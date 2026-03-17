/**
 * Main App Component
 */

import React, { useState, useEffect } from 'react';
import EnhancedWeedMap from './components/WeedMap';
import Dashboard from './components/Dashboard';
import EnhancedVideoUpload from './components/VideoUpload';
import EnhancedExportUI from './components/EnhancedExportUI';
import APIService from './services/api';
import './App.css';

function App() {
  const [activeTab, setActiveTab] = useState('map');
  const [detections, setDetections] = useState([]);
  const [hotspots, setHotspots] = useState([]);
  const [mostInvaded, setMostInvaded] = useState(null);
  const [stats, setStats] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [selectedSpecies, setSelectedSpecies] = useState('all');

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);

      // Load all data - fetch more detections for comprehensive analytics
      const [detectionsData, hotspotsData, statsData, sessionsData] = 
        await Promise.all([
          APIService.getDetections(0, 5000), // Increased limit for better analytics
          APIService.getHotspots(50), // More hotspots for analysis
          APIService.getStatistics(),
          APIService.getFlightSessions(0, 100), // All sessions
        ]);

      setDetections(detectionsData);
      setHotspots(hotspotsData);
      setStats(statsData);
      setSessions(sessionsData);
      
      // Get most invaded - handle case where it doesn't exist
      try {
        const mostInvadedData = await APIService.getMostInvadedArea();
        if (mostInvadedData && mostInvadedData.weed_count > 0) {
          setMostInvaded(mostInvadedData);
        } else {
          setMostInvaded(null);
        }
      } catch (error) {
        console.log('No most invaded area yet');
        setMostInvaded(null);
      }
      
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleUploadSuccess = (result) => {
    console.log('Upload successful:', result);
    setTimeout(() => {
      loadData();
    }, 5000);
  };

  const handleSpeciesFilter = (species) => {
    setSelectedSpecies(species);
    if (species === 'all') {
      loadData();
    } else {
      APIService.getDetections(0, 1000, species)
        .then(data => setDetections(data))
        .catch(console.error);
    }
  };

  const handleDeleteArea = async (minLat, maxLat, minLon, maxLon) => {
    try {
      const response = await fetch(
        `http://localhost:8000/api/detections/area?` +
        `min_lat=${minLat}&max_lat=${maxLat}&` +
        `min_lon=${minLon}&max_lon=${maxLon}`,
        { method: 'DELETE' }
      );

      if (response.ok) {
        const result = await response.json();
        alert(`✓ ${result.message}`);
        // Reload data
        await loadData();
      } else {
        alert('Failed to delete area');
      }
    } catch (error) {
      console.error('Error deleting area:', error);
      alert('Error deleting area');
    }
  };

  const filteredDetections = selectedSpecies === 'all' 
    ? detections 
    : detections.filter(d => 
        d.weed_instances?.some(w => w.class_name === selectedSpecies)
      );

  return (
    <div className="app">
      {/* Header */}
      <header className="app-header">
        <div className="header-content">
          <div className="logo">
            <span className="logo-icon">🌿</span>
            <h1>Nilgiris Weed Detection System</h1>
          </div>
          <div className="header-info">
            <span className="badge">GPS-Free Drone System</span>
            <span className="badge location">📍 Nilgiris, India</span>
          </div>
        </div>
      </header>

      {/* Navigation */}
      <nav className="nav-tabs">
        <button 
          className={`nav-tab ${activeTab === 'map' ? 'active' : ''}`}
          onClick={() => setActiveTab('map')}
        >
          🗺️ Map View
        </button>
        <button 
          className={`nav-tab ${activeTab === 'dashboard' ? 'active' : ''}`}
          onClick={() => setActiveTab('dashboard')}
        >
          📊 Dashboard
        </button>
        <button 
          className={`nav-tab ${activeTab === 'export' ? 'active' : ''}`}
          onClick={() => setActiveTab('export')}
        >
          📤 Export Data
        </button>
        <button 
          className={`nav-tab ${activeTab === 'upload' ? 'active' : ''}`}
          onClick={() => setActiveTab('upload')}
        >
          📹 Upload Video
        </button>
      </nav>

      {/* Main Content */}
      <main className="app-main">
        {loading && activeTab !== 'upload' ? (
          <div className="loading-screen">
            <div className="spinner"></div>
            <p>Loading weed detection data...</p>
          </div>
        ) : (
          <>
            {activeTab === 'map' && (
              <div className="map-section">
                {/* Controls */}
                <div className="map-controls">
                  <div className="control-group">
                    <label>Species Filter:</label>
                    <select 
                      value={selectedSpecies}
                      onChange={(e) => handleSpeciesFilter(e.target.value)}
                      className="species-select"
                    >
                      <option value="all">All Species</option>
                      <option value="Cestrum">Cestrum</option>
                      <option value="Parthenium">Parthenium</option>
                      <option value="Solanum">Solanum</option>
                    </select>
                  </div>

                  <div className="control-group">
                    <label>
                      <input
                        type="checkbox"
                        checked={showHeatmap}
                        onChange={(e) => setShowHeatmap(e.target.checked)}
                      />
                      Show Hotspot Zones
                    </label>
                  </div>

                  <button 
                    className="refresh-button"
                    onClick={loadData}
                  >
                    🔄 Refresh Data
                  </button>
                </div>

                {/* Enhanced Map with Delete */}
                <EnhancedWeedMap
                  detections={filteredDetections}
                  hotspots={hotspots}
                  mostInvaded={mostInvaded}
                  showHeatmap={showHeatmap}
                  onDeleteArea={handleDeleteArea}
                />

                {/* Summary Stats */}
                <div className="map-summary">
                  <div className="summary-item">
                    <span className="summary-label">Total Detections:</span>
                    <span className="summary-value">{detections.length}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-label">Hotspots:</span>
                    <span className="summary-value">{hotspots.length}</span>
                  </div>
                  {mostInvaded && mostInvaded.weed_count > 0 && (
                    <div className="summary-item highlight">
                      <span className="summary-label">Most Invaded:</span>
                      <span className="summary-value">
                        {mostInvaded.weed_count || mostInvaded.total_weeds} weeds ({mostInvaded.dominant_species})
                      </span>
                    </div>
                  )}
                </div>
              </div>
            )}

            {activeTab === 'dashboard' && (
              <Dashboard stats={stats} sessions={sessions} detections={detections} hotspots={hotspots} />
            )}

            {activeTab === 'export' && (
              <EnhancedExportUI stats={stats} detections={detections} />
            )}

            {activeTab === 'upload' && (
              <EnhancedVideoUpload onUploadSuccess={handleUploadSuccess} />
            )}
          </>
        )}
      </main>

      {/* Footer */}
      <footer className="app-footer">
        <p>Weed Detection System v1.0 | Powered by YOLOv8 & Visual Odometry</p>
        <p className="footer-note">
          Invasive Species: Cestrum sp., Parthenium, Solanum | MH-Weed16 Dataset
        </p>
      </footer>
    </div>
  );
}

export default App;