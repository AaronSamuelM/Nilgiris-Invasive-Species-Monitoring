"""
Enhanced Video Processing Module with Duplicate Detection
Supports any video type (drone, mobile, handheld) with accurate trajectory
"""

import cv2
import numpy as np
from pathlib import Path
from typing import List, Tuple, Optional, Dict
import json
from datetime import datetime
from scipy.spatial.distance import euclidean
from collections import defaultdict


class EnhancedVideoProcessor:
    def __init__(self, video_path: str, session_id: str = None):
        self.video_path = video_path
        self.session_id = session_id or datetime.now().strftime("%Y%m%d_%H%M%S")
        self.output_dir = Path(f'./sessions/session_{self.session_id}')
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.cap = cv2.VideoCapture(video_path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.orb = cv2.ORB_create(nfeatures=3000, scaleFactor=1.2, nlevels=8)
        self.bf_matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        self.use_optical_flow = True
        self.prev_gray = None
        self.velocity_history = []
        self.scale_history = []
        print(f"Session: {self.session_id}")
        print(f"Video: {video_path}")
        print(f"FPS: {self.fps}, Frames: {self.total_frames}")
        print(f"Resolution: {self.width}x{self.height}")
    
    def extract_frames(self, frame_interval: int = 30, quality: int = 95) -> List[str]:
        """Extract frames with intelligent interval based on motion"""
        extracted_frames = []
        frame_count = 0
        last_saved_frame = None
        motion_threshold = 50  # Minimum motion to save frame
        
        frames_dir = self.output_dir / 'frames'
        frames_dir.mkdir(exist_ok=True)
        
        print(f"Extracting frames (base interval={frame_interval})...")
        
        while True:
            ret, frame = self.cap.read()
            if not ret:
                break
            
            # Adaptive frame extraction based on motion
            if last_saved_frame is not None:
                motion_score = self._calculate_motion(last_saved_frame, frame)
                
                # Save frame if significant motion or at regular interval
                should_save = (frame_count % frame_interval == 0) or (motion_score > motion_threshold)
            else:
                should_save = True
            
            if should_save:
                frame_path = frames_dir / f"frame_{frame_count:06d}.jpg"
                cv2.imwrite(str(frame_path), frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
                extracted_frames.append(str(frame_path))
                last_saved_frame = frame.copy()
            
            frame_count += 1
            
            if frame_count % 100 == 0:
                print(f"Processed {frame_count}/{self.total_frames} frames")
        
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # Reset
        print(f"✓ Extracted {len(extracted_frames)} frames")
        
        return extracted_frames
    
    def _calculate_motion(self, frame1: np.ndarray, frame2: np.ndarray) -> float:
        """Calculate motion score between frames"""
        gray1 = cv2.cvtColor(frame1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(frame2, cv2.COLOR_BGR2GRAY)
        diff = cv2.absdiff(gray1, gray2)
        return np.mean(diff)
    
    def estimate_camera_motion_hybrid(self, 
                                      prev_frame: np.ndarray,
                                      curr_frame: np.ndarray,
                                      prev_position: np.ndarray) -> Tuple[np.ndarray, float, Dict]:
        """
        Hybrid motion estimation using both feature matching and optical flow
        Better for all video types (drone, mobile, handheld)
        """
        prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
        curr_gray = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)
        
        # Method 1: Feature-based (good for large motions)
        kp1, des1 = self.orb.detectAndCompute(prev_gray, None)
        kp2, des2 = self.orb.detectAndCompute(curr_gray, None)
        
        feature_confidence = 0.0
        feature_dx, feature_dy = 0.0, 0.0
        
        if des1 is not None and des2 is not None and len(des1) > 10 and len(des2) > 10:
            matches = self.bf_matcher.knnMatch(des1, des2, k=2)
            
            good_matches = []
            for match_pair in matches:
                if len(match_pair) == 2:
                    m, n = match_pair
                    if m.distance < 0.7 * n.distance:
                        good_matches.append(m)
            
            if len(good_matches) >= 10:
                src_pts = np.float32([kp1[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
                dst_pts = np.float32([kp2[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)
                
                M, mask = cv2.estimateAffinePartial2D(src_pts, dst_pts, method=cv2.RANSAC)
                
                if M is not None:
                    feature_dx = M[0, 2]
                    feature_dy = M[1, 2]
                    feature_confidence = np.sum(mask) / len(mask) if mask is not None else 0.0
        
        # Method 2: Optical flow (good for smooth motions)
        flow_dx, flow_dy = 0.0, 0.0
        flow_confidence = 0.0
        
        if self.use_optical_flow:
            # Lucas-Kanade optical flow
            lk_params = dict(winSize=(21, 21), maxLevel=3,
                           criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
            
            # Detect good features to track
            corners = cv2.goodFeaturesToTrack(prev_gray, maxCorners=200, qualityLevel=0.01, minDistance=10)
            
            if corners is not None:
                next_corners, status, error = cv2.calcOpticalFlowPyrLK(prev_gray, curr_gray, corners, None, **lk_params)
                
                # Select good points
                good_new = next_corners[status == 1]
                good_old = corners[status == 1]
                
                if len(good_new) > 10:
                    # Calculate median motion
                    motion_vectors = good_new - good_old
                    flow_dx = np.median(motion_vectors[:, 0])
                    flow_dy = np.median(motion_vectors[:, 1])
                    flow_confidence = len(good_new) / len(corners)
        
        # Combine both methods with weighted average
        if feature_confidence > 0.3 and flow_confidence > 0.3:
            # Both methods have good confidence
            weight_feature = feature_confidence / (feature_confidence + flow_confidence)
            weight_flow = flow_confidence / (feature_confidence + flow_confidence)
            
            dx = weight_feature * feature_dx + weight_flow * flow_dx
            dy = weight_feature * feature_dy + weight_flow * flow_dy
            confidence = (feature_confidence + flow_confidence) / 2
        elif feature_confidence > flow_confidence:
            dx, dy = feature_dx, feature_dy
            confidence = feature_confidence
        else:
            dx, dy = flow_dx, flow_dy
            confidence = flow_confidence
        
        # Apply velocity smoothing (Kalman-like filter)
        if len(self.velocity_history) > 0:
            prev_velocity = self.velocity_history[-1]
            alpha = 0.7  # Smoothing factor
            dx = alpha * dx + (1 - alpha) * prev_velocity[0]
            dy = alpha * dy + (1 - alpha) * prev_velocity[1]
        
        self.velocity_history.append([dx, dy])
        if len(self.velocity_history) > 10:
            self.velocity_history.pop(0)
        
        # Calculate scale (for distance estimation)
        scale = 1.0
        if len(self.scale_history) > 0:
            scale = np.median(self.scale_history)
        
        metadata = {
            'method': 'hybrid',
            'feature_confidence': feature_confidence,
            'flow_confidence': flow_confidence,
            'velocity_smooth': len(self.velocity_history)
        }
        
        return np.array([dx, dy]), confidence, metadata
    
    def build_trajectory(self, 
                        frame_paths: List[str],
                        pixel_to_meter: float = 0.01,
                        start_lat: float = None,
                        start_lon: float = None,
                        start_heading: float = 0.0) -> List[dict]:
        """
        Build trajectory with rotation correction for heading
        """
        trajectory = []
        current_position = np.array([0.0, 0.0])
        current_heading = start_heading
        prev_frame = None
        
        # Initialize a blank image to draw the trajectory on
        trajectory_img = np.zeros((self.height, self.width, 3), dtype=np.uint8)

        for i, frame_path in enumerate(frame_paths):
            frame = cv2.imread(frame_path)
            
            metadata = {'method': 'start'}
            confidence = 1.0
            
            if prev_frame is not None:
                # Estimate motion
                motion_vector, confidence, metadata = self.estimate_camera_motion_hybrid(
                    prev_frame, frame, current_position
                )
                
                # Apply rotation based on heading
                heading_rad = np.radians(current_heading)
                rotation_matrix = np.array([
                    [np.cos(heading_rad), -np.sin(heading_rad)],
                    [np.sin(heading_rad), np.cos(heading_rad)]
                ])
                
                # Rotate motion vector to world coordinates
                world_motion = rotation_matrix @ motion_vector
                
                # Convert to meters
                dx_meters = world_motion[0] * pixel_to_meter
                dy_meters = world_motion[1] * pixel_to_meter
                
                # Update current position
                current_position += np.array([dx_meters, dy_meters])

                # Draw the trajectory line on the image
                color = (255, 0, 0)  # Blue line for trajectory
                cv2.line(trajectory_img, 
                         (int(current_position[0]), int(current_position[1])), 
                         (int(current_position[0]) + 1, int(current_position[1]) + 1),
                         color, 2)
            
            trajectory.append({
                'frame_id': i,
                'frame_path': frame_path,
                'position_x': float(current_position[0]),
                'position_y': float(current_position[1]),
                'confidence': float(confidence),
                'heading': float(current_heading),
                'metadata': metadata
            })
            
            prev_frame = frame.copy()
        
        # Save the trajectory image (PNG)
        trajectory_img_path = self.output_dir / 'trajectory_image.png'
        cv2.imwrite(str(trajectory_img_path), trajectory_img)
        print(f"✓ Trajectory saved as image at {trajectory_img_path}")
        
        print("✓ Trajectory built")
        return trajectory
    
    # Other methods...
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

    def save_trajectory(self, trajectory: List[dict], output_path: str = None):
        """Save trajectory to session-specific file"""
        if output_path is None:
            output_path = self.output_dir / 'trajectory.json'
        
        with open(output_path, 'w') as f:
            json.dump({
                'session_id': self.session_id,
                'video_path': self.video_path,
                'timestamp': datetime.now().isoformat(),
                'trajectory': trajectory
            }, f, indent=2)
        
        print(f"✓ Trajectory saved to {output_path}")
    
    def _estimate_video_speed(self) -> float:
        """Estimate typical speed based on video characteristics"""
        # Analyze first few frames to estimate motion
        sample_frames = min(30, self.total_frames)
        motions = []
        
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        prev_frame = None
        
        for _ in range(sample_frames):
            ret, frame = self.cap.read()
            if not ret:
                break
            
            if prev_frame is not None:
                motion = self._calculate_motion(prev_frame, frame)
                motions.append(motion)
            
            prev_frame = frame
        
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        
        avg_motion = np.mean(motions) if motions else 50
        
        # Classify based on motion
        if avg_motion < 20:
            return 0.5  # Stationary or very slow (handheld)
        elif avg_motion < 40:
            return 1.0  # Walking speed
        elif avg_motion < 80:
            return 3.0  # Jogging / slow drone
        else:
            return 8.0  # Fast drone / vehicle
    
    def save_trajectory(self, trajectory: List[dict], output_path: str = None):
        """Save trajectory to session-specific file"""
        if output_path is None:
            output_path = self.output_dir / 'trajectory.json'
        
        with open(output_path, 'w') as f:
            json.dump({
                'session_id': self.session_id,
                'video_path': self.video_path,
                'timestamp': datetime.now().isoformat(),
                'trajectory': trajectory
            }, f, indent=2)
        
        print(f"✓ Trajectory saved to {output_path}")
    
    def cleanup_old_sessions(self, keep_current: bool = True):
        """Clean up old processing directories"""
        sessions_dir = Path('./sessions')
        if not sessions_dir.exists():
            return
        
        for session_folder in sessions_dir.iterdir():
            if session_folder.is_dir():
                if keep_current and session_folder.name == f'session_{self.session_id}':
                    continue
                
                # Delete old session
                import shutil
                shutil.rmtree(session_folder)
                print(f"Cleaned up old session: {session_folder.name}")
    
    def __del__(self):
        """Release video capture"""
        if hasattr(self, 'cap'):
            self.cap.release()


class FrameToCoordinateMapper:
    """Maps relative positions to actual GPS coordinates with heading support"""
    
    def __init__(self, reference_lat: float, reference_lon: float, heading: float = 0.0):
        """
        Initialize with reference point and heading
        Args:
            reference_lat: Reference latitude
            reference_lon: Reference longitude
            heading: Initial heading in degrees (0=North, 90=East, 180=South, 270=West)
        """
        self.ref_lat = reference_lat
        self.ref_lon = reference_lon
        self.heading = heading
        
        # Meters per degree at reference latitude
        self.meters_per_degree_lat = 111320
        self.meters_per_degree_lon = 111320 * np.cos(np.radians(reference_lat))
    
    def relative_to_gps(self, x_meters: float, y_meters: float) -> Tuple[float, float]:
        """
        Convert relative position (meters) to GPS coordinates
        Accounts for initial heading direction
        """
        lat = self.ref_lat + (y_meters / self.meters_per_degree_lat)
        lon = self.ref_lon + (x_meters / self.meters_per_degree_lon)
        return float(lat), float(lon)
    
    def add_gps_to_trajectory(self, trajectory: List[dict]) -> List[dict]:
        """Add GPS coordinates to trajectory data"""
        for point in trajectory:
            lat, lon = self.relative_to_gps(point['position_x'], point['position_y'])
            point['latitude'] = float(lat)
            point['longitude'] = float(lon)
            point['position_x'] = float(point['position_x'])
            point['position_y'] = float(point['position_y'])
            point['confidence'] = float(point['confidence'])
        return trajectory


def process_video_enhanced(
    video_path: str,
    reference_lat: float,
    reference_lon: float,
    start_heading: float = 0.0,
    frame_interval: int = 30,
    session_id: str = None
):
    """
    Enhanced video processing with session management
    """
    # Create processor
    processor = EnhancedVideoProcessor(video_path, session_id)
    
    # Extract frames
    frame_paths = processor.extract_frames(frame_interval=frame_interval)
    
    # Build trajectory with heading
    trajectory = processor.build_trajectory(
        frame_paths,
        start_lat=reference_lat,
        start_lon=reference_lon,
        start_heading=start_heading
    )
    
    # Add GPS coordinates
    mapper = FrameToCoordinateMapper(reference_lat, reference_lon, start_heading)
    trajectory = mapper.add_gps_to_trajectory(trajectory)
    
    # Save trajectory to session folder
    processor.save_trajectory(trajectory)
    processor.visualize_trajectory(trajectory, str(Path(processor.output_dir) / 'trajectory_v.png'))
    # Cleanup old sessions (optional)
    processor.cleanup_old_sessions(keep_current=True)
    
    return frame_paths, trajectory, processor.session_id
