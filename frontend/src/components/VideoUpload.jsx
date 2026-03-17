/**
 * Enhanced VideoUpload Component with Heading and Current Location
 */

import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Marker, Popup, useMapEvents, useMap } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import './VideoUpload.css';

// Fix for default marker icons
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: require('leaflet/dist/images/marker-icon-2x.png'),
  iconUrl: require('leaflet/dist/images/marker-icon.png'),
  shadowUrl: require('leaflet/dist/images/marker-shadow.png'),
});

// Nilgiris bounds
const NILGIRIS_BOUNDS = [[11.1, 76.4], [11.7, 77.0]];
const NILGIRIS_CENTER = [11.4102, 76.6950];

// Function to check if coordinates are within Nilgiris area
const isWithinNilgiris = (lat, lon) => {
  return lat >= 11.1 && lat <= 11.7 && lon >= 76.4 && lon <= 77.0;
};

const DIRECTIONS = [
  { value: 0, label: 'North ↑', icon: '⬆️' },
  { value: 45, label: 'NE ↗', icon: '↗️' },
  { value: 90, label: 'East →', icon: '➡️' },
  { value: 135, label: 'SE ↘', icon: '↘️' },
  { value: 180, label: 'South ↓', icon: '⬇️' },
  { value: 225, label: 'SW ↙', icon: '↙️' },
  { value: 270, label: 'West ←', icon: '⬅️' },
  { value: 315, label: 'NW ↖', icon: '↖️' },
];

// Component to enforce map bounds
const MapBoundsEnforcer = () => {
  const map = useMap();

  useEffect(() => {
    map.setMaxBounds(NILGIRIS_BOUNDS);
    map.setMinZoom(10);
    map.setMaxZoom(16);
  }, [map]);

  return null;
};

// Component to handle map clicks for location picking
const LocationPicker = ({ onLocationPicked, currentLat, currentLon }) => {
  const map = useMap();

  useMapEvents({
    click: (e) => {
      const { lat, lng } = e.latlng;
      onLocationPicked(lat, lng);
    },
  });

  return currentLat && currentLon ? (
    <Marker position={[currentLat, currentLon]}>
      <Popup>
        Selected Location<br />
        Lat: {currentLat.toFixed(6)}<br />
        Lon: {currentLon.toFixed(6)}
      </Popup>
    </Marker>
  ) : null;
};

