"""
Data Export Module
Export detection data and generate map visualizations
"""

import json
import csv
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import folium
from folium import plugins
import io
from PIL import Image
import base64


class DataExporter:
    """Export weed detection data in various formats"""
    
    def __init__(self, output_dir: str = './exports'):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def clear_previous_exports(self, keep_recent: int = 0):
        """
        Clear previous export files to avoid clutter
        Args:
            keep_recent: Number of most recent files to keep (0 = delete all)
        """
        if not self.output_dir.exists():
            return
        
        # Get all export files sorted by modification time
        export_files = sorted(
            self.output_dir.glob('*'),
            key=lambda p: p.stat().st_mtime,
            reverse=True
        )
        
        # Keep the most recent files if specified
        files_to_delete = export_files[keep_recent:] if keep_recent > 0 else export_files
        
        deleted_count = 0
        for file_path in files_to_delete:
            try:
                if file_path.is_file():
                    file_path.unlink()
                    deleted_count += 1
            except Exception as e:
                print(f"Warning: Could not delete {file_path}: {e}")
        
        if deleted_count > 0:
            print(f"✓ Cleared {deleted_count} previous export file(s)")
    
    def export_to_csv(self, 
                     detections: List[Dict],
                     unique_plants: Dict = None,
                     filename: str = None) -> str:
        """
        Export detections to CSV
        Args:
            detections: List of detection records
            unique_plants: Optional unique plants data
            filename: Output filename
        Returns:
            Path to exported file
        """
        if filename is None:
            filename = f"detections_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        output_path = self.output_dir / filename
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            if unique_plants:
                # Export unique plants
                writer = csv.DictWriter(f, fieldnames=[
                    'plant_id', 'species', 'latitude', 'longitude',
                    'position_x', 'position_y', 'confidence', 'detection_count',
                    'first_seen_frame'
                ])
                writer.writeheader()
                
                for plant_id, plant_data in unique_plants.items():
                    writer.writerow({
                        'plant_id': plant_id,
                        'species': plant_data['species'],
                        'latitude': plant_data['latitude'],
                        'longitude': plant_data['longitude'],
                        'position_x': plant_data['position_x'],
                        'position_y': plant_data['position_y'],
                        'confidence': plant_data['avg_confidence'],
                        'detection_count': plant_data['count'],
                        'first_seen_frame': plant_data['first_seen_frame']
                    })
            else:
                # Export all detections
                writer = csv.DictWriter(f, fieldnames=[
                    'frame_id', 'species', 'latitude', 'longitude',
                    'position_x', 'position_y', 'confidence', 'bbox',
                    'timestamp'
                ])
                writer.writeheader()
                
                for det in detections:
                    for weed in det.get('weed_instances', det.get('detections', [])):
                        writer.writerow({
                            'frame_id': det.get('frame_id', det.get('id')),
                            'species': weed.get('class_name'),
                            'latitude': det.get('latitude'),
                            'longitude': det.get('longitude'),
                            'position_x': det.get('position_x'),
                            'position_y': det.get('position_y'),
                            'confidence': weed.get('confidence'),
                            'bbox': str(weed.get('bbox')),
                            'timestamp': det.get('timestamp', '')
                        })
        
        print(f"✓ CSV exported to {output_path}")
        return str(output_path)
    
    def export_to_geojson(self,
                         detections: List[Dict] = None,
                         unique_plants: Dict = None,
                         hotspots: List[Dict] = None,
                         filename: str = None) -> str:
        """
        Export to GeoJSON format for GIS applications
        """
        if filename is None:
            filename = f"weed_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.geojson"
        
        output_path = self.output_dir / filename
        
        features = []
        
        # Add unique plants
        if unique_plants:
            for plant_id, plant_data in unique_plants.items():
                features.append({
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [plant_data['longitude'], plant_data['latitude']]
                    },
                    "properties": {
                        "id": plant_id,
                        "species": plant_data['species'],
                        "confidence": plant_data['avg_confidence'],
                        "detection_count": plant_data['count'],
                        "type": "plant"
                    }
                })
        
        # Add detections
        if detections:
            for det in detections:
                for weed in det.get('weed_instances', det.get('detections', [])):
                    features.append({
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [det['longitude'], det['latitude']]
                        },
                        "properties": {
                            "frame_id": det.get('frame_id'),
                            "species": weed.get('class_name'),
                            "confidence": weed.get('confidence'),
                            "type": "detection"
                        }
                    })
        
        # Add hotspots
        if hotspots:
            for hotspot in hotspots:
                features.append({
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [hotspot['longitude'], hotspot['latitude']]
                    },
                    "properties": {
                        "weed_count": hotspot['weed_count'],
                        "dominant_species": hotspot['dominant_species'],
                        "species_breakdown": hotspot.get('species_breakdown', {}),
                        "type": "hotspot"
                    }
                })
        
        geojson = {
            "type": "FeatureCollection",
            "features": features
        }
        
        with open(output_path, 'w') as f:
            json.dump(geojson, f, indent=2)
        
        print(f"✓ GeoJSON exported to {output_path}")
        return str(output_path)
    
    def export_to_kml(self,
                     detections: List[Dict] = None,
                     unique_plants: Dict = None,
                     filename: str = None) -> str:
        """Export to KML format for Google Earth"""
        if filename is None:
            filename = f"weed_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.kml"
        
        output_path = self.output_dir / filename
        
        kml_content = ['<?xml version="1.0" encoding="UTF-8"?>']
        kml_content.append('<kml xmlns="http://www.opengis.net/kml/2.2">')
        kml_content.append('<Document>')
        kml_content.append('<name>Weed Detection Map</name>')
        
        # Add styles
        for species, color in [('Cestrum', 'ff0000ff'), ('Parthenium', 'ff00ff00'), ('Solanum', 'ffff0000')]:
            kml_content.append(f'<Style id="{species}">')
            kml_content.append('<IconStyle>')
            kml_content.append(f'<color>{color}</color>')
            kml_content.append('<scale>1.0</scale>')
            kml_content.append('</IconStyle>')
            kml_content.append('</Style>')
        
        # Add placemarks
        if unique_plants:
            for plant_id, plant_data in unique_plants.items():
                kml_content.append('<Placemark>')
                kml_content.append(f'<name>{plant_data["species"]}</name>')
                kml_content.append(f'<styleUrl>#{plant_data["species"]}</styleUrl>')
                kml_content.append('<description>')
                kml_content.append(f'Plant ID: {plant_id}\n')
                kml_content.append(f'Confidence: {plant_data["avg_confidence"]:.2f}\n')
                kml_content.append(f'Detections: {plant_data["count"]}')
                kml_content.append('</description>')
                kml_content.append('<Point>')
                kml_content.append(f'<coordinates>{plant_data["longitude"]},{plant_data["latitude"]},0</coordinates>')
                kml_content.append('</Point>')
                kml_content.append('</Placemark>')
        
        kml_content.append('</Document>')
        kml_content.append('</kml>')
        
        with open(output_path, 'w') as f:
            f.write('\n'.join(kml_content))
        
        print(f"✓ KML exported to {output_path}")
        return str(output_path)
    
    def generate_map_png(self,
                        unique_plants: Dict = None,
                        hotspots: List[Dict] = None,
                        bounds: Tuple[float, float, float, float] = None,
                        filename: str = None,
                        width: int = 1920,
                        height: int = 1080,
                        zoom: int = None,
                        include_hotspots: bool = True) -> str:
        """
        Generate high-resolution PNG map with interactive markers using Folium
        Args:
            bounds: (min_lat, min_lon, max_lat, max_lon) - user selected area
            width: Map width in pixels
            height: Map height in pixels
            zoom: Zoom level (auto-calculated if None)
        """
        if filename is None:
            filename = f"weed_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        
        output_path = self.output_dir / filename
        
        # Determine center and bounds
        if bounds:
            min_lat, min_lon, max_lat, max_lon = bounds
            center_lat = (min_lat + max_lat) / 2
            center_lon = (min_lon + max_lon) / 2
        elif unique_plants:
            # Calculate from data
            lats = [p['latitude'] for p in unique_plants.values()]
            lons = [p['longitude'] for p in unique_plants.values()]
            min_lat, max_lat = min(lats), max(lats)
            min_lon, max_lon = min(lons), max(lons)
            center_lat = (min_lat + max_lat) / 2
            center_lon = (min_lon + max_lon) / 2
        else:
            # Default Nilgiris bounds
            min_lat, max_lat = 11.1, 11.7
            min_lon, max_lon = 76.4, 77.0
            center_lat, center_lon = 11.4102, 76.6950
        
        # Create map with satellite imagery
        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=zoom or 13,
            tiles='OpenStreetMap',
            width=width,
            height=height
        )
        
        # Add satellite layer
        folium.TileLayer(
            tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
            attr='Esri',
            name='Satellite',
            overlay=False,
            control=True,
            opacity=0.7
        ).add_to(m)
        
        # Color mapping for species
        colors = {
            'Cestrum': '#2563eb',
            'Parthenium': '#16a34a',
            'Solanum': '#dc2626'
        }
        
        # Add unique plants as markers
        marker_locations = []
        if unique_plants:
            print(f"Adding {len(unique_plants)} markers to map...")
            for plant_id, plant_data in unique_plants.items():
                species = plant_data['species']
                color = colors.get(species, '#6b7280')
                lat = plant_data['latitude']
                lon = plant_data['longitude']
                marker_locations.append([lat, lon])
                
                # Use CircleMarker as small visible dots
                folium.CircleMarker(
                    location=[lat, lon],
                    radius=6,
                    popup=f"""
                    <b>{species}</b><br>
                    Confidence: {plant_data['avg_confidence']:.2%}<br>
                    Detections: {plant_data['count']}<br>
                    ID: {plant_id}
                    """,
                    color=color,
                    fill=True,
                    fillColor=color,
                    fillOpacity=1.0,
                    weight=1
                ).add_to(m)
            print(f"✓ Added {len(marker_locations)} markers")
        else:
            print("⚠️ No unique_plants data provided - no markers will be added")
        
        # Fit map to show all markers if we have them
        if marker_locations:
            if bounds:
                # Expand bounds to include all markers
                marker_lats = [loc[0] for loc in marker_locations]
                marker_lons = [loc[1] for loc in marker_locations]
                expanded_min_lat = min(min_lat, min(marker_lats))
                expanded_max_lat = max(max_lat, max(marker_lats))
                expanded_min_lon = min(min_lon, min(marker_lons))
                expanded_max_lon = max(max_lon, max(marker_lons))
                m.fit_bounds([[expanded_min_lat, expanded_min_lon], [expanded_max_lat, expanded_max_lon]], padding=(50, 50))
            else:
                m.fit_bounds(marker_locations, padding=(50, 50))
        
        # Add hotspots as circles (more translucent) - only if include_hotspots is True
        if include_hotspots and hotspots:
            for hotspot in hotspots:
                # Use accurate radius from hotspot data (in meters)
                # If radius_meters is not available, fall back to calculated value
                radius_meters = hotspot.get('radius_meters', 
                    max(10.0, hotspot.get('weed_count', 0) * 2))  # Fallback calculation
                
                # Get area information if available
                area_hectares = hotspot.get('area_hectares', 0)
                area_sq_meters = hotspot.get('area_sq_meters', 0)
                weed_density = hotspot.get('weed_density', 0)
                
                # Create popup with detailed information
                popup_html = f"""
                <b>🔥 Hotspot Zone</b><br>
                <b>Weeds:</b> {hotspot['weed_count']}<br>
                <b>Dominant Species:</b> {hotspot['dominant_species']}<br>
                """
                
                if area_hectares > 0:
                    popup_html += f"<b>Area:</b> {area_hectares:.4f} ha ({area_sq_meters:.1f} m²)<br>"
                if weed_density > 0:
                    popup_html += f"<b>Density:</b> {weed_density:.2f} weeds/m²<br>"
                popup_html += f"<b>Radius:</b> {radius_meters:.1f} m"
                
                folium.Circle(
                    location=[hotspot['latitude'], hotspot['longitude']],
                    radius=radius_meters,  # Use accurate radius in meters
                    color='#ef4444',
                    fill=True,
                    fillColor='#fca5a5',
                    fillOpacity=0.15,
                    weight=1.5,
                    popup=popup_html
                ).add_to(m)
        
        # Add legend
        legend_html = '''
        <div style="
            position: fixed; 
            bottom: 50px; 
            right: 50px; 
            width: 200px; 
            background-color: white; 
            border-radius: 10px;
            padding: 15px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
            z-index: 9999;
            font-family: Arial, sans-serif;
        ">
            <h4 style="margin: 0 0 10px 0; font-size: 16px; color: #1f2937;">Legend</h4>
        '''
        
        # Add species to legend
        for species, color in colors.items():
            legend_html += f'''
            <div style="display: flex; align-items: center; margin: 8px 0;">
                <div style="
                    width: 20px; 
                    height: 20px; 
                    background-color: {color}; 
                    border-radius: 50%;
                    border: 2px solid white;
                    margin-right: 10px;
                "></div>
                <span style="font-size: 14px; color: #4b5563;">{species}</span>
            </div>
            '''
        
        # Add hotspot to legend only if hotspots are included
        if include_hotspots:
            legend_html += '''
                <div style="display: flex; align-items: center; margin: 8px 0;">
                    <div style="
                        width: 20px; 
                        height: 20px; 
                        background: linear-gradient(135deg, #fca5a5, #ef4444);
                        border-radius: 50%;
                        border: 2px solid white;
                        margin-right: 10px;
                        opacity: 0.6;
                    "></div>
                    <span style="font-size: 14px; color: #4b5563;">Hotspot Zone</span>
                </div>
            '''
        
        # Add statistics
        if unique_plants:
            total_plants = len(unique_plants)
            species_counts = {}
            for plant_data in unique_plants.values():
                species = plant_data['species']
                species_counts[species] = species_counts.get(species, 0) + 1
            
            legend_html += f'''
            <hr style="margin: 10px 0; border: none; border-top: 1px solid #e5e7eb;">
            <div style="font-size: 12px; color: #6b7280;">
                <b>Total Plants:</b> {total_plants}<br>
            '''
            for species, count in species_counts.items():
                legend_html += f'<b>{species}:</b> {count}<br>'
            
            legend_html += '</div>'
        
        legend_html += '</div>'
        m.get_root().html.add_child(folium.Element(legend_html))
        
        # Add scale bar
        plugins.MeasureControl(position='topleft').add_to(m)
        
        # Add coordinates info
        title_html = f'''
        <div style="
            position: fixed;
            top: 10px;
            left: 50%;
            transform: translateX(-50%);
            background-color: white;
            padding: 10px 20px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.2);
            z-index: 9999;
            font-family: Arial, sans-serif;
        ">
            <h3 style="margin: 0; font-size: 18px; color: #1f2937;">
                📍 Invasive Weed Detection Map - Nilgiris
            </h3>
            <p style="margin: 5px 0 0 0; font-size: 12px; color: #6b7280;">
                Area: {min_lat:.4f}°N to {max_lat:.4f}°N, {min_lon:.4f}°E to {max_lon:.4f}°E
            </p>
        </div>
        '''
        m.get_root().html.add_child(folium.Element(title_html))
        
        # Add bounding box rectangle if bounds are specified
        if bounds:
            # Create rectangle for the selected area
            folium.Rectangle(
                bounds=[[min_lat, min_lon], [max_lat, max_lon]],
                color='#10b981',
                fillColor='#86efac',
                fillOpacity=0.15,
                weight=4,
                dashArray='5, 5',
                popup=f'Selected Export Area\n{min_lat:.4f}°N to {max_lat:.4f}°N\n{min_lon:.4f}°E to {max_lon:.4f}°E'
            ).add_to(m)
            m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])
        
        # Save as HTML first
        html_path = self.output_dir / f"temp_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        m.save(str(html_path))
        
        # Convert HTML to PNG using selenium
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC
            import time
            
            chrome_options = Options()
            chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument(f'--window-size={width},{height}')
            
            driver = webdriver.Chrome(options=chrome_options)
            driver.set_window_size(width, height)
            driver.get(f'file://{html_path.absolute()}')
            
            # Wait for map tiles and markers to load
            try:
                # Wait for leaflet map container
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.CLASS_NAME, "leaflet-container"))
                )
                
                # Wait for markers to be present (if we have unique_plants)
                if unique_plants and len(unique_plants) > 0:
                    # Wait for circle markers to appear in SVG
                    try:
                        WebDriverWait(driver, 10).until(
                            lambda d: len(d.find_elements(By.CSS_SELECTOR, "svg.leaflet-zoom-animated path")) > 0
                        )
                        print(f"✓ Markers detected in DOM")
                    except Exception as e:
                        print(f"Warning: Could not detect markers: {e}")
                
                # Additional wait for tiles and markers to fully render
                time.sleep(8)  # Increased wait time for markers to fully render
            except Exception as e:
                print(f"Warning: Timeout waiting for map elements: {e}")
                time.sleep(8)  # Fallback wait
            
            driver.save_screenshot(str(output_path))
            driver.quit()
            
            # Clean up temp HTML
            html_path.unlink()
            
            print(f"✓ Map PNG exported to {output_path} ({width}x{height}px)")
            
        except Exception as e:
            print(f"⚠️ Could not generate PNG (selenium not available): {e}")
            print(f"✓ Map HTML saved to {html_path}")
            # Return HTML path as fallback
            return str(html_path)
        
        return str(output_path)
    
    def export_full_dataset(self,
                           detections: List[Dict] = None,
                           unique_plants: Dict = None,
                           hotspots: List[Dict] = None,
                           bounds: Optional[Dict[str, float]] = None,
                           trajectory: List[Dict] = None,
                           export_formats: List[str] = None,
                           map_bounds: Tuple[float, float, float, float] = None,
                           clear_previous: bool = True,
                           include_hotspots: bool = True) -> Dict[str, str]:
        """
        Export complete dataset in multiple formats
        Args:
            export_formats: List of formats ['csv', 'geojson', 'kml', 'png', 'json']
            map_bounds: (min_lat, min_lon, max_lat, max_lon) for map export
            clear_previous: Whether to clear previous exports before generating new ones
            include_hotspots: Whether to include hotspots in map export
        Returns:
            Dictionary of format -> filepath
        """
        if export_formats is None:
            export_formats = ['csv', 'geojson', 'png', 'json']
        
        # Clear previous exports before generating new ones
        if clear_previous:
            self.clear_previous_exports(keep_recent=0)
        
        exports = {}
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # CSV
        if 'csv' in export_formats:
            if unique_plants:
                exports['csv'] = self.export_to_csv(None, unique_plants, f'unique_plants_{timestamp}.csv')
            elif detections:
                exports['csv'] = self.export_to_csv(detections, None, f'detections_{timestamp}.csv')
        
        # GeoJSON
        if 'geojson' in export_formats:
            exports['geojson'] = self.export_to_geojson(detections, unique_plants, hotspots, f'weed_map_{timestamp}.geojson')
        
        # KML
        if 'kml' in export_formats:
            exports['kml'] = self.export_to_kml(detections, unique_plants, f'weed_map_{timestamp}.kml')
        
        # PNG Map
        if 'png' in export_formats:
            # map_bounds is already in format (min_lat, min_lon, max_lat, max_lon)
            # generate_map_png expects Tuple[float, float, float, float]
            exports['png'] = self.generate_map_png(
                unique_plants, 
                hotspots if include_hotspots else None, 
                bounds=map_bounds,
                filename=f'weed_map_{timestamp}.png',
                include_hotspots=include_hotspots
            )
        
        # JSON
        if 'json' in export_formats:
            json_path = self.output_dir / f'full_export_{timestamp}.json'
            export_data = {
                'timestamp': timestamp,
                'unique_plants': unique_plants,
                'hotspots': hotspots,
                'trajectory': trajectory,
                'detections': detections[:100] if detections else []  # Limit size
            }
            with open(json_path, 'w') as f:
                json.dump(export_data, f, indent=2)
            exports['json'] = str(json_path)
        
        print(f"\n✓ Full dataset exported in {len(exports)} formats")
        return exports
