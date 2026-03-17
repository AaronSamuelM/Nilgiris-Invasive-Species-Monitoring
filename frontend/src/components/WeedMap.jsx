import React, { useEffect, useState, useRef } from 'react';
import { MapContainer, TileLayer, Marker, Popup, Circle, Rectangle, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import './WeedMap.css';
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: require('leaflet/dist/images/marker-icon-2x.png'),
  iconUrl: require('leaflet/dist/images/marker-icon.png'),
  shadowUrl: require('leaflet/dist/images/marker-shadow.png'),
});

// Nilgiris bounds
const NILGIRIS_BOUNDS = [
  [11.1, 76.4],  // Southwest
  [11.7, 77.0]   // Northeast
];

const NILGIRIS_CENTER = [11.4102, 76.6950];

// Custom icons for different weed species
const createWeedIcon = (species, size = 'large') => {
  const colors = {
    Cestrum: '#2563eb',
    Parthenium: '#16a34a',
    Solanum: '#dc2626',
  };

  const sizes = {
    small: 20,
    medium: 30,
    large: 40,
  };

  const iconSize = sizes[size] || sizes.large;

  return L.divIcon({
    className: 'custom-weed-marker',
    html: `
      <div style="
        background-color: ${colors[species] || '#6b7280'};
        width: ${iconSize}px;
        height: ${iconSize}px;
        border-radius: 50%;
        border: 3px solid white;
        box-shadow: 0 2px 8px rgba(0,0,0,0.3);
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: bold;
        color: white;
        font-size: ${iconSize * 0.4}px;
      ">
        ${species[0]}
      </div>
    `,
    iconSize: [iconSize, iconSize],
    iconAnchor: [iconSize / 2, iconSize / 2],
  });
};

// Component to enforce map bounds
const MapBoundsEnforcer = () => {
  const map = useMap();

  useEffect(() => {
    map.setMaxBounds(NILGIRIS_BOUNDS);
    map.fitBounds(NILGIRIS_BOUNDS);
  }, [map]);

  return null;
};

// Delete area selector component
const DeleteAreaSelector = ({ deleteMode, onAreaSelected }) => {
  const map = useMap();
  const [startPoint, setStartPoint] = useState(null);
  const [currentPoint, setCurrentPoint] = useState(null);
  const rectangleRef = useRef(null);

  useMapEvents({
    mousedown: (e) => {
      if (deleteMode) {
        setStartPoint(e.latlng);
        setCurrentPoint(e.latlng);
      }
    },
    mousemove: (e) => {
      if (deleteMode && startPoint) {
        setCurrentPoint(e.latlng);
      }
    },
    mouseup: (e) => {
      if (deleteMode && startPoint) {
        const bounds = L.latLngBounds(startPoint, e.latlng);
        onAreaSelected(bounds);
        setStartPoint(null);
        setCurrentPoint(null);
      }
    }
  });

  useEffect(() => {
    if (deleteMode) {
      map.dragging.disable();
      map.getContainer().style.cursor = 'crosshair';
    } else {
      map.dragging.enable();
      map.getContainer().style.cursor = '';
    }
  }, [deleteMode, map]);

  return (
    <>
      {startPoint && currentPoint && deleteMode && (
        <Rectangle
          bounds={L.latLngBounds(startPoint, currentPoint)}
          pathOptions={{
            color: '#1a1a1a',
            fillColor: '#a3a3a3',
            fillOpacity: 0.3,
            weight: 3,
            dashArray: '10, 5'
          }}
        />
      )}
    </>
  );
};