const VideoUpload = ({ onUploadSuccess }) => {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState(null);
  
  const [useCurrentLocation, setUseCurrentLocation] = useState(false);
  const [referenceLat, setReferenceLat] = useState(11.4102);
  const [referenceLon, setReferenceLon] = useState(76.6950);
  const [gettingLocation, setGettingLocation] = useState(false);
  const [locationError, setLocationError] = useState(null);
  const [showMapPicker, setShowMapPicker] = useState(false);
  const [coordinateError, setCoordinateError] = useState(null);
  
  const [heading, setHeading] = useState(0);
  const [customHeading, setCustomHeading] = useState(false);

  // Validate coordinates whenever they change
  useEffect(() => {
    if (referenceLat && referenceLon) {
      if (!isWithinNilgiris(referenceLat, referenceLon)) {
        setCoordinateError('⚠️ Location is outside Nilgiris area. Please select a location within Nilgiris bounds (Lat: 11.1-11.7, Lon: 76.4-77.0).');
      } else {
        setCoordinateError(null);
      }
    }
  }, [referenceLat, referenceLon]);

  const getCurrentLocation = () => {
    setGettingLocation(true);
    setLocationError(null);
    setCoordinateError(null);

    if (!navigator.geolocation) {
      setLocationError('Geolocation is not supported by your browser');
      setGettingLocation(false);
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (position) => {
        const lat = position.coords.latitude;
        const lon = position.coords.longitude;
        
        if (!isWithinNilgiris(lat, lon)) {
          setLocationError('Your current location is outside Nilgiris area. Please use the map picker to select a location within Nilgiris.');
          setGettingLocation(false);
          return;
        }
        
        setReferenceLat(lat);
        setReferenceLon(lon);
        setUseCurrentLocation(true);
        setGettingLocation(false);
        setLocationError(null);
        setCoordinateError(null);
      },
      (error) => {
        setLocationError(`Error: ${error.message}`);
        setGettingLocation(false);
      },
      {
        enableHighAccuracy: true,
        timeout: 5000,
        maximumAge: 0
      }
    );
  };

  const handleLocationPicked = (lat, lon) => {
    if (!isWithinNilgiris(lat, lon)) {
      setCoordinateError('⚠️ Selected location is outside Nilgiris area. Please select a location within Nilgiris bounds (Lat: 11.1-11.7, Lon: 76.4-77.0).');
      return;
    }
    
    setReferenceLat(lat);
    setReferenceLon(lon);
    setUseCurrentLocation(false);
    setCoordinateError(null);
    setLocationError(null);
  };

  const handleFileChange = (event) => {
    const selectedFile = event.target.files[0];
    
    if (selectedFile) {
      // Validate file type
      const validTypes = ['video/mp4', 'video/avi', 'video/mov', 'video/quicktime', 'video/x-msvideo'];
      if (!validTypes.includes(selectedFile.type) && !selectedFile.name.match(/\.(mp4|avi|mov)$/i)) {
        setError('Please select a valid video file (MP4, AVI, MOV)');
        return;
      }

      // Validate file size (max 500MB)
      const maxSize = 500 * 1024 * 1024;
      if (selectedFile.size > maxSize) {
        setError('File size must be less than 500MB');
        return;
      }

      setFile(selectedFile);
      setError(null);
    }
  };

  const handleUpload = async () => {
    if (!file) {
      setError('Please select a video file');
      return;
    }

    // Validate coordinates before upload
    if (!isWithinNilgiris(referenceLat, referenceLon)) {
      setError('Location is outside Nilgiris area. Please select a location within Nilgiris bounds (Lat: 11.1-11.7, Lon: 76.4-77.0) before uploading.');
      return;
    }

    setUploading(true);
    setProgress(0);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('video', file);

      const url = new URL('http://localhost:8000/api/upload-video');
      url.searchParams.append('reference_lat', referenceLat);
      url.searchParams.append('reference_lon', referenceLon);
      url.searchParams.append('heading', heading);
      url.searchParams.append('use_current_location', useCurrentLocation);

      const response = await fetch(url, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error('Upload failed');
      }

      const result = await response.json();
      
      // Simulate progress
      const interval = setInterval(() => {
        setProgress(prev => {
          if (prev >= 90) {
            clearInterval(interval);
            return 90;
          }
          return prev + 10;
        });
      }, 500);

      setTimeout(() => {
        clearInterval(interval);
        setProgress(100);
        setUploading(false);
        
        if (onUploadSuccess) {
          onUploadSuccess(result);
        }

        setTimeout(() => {
          setFile(null);
          setProgress(0);
        }, 2000);
      }, 3000);

    } catch (err) {
      setError('Upload failed. Please try again.');
      setUploading(false);
      setProgress(0);
    }
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
  };

  return (
    <div className="video-upload">
      <div className="upload-header">
        <h2>📹 Upload Video for Analysis</h2>
        <p>Works with drone, mobile, or any video footage</p>
      </div>

      {/* Location Settings */}
      <div className="location-section">
        <div className="section-header">
          <h3>📍 Starting Location</h3>
          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            <button
              className="btn-current-location"
              onClick={getCurrentLocation}
              disabled={gettingLocation || uploading}
            >
              {gettingLocation ? '⌛ Getting Location...' : '🎯 Use My Current Location'}
            </button>
            <button
              className="btn-current-location"
              onClick={() => setShowMapPicker(!showMapPicker)}
              disabled={uploading}
              style={{ background: showMapPicker ? '#525252' : '#1a1a1a' }}
            >
              {showMapPicker ? '🗺️ Hide Map' : '🗺️ Pick from Map'}
            </button>
          </div>
        </div>

        {locationError && (
          <div className="location-error">
            ⚠️ {locationError}
          </div>
        )}

        {coordinateError && (
          <div className="location-error">
            {coordinateError}
          </div>
        )}

        <div className="location-inputs">
          <div className="input-group">
            <label>Latitude</label>
            <input
              type="number"
              step="0.0001"
              value={referenceLat}
              onChange={(e) => setReferenceLat(parseFloat(e.target.value) || 0)}
              disabled={uploading}
            />
          </div>
          <div className="input-group">
            <label>Longitude</label>
            <input
              type="number"
              step="0.0001"
              value={referenceLon}
              onChange={(e) => setReferenceLon(parseFloat(e.target.value) || 0)}
              disabled={uploading}
            />
          </div>
        </div>

        {/* Map Picker */}
        {showMapPicker && (
          <div style={{ marginTop: '15px', marginBottom: '10px' }}>
            <div style={{ 
              padding: '10px', 
              background: '#f5f5f5', 
              borderRadius: '8px', 
              marginBottom: '10px',
              fontSize: '13px',
              color: '#1a1a1a'
            }}>
              ℹ️ Click on the map to select your location. The marker will show your selected coordinates.
            </div>
            <div style={{ height: '300px', width: '100%', borderRadius: '8px', overflow: 'hidden', border: '2px solid #d4d4d4' }}>
              <MapContainer
                center={[referenceLat, referenceLon]}
                zoom={12}
                minZoom={10}
                maxZoom={16}
                style={{ height: '100%', width: '100%' }}
                bounds={NILGIRIS_BOUNDS}
                maxBounds={NILGIRIS_BOUNDS}
                maxBoundsViscosity={1.0}
              >
                <MapBoundsEnforcer />
                <TileLayer
                  url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"
                  attribution='&copy; <a href="https://www.esri.com">Esri</a>'
                />
                <LocationPicker
                  onLocationPicked={handleLocationPicked}
                  currentLat={referenceLat}
                  currentLon={referenceLon}
                />
              </MapContainer>
            </div>
          </div>
        )}

        {useCurrentLocation && !coordinateError && (
          <div className="location-note success">
            ✓ Using your current location
          </div>
        )}
        {!useCurrentLocation && !coordinateError && (
          <div className="location-note">
            Using Nilgiris center coordinates (you can change these or pick from map)
          </div>
        )}
        {coordinateError && (
          <div className="location-note" style={{ background: '#e5e5e5', color: '#1a1a1a', border: '1px solid #a3a3a3' }}>
            ⚠️ Location outside Nilgiris area
          </div>
        )}
      </div>

      {/* Direction Settings */}
      <div className="direction-section">
        <h3>🧭 Initial Direction of Movement</h3>
        <p className="direction-help">Select the direction you were moving when the video started</p>
        
        <div className="direction-selector">
          {DIRECTIONS.map((dir) => (
            <button
              key={dir.value}
              className={`direction-btn ${heading === dir.value ? 'active' : ''}`}
              onClick={() => setHeading(dir.value)}
              disabled={uploading}
            >
              <span className="direction-icon">{dir.icon}</span>
              <span className="direction-label">{dir.label}</span>
            </button>
          ))}
        </div>

        <div className="custom-heading">
          <label>
            <input
              type="checkbox"
              checked={customHeading}
              onChange={(e) => setCustomHeading(e.target.checked)}
              disabled={uploading}
            />
            Use custom heading (degrees)
          </label>
          {customHeading && (
            <input
              type="number"
              min="0"
              max="360"
              value={heading}
              onChange={(e) => setHeading(parseFloat(e.target.value))}
              disabled={uploading}
              placeholder="0-360"
            />
          )}
        </div>

        <div className="heading-preview">
          Current heading: <strong>{heading}°</strong>
        </div>
      </div>

      {/* File Input */}
      <div className="upload-area">
        <input
          type="file"
          id="video-file"
          accept="video/*"
          onChange={handleFileChange}
          disabled={uploading}
          style={{ display: 'none' }}
        />
        
        <label htmlFor="video-file" className={`upload-label ${file ? 'has-file' : ''}`}>
          {file ? (
            <div className="file-info">
              <div className="file-icon">📁</div>
              <div className="file-details">
                <p className="file-name">{file.name}</p>
                <p className="file-size">{formatFileSize(file.size)}</p>
              </div>
            </div>
          ) : (
            <div className="upload-placeholder">
              <div className="upload-icon">☁️</div>
              <p>Click to select video or drag and drop</p>
              <p className="upload-hint">MP4, AVI, MOV (Max 500MB) - Drone, Mobile, or Handheld</p>
            </div>
          )}
        </label>
      </div>

      {/* Error Message */}
      {error && (
        <div className="error-message">
          ⚠️ {error}
        </div>
      )}

      {/* Progress Bar */}
      {uploading && (
        <div className="progress-container">
          <div className="progress-bar">
            <div 
              className="progress-fill" 
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="progress-text">
            {progress < 100 ? `Uploading and processing... ${progress}%` : 'Processing complete! ✓'}
          </p>
        </div>
      )}

      {/* Upload Button */}
      <button
        className="upload-button"
        onClick={handleUpload}
        disabled={!file || uploading}
      >
        {uploading ? 'Processing...' : '🚀 Upload and Process'}
      </button>

      {/* Info */}
      <div className="upload-info">
        <h4>ℹ️ Processing Features:</h4>
        <ol>
          <li>✨ <strong>Duplicate Detection</strong> - Same plant detected only once</li>
          <li>🎯 <strong>Accurate Trajectory</strong> - Works with any video type</li>
          <li>🧭 <strong>Direction-Aware</strong> - Accounts for movement direction</li>
          <li>📍 <strong>GPS Mapping</strong> - Precise location tagging</li>
          <li>🔥 <strong>Hotspot Analysis</strong> - Identifies high invasion areas</li>
        </ol>
      </div>
    </div>
  );
};

export default VideoUpload;