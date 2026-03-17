"""
Duplicate Detection Module
Identifies when the same plant appears in multiple frames
"""

import numpy as np
from typing import List, Dict, Set, Tuple
from scipy.spatial.distance import euclidean
from collections import defaultdict
import cv2


class DuplicateDetector:
    """Detect and merge duplicate weed detections across frames"""
    
    def __init__(self, 
                 spatial_threshold: float = 5.0,  # meters
                 temporal_threshold: int = 10,     # frames
                 feature_similarity_threshold: float = 0.7):
        """
        Args:
            spatial_threshold: Max distance (meters) to consider same plant
            temporal_threshold: Max frame difference to compare
            feature_similarity_threshold: Min similarity score (0-1)
        """
        self.spatial_threshold = spatial_threshold
        self.temporal_threshold = temporal_threshold
        self.feature_similarity_threshold = feature_similarity_threshold
        
        # For feature extraction
        self.sift = cv2.SIFT_create(nfeatures=100)
        self.matcher = cv2.BFMatcher(cv2.NORM_L2, crossCheck=False)
    
    def extract_plant_features(self, 
                               frame_path: str, 
                               bbox: List[float]) -> np.ndarray:
        """
        Extract visual features from detected plant region
        Args:
            frame_path: Path to frame image
            bbox: [x1, y1, x2, y2]
        Returns:
            Feature descriptor
        """
        try:
            image = cv2.imread(frame_path)
            if image is None:
                return None
            
            x1, y1, x2, y2 = [int(v) for v in bbox]
            
            # Extract region with padding
            h, w = image.shape[:2]
            pad = 10
            x1 = max(0, x1 - pad)
            y1 = max(0, y1 - pad)
            x2 = min(w, x2 + pad)
            y2 = min(h, y2 + pad)
            
            crop = image[y1:y2, x1:x2]
            
            if crop.size == 0:
                return None
            
            # Convert to grayscale
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            
            # Extract SIFT features
            keypoints, descriptors = self.sift.detectAndCompute(gray, None)
            
            if descriptors is None or len(descriptors) == 0:
                # Fallback: use color histogram
                hist = cv2.calcHist([crop], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256])
                return cv2.normalize(hist, hist).flatten()
            
            # Use mean descriptor as feature
            return np.mean(descriptors, axis=0)
            
        except Exception as e:
            print(f"Error extracting features: {e}")
            return None

    def save_detected_image(self, frame_path: str, bbox: List[float], output_path: str):
        """
        Saves an image with a bounding box drawn around the detected region.
        Args:
            frame_path: Path to the input image
            bbox: [x1, y1, x2, y2] bounding box coordinates
            output_path: Path to save the output image with the bounding box
        """
        try:
            # Read the image
            image = cv2.imread(frame_path)
            if image is None:
                print(f"Failed to load image: {frame_path}")
                return

            x1, y1, x2, y2 = [int(v) for v in bbox]

            # Draw a bounding box around the detected region
            color = (0, 255, 0)  # Green bounding box
            thickness = 2  # Thickness of the bounding box
            image_with_bbox = cv2.rectangle(image.copy(), (x1, y1), (x2, y2), color, thickness)

            # Save the image with bounding box
            cv2.imwrite(output_path, image_with_bbox)
            print(f"Image saved with bounding box at: {output_path}")

        except Exception as e:
            print(f"Error saving detected image: {e}")

    def calculate_similarity(self, 
                            features1: np.ndarray, 
                            features2: np.ndarray) -> float:
        if features1 is None or features2 is None:
            return 0.0
        
        # Ensure both feature vectors are of the same size
        if features1.shape != features2.shape:
            print(f"Feature sizes do not match: {features1.shape} vs {features2.shape}")
            return 0.0
        
        # Cosine similarity
        dot_product = np.dot(features1, features2)
        norm1 = np.linalg.norm(features1)
        norm2 = np.linalg.norm(features2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        similarity = dot_product / (norm1 * norm2)
        return (similarity + 1) / 2  # Normalize to 0-1

    
    def detect_duplicates(self, detection_results: List[Dict]) -> Dict:
        """
        Identify duplicate detections across frames
        Returns: Dictionary mapping unique plant IDs to detection instances
        """
        print("Detecting duplicate plants across frames...")
        
        # Build spatial index
        plants_by_location = defaultdict(list)
        
        # Extract features for all detections
        for frame_result in detection_results:
            frame_id = frame_result['frame_id']
            frame_path = frame_result['frame_path']
            
            for det_idx, detection in enumerate(frame_result['detections']):
                lat = frame_result['latitude']
                lon = frame_result['longitude']
                
                # Create unique detection ID
                det_id = f"{frame_id}_{det_idx}"
                
                # Extract features
                features = self.extract_plant_features(frame_path, detection['bbox'])
                
                detection_info = {
                    'id': det_id,
                    'frame_id': frame_id,
                    'frame_path': frame_path,
                    'detection': detection,
                    'latitude': lat,
                    'longitude': lon,
                    'features': features,
                    'position': (frame_result['position_x'], frame_result['position_y'])
                }
                #bbox = detection['bbox']
                #output_image_path = f"output_with_bbox_{frame_id}_{det_idx}.jpg"  # Path to save the image
                #self.save_detected_image(frame_path, bbox, output_image_path)
                grid_key = (int(lat * 1000), int(lon * 1000))  # ~100m grid cells
                plants_by_location[grid_key].append(detection_info)
        
        # Find duplicates within each grid cell
        unique_plants = {}
        plant_id_counter = 0
        detection_to_plant = {}  # Maps detection_id to plant_id
        
        for grid_key, detections in plants_by_location.items():
            # Sort by frame_id
            detections.sort(key=lambda x: x['frame_id'])
            
            for det in detections:
                det_id = det['id']
                
                # Check if this detection matches any existing plant
                matched_plant_id = None
                best_match_score = 0.0
                
                for plant_id, plant_data in unique_plants.items():
                    # Get representative detection from this plant
                    representative = plant_data['detections'][0]
                    
                    # Check temporal proximity
                    frame_diff = abs(det['frame_id'] - representative['frame_id'])
                    if frame_diff > self.temporal_threshold:
                        continue
                    
                    # Check spatial proximity
                    spatial_dist = euclidean(det['position'], representative['position'])
                    if spatial_dist > self.spatial_threshold:
                        continue
                    
                    # Check species match
                    if det['detection']['class_name'] != representative['detection']['class_name']:
                        continue
                    
                    # Check visual similarity
                    if det['features'] is not None and representative['features'] is not None:
                        similarity = self.calculate_similarity(det['features'], representative['features'])
                        
                        if similarity > best_match_score:
                            best_match_score = similarity
                            if similarity >= self.feature_similarity_threshold:
                                matched_plant_id = plant_id
                
                # Assign to plant
                if matched_plant_id is not None:
                    # Add to existing plant
                    unique_plants[matched_plant_id]['detections'].append(det)
                    unique_plants[matched_plant_id]['count'] += 1
                    detection_to_plant[det_id] = matched_plant_id
                else:
                    # Create new plant
                    plant_id = f"plant_{plant_id_counter}"
                    plant_id_counter += 1
                    
                    unique_plants[plant_id] = {
                        'plant_id': plant_id,
                        'species': det['detection']['class_name'],
                        'first_seen_frame': det['frame_id'],
                        'detections': [det],
                        'count': 1,
                        'avg_confidence': det['detection']['confidence']
                    }
                    detection_to_plant[det_id] = plant_id
        
        # Calculate average positions and confidences
        for plant_id, plant_data in unique_plants.items():
            detections = plant_data['detections']
            
            avg_lat = np.mean([d['latitude'] for d in detections])
            avg_lon = np.mean([d['longitude'] for d in detections])
            avg_conf = np.mean([d['detection']['confidence'] for d in detections])
            
            plant_data['latitude'] = float(avg_lat)
            plant_data['longitude'] = float(avg_lon)
            plant_data['avg_confidence'] = float(avg_conf)
            plant_data['position_x'] = float(np.mean([d['position'][0] for d in detections]))
            plant_data['position_y'] = float(np.mean([d['position'][1] for d in detections]))
        
        print(f"✓ Found {len(unique_plants)} unique plants from {sum(len(r['detections']) for r in detection_results)} detections")
        
        return {
            'unique_plants': unique_plants,
            'detection_to_plant_map': detection_to_plant,
            'total_detections': sum(len(r['detections']) for r in detection_results),
            'unique_count': len(unique_plants)
        }
    
    def merge_duplicate_detections(self, 
                                   detection_results: List[Dict]) -> Tuple[List[Dict], Dict]:
        """
        Remove duplicates and return cleaned results
        Returns: (cleaned_results, duplicate_info)
        """
        duplicate_info = self.detect_duplicates(detection_results)
        
        # Create cleaned results with unique plants only
        cleaned_results = []
        seen_plants = set()
        
        for frame_result in detection_results:
            frame_detections = []
            
            for det_idx, detection in enumerate(frame_result['detections']):
                det_id = f"{frame_result['frame_id']}_{det_idx}"
                plant_id = duplicate_info['detection_to_plant_map'].get(det_id)
                
                if plant_id and plant_id not in seen_plants:
                    # First time seeing this plant - keep it
                    frame_detections.append(detection)
                    seen_plants.add(plant_id)
            
            if frame_detections:
                cleaned_frame = frame_result.copy()
                cleaned_frame['detections'] = frame_detections
                cleaned_frame['weed_count'] = len(frame_detections)
                cleaned_results.append(cleaned_frame)
        
        print(f"✓ Reduced from {duplicate_info['total_detections']} to {len(seen_plants)} unique detections")
        
        return cleaned_results, duplicate_info


def apply_duplicate_detection(detection_results: List[Dict],
                              spatial_threshold: float = 5.0) -> Tuple[List[Dict], Dict]:
    """
    Convenience function to apply duplicate detection
    """
    detector = DuplicateDetector(spatial_threshold=spatial_threshold)
    return detector.merge_duplicate_detections(detection_results)