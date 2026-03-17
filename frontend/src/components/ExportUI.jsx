/**
 * Export UI Component with Filters and Map Export
 */

import React, { useState } from 'react';
import './ExportUI.css';

const ExportUI = ({ stats }) => {
  const [activeTab, setActiveTab] = useState('data'); // 'data' or 'map'
  const [exporting, setExporting] = useState(false);
  const [selectedFormats, setSelectedFormats] = useState(['csv', 'png']);
  const [exportResult, setExportResult] = useState(null);
  const [error, setError] = useState(null);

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
      description: 'High-resolution PNG (300 DPI)',
      extension: '.png'
    }
  ];

  const toggleFormat = (formatId) => {
    setSelectedFormats(prev =>
      prev.includes(formatId)
        ? prev.filter(f => f !== formatId)
        : [...prev, formatId]
    );
  };

  const handleExport = async () => {
    if (selectedFormats.length === 0) {
      setError('Please select at least one export format');
      return;
    }

    setExporting(true);
    setError(null);
    setExportResult(null);

    try {
      const response = await fetch('http://localhost:8000/api/export', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          formats: selectedFormats
        })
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
      Object.values(exportResult.exports).forEach(filepath => {
        const filename = filepath.split('/').pop();
        setTimeout(() => handleDownload(filename), 100);
      });
    }
  };

  return (
    <div className="export-ui">
      <div className="export-header">
        <h2>📤 Export Detection Data</h2>
        <p>Download your weed detection data in multiple formats</p>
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
              </div>
              <div className="format-checkbox">
                {selectedFormats.includes(format.id) ? '✓' : '○'}
              </div>
            </div>
          ))}
        </div>
      </div>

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
            {Object.entries(exportResult.exports).map(([format, filepath]) => {
              const filename = filepath.split('/').pop();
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
        <h4>💡 Format Guide</h4>
        <div className="guide-grid">
          <div className="guide-item">
            <strong>📊 CSV:</strong> Open in Excel, Google Sheets, or any spreadsheet software
          </div>
          <div className="guide-item">
            <strong>🗺️ GeoJSON:</strong> Import into QGIS, ArcGIS, or other GIS applications
          </div>
          <div className="guide-item">
            <strong>🌍 KML:</strong> Open in Google Earth for 3D visualization
          </div>
          <div className="guide-item">
            <strong>🖼️ PNG:</strong> High-quality map image for reports and presentations
          </div>
        </div>
      </div>
    </div>
  );
};

export default ExportUI;