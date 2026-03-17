import cv2
import numpy as np
from pathlib import Path
from typing import List, Tuple, Optional
import json
class DroneVideoProcessor:
    def __init__(self, video_path: str, output_dir: str = './processed_frames'):
        self.video_path = video_path
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.cap = cv2.VideoCapture(video_path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.orb = cv2.ORB_create(nfeatures=2000)
        self.bf_matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)   
        print(f"Video: {video_path}")
        print(f"FPS: {self.fps}, Frames: {self.total_frames}")
        print(f"Resolution: {self.width}x{self.height}")
    def extract_frames(self, 
                       frame_interval: int = 30,
                       quality: int = 95) -> List[str]:
        extracted_frames = []
        frame_count = 0
        print(f"Extracting frames (interval={frame_interval})...")
        while True:
            ret, frame = self.cap.read()
            if not ret:
                break
            if frame_count % frame_interval == 0:
                frame_path = self.output_dir / f"frame_{frame_count:06d}.jpg"
                cv2.imwrite(str(frame_path), frame, 
                           [cv2.IMWRITE_JPEG_QUALITY, quality])
                extracted_frames.append(str(frame_path))
            frame_count += 1
            if frame_count % 100 == 0:
                print(f"Processed {frame_count}/{self.total_frames} frames")
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  
        print(f"✓ Extracted {len(extracted_frames)} frames")
        return extracted_frames
    def estimate_camera_motion(self, 
                               prev_frame: np.ndarray,
                               curr_frame: np.ndarray) -> Tuple[np.ndarray, float]:
        prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
        curr_gray = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)
        kp1, des1 = self.orb.detectAndCompute(prev_gray, None)
        kp2, des2 = self.orb.detectAndCompute(curr_gray, None)
        if des1 is None or des2 is None:
            return np.eye(3), 0.0
        matches = self.bf_matcher.knnMatch(des1, des2, k=2)
        good_matches = []
        for match_pair in matches:
            if len(match_pair) == 2:
                m, n = match_pair
                if m.distance < 0.75 * n.distance:
                    good_matches.append(m)
        
        if len(good_matches) < 10:
            return np.eye(3), 0.0
        src_pts = np.float32([kp1[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
        dst_pts = np.float32([kp2[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)
        M, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
        if M is None:
            return np.eye(3), 0.0
        confidence = np.sum(mask) / len(mask) if mask is not None else 0.0
        return M, confidence
    def build_trajectory(self, 
                        frame_paths: List[str],
                        pixel_to_meter: float = 0.01) -> List[dict]:
        trajectory = []
        current_position = np.array([0.0, 0.0])
        print("Building trajectory from visual odometry...")
        prev_frame = None
        for i, frame_path in enumerate(frame_paths):
            frame = cv2.imread(frame_path)
            if prev_frame is not None:
                M, confidence = self.estimate_camera_motion(prev_frame, frame)
                if M is not None and confidence > 0.3:
                    dx = M[0, 2] * pixel_to_meter
                    dy = M[1, 2] * pixel_to_meter
                    current_position += np.array([dx, dy])
            trajectory.append({
                'frame_id': i,
                'frame_path': frame_path,
                'position_x': float(current_position[0]),
                'position_y': float(current_position[1]),
                'confidence': float(confidence) if prev_frame is not None else 1.0
            })
            prev_frame = frame.copy()
            if (i + 1) % 10 == 0:
                print(f"Processed {i + 1}/{len(frame_paths)} frames")
        print("✓ Trajectory built")
        return trajectory
    def save_trajectory(self, trajectory: List[dict], output_path: str):
        with open(output_path, 'w') as f:
            json.dump(trajectory, f, indent=2)
        print(f"✓ Trajectory saved to {output_path}")
    def visualize_trajectory(self, 
                            trajectory: List[dict],
                            output_path: str = './trajectory.png'):
        positions = np.array([[t['position_x'], t['position_y']] for t in trajectory])
        import matplotlib.pyplot as plt
        plt.figure(figsize=(12, 10))
        plt.plot(positions[:, 0], positions[:, 1], 'b-', linewidth=2)
        plt.scatter(positions[0, 0], positions[0, 1], c='green', s=100, label='Start')
        plt.scatter(positions[-1, 0], positions[-1, 1], c='red', s=100, label='End')
        plt.xlabel('X Position (m)')
        plt.ylabel('Y Position (m)')
        plt.title('Drone Trajectory (Visual Odometry)')
        plt.legend()
        plt.grid(True)
        plt.axis('equal')
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        print(f"✓ Trajectory visualization saved to {output_path}")
    def __del__(self):
        """Release video capture"""
        if hasattr(self, 'cap'):
            self.cap.release()
class FrameToCoordinateMapper:
    def __init__(self, reference_lat: float, reference_lon: float):
        self.ref_lat = reference_lat
        self.ref_lon = reference_lon
        self.meters_per_degree_lat = 111320
        self.meters_per_degree_lon = 111320 * np.cos(np.radians(reference_lat))
    def relative_to_gps(self, x_meters: float, y_meters: float) -> Tuple[float, float]:
        lat = self.ref_lat + (y_meters / self.meters_per_degree_lat)
        lon = self.ref_lon + (x_meters / self.meters_per_degree_lon)
        return lat, lon
    def add_gps_to_trajectory(self, trajectory: List[dict]) -> List[dict]:
        for point in trajectory:
            lat, lon = self.relative_to_gps(point['position_x'], point['position_y'])
            point['latitude'] = float(lat)
            point['longitude'] = float(lon)
            point['position_x'] = float(point['position_x'])
            point['position_y'] = float(point['position_y'])
            point['confidence'] = float(point['confidence'])
        return trajectory
def process_drone_video(
    video_path: str,
    reference_lat: float = 11.4102,
    reference_lon: float = 76.6950,
    frame_interval: int = 30
):
    processor = DroneVideoProcessor(video_path)
    frame_paths = processor.extract_frames(frame_interval=frame_interval)
    trajectory = processor.build_trajectory(frame_paths)
    mapper = FrameToCoordinateMapper(reference_lat, reference_lon)
    trajectory = mapper.add_gps_to_trajectory(trajectory)
    output_json = Path(processor.output_dir) / 'trajectory.json'
    processor.save_trajectory(trajectory, str(output_json))
    processor.visualize_trajectory(trajectory, 
str(Path(processor.output_dir) / 'trajectory.png'))
    return frame_paths, trajectory
if __name__ == '__main__':
    video_path = './drone_footage.mp4'
    frame_paths, trajectory = process_drone_video(video_path)
    print(f"\n✓ Video processing complete!")
    print(f"Frames extracted: {len(frame_paths)}")
    print(f"Trajectory points: {len(trajectory)}")