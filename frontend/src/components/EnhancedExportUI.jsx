/**
 * Enhanced Export UI Component with Area Selection for Map Export
 */

import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Rectangle, useMapEvents, Marker, Popup, useMap } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import './EnhancedExportUI.css';

// Fix for default marker icons
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: require('leaflet/dist/images/marker-icon-2x.png'),
  iconUrl: require('leaflet/dist/images/marker-icon.png'),
  shadowUrl: require('leaflet/dist/images/marker-shadow.png'),
});

const NILGIRIS_BOUNDS = [[11.1, 76.4], [11.7, 77.0]];
const NILGIRIS_CENTER = [11.4102, 76.6950];

// Function to check if coordinates are within Nilgiris area
const isWithinNilgiris = (lat, lon) => {
  return lat >= 11.1 && lat <= 11.7 && lon >= 76.4 && lon <= 77.0;
};

// Function to check if area bounds are within Nilgiris
const isAreaWithinNilgiris = (area) => {
  if (!area) return false;
  return (
    area.min_lat >= 11.1 &&
    area.max_lat <= 11.7 &&
    area.min_lon >= 76.4 &&
    area.max_lon <= 77.0 &&
    area.min_lat <= area.max_lat &&
    area.min_lon <= area.max_lon
  );
};

// Custom icon creator for weed species
const createWeedIcon = (species) => {
  const colors = {
    Cestrum: '#2563eb',
    Parthenium: '#16a34a',
    Solanum: '#dc2626',
  };

  const color = colors[species] || '#6b7280';

  return L.divIcon({
    className: 'custom-weed-marker',
    html: `
      <div style="
        background-color: ${color};
        width: 24px;
        height: 24px;
        border-radius: 50%;
        border: 3px solid white;
        box-shadow: 0 2px 8px rgba(0,0,0,0.4);
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: bold;
        color: white;
        font-size: 12px;
      ">
        ${species[0]}
      </div>
    `,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
};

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

// Area selector component
const AreaSelector = ({ onAreaSelected, selectedArea }) => {
  const map = useMap();
  const [selecting, setSelecting] = useState(false);
  const [startPoint, setStartPoint] = useState(null);
  const [currentPoint, setCurrentPoint] = useState(null);

  // Disable dragging when selecting
  useEffect(() => {
    if (selecting) {
      map.dragging.disable();
      map.getContainer().style.cursor = 'crosshair';
    } else {
      map.dragging.enable();
      map.getContainer().style.cursor = '';
    }
  }, [selecting, map]);

  useMapEvents({
    mousedown: (e) => {
      setSelecting(true);
      setStartPoint(e.latlng);
      setCurrentPoint(e.latlng);
    },
    mousemove: (e) => {
      if (selecting && startPoint) {
        setCurrentPoint(e.latlng);
      }
    },
    mouseup: (e) => {
      if (selecting && startPoint) {
        const bounds = {
          min_lat: Math.min(startPoint.lat, e.latlng.lat),
          max_lat: Math.max(startPoint.lat, e.latlng.lat),
          min_lon: Math.min(startPoint.lng, e.latlng.lng),
          max_lon: Math.max(startPoint.lng, e.latlng.lng)
        };
        onAreaSelected(bounds);
        setSelecting(false);
        setStartPoint(null);
        setCurrentPoint(null);
      }
    }
  });

  return (
    <>
      {startPoint && currentPoint && selecting && (
        <Rectangle
          bounds={L.latLngBounds(startPoint, currentPoint)}
          pathOptions={{
            color: '#3b82f6',
            fillColor: '#93c5fd',
            fillOpacity: 0.3,
            weight: 3,
            dashArray: '10, 5'
          }}
        />
      )}
      {selectedArea && !selecting && (
        <Rectangle
          bounds={L.latLngBounds(
            [selectedArea.min_lat, selectedArea.min_lon],
            [selectedArea.max_lat, selectedArea.max_lon]
          )}
          pathOptions={{
            color: '#10b981',
            fillColor: '#86efac',
            fillOpacity: 0.25,
            weight: 4,
            dashArray: '5, 5'
          }}
        />
      )}
    </>
  );
};

// Component to display detection markers
const DetectionMarkers = ({ detections }) => {
  if (!detections || detections.length === 0) {
    return null;
  }

  return (
    <>
      {detections.map((detection, index) => {
        if (!detection.latitude || !detection.longitude) return null;
        
        // Get species from weed_instances if available
        let species = 'Unknown';
        if (detection.weed_instances && detection.weed_instances.length > 0) {
          species = detection.weed_instances[0].class_name || 'Unknown';
        } else if (detection.class_name) {
          species = detection.class_name;
        }

        return (
          <Marker
            key={index}
            position={[detection.latitude, detection.longitude]}
            icon={createWeedIcon(species)}
          >
            <Popup>
              <div>
                <strong>Species:</strong> {species}<br />
                {detection.weed_instances && detection.weed_instances[0] && (
                  <>
                    <strong>Confidence:</strong> {(detection.weed_instances[0].confidence * 100).toFixed(1)}%<br />
                  </>
                )}
                <strong>Location:</strong> {detection.latitude.toFixed(6)}, {detection.longitude.toFixed(6)}
              </div>
            </Popup>
          </Marker>
        );
      })}
    </>
  );
};

const EnhancedExportUI = ({ stats, detections = [] }) => {
  const [exporting, setExporting] = useState(false);
  const [selectedFormats, setSelectedFormats] = useState(['csv', 'png']);
  const [exportResult, setExportResult] = useState(null);
  const [error, setError] = useState(null);
  
  // Map export settings
  const [selectedArea, setSelectedArea] = useState(null);
  const [showAreaSelector, setShowAreaSelector] = useState(false);
  const [mapSettings, setMapSettings] = useState({
    width: 1920,
    height: 1080,
    zoom: 12,
    style: 'satellite'
  });

  const formats = [
    {
      id: 'csv',
      name: 'CSV Spreadsheet',
      icon: '📊',
      description: 'Excel-compatible data file',
      extension: '.csv'
    },
    {
      id: 'geojson',
      name: 'GeoJSON',
      icon: '🗺️',
      description: 'GIS standard format (QGIS, ArcGIS)',
      extension: '.geojson'
    },
    {
      id: 'kml',
      name: 'KML',
      icon: '🌍',
      description: 'Google Earth compatible',
      extension: '.kml'
    },
    {
      id: 'png',
      name: 'Map Image',
      icon: '🖼️',
      description: 'High-resolution PNG with markers',
      extension: '.png',
      requiresArea: true
    }
  ];

  const toggleFormat = (formatId) => {
    setSelectedFormats(prev =>
      prev.includes(formatId)
        ? prev.filter(f => f !== formatId)
        : [...prev, formatId]
    );
  };

  const handleAreaSelected = (bounds) => {
    // Validate that the selected area is within Nilgiris bounds
    if (!isAreaWithinNilgiris(bounds)) {
      setError('Selected area is outside Nilgiris bounds. Please select an area within Nilgiris (Lat: 11.1-11.7, Lon: 76.4-77.0).');
      setSelectedArea(null);
      return;
    }
    
    setSelectedArea(bounds);
    setError(null);
    console.log('Area selected:', bounds);
  };

  const resetArea = () => {
    setSelectedArea(null);
  };

  const useFullArea = () => {
    setSelectedArea({
      min_lat: 11.1,
      max_lat: 11.7,
      min_lon: 76.4,
      max_lon: 77.0
    });
  };

  const handleExport = async () => {
    if (selectedFormats.length === 0) {
      setError('Please select at least one export format');
      return;
    }

    if (selectedFormats.includes('png') && !selectedArea) {
      setError('Please select an area on the map for PNG export (or use "Full Nilgiris Area")');
      return;
    }

    // Validate that the selected area is within Nilgiris bounds
    if (selectedFormats.includes('png') && selectedArea && !isAreaWithinNilgiris(selectedArea)) {
      setError('Selected area is outside Nilgiris bounds. Please select an area within Nilgiris (Lat: 11.1-11.7, Lon: 76.4-77.0).');
      return;
    }

    setExporting(true);
    setError(null);
    setExportResult(null);

    try {
      const exportData = {
        formats: selectedFormats
      };

      // Add bounds if PNG is selected
      if (selectedFormats.includes('png') && selectedArea) {
        exportData.bounds = [
          selectedArea.min_lat,
          selectedArea.min_lon,
          selectedArea.max_lat,
          selectedArea.max_lon
        ];
        exportData.map_settings = mapSettings;
      }

      const response = await fetch('http://localhost:8000/api/export', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(exportData)
      });

      if (!response.ok) {
        throw new Error('Export failed');
      }

      const result = await response.json();
      setExportResult(result);

    } catch (err) {
      setError('Export failed. Please try again.');
    } finally {
      setExporting(false);
    }
  };

  const handleDownload = async (filename) => {
    try {
      const response = await fetch(`http://localhost:8000/api/export/download/${filename}`);
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      console.error('Download failed:', err);
    }
  };

  const downloadAll = () => {
    if (exportResult && exportResult.exports) {
      Object.values(exportResult.exports).forEach((filename, idx) => {
        setTimeout(() => handleDownload(filename), idx * 200);
      });
    }
  };

  return (
    <div className="enhanced-export-ui">
      <div className="export-header">
        <h2>📤 Export Detection Data</h2>
        <p>Download your weed detection data with customizable map export</p>
      </div>

      {/* Statistics Summary */}
      {stats && (
        <div className="export-stats">
          <div className="stat-box">
            <span className="stat-icon">🌿</span>
            <div className="stat-content">
              <span className="stat-value">{stats.total_detections}</span>
              <span className="stat-label">Total Detections</span>
            </div>
          </div>
          <div className="stat-box">
            <span className="stat-icon">📍</span>
            <div className="stat-content">
              <span className="stat-value">{stats.total_frames}</span>
              <span className="stat-label">Unique Locations</span>
            </div>
          </div>
          <div className="stat-box">
            <span className="stat-icon">🔥</span>
            <div className="stat-content">
              <span className="stat-value">
                {stats.most_invaded_area ? stats.most_invaded_area.total_weeds : 'N/A'}
              </span>
              <span className="stat-label">Max in One Area</span>
            </div>
          </div>
        </div>
      )}

      {/* Format Selection */}
      <div className="format-selection">
        <h3>Select Export Formats</h3>
        <div className="format-grid">
          {formats.map(format => (
            <div
              key={format.id}
              className={`format-card ${selectedFormats.includes(format.id) ? 'selected' : ''}`}
              onClick={() => toggleFormat(format.id)}
            >
              <div className="format-icon">{format.icon}</div>
              <div className="format-info">
                <h4>{format.name}</h4>
                <p>{format.description}</p>
                <span className="format-extension">{format.extension}</span>
                {format.requiresArea && (
                  <span className="format-note">Requires area selection</span>
                )}
              </div>
              <div className="format-checkbox">
                {selectedFormats.includes(format.id) ? '✓' : '○'}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Map Area Selection for PNG */}
      {selectedFormats.includes('png') && (
        <div className="map-export-section">
          <div className="section-header">
            <h3>🗺️ Select Area for Map Export</h3>
            <div className="area-buttons">
              <button
                className="area-btn"
                onClick={useFullArea}
              >
                📍 Full Nilgiris Area
              </button>
              <button
                className="area-btn"
                onClick={resetArea}
                disabled={!selectedArea}
              >
                🔄 Reset Selection
              </button>
            </div>
          </div>

          {selectedArea && (
            <div className="selected-area-info">
              <h4>✓ Area Selected</h4>
              <div className="area-coords">
                <div><strong>Lat:</strong> {selectedArea.min_lat.toFixed(4)} to {selectedArea.max_lat.toFixed(4)}</div>
                <div><strong>Lon:</strong> {selectedArea.min_lon.toFixed(4)} to {selectedArea.max_lon.toFixed(4)}</div>
                <div><strong>Size:</strong> {((selectedArea.max_lat - selectedArea.min_lat) * 111).toFixed(2)} km × {((selectedArea.max_lon - selectedArea.min_lon) * 111).toFixed(2)} km</div>
              </div>
            </div>
          )}

          <div className="map-selector-container">
            <div className="map-instructions">
              <span className="instruction-icon">ℹ️</span>
              <span>Click and drag on the map to select the area you want to export</span>
            </div>
            
            <MapContainer
              center={NILGIRIS_CENTER}
              zoom={11}
              minZoom={10}
              maxZoom={18}
              style={{ height: '400px', width: '100%', borderRadius: '12px' }}
              bounds={NILGIRIS_BOUNDS}
              maxBounds={NILGIRIS_BOUNDS}
              maxBoundsViscosity={1.0}
            >
              <MapBoundsEnforcer />
              <TileLayer
                url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"
                attribution='&copy; <a href="https://www.esri.com">Esri</a>'
              />
              <DetectionMarkers detections={detections} />
              <AreaSelector 
                onAreaSelected={handleAreaSelected}
                selectedArea={selectedArea}
              />
            </MapContainer>
          </div>

          {/* Map Settings */}
          <div className="map-settings">
            <h4>Map Export Settings</h4>
            <div className="settings-grid">
              <div className="setting-item">
                <label>Width (pixels)</label>
                <input
                  type="number"
                  value={mapSettings.width}
                  onChange={(e) => setMapSettings({...mapSettings, width: parseInt(e.target.value)})}
                  min="800"
                  max="4000"
                  step="100"
                />
              </div>
              <div className="setting-item">
                <label>Height (pixels)</label>
                <input
                  type="number"
                  value={mapSettings.height}
                  onChange={(e) => setMapSettings({...mapSettings, height: parseInt(e.target.value)})}
                  min="600"
                  max="3000"
                  step="100"
                />
              </div>
              <div className="setting-item">
                <label>Zoom Level</label>
                <input
                  type="range"
                  value={mapSettings.zoom}
                  onChange={(e) => setMapSettings({...mapSettings, zoom: parseInt(e.target.value)})}
                  min="10"
                  max="15"
                />
                <span>{mapSettings.zoom}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Export Button */}
      <div className="export-actions">
        <button
          className="export-button"
          onClick={handleExport}
          disabled={exporting || selectedFormats.length === 0}
        >
          {exporting ? (
            <>
              <span className="spinner"></span>
              Exporting...
            </>
          ) : (
            <>
              📦 Export {selectedFormats.length} Format{selectedFormats.length !== 1 ? 's' : ''}
            </>
          )}
        </button>

        {selectedFormats.length === 0 && (
          <p className="export-hint">Select at least one format to export</p>
        )}
      </div>

      {/* Error Message */}
      {error && (
        <div className="export-error">
          <span className="error-icon">⚠️</span>
          <span>{error}</span>
        </div>
      )}

      {/* Export Results */}
      {exportResult && (
        <div className="export-results">
          <div className="results-header">
            <h3>✓ Export Complete!</h3>
            <button className="download-all-btn" onClick={downloadAll}>
              ⬇️ Download All Files
            </button>
          </div>

          <div className="results-summary">
            <p><strong>Total Plants:</strong> {exportResult.total_plants}</p>
            <p><strong>Hotspots:</strong> {exportResult.total_hotspots}</p>
          </div>

          <div className="results-files">
            <h4>Generated Files:</h4>
            {Object.entries(exportResult.exports).map(([format, filename]) => {
              const formatInfo = formats.find(f => f.id === format);
              
              return (
                <div key={format} className="result-file">
                  <span className="file-icon">{formatInfo?.icon || '📄'}</span>
                  <div className="file-info">
                    <span className="file-name">{filename}</span>
                    <span className="file-type">{formatInfo?.name}</span>
                  </div>
                  <button
                    className="download-btn"
                    onClick={() => handleDownload(filename)}
                  >
                    ⬇️ Download
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Usage Guide */}
      <div className="export-guide">
        <h4>💡 Export Guide</h4>
        <div className="guide-grid">
          <div className="guide-item">
            <strong>📊 CSV:</strong> Open in Excel, Google Sheets - contains lat/lon coordinates
          </div>
          <div className="guide-item">
            <strong>🗺️ GeoJSON:</strong> Import into QGIS, ArcGIS for GIS analysis
          </div>
          <div className="guide-item">
            <strong>🌍 KML:</strong> Open in Google Earth for 3D visualization
          </div>
          <div className="guide-item">
            <strong>🖼️ PNG Map:</strong> High-quality image with markers, legends, and scale - perfect for reports
          </div>
        </div>
      </div>
    </div>
  );
};

export default EnhancedExportUI;
