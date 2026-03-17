import cv2
import numpy as np
from ultralytics import YOLO
from pathlib import Path
from typing import List, Dict, Tuple
import json
import math
class WeedDetector:
    def __init__(self, model_path: str, conf_threshold: float = 0.25):
        self.model = YOLO(model_path)
        self.conf_threshold = conf_threshold
        self.class_names = ['Cestrum', 'Parthenium', 'Solanum'] 
        print(f"✓ Model loaded: {model_path}")
    def detect_weeds(self, image_path: str) -> List[Dict]:
        results = self.model(image_path, conf=self.conf_threshold, verbose=False)   
        detections = []
        for result in results:
            boxes = result.boxes
            
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                confidence = float(box.conf[0].cpu().numpy())
                class_id = int(box.cls[0].cpu().numpy())
                
                detections.append({
                    'bbox': [float(x1), float(y1), float(x2), float(y2)],
                    'confidence': confidence,
                    'class_id': class_id,
                    'class_name': self.class_names[class_id],
                    'center': [float((x1 + x2) / 2), float((y1 + y2) / 2)]
                })  
        return detections
    def process_frames_batch(self, 
                            frame_paths: List[str],
                            trajectory: List[Dict]) -> List[Dict]:
        results = []
        print(f"Processing {len(frame_paths)} frames...")
        for i, frame_path in enumerate(frame_paths):
            detections = self.detect_weeds(frame_path)  
            traj_data = trajectory[i] if i < len(trajectory) else {}
            frame_result = {
                'frame_id': i,
                'frame_path': frame_path,
                'latitude': traj_data.get('latitude', 0),
                'longitude': traj_data.get('longitude', 0),
                'position_x': traj_data.get('position_x', 0),
                'position_y': traj_data.get('position_y', 0),
                'detections': detections,
                'weed_count': len(detections)
            }  
            results.append(frame_result)
            if (i + 1) % 10 == 0:
                print(f"Processed {i + 1}/{len(frame_paths)} frames")
        print("✓ Batch processing complete")
        return results
    def draw_detections(self, 
                       image_path: str,
                       detections: List[Dict],
                       output_path: str = None) -> np.ndarray:
        image = cv2.imread(image_path)
        colors = {
            'Cestrum': (255, 0, 0), 
            'Parthenium': (0, 255, 0),
            'Solanum': (0, 0, 255) 
        }
        for det in detections:
            x1, y1, x2, y2 = [int(v) for v in det['bbox']]
            class_name = det['class_name']
            confidence = det['confidence']
            color = colors.get(class_name, (255, 255, 255))
            cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
            label = f"{class_name} {confidence:.2f}"
            (w, h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1)
            cv2.rectangle(image, (x1, y1 - 20), (x1 + w, y1), color, -1)
            cv2.putText(image, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        if output_path:
            cv2.imwrite(output_path, image)
        return image
class InvasiveSpeciesAnalyzer:
    def __init__(self, detection_results: List[Dict]):
        self.results = detection_results
    def calculate_weed_density(self) -> Dict:
        species_counts = {'Cestrum': 0, 'Parthenium': 0, 'Solanum': 0}
        total_area = len(self.results)  # frames as proxy for area
        for result in self.results:
            for det in result['detections']:
                species_counts[det['class_name']] += 1
        density = {
            species: count / total_area if total_area > 0 else 0
            for species, count in species_counts.items()
        }
        return density
    
    def _degrees_to_meters(self, lat: float, lon_degrees: float) -> float:
        """
        Convert degrees of longitude to meters at a given latitude
        At equator: 1 degree longitude ≈ 111,320 meters
        At latitude lat: 1 degree longitude ≈ 111,320 * cos(lat) meters
        """
        return 111320.0 * math.cos(math.radians(lat))
    
    def _calculate_grid_area(self, grid_size_degrees: float, center_lat: float) -> float:
        """
        Calculate the area of a grid cell in square meters
        Args:
            grid_size_degrees: Grid cell size in degrees (same for lat and lon)
            center_lat: Center latitude of the grid cell
        Returns:
            Area in square meters
        """
        # 1 degree of latitude ≈ 111,320 meters (constant)
        lat_size_meters = grid_size_degrees * 111320.0
        
        # 1 degree of longitude varies with latitude
        lon_size_meters = grid_size_degrees * self._degrees_to_meters(center_lat, grid_size_degrees)
        
        # Area = width * height
        area_sq_meters = lat_size_meters * lon_size_meters
        return area_sq_meters
    
    def _calculate_radius_from_area(self, area_sq_meters: float, grid_size_degrees: float, center_lat: float) -> float:
        """
        Calculate radius (in meters) for a circular zone that represents the grid cell
        Uses half the diagonal of the grid cell to prevent overlaps with adjacent cells
        """
        if area_sq_meters <= 0:
            return 20.0  # Minimum radius of 20 meters
        
        # Calculate grid cell dimensions in meters
        lat_size_meters = grid_size_degrees * 111320.0
        lon_size_meters = grid_size_degrees * self._degrees_to_meters(center_lat, grid_size_degrees)
        
        # Use half the diagonal to ensure no overlap with adjacent cells
        # Diagonal = sqrt(width² + height²)
        diagonal = math.sqrt(lat_size_meters**2 + lon_size_meters**2)
        radius = diagonal / 2.0
        
        # Cap at reasonable maximum (50m) and minimum (15m)
        radius = max(15.0, min(radius, 50.0))
        return radius
    
    def find_hotspots(self, grid_size: float = 0.001) -> List[Dict]:
        """
        Find hotspots using a geographic grid
        Args:
            grid_size: Grid cell size in degrees (default 0.001 ≈ 111 meters)
        Returns:
            List of hotspot dictionaries with accurate area and radius calculations
        """
        grid = {}
        
        # First pass: collect all detections into grid cells
        for result in self.results:
            lat = result['latitude']
            lon = result['longitude']
            
            # Properly calculate grid cell indices
            # Use floor division to ensure consistent grid cell assignment
            grid_lat_idx = int(math.floor(lat / grid_size))
            grid_lon_idx = int(math.floor(lon / grid_size))
            grid_key = (grid_lat_idx, grid_lon_idx)
            
            if grid_key not in grid:
                # Calculate actual center of the grid cell
                lat_min = grid_lat_idx * grid_size
                lat_max = (grid_lat_idx + 1) * grid_size
                lon_min = grid_lon_idx * grid_size
                lon_max = (grid_lon_idx + 1) * grid_size
                
                lat_center = (lat_min + lat_max) / 2.0
                lon_center = (lon_min + lon_max) / 2.0
                
                # Calculate area of this grid cell
                area_sq_meters = self._calculate_grid_area(grid_size, lat_center)
                
                grid[grid_key] = {
                    'lat_center': lat_center,
                    'lon_center': lon_center,
                    'lat_min': lat_min,
                    'lat_max': lat_max,
                    'lon_min': lon_min,
                    'lon_max': lon_max,
                    'area_sq_meters': area_sq_meters,
                    'weed_count': 0,
                    'species_breakdown': {'Cestrum': 0, 'Parthenium': 0, 'Solanum': 0},
                    'detection_points': []  # Store actual detection locations
                }
            
            # Add detection to grid cell
            grid[grid_key]['weed_count'] += result['weed_count']
            grid[grid_key]['detection_points'].append({
                'lat': lat,
                'lon': lon,
                'weed_count': result['weed_count']
            })
            
            # Count species
            for det in result['detections']:
                species = det['class_name']
                grid[grid_key]['species_breakdown'][species] += 1
        
        # Second pass: create hotspots with accurate area and radius
        hotspots = []
        for key, data in grid.items():
            # Only create hotspots for cells with significant weed counts (at least 2 weeds)
            if data['weed_count'] < 2:
                continue
            
            # Calculate radius based on grid cell size (half diagonal to prevent overlaps)
            radius_meters = self._calculate_radius_from_area(
                data['area_sq_meters'], 
                grid_size, 
                data['lat_center']
            )
            
            # Calculate weed density (weeds per square meter)
            weed_density = data['weed_count'] / data['area_sq_meters'] if data['area_sq_meters'] > 0 else 0
            
            hotspot = {
                'latitude': data['lat_center'],
                'longitude': data['lon_center'],
                'weed_count': data['weed_count'],
                'species': data['species_breakdown'],
                'dominant_species': max(data['species_breakdown'], 
                                       key=data['species_breakdown'].get) if data['species_breakdown'] else 'Unknown',
                'area_sq_meters': data['area_sq_meters'],
                'area_hectares': data['area_sq_meters'] / 10000.0,  # Convert to hectares
                'radius_meters': radius_meters,
                'weed_density': weed_density,  # weeds per square meter
                'bounds': {
                    'min_lat': data['lat_min'],
                    'max_lat': data['lat_max'],
                    'min_lon': data['lon_min'],
                    'max_lon': data['lon_max']
                }
            }
            hotspots.append(hotspot)
        
        # Deduplicate: merge hotspots that are too close together
        hotspots = self._deduplicate_hotspots(hotspots, min_distance_meters=100.0)
        
        # Sort by weed count (descending)
        hotspots.sort(key=lambda x: x['weed_count'], reverse=True)
        
        return hotspots
    
    def _deduplicate_hotspots(self, hotspots: List[Dict], min_distance_meters: float = 100.0) -> List[Dict]:
        """
        Merge hotspots that are too close together
        Args:
            hotspots: List of hotspot dictionaries
            min_distance_meters: Minimum distance between hotspot centers (in meters)
        Returns:
            Deduplicated list of hotspots
        """
        if len(hotspots) <= 1:
            return hotspots
        
        # Convert min_distance_meters to degrees (approximate)
        # 1 degree ≈ 111,320 meters
        min_distance_degrees = min_distance_meters / 111320.0
        
        merged = []
        used = set()
        
        for i, hotspot in enumerate(hotspots):
            if i in used:
                continue
            
            # Find nearby hotspots to merge
            nearby_indices = [i]
            for j, other in enumerate(hotspots):
                if i == j or j in used:
                    continue
                
                # Calculate distance in degrees
                lat_diff = abs(hotspot['latitude'] - other['latitude'])
                lon_diff = abs(hotspot['longitude'] - other['longitude'])
                distance_degrees = math.sqrt(lat_diff**2 + lon_diff**2)
                
                if distance_degrees < min_distance_degrees:
                    nearby_indices.append(j)
            
            # Merge nearby hotspots
            if len(nearby_indices) > 1:
                # Combine weed counts and species
                total_weeds = sum(hotspots[idx]['weed_count'] for idx in nearby_indices)
                combined_species = {}
                for idx in nearby_indices:
                    for species, count in hotspots[idx]['species'].items():
                        combined_species[species] = combined_species.get(species, 0) + count
                
                # Use the location of the hotspot with most weeds
                main_idx = max(nearby_indices, key=lambda idx: hotspots[idx]['weed_count'])
                main_hotspot = hotspots[main_idx]
                
                # Create merged hotspot
                merged_hotspot = {
                    'latitude': main_hotspot['latitude'],
                    'longitude': main_hotspot['longitude'],
                    'weed_count': total_weeds,
                    'species': combined_species,
                    'dominant_species': max(combined_species, key=combined_species.get) if combined_species else 'Unknown',
                    'area_sq_meters': main_hotspot['area_sq_meters'],
                    'area_hectares': main_hotspot['area_hectares'],
                    'radius_meters': main_hotspot['radius_meters'],
                    'weed_density': total_weeds / main_hotspot['area_sq_meters'] if main_hotspot['area_sq_meters'] > 0 else 0,
                    'bounds': main_hotspot['bounds']
                }
                merged.append(merged_hotspot)
                
                # Mark all as used
                for idx in nearby_indices:
                    used.add(idx)
            else:
                # No merge needed
                merged.append(hotspot)
                used.add(i)
        
        return merged
    def get_most_invaded_area(self) -> Dict:
        hotspots = self.find_hotspots()
        if not hotspots:
            return None
        most_invaded = hotspots[0]
        return {
            'latitude': most_invaded['latitude'],
            'longitude': most_invaded['longitude'],
            'total_weeds': most_invaded['weed_count'],
            'dominant_species': most_invaded['dominant_species'],
            'species_breakdown': most_invaded['species']
        }
def run_detection_pipeline(
    model_path: str,
    frame_paths: List[str],
    trajectory: List[Dict],
    output_dir: str = './detection_results') -> Tuple[List[Dict], Dict]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    detector = WeedDetector(model_path)
    detection_results = detector.process_frames_batch(frame_paths, trajectory)
    results_json = output_path / 'detection_results.json'
    with open(results_json, 'w') as f:
        json.dump(detection_results, f, indent=2)
    print(f"✓ Detection results saved to {results_json}")
    analyzer = InvasiveSpeciesAnalyzer(detection_results)
    density = analyzer.calculate_weed_density()
    hotspots = analyzer.find_hotspots()
    most_invaded = analyzer.get_most_invaded_area()
    analysis = {
        'weed_density': density,
        'hotspots': hotspots[:10],
        'most_invaded_area': most_invaded
    }
    analysis_json = output_path / 'analysis.json'
    with open(analysis_json, 'w') as f:
        json.dump(analysis, f, indent=2)
    print(f"✓ Analysis saved to {analysis_json}")
    sample_frames = frame_paths[::len(frame_paths)//5] if len(frame_paths) > 5 else frame_paths
    for frame_path in sample_frames:
        frame_idx = frame_paths.index(frame_path)
        detections = detection_results[frame_idx]['detections']
        output_img = output_path / f"annotated_{Path(frame_path).name}"
        detector.draw_detections(frame_path, detections, str(output_img))
    print(f"✓ Sample annotated images saved")
    return detection_results, analysis
if __name__ == '__main__':
    model_path = './models/best.pt'
    frame_paths = list(Path('./processed_frames').glob('*.jpg'))
    with open('./processed_frames/trajectory.json', 'r') as f:
        trajectory = json.load(f)
    results, analysis = run_detection_pipeline(model_path, frame_paths, trajectory)
    print("\n=== Detection Summary ===")
    print(f"Total frames processed: {len(results)}")
    print(f"Weed density: {analysis['weed_density']}")
    print(f"Most invaded area: {analysis['most_invaded_area']}")