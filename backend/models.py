"""
Database Models for Weed Detection System
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, JSON, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


class Detection(Base):
    """Weed detection records"""
    __tablename__ = 'detections'
    
    id = Column(Integer, primary_key=True, index=True)
    frame_id = Column(Integer, index=True)
    frame_path = Column(String)
    latitude = Column(Float, index=True)
    longitude = Column(Float, index=True)
    position_x = Column(Float)
    position_y = Column(Float)
    weed_count = Column(Integer)
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    weed_instances = relationship("WeedInstance", back_populates="detection")


class WeedInstance(Base):
    """Individual weed detections"""
    __tablename__ = 'weed_instances'
    
    id = Column(Integer, primary_key=True, index=True)
    detection_id = Column(Integer, ForeignKey('detections.id'))
    
    class_id = Column(Integer)
    class_name = Column(String, index=True)
    confidence = Column(Float)
    bbox = Column(JSON)  # [x1, y1, x2, y2]
    center = Column(JSON)  # [x, y]
    
    # Relationships
    detection = relationship("Detection", back_populates="weed_instances")


class Hotspot(Base):
    """Invasive species hotspots"""
    __tablename__ = 'hotspots'
    
    id = Column(Integer, primary_key=True, index=True)
    latitude = Column(Float, index=True)
    longitude = Column(Float, index=True)
    weed_count = Column(Integer)
    dominant_species = Column(String)
    species_breakdown = Column(JSON)  # {'Cestrum': 10, 'Parthenium': 5, ...}
    last_updated = Column(DateTime, default=datetime.utcnow)


class FlightSession(Base):
    """Drone flight sessions"""
    __tablename__ = 'flight_sessions'
    
    id = Column(Integer, primary_key=True, index=True)
    session_name = Column(String)
    start_time = Column(DateTime, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    video_path = Column(String)
    total_frames = Column(Integer)
    total_detections = Column(Integer, default=0)
    trajectory_data = Column(JSON)