const WeedMap = ({ detections = [], hotspots = [], mostInvaded = null, showHeatmap = true, onDeleteArea }) => {
  const [selectedDetection, setSelectedDetection] = useState(null);
  const [deleteMode, setDeleteMode] = useState(false);
  const [showBufferZones, setShowBufferZones] = useState(true);
  const [bufferRadius, setBufferRadius] = useState(2); // meters

  const handleAreaSelected = async (bounds) => {
    const sw = bounds.getSouthWest();
    const ne = bounds.getNorthEast();
    
    const confirmed = window.confirm(
      `Delete all weeds in selected area?\n\n` +
      `This will remove detections between:\n` +
      `Lat: ${sw.lat.toFixed(5)} to ${ne.lat.toFixed(5)}\n` +
      `Lon: ${sw.lng.toFixed(5)} to ${ne.lng.toFixed(5)}`
    );

    if (confirmed && onDeleteArea) {
      await onDeleteArea(sw.lat, ne.lat, sw.lng, ne.lng);
      setDeleteMode(false);
    }
  };

  return (
    <div className="weed-map-container">
      {/* Map Controls */}
      <div className="map-toolbar">
        <button
          className={`toolbar-btn ${deleteMode ? 'active delete-active' : ''}`}
          onClick={() => setDeleteMode(!deleteMode)}
          title="Delete Mode"
        >
          {deleteMode ? '✓ Click & Drag to Select Area' : '🗑️ Delete Mode'}
        </button>
        
        <button
          className={`toolbar-btn ${showBufferZones ? 'active' : ''}`}
          onClick={() => setShowBufferZones(!showBufferZones)}
          title="Show Buffer Zones"
        >
          {showBufferZones ? '👁️ Buffer ON' : '👁️‍🗨️ Buffer OFF'}
        </button>

        {showBufferZones && (
          <div className="buffer-control">
            <label>Buffer: {bufferRadius}m</label>
            <input
              type="range"
              min="1"
              max="10"
              value={bufferRadius}
              onChange={(e) => setBufferRadius(parseInt(e.target.value))}
              className="buffer-slider"
            />
          </div>
        )}
      </div>

      <MapContainer
        center={NILGIRIS_CENTER}
        zoom={11}
        maxZoom={16}
        minZoom={10}
        style={{ height: '100%', width: '100%' }}
        bounds={NILGIRIS_BOUNDS}
        maxBounds={NILGIRIS_BOUNDS}
        maxBoundsViscosity={1.0}
      >
        <MapBoundsEnforcer />
        <DeleteAreaSelector deleteMode={deleteMode} onAreaSelected={handleAreaSelected} />
        
        {/* Terrain map layer */}
        <TileLayer
          attribution='&copy; <a href="https://www.esri.com">Esri</a>'
          url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"
        />

        {/* Nilgiris boundary */}
        <Rectangle
          bounds={NILGIRIS_BOUNDS}
          pathOptions={{
            color: '#525252',
            weight: 3,
            fillOpacity: 0,
            dashArray: '10, 10',
          }}
        />

        {/* Hotspots with circles */}
        {showHeatmap && hotspots.map((hotspot, index) => {
          // Use accurate radius from hotspot data (in meters)
          // If radius_meters is not available, fall back to calculated value
          const radiusMeters = hotspot.radius_meters || Math.max(10, hotspot.weed_count * 2);
          
          return (
            <Circle
              key={`hotspot-${index}`}
              center={[hotspot.latitude, hotspot.longitude]}
              radius={radiusMeters}
              pathOptions={{
                color: '#1a1a1a',
                fillColor: '#737373',
                fillOpacity: 0.4,
                weight: 2,
              }}
            >
              <Popup>
                <div className="hotspot-popup">
                  <h3>🔥 Hotspot Zone #{index + 1}</h3>
                  <p><strong>Total Weeds:</strong> {hotspot.weed_count}</p>
                  <p><strong>Dominant Species:</strong> {hotspot.dominant_species}</p>
                  {hotspot.area_hectares && (
                    <p><strong>Area:</strong> {hotspot.area_hectares.toFixed(4)} ha ({hotspot.area_sq_meters?.toFixed(1) || 'N/A'} m²)</p>
                  )}
                  {hotspot.weed_density && (
                    <p><strong>Density:</strong> {hotspot.weed_density.toFixed(2)} weeds/m²</p>
                  )}
                  <p><strong>Radius:</strong> {radiusMeters.toFixed(1)} m</p>
                  <div className="species-breakdown">
                    <strong>Species Breakdown:</strong>
                    {Object.entries(hotspot.species_breakdown || {}).map(([species, count]) => (
                      <div key={species}>
                        {species}: {count}
                      </div>
                    ))}
                  </div>
                </div>
              </Popup>
            </Circle>
          );
        })}

        {/* Individual detections with buffer zones */}
        {detections.map((detection, index) => (
          detection.weed_instances && detection.weed_instances.map((weed, weedIndex) => (
            <React.Fragment key={`detection-${index}-${weedIndex}`}>
              {/* Buffer zone around plant */}
              {showBufferZones && (
                <Circle
                  center={[detection.latitude, detection.longitude]}
                  radius={bufferRadius}
                  pathOptions={{
                    color: weed.class_name === 'Cestrum' ? '#2563eb' :
                           weed.class_name === 'Parthenium' ? '#16a34a' : '#dc2626',
                    fillColor: weed.class_name === 'Cestrum' ? '#93c5fd' :
                               weed.class_name === 'Parthenium' ? '#86efac' : '#fca5a5',
                    fillOpacity: 0.15,
                    weight: 1,
                    dashArray: '3, 3'
                  }}
                />
              )}
              
              {/* Plant marker */}
              <Marker
                position={[detection.latitude, detection.longitude]}
                icon={createWeedIcon(weed.class_name, 'small')}
                eventHandlers={{
                  click: () => setSelectedDetection({ detection, weed }),
                }}
              >
                <Popup>
                  <div className="detection-popup">
                    <h4>{weed.class_name}</h4>
                    <p><strong>Confidence:</strong> {(weed.confidence * 100).toFixed(1)}%</p>
                    <p><strong>Location:</strong></p>
                    <p>Lat: {detection.latitude.toFixed(6)}</p>
                    <p>Lon: {detection.longitude.toFixed(6)}</p>
                    <p><strong>Frame:</strong> {detection.frame_id}</p>
                    {showBufferZones && (
                      <p><strong>Buffer Zone:</strong> {bufferRadius}m radius</p>
                    )}
                  </div>
                </Popup>
              </Marker>
            </React.Fragment>
          ))
        ))}

        {/* Most invaded area highlight */}
        {mostInvaded && mostInvaded.weed_count > 0 && (
          <>
            <Circle
              center={[mostInvaded.latitude, mostInvaded.longitude]}
              radius={200}
              pathOptions={{
                color: '#dc2626',
                fillColor: '#fca5a5',
                fillOpacity: 0.6,
                weight: 4,
              }}
            >
              <Popup>
                <div className="most-invaded-popup">
                  <h3>⚠️ Most Invaded Area</h3>
                  <p><strong>Total Weeds:</strong> {mostInvaded.weed_count || mostInvaded.total_weeds}</p>
                  <p><strong>Dominant:</strong> {mostInvaded.dominant_species}</p>
                  <div className="species-breakdown">
                    {Object.entries(mostInvaded.species_breakdown || {}).map(([species, count]) => (
                      <div key={species}>
                        {species}: {count}
                      </div>
                    ))}
                  </div>
                </div>
              </Popup>
            </Circle>
            <Marker
              position={[mostInvaded.latitude, mostInvaded.longitude]}
              icon={L.divIcon({
                className: 'alert-marker',
                html: '<div style="font-size: 40px;">⚠️</div>',
                iconSize: [40, 40],
                iconAnchor: [20, 40],
              })}
            />
          </>
        )}
      </MapContainer>

      {/* Legend */}
      <div className="map-legend">
        <h4>Legend</h4>
        <div className="legend-item">
          <div className="legend-icon" style={{ backgroundColor: '#2563eb' }}></div>
          <span>Cestrum</span>
        </div>
        <div className="legend-item">
          <div className="legend-icon" style={{ backgroundColor: '#16a34a' }}></div>
          <span>Parthenium</span>
        </div>
        <div className="legend-item">
          <div className="legend-icon" style={{ backgroundColor: '#dc2626' }}></div>
          <span>Solanum</span>
        </div>
        <div className="legend-item">
          <div className="legend-icon heatmap"></div>
          <span>Hotspot Zone</span>
        </div>
        {showBufferZones && (
          <div className="legend-item">
            <div className="legend-icon buffer"></div>
            <span>Buffer Zone ({bufferRadius}m)</span>
          </div>
        )}
      </div>

      {/* Delete Mode Indicator */}
      {deleteMode && (
        <div className="delete-mode-indicator">
          <div className="indicator-content">
            <span className="indicator-icon">🗑️</span>
            <span className="indicator-text">DELETE MODE ACTIVE</span>
            <span className="indicator-help">Click and drag to select area</span>
          </div>
        </div>
      )}
    </div>
  );
};

export default WeedMap;