"""
Pydantic Schemas for API Request/Response Validation
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Union
from datetime import datetime


class WeedInstanceBase(BaseModel):
    class_id: int
    class_name: str
    confidence: float
    bbox: List[float] = Field(..., description="[x1, y1, x2, y2]")
    center: List[float] = Field(..., description="[x, y]")


class WeedInstanceCreate(WeedInstanceBase):
    detection_id: int


class WeedInstance(WeedInstanceBase):
    id: int
    detection_id: int
    
    class Config:
        from_attributes = True


class DetectionBase(BaseModel):
    frame_id: int
    frame_path: str
    latitude: float
    longitude: float
    position_x: float
    position_y: float
    weed_count: int


class DetectionCreate(DetectionBase):
    pass


class Detection(DetectionBase):
    id: int
    timestamp: datetime
    weed_instances: List[WeedInstance] = []
    
    class Config:
        from_attributes = True


class HotspotBase(BaseModel):
    latitude: float
    longitude: float
    weed_count: int
    dominant_species: str
    species_breakdown: Dict[str, int]
    # Optional metadata fields
    area_sq_meters: Optional[float] = None
    radius_meters: Optional[float] = None
    area_hectares: Optional[float] = None
    weed_density: Optional[float] = None


class HotspotCreate(HotspotBase):
    pass


class Hotspot(HotspotBase):
    id: int
    last_updated: datetime
    
    class Config:
        from_attributes = True


class FlightSessionBase(BaseModel):
    session_name: str
    video_path: str
    total_frames: int


class FlightSessionCreate(FlightSessionBase):
    pass


class FlightSession(FlightSessionBase):
    id: int
    start_time: datetime
    end_time: Optional[datetime] = None
    total_detections: int
    trajectory_data: Optional[Any] = None  # Can be List or Dict
    
    class Config:
        from_attributes = True


class DetectionStats(BaseModel):
    total_detections: int
    weed_density: Dict[str, float]
    most_invaded_area: Optional[Dict]
    total_frames: int


class VideoUploadResponse(BaseModel):
    session_id: int
    message: str
    frames_extracted: int
    processing_status: str