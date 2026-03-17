from fastapi import FastAPI, File, UploadFile, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
import shutil
from pathlib import Path
import json
import sys
import numpy as np

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from backend.database import get_db, init_db
from backend import models, schemas
from utils.enhanced_video_processor import process_video_enhanced
from utils.weed_detector import run_detection_pipeline
from utils.duplicate_detector import apply_duplicate_detection
from utils.data_exporter import DataExporter


class ExportRequest(BaseModel):
    formats: List[str] = ['csv', 'geojson', 'png']
    bounds: Optional[List[float]] = None  # [min_lat, min_lon, max_lat, max_lon]
    map_settings: Optional[dict] = None  # {width, height, zoom, style}
    map_bounds: Optional[List[float]] = None  # [min_lat, min_lon, max_lat, max_lon]
    map_width: Optional[int] = 1920
    map_height: Optional[int] = 1080
    map_zoom: Optional[int] = None
    include_hotspots: bool = True  # Whether to include hotspots in map export


def sanitize_numpy_types(obj):
    """
    Convert NumPy types to Python native types for database compatibility
    """
    if isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, dict):
        return {key: sanitize_numpy_types(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_numpy_types(item) for item in obj]
    return obj

app = FastAPI(
    title="Weed Detection API",
    description="GPS-free drone-based weed detection and geo-tagging system",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify actual origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
UPLOAD_DIR = Path("./uploads")
MODELS_DIR = Path("./models")
UPLOAD_DIR.mkdir(exist_ok=True)

# Model path
MODEL_PATH = MODELS_DIR / "best.pt"


@app.on_event("startup")
async def startup_event():
    """Initialize database on startup"""
    init_db()


@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "online",
        "message": "Weed Detection API v1.0.0",
        "model_loaded": MODEL_PATH.exists()
    }


@app.post("/api/upload-video", response_model=schemas.VideoUploadResponse)
async def upload_video(
    background_tasks: BackgroundTasks,
    video: UploadFile = File(...),
    reference_lat: float = 11.4102,
    reference_lon: float = 76.6950,
    heading: float = 0.0,  # 0=North, 90=East, 180=South, 270=West
    use_current_location: bool = False,
    db: Session = Depends(get_db)
):
    """
    Upload drone/mobile video for processing
    Now supports heading and current location
    """
    # Validate coordinates are within Nilgiris area
    NILGIRIS_MIN_LAT = 11.1
    NILGIRIS_MAX_LAT = 11.7
    NILGIRIS_MIN_LON = 76.4
    NILGIRIS_MAX_LON = 77.0
    
    if not (NILGIRIS_MIN_LAT <= reference_lat <= NILGIRIS_MAX_LAT and 
            NILGIRIS_MIN_LON <= reference_lon <= NILGIRIS_MAX_LON):
        raise HTTPException(
            status_code=400,
            detail=f"Location ({reference_lat}, {reference_lon}) is outside Nilgiris area. "
                  f"Please provide coordinates within bounds: Lat {NILGIRIS_MIN_LAT}-{NILGIRIS_MAX_LAT}, "
                  f"Lon {NILGIRIS_MIN_LON}-{NILGIRIS_MAX_LON}"
        )
    
    # Save uploaded video
    video_path = UPLOAD_DIR / video.filename
    with open(video_path, "wb") as buffer:
        shutil.copyfileobj(video.file, buffer)
    
    # Create flight session
    session = models.FlightSession(
        session_name=video.filename,
        video_path=str(video_path),
        total_frames=0
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    
    # Process video in background with heading
    background_tasks.add_task(
        process_video_background,
        session.id,
        str(video_path),
        reference_lat,
        reference_lon,
        heading
    )
    
    return schemas.VideoUploadResponse(
        session_id=session.id,
        message="Video uploaded successfully. Processing in background.",
        frames_extracted=0,
        processing_status="processing"
    )


def process_video_background(
    session_id: int,
    video_path: str,
    reference_lat: float,
    reference_lon: float,
    heading: float = 0.0
):
    """Background task to process video with enhanced features"""
    from backend.database import SessionLocal
    
    db = SessionLocal()
    
    try:
        # Process video with enhanced processor
        frame_paths, trajectory, proc_session_id = process_video_enhanced(
            video_path,
            reference_lat,
            reference_lon,
            start_heading=heading,
            frame_interval=30,
            session_id=str(session_id)
        )
        
        # Run detection
        if MODEL_PATH.exists():
            detection_results, analysis = run_detection_pipeline(
                str(MODEL_PATH),
                frame_paths,
                trajectory
            )
            
            # Apply duplicate detection
            cleaned_results, duplicate_info = apply_duplicate_detection(
                detection_results,
                spatial_threshold=5.0
            )
            
            # Store unique plants instead of all detections
            store_unique_plants(db, session_id, duplicate_info, cleaned_results, analysis)
        
        # Update session
        session = db.query(models.FlightSession).filter(
            models.FlightSession.id == session_id
        ).first()
        
        if session:
            session.total_frames = len(frame_paths)
            session.trajectory_data = sanitize_numpy_types(trajectory)
            db.commit()
        
    except Exception as e:
        print(f"Error processing video: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


def store_detection_results(
    db: Session,
    session_id: int,
    detection_results: List[dict],
    analysis: dict
):
    """Store detection results in database"""
    
    total_detections = 0
    
    # Sanitize all data first to convert NumPy types
    detection_results = sanitize_numpy_types(detection_results)
    analysis = sanitize_numpy_types(analysis)
    
    # Store detections
    for result in detection_results:
        detection = models.Detection(
            frame_id=result['frame_id'],
            frame_path=result['frame_path'],
            latitude=result['latitude'],
            longitude=result['longitude'],
            position_x=result['position_x'],
            position_y=result['position_y'],
            weed_count=result['weed_count']
        )
        db.add(detection)
        db.flush()
        
        # Store weed instances
        for det in result['detections']:
            weed = models.WeedInstance(
                detection_id=detection.id,
                class_id=det['class_id'],
                class_name=det['class_name'],
                confidence=det['confidence'],
                bbox=det['bbox'],
                center=det['center']
            )
            db.add(weed)
            total_detections += 1
    
    # Store hotspots
    for hotspot_data in analysis.get('hotspots', []):
        # Store species breakdown with metadata (area, radius, density) if available
        species_breakdown = hotspot_data.get('species', hotspot_data.get('species_breakdown', {}))
        
        # Add metadata fields to species_breakdown JSON for storage
        if isinstance(species_breakdown, dict):
            if 'area_sq_meters' in hotspot_data:
                species_breakdown['area_sq_meters'] = hotspot_data['area_sq_meters']
            if 'radius_meters' in hotspot_data:
                species_breakdown['radius_meters'] = hotspot_data['radius_meters']
            if 'area_hectares' in hotspot_data:
                species_breakdown['area_hectares'] = hotspot_data['area_hectares']
            if 'weed_density' in hotspot_data:
                species_breakdown['weed_density'] = hotspot_data['weed_density']
        
        hotspot = models.Hotspot(
            latitude=hotspot_data['latitude'],
            longitude=hotspot_data['longitude'],
            weed_count=hotspot_data['weed_count'],
            dominant_species=hotspot_data['dominant_species'],
            species_breakdown=species_breakdown
        )
        db.add(hotspot)
    
    # Update session
    session = db.query(models.FlightSession).filter(
        models.FlightSession.id == session_id
    ).first()
    if session:
        session.total_detections = total_detections
    
    db.commit()


def store_unique_plants(
    db: Session,
    session_id: int,
    duplicate_info: dict,
    cleaned_results: List[dict],
    analysis: dict
):
    duplicate_info = sanitize_numpy_types(duplicate_info)
    cleaned_results = sanitize_numpy_types(cleaned_results)
    analysis = sanitize_numpy_types(analysis)
    
    total_plants = 0
    unique_plants = duplicate_info['unique_plants']
    for plant_id, plant_data in unique_plants.items():
        first_det = plant_data['detections'][0]
        
        detection = models.Detection(
            frame_id=first_det['frame_id'],
            frame_path=first_det['frame_path'],
            latitude=plant_data['latitude'],
            longitude=plant_data['longitude'],
            position_x=plant_data['position_x'],
            position_y=plant_data['position_y'],
            weed_count=1
        )
        db.add(detection)
        db.flush()
        
        # Store weed instance
        weed = models.WeedInstance(
            detection_id=detection.id,
            class_id=first_det['detection']['class_id'],
            class_name=first_det['detection']['class_name'],
            confidence=plant_data['avg_confidence'],
            bbox=first_det['detection']['bbox'],
            center=first_det['detection']['center']
        )
        db.add(weed)
        total_plants += 1
    
    # Store hotspots
    for hotspot_data in analysis.get('hotspots', []):
        # Store species breakdown with metadata (area, radius, density) if available
        species_breakdown = hotspot_data.get('species', hotspot_data.get('species_breakdown', {}))
        
        # Add metadata fields to species_breakdown JSON for storage
        if isinstance(species_breakdown, dict):
            if 'area_sq_meters' in hotspot_data:
                species_breakdown['area_sq_meters'] = hotspot_data['area_sq_meters']
            if 'radius_meters' in hotspot_data:
                species_breakdown['radius_meters'] = hotspot_data['radius_meters']
            if 'area_hectares' in hotspot_data:
                species_breakdown['area_hectares'] = hotspot_data['area_hectares']
            if 'weed_density' in hotspot_data:
                species_breakdown['weed_density'] = hotspot_data['weed_density']
        
        hotspot = models.Hotspot(
            latitude=hotspot_data['latitude'],
            longitude=hotspot_data['longitude'],
            weed_count=hotspot_data['weed_count'],
            dominant_species=hotspot_data['dominant_species'],
            species_breakdown=species_breakdown
        )
        db.add(hotspot)
    
    # Update session
    session = db.query(models.FlightSession).filter(
        models.FlightSession.id == session_id
    ).first()
    if session:
        session.total_detections = total_plants
    
    db.commit()
    
    print(f"✓ Stored {total_plants} unique plants (reduced from {duplicate_info['total_detections']} detections)")


@app.get("/api/detections", response_model=List[schemas.Detection])
async def get_detections(
    skip: int = 0,
    limit: int = 100,
    species: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Get detection records
    """
    query = db.query(models.Detection)
    
    if species:
        query = query.join(models.WeedInstance).filter(
            models.WeedInstance.class_name == species
        )
    
    detections = query.offset(skip).limit(limit).all()
    return detections


@app.get("/api/hotspots", response_model=List[schemas.Hotspot])
async def get_hotspots(
    limit: int = 10,
    db: Session = Depends(get_db)
):
    """
    Get invasive species hotspots
    """
    hotspots = db.query(models.Hotspot)\
        .order_by(models.Hotspot.weed_count.desc())\
        .limit(limit)\
        .all()
    
    # Extract metadata from species_breakdown and return as separate fields
    result = []
    for h in hotspots:
        species_breakdown = h.species_breakdown if isinstance(h.species_breakdown, dict) else {}
        
        # Extract metadata fields (don't modify original)
        area_sq_meters = species_breakdown.get('area_sq_meters') if isinstance(species_breakdown, dict) else None
        radius_meters = species_breakdown.get('radius_meters') if isinstance(species_breakdown, dict) else None
        area_hectares = species_breakdown.get('area_hectares') if isinstance(species_breakdown, dict) else None
        weed_density = species_breakdown.get('weed_density') if isinstance(species_breakdown, dict) else None
        
        # Filter to keep only species counts (integers), excluding metadata fields
        metadata_keys = {'area_sq_meters', 'radius_meters', 'area_hectares', 'weed_density', 'bounds'}
        species_only = {k: int(v) for k, v in species_breakdown.items() 
                       if isinstance(v, (int, float)) and k not in metadata_keys}
        
        hotspot_dict = {
            'id': h.id,
            'latitude': h.latitude,
            'longitude': h.longitude,
            'weed_count': h.weed_count,
            'dominant_species': h.dominant_species,
            'species_breakdown': species_only,
            'last_updated': h.last_updated,
            'area_sq_meters': area_sq_meters,
            'radius_meters': radius_meters,
            'area_hectares': area_hectares,
            'weed_density': weed_density
        }
        result.append(hotspot_dict)
    
    return result


@app.get("/api/most-invaded")
async def get_most_invaded_area(db: Session = Depends(get_db)):
    """
    Get the most invaded area
    """
    hotspot = db.query(models.Hotspot)\
        .order_by(models.Hotspot.weed_count.desc())\
        .first()
    
    if not hotspot:
        # Return empty result instead of 404 when no data exists
        return {
            "latitude": 0,
            "longitude": 0,
            "weed_count": 0,
            "dominant_species": "None",
            "species_breakdown": {},
            "last_updated": None
        }
    
    return hotspot


@app.get("/api/stats", response_model=schemas.DetectionStats)
async def get_statistics(db: Session = Depends(get_db)):
    """
    Get detection statistics
    """
    from sqlalchemy import func
    
    total_detections = db.query(models.WeedInstance).count()
    total_frames = db.query(models.Detection).count()
    
    # Calculate weed density
    species_counts = db.query(
        models.WeedInstance.class_name,
        func.count(models.WeedInstance.id)
    ).group_by(models.WeedInstance.class_name).all()
    
    weed_density = {
        species: count / total_frames if total_frames > 0 else 0
        for species, count in species_counts
    }
    
    # Ensure all species are present
    for species in ['Cestrum', 'Parthenium', 'Solanum']:
        if species not in weed_density:
            weed_density[species] = 0.0
    
    # Most invaded area
    most_invaded = db.query(models.Hotspot)\
        .order_by(models.Hotspot.weed_count.desc())\
        .first()
    
    most_invaded_dict = {
        'latitude': most_invaded.latitude,
        'longitude': most_invaded.longitude,
        'total_weeds': most_invaded.weed_count,
        'dominant_species': most_invaded.dominant_species
    } if most_invaded else None
    
    return schemas.DetectionStats(
        total_detections=total_detections,
        weed_density=weed_density,
        most_invaded_area=most_invaded_dict,
        total_frames=total_frames
    )


@app.get("/api/sessions", response_model=List[schemas.FlightSession])
async def get_flight_sessions(
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db)
):
    """
    Get flight sessions
    """
    sessions = db.query(models.FlightSession)\
        .order_by(models.FlightSession.start_time.desc())\
        .offset(skip)\
        .limit(limit)\
        .all()
    
    return sessions


@app.get("/api/detections/by-location")
async def get_detections_by_location(
    lat: float,
    lon: float,
    radius: float = 0.01,  # degrees (~1km)
    db: Session = Depends(get_db)
):
    """
    Get detections near a specific location
    """
    detections = db.query(models.Detection).filter(
        models.Detection.latitude.between(lat - radius, lat + radius),
        models.Detection.longitude.between(lon - radius, lon + radius)
    ).all()
    
    return detections


@app.post("/api/export")
async def export_data(
    request: ExportRequest,
    db: Session = Depends(get_db)
):
    """
    Export detection data in multiple formats with optional area bounds
    Request body: {
        "formats": ["csv", "geojson", "png"],
        "bounds": [min_lat, min_lon, max_lat, max_lon],  # optional for PNG
        "map_settings": {"width": 1920, "height": 1080, "zoom": 12}  # optional
    }
    """
    # Validate bounds if provided
    NILGIRIS_MIN_LAT = 11.1
    NILGIRIS_MAX_LAT = 11.7
    NILGIRIS_MIN_LON = 76.4
    NILGIRIS_MAX_LON = 77.0
    
    # Check bounds if provided (for PNG export)
    bounds_to_check = request.map_bounds if request.map_bounds else request.bounds
    if bounds_to_check and len(bounds_to_check) == 4:
        min_lat, min_lon, max_lat, max_lon = bounds_to_check
        if not (NILGIRIS_MIN_LAT <= min_lat <= NILGIRIS_MAX_LAT and
                NILGIRIS_MIN_LAT <= max_lat <= NILGIRIS_MAX_LAT and
                NILGIRIS_MIN_LON <= min_lon <= NILGIRIS_MAX_LON and
                NILGIRIS_MIN_LON <= max_lon <= NILGIRIS_MAX_LON):
            raise HTTPException(
                status_code=400,
                detail=f"Selected area bounds are outside Nilgiris area. "
                      f"Please select an area within bounds: Lat {NILGIRIS_MIN_LAT}-{NILGIRIS_MAX_LAT}, "
                      f"Lon {NILGIRIS_MIN_LON}-{NILGIRIS_MAX_LON}"
            )
    
    # Get all data
    detections = db.query(models.Detection).all()
    hotspots = db.query(models.Hotspot).all()
    
    # Convert to dicts
    detections_dict = [
        {
            'frame_id': d.frame_id,
            'latitude': d.latitude,
            'longitude': d.longitude,
            'position_x': d.position_x,
            'position_y': d.position_y,
            'weed_instances': [
                {
                    'class_name': w.class_name,
                    'confidence': w.confidence,
                    'bbox': w.bbox
                } for w in d.weed_instances
            ]
        } for d in detections
    ]
    
    # Convert hotspots to dict, including area/radius if available in species_breakdown metadata
    hotspots_dict = []
    for h in hotspots:
        hotspot_dict = {
            'latitude': h.latitude,
            'longitude': h.longitude,
            'weed_count': h.weed_count,
            'dominant_species': h.dominant_species,
            'species_breakdown': h.species_breakdown if isinstance(h.species_breakdown, dict) else {}
        }
        
        # If species_breakdown contains metadata fields, extract them
        if isinstance(h.species_breakdown, dict):
            # Check if metadata fields are stored in species_breakdown
            if 'area_sq_meters' in h.species_breakdown:
                hotspot_dict['area_sq_meters'] = h.species_breakdown['area_sq_meters']
            if 'radius_meters' in h.species_breakdown:
                hotspot_dict['radius_meters'] = h.species_breakdown['radius_meters']
            if 'area_hectares' in h.species_breakdown:
                hotspot_dict['area_hectares'] = h.species_breakdown['area_hectares']
            if 'weed_density' in h.species_breakdown:
                hotspot_dict['weed_density'] = h.species_breakdown['weed_density']
            
            # Filter out metadata from species_breakdown to keep only species counts
            species_only = {k: v for k, v in h.species_breakdown.items() 
                          if k not in ['area_sq_meters', 'radius_meters', 'area_hectares', 'weed_density', 'bounds']}
            hotspot_dict['species_breakdown'] = species_only
        
        hotspots_dict.append(hotspot_dict)
    
    # Create unique plants dict (from detections)
    unique_plants = {}
    for i, d in enumerate(detections):
        if d.weed_instances:
            w = d.weed_instances[0]
            unique_plants[f"plant_{i}"] = {
                'species': w.class_name,
                'latitude': d.latitude,
                'longitude': d.longitude,
                'position_x': d.position_x,
                'position_y': d.position_y,
                'avg_confidence': w.confidence,
                'count': 1,
                'first_seen_frame': d.frame_id
            }
    
    # Export
    exporter = DataExporter()
    
    # Prepare export kwargs
    export_kwargs = {
        'detections': detections_dict,
        'unique_plants': unique_plants,
        'hotspots': hotspots_dict,
        'export_formats': request.formats,
        'include_hotspots': request.include_hotspots
    }
    
    # Add map_bounds if provided (for PNG export)
    # Prefer map_bounds over bounds if both are provided
    if request.map_bounds and len(request.map_bounds) == 4:
        export_kwargs['map_bounds'] = tuple(request.map_bounds)
    elif request.bounds and len(request.bounds) == 4:
        export_kwargs['map_bounds'] = tuple(request.bounds)
    
    exports = exporter.export_full_dataset(**export_kwargs)
    
    # FIXED: Extract just the filename from the full path
    exports_cleaned = {}
    for format_type, filepath in exports.items():
        filename = Path(filepath).name
        exports_cleaned[format_type] = filename
    
    return {
        'success': True,
        'exports': exports_cleaned,
        'total_plants': len(unique_plants),
        'total_hotspots': len(hotspots_dict)
    }


@app.get("/api/export/download/{filename}")
async def download_export(filename: str):
    """Download exported file"""
    file_path = Path('./exports') / filename
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type='application/octet-stream'
    )


@app.delete("/api/detections/area")
async def delete_detections_in_area(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    db: Session = Depends(get_db)
):
    """
    Delete all detections within a bounding box
    Used when weeds have been removed
    """
    # Find detections in area
    detections = db.query(models.Detection).filter(
        models.Detection.latitude.between(min_lat, max_lat),
        models.Detection.longitude.between(min_lon, max_lon)
    ).all()
    
    count = len(detections)
    
    # Delete associated weed instances first
    for detection in detections:
        for weed in detection.weed_instances:
            db.delete(weed)
        db.delete(detection)
    
    # Also delete hotspots in area
    hotspots = db.query(models.Hotspot).filter(
        models.Hotspot.latitude.between(min_lat, max_lat),
        models.Hotspot.longitude.between(min_lon, max_lon)
    ).all()
    
    hotspot_count = len(hotspots)
    
    for hotspot in hotspots:
        db.delete(hotspot)
    
    db.commit()
    
    return {
        'success': True,
        'deleted_detections': count,
        'deleted_hotspots': hotspot_count,
        'message': f'Removed {count} detections and {hotspot_count} hotspots from selected area'
    }


@app.delete("/api/detections/{detection_id}")
async def delete_single_detection(
    detection_id: int,
    db: Session = Depends(get_db)
):
    """Delete a single detection"""
    detection = db.query(models.Detection).filter(
        models.Detection.id == detection_id
    ).first()
    
    if not detection:
        raise HTTPException(status_code=404, detail="Detection not found")
    
    # Delete weed instances
    for weed in detection.weed_instances:
        db.delete(weed)
    
    db.delete(detection)
    db.commit()
    
    return {'success': True, 'message': 'Detection deleted'}


class MapExportRequest(BaseModel):
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float
    zoom_level: int = 13
    dpi: int = 300


@app.post("/api/export/map-custom")
async def export_custom_map_area(
    request: MapExportRequest,
    db: Session = Depends(get_db)
):
    """
    Export a custom map area selected by user
    """
    # Validate bounds are within Nilgiris area
    NILGIRIS_MIN_LAT = 11.1
    NILGIRIS_MAX_LAT = 11.7
    NILGIRIS_MIN_LON = 76.4
    NILGIRIS_MAX_LON = 77.0
    
    if not (NILGIRIS_MIN_LAT <= request.min_lat <= NILGIRIS_MAX_LAT and
            NILGIRIS_MIN_LAT <= request.max_lat <= NILGIRIS_MAX_LAT and
            NILGIRIS_MIN_LON <= request.min_lon <= NILGIRIS_MAX_LON and
            NILGIRIS_MIN_LON <= request.max_lon <= NILGIRIS_MAX_LON):
        raise HTTPException(
            status_code=400,
            detail=f"Selected area bounds are outside Nilgiris area. "
                  f"Please select an area within bounds: Lat {NILGIRIS_MIN_LAT}-{NILGIRIS_MAX_LAT}, "
                  f"Lon {NILGIRIS_MIN_LON}-{NILGIRIS_MAX_LON}"
        )
    
    # Get detections in the selected area
    detections = db.query(models.Detection).filter(
        models.Detection.latitude.between(request.min_lat, request.max_lat),
        models.Detection.longitude.between(request.min_lon, request.max_lon)
    ).all()
    
    # Get hotspots in the selected area
    hotspots = db.query(models.Hotspot).filter(
        models.Hotspot.latitude.between(request.min_lat, request.max_lat),
        models.Hotspot.longitude.between(request.min_lon, request.max_lon)
    ).all()
    
    # Convert to unique plants dict
    unique_plants = {}
    for i, d in enumerate(detections):
        if d.weed_instances:
            w = d.weed_instances[0]
            unique_plants[f"plant_{i}"] = {
                'species': w.class_name,
                'latitude': d.latitude,
                'longitude': d.longitude,
                'position_x': d.position_x,
                'position_y': d.position_y,
                'avg_confidence': w.confidence,
                'count': 1,
                'first_seen_frame': d.frame_id
            }
    
    # Convert hotspots to dict, including area/radius if available
    hotspots_dict = []
    for h in hotspots:
        hotspot_dict = {
            'latitude': h.latitude,
            'longitude': h.longitude,
            'weed_count': h.weed_count,
            'dominant_species': h.dominant_species,
            'species_breakdown': h.species_breakdown if isinstance(h.species_breakdown, dict) else {}
        }
        
        # If species_breakdown contains metadata fields, extract them
        if isinstance(h.species_breakdown, dict):
            if 'area_sq_meters' in h.species_breakdown:
                hotspot_dict['area_sq_meters'] = h.species_breakdown['area_sq_meters']
            if 'radius_meters' in h.species_breakdown:
                hotspot_dict['radius_meters'] = h.species_breakdown['radius_meters']
            if 'area_hectares' in h.species_breakdown:
                hotspot_dict['area_hectares'] = h.species_breakdown['area_hectares']
            if 'weed_density' in h.species_breakdown:
                hotspot_dict['weed_density'] = h.species_breakdown['weed_density']
            
            # Filter out metadata from species_breakdown
            species_only = {k: v for k, v in h.species_breakdown.items() 
                          if k not in ['area_sq_meters', 'radius_meters', 'area_hectares', 'weed_density', 'bounds']}
            hotspot_dict['species_breakdown'] = species_only
        
        hotspots_dict.append(hotspot_dict)
    
    # Generate map
    exporter = DataExporter()
    bounds = [request.min_lat, request.max_lat, request.min_lon, request.max_lon]
    
    filename = exporter.generate_map_png(
        unique_plants=unique_plants,
        hotspots=hotspots_dict,
        bounds=bounds,
        zoom=request.zoom_level
    )
    
    # Extract just the filename
    filename_only = Path(filename).name
    
    return {
        'success': True,
        'filename': filename_only,
        'total_plants': len(unique_plants),
        'total_hotspots': len(hotspots_dict),
        'bounds': {
            'min_lat': request.min_lat,
            'max_lat': request.max_lat,
            'min_lon': request.min_lon,
            'max_lon': request.max_lon
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)