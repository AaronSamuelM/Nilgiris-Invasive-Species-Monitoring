/**
 * Enhanced Analytics Dashboard Component
 * Comprehensive data visualization and analysis
 */

import React, { useMemo, useState } from 'react';
import {
  BarChart, Bar, PieChart, Pie, Cell, LineChart, Line, AreaChart, Area,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
  ScatterChart, Scatter, ComposedChart, RadarChart, PolarGrid, PolarAngleAxis,
  PolarRadiusAxis, Radar, ReferenceLine
} from 'recharts';
import './Dashboard.css';

// Monochrome color palette
const GREY_COLORS = {
  Cestrum: '#737373',
  Parthenium: '#a3a3a3',
  Solanum: '#404040',
  default: '#525252',
  light: '#d4d4d4',
  medium: '#737373',
  dark: '#1a1a1a',
};

const Dashboard = ({ stats, sessions, detections = [], hotspots = [] }) => {
  const [selectedTimeRange, setSelectedTimeRange] = useState('all');
  const [selectedMetric, setSelectedMetric] = useState('count');

  // Process detections for advanced analytics
  // All hooks must be called before any early returns
  const processedData = useMemo(() => {
    if (!detections || detections.length === 0) return null;

    // Extract all weed instances with their data
    const allWeeds = [];
    detections.forEach(detection => {
      if (detection.weed_instances && detection.weed_instances.length > 0) {
        detection.weed_instances.forEach(weed => {
          allWeeds.push({
            ...weed,
            detectionId: detection.id,
            latitude: detection.latitude,
            longitude: detection.longitude,
            timestamp: detection.timestamp,
            frameId: detection.frame_id,
          });
        });
      }
    });

    return { allWeeds, totalWeeds: allWeeds.length };
  }, [detections]);

  // Time series data
  const timeSeriesData = useMemo(() => {
    if (!processedData || !processedData.allWeeds.length) return [];

    // Group by date
    const grouped = {};
    processedData.allWeeds.forEach(weed => {
      if (weed.timestamp) {
        const date = new Date(weed.timestamp).toLocaleDateString('en-US', {
          month: 'short',
          day: 'numeric',
        });
        if (!grouped[date]) {
          grouped[date] = { date, Cestrum: 0, Parthenium: 0, Solanum: 0, total: 0 };
        }
        grouped[date][weed.class_name] = (grouped[date][weed.class_name] || 0) + 1;
        grouped[date].total += 1;
      }
    });

    return Object.values(grouped).sort((a, b) => 
      new Date(a.date) - new Date(b.date)
    );
  }, [processedData]);

  // Confidence distribution
  const confidenceData = useMemo(() => {
    if (!processedData || !processedData.allWeeds.length) return [];

    const bins = [0, 0.2, 0.4, 0.6, 0.8, 1.0];
    const distribution = bins.slice(0, -1).map((bin, i) => ({
      range: `${(bin * 100).toFixed(0)}-${(bins[i + 1] * 100).toFixed(0)}%`,
      count: 0,
      Cestrum: 0,
      Parthenium: 0,
      Solanum: 0,
    }));

    processedData.allWeeds.forEach(weed => {
      const conf = weed.confidence || 0;
      const binIndex = bins.findIndex(bin => conf < bin) - 1;
      if (binIndex >= 0 && binIndex < distribution.length) {
        distribution[binIndex].count += 1;
        distribution[binIndex][weed.class_name] = (distribution[binIndex][weed.class_name] || 0) + 1;
      }
    });

    return distribution;
  }, [processedData]);

  // Species comparison metrics
  const speciesMetrics = useMemo(() => {
    if (!processedData || !processedData.allWeeds.length) return [];

    const speciesData = {};
    processedData.allWeeds.forEach(weed => {
      const species = weed.class_name;
      if (!speciesData[species]) {
        speciesData[species] = {
          name: species,
          count: 0,
          confidences: [],
          avgConfidence: 0,
          minConfidence: 1,
          maxConfidence: 0,
        };
      }
      speciesData[species].count += 1;
      const conf = weed.confidence || 0;
      speciesData[species].confidences.push(conf);
      speciesData[species].minConfidence = Math.min(speciesData[species].minConfidence, conf);
      speciesData[species].maxConfidence = Math.max(speciesData[species].maxConfidence, conf);
    });

    return Object.values(speciesData).map(species => ({
      ...species,
      avgConfidence: species.confidences.reduce((a, b) => a + b, 0) / species.confidences.length,
      medianConfidence: [...species.confidences].sort((a, b) => a - b)[Math.floor(species.confidences.length / 2)],
      stdDev: Math.sqrt(
        species.confidences.reduce((sum, conf) => sum + Math.pow(conf - species.avgConfidence, 2), 0) / 
        species.confidences.length
      ),
    }));
  }, [processedData]);

  // Geographic distribution (lat/lon bins)
  const geographicData = useMemo(() => {
    if (!processedData || !processedData.allWeeds.length) return [];

    const latBins = {};
    const lonBins = {};

    processedData.allWeeds.forEach(weed => {
      // Latitude bins (0.01 degree ≈ 1.1 km)
      const latBin = Math.floor(weed.latitude * 100) / 100;
      if (!latBins[latBin]) latBins[latBin] = 0;
      latBins[latBin] += 1;

      // Longitude bins
      const lonBin = Math.floor(weed.longitude * 100) / 100;
      if (!lonBins[lonBin]) lonBins[lonBin] = 0;
      lonBins[lonBin] += 1;
    });

    return {
      latitude: Object.entries(latBins).map(([bin, count]) => ({
        bin: parseFloat(bin).toFixed(2),
        count,
      })).sort((a, b) => parseFloat(a.bin) - parseFloat(b.bin)),
      longitude: Object.entries(lonBins).map(([bin, count]) => ({
        bin: parseFloat(bin).toFixed(2),
        count,
      })).sort((a, b) => parseFloat(a.bin) - parseFloat(b.bin)),
    };
  }, [processedData]);

  // Hotspot analysis
  const hotspotAnalysis = useMemo(() => {
    if (!hotspots || hotspots.length === 0) return null;

    const speciesBreakdown = {};
    const densityData = [];

    hotspots.forEach(hotspot => {
      if (hotspot.species_breakdown) {
        Object.entries(hotspot.species_breakdown).forEach(([species, count]) => {
          speciesBreakdown[species] = (speciesBreakdown[species] || 0) + count;
        });
      }

      if (hotspot.weed_density !== null && hotspot.weed_density !== undefined) {
        densityData.push({
          name: `Hotspot ${hotspot.id}`,
          density: hotspot.weed_density,
          count: hotspot.weed_count,
          species: hotspot.dominant_species,
        });
      }
    });

    return { speciesBreakdown, densityData };
  }, [hotspots]);

  // Session analysis
  const sessionAnalysis = useMemo(() => {
    if (!sessions || sessions.length === 0) return null;

    return sessions.map(session => ({
      name: session.session_name || `Session ${session.id}`,
      detections: session.total_detections || 0,
      frames: session.total_frames || 0,
      efficiency: session.total_frames > 0 
        ? ((session.total_detections / session.total_frames) * 100).toFixed(2)
        : 0,
    }));
  }, [sessions]);

  // Prepare basic chart data - handle null stats
  const speciesData = useMemo(() => {
    if (!stats || !stats.weed_density) return [];
    return Object.entries(stats.weed_density).map(([name, value]) => ({
      name,
      density: parseFloat(value.toFixed(4)),
      count: Math.round(value * (stats.total_frames || 0)),
      color: GREY_COLORS[name] || GREY_COLORS.default,
    }));
  }, [stats]);

  const pieData = useMemo(() => {
    return speciesData.map(item => ({
      name: item.name,
      value: item.count,
      color: item.color,
    })).filter(item => item.value > 0);
  }, [speciesData]);

  const hasData = stats && stats.total_detections > 0;

  // Statistical summaries
  const statistics = useMemo(() => {
    if (!processedData || !processedData.allWeeds.length) return null;

    const confidences = processedData.allWeeds.map(w => w.confidence || 0);
    const mean = confidences.reduce((a, b) => a + b, 0) / confidences.length;
    const sorted = [...confidences].sort((a, b) => a - b);
    const median = sorted[Math.floor(sorted.length / 2)];
    const variance = confidences.reduce((sum, conf) => sum + Math.pow(conf - mean, 2), 0) / confidences.length;
    const stdDev = Math.sqrt(variance);

    return {
      mean: mean.toFixed(3),
      median: median.toFixed(3),
      stdDev: stdDev.toFixed(3),
      min: Math.min(...confidences).toFixed(3),
      max: Math.max(...confidences).toFixed(3),
      total: confidences.length,
    };
  }, [processedData]);

  // Early return after all hooks are called
  if (!stats) {
    return <div className="dashboard-loading">Loading statistics...</div>;
  }

  return (
    <div className="dashboard">
      {!hasData && (
        <div className="no-data-message">
          <h3>📊 No Detection Data Yet</h3>
          <p>Upload a drone video to start detecting weeds and see statistics here.</p>
          <p>Go to the "Upload Video" tab to get started!</p>
        </div>
      )}

      {hasData && (
        <>
          {/* Key Metrics Cards */}
          <div className="stats-grid">
            <div className="stat-card primary">
              <div className="stat-icon">🔍</div>
              <div className="stat-content">
                <h3>Total Detections</h3>
                <p className="stat-value">{stats.total_detections.toLocaleString()}</p>
                <p className="stat-label">Across {stats.total_frames} frames</p>
                {processedData && (
                  <p className="stat-sublabel">{processedData.totalWeeds} unique instances</p>
                )}
              </div>
            </div>

            <div className="stat-card danger">
              <div className="stat-icon">⚠️</div>
              <div className="stat-content">
                <h3>Most Invaded Area</h3>
                {stats.most_invaded_area ? (
                  <>
                    <p className="stat-value">{stats.most_invaded_area.total_weeds}</p>
                    <p className="stat-label">{stats.most_invaded_area.dominant_species}</p>
                    <p className="stat-sublabel">
                      @ {stats.most_invaded_area.latitude.toFixed(4)}, 
                      {stats.most_invaded_area.longitude.toFixed(4)}
                    </p>
                  </>
                ) : (
                  <p className="stat-value">N/A</p>
                )}
              </div>
            </div>

            {speciesMetrics.map((species, idx) => (
              <div key={species.name} className={`stat-card ${species.name.toLowerCase()}`}>
                <div className="stat-icon">🌿</div>
                <div className="stat-content">
                  <h3>{species.name}</h3>
                  <p className="stat-value">{species.count.toLocaleString()}</p>
                  <p className="stat-label">Avg Confidence: {(species.avgConfidence * 100).toFixed(1)}%</p>
                  <p className="stat-sublabel">Range: {(species.minConfidence * 100).toFixed(0)}% - {(species.maxConfidence * 100).toFixed(0)}%</p>
                </div>
              </div>
            ))}

            <div className="stat-card info">
              <div className="stat-icon">✈️</div>
              <div className="stat-content">
                <h3>Flight Sessions</h3>
                <p className="stat-value">{sessions?.length || 0}</p>
                <p className="stat-label">Total surveys completed</p>
              </div>
            </div>

            {statistics && (
              <div className="stat-card primary">
                <div className="stat-icon">📈</div>
                <div className="stat-content">
                  <h3>Confidence Stats</h3>
                  <p className="stat-value">{statistics.mean}</p>
                  <p className="stat-label">Mean: {statistics.mean} | Median: {statistics.median}</p>
                  <p className="stat-sublabel">Std Dev: {statistics.stdDev}</p>
                </div>
              </div>
            )}

            {hotspots && hotspots.length > 0 && (
              <div className="stat-card info">
                <div className="stat-icon">🔥</div>
                <div className="stat-content">
                  <h3>Active Hotspots</h3>
                  <p className="stat-value">{hotspots.length}</p>
                  <p className="stat-label">High-density areas identified</p>
                </div>
              </div>
            )}
          </div>

          {/* Advanced Analytics Section */}
          <div className="analytics-section">
            <h2 className="section-title">📊 Advanced Analytics</h2>

            {/* Time Series Analysis */}
            {timeSeriesData.length > 0 && (
              <div className="chart-row">
                <div className="chart-container large">
                  <h3 className="chart-title">Time Series Analysis - Detection Trends</h3>
                  <ResponsiveContainer width="100%" height={350}>
                    <AreaChart data={timeSeriesData}>
                      <defs>
                        <linearGradient id="colorCestrum" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={GREY_COLORS.Cestrum} stopOpacity={0.8}/>
                          <stop offset="95%" stopColor={GREY_COLORS.Cestrum} stopOpacity={0}/>
                        </linearGradient>
                        <linearGradient id="colorParthenium" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={GREY_COLORS.Parthenium} stopOpacity={0.8}/>
                          <stop offset="95%" stopColor={GREY_COLORS.Parthenium} stopOpacity={0}/>
                        </linearGradient>
                        <linearGradient id="colorSolanum" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={GREY_COLORS.Solanum} stopOpacity={0.8}/>
                          <stop offset="95%" stopColor={GREY_COLORS.Solanum} stopOpacity={0}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                      <XAxis dataKey="date" stroke="#525252" />
                      <YAxis stroke="#525252" />
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                        labelStyle={{ color: '#1a1a1a' }}
                      />
                      <Legend />
                      <Area type="monotone" dataKey="Cestrum" stackId="1" stroke={GREY_COLORS.Cestrum} fill="url(#colorCestrum)" />
                      <Area type="monotone" dataKey="Parthenium" stackId="1" stroke={GREY_COLORS.Parthenium} fill="url(#colorParthenium)" />
                      <Area type="monotone" dataKey="Solanum" stackId="1" stroke={GREY_COLORS.Solanum} fill="url(#colorSolanum)" />
                      <Line type="monotone" dataKey="total" stroke={GREY_COLORS.dark} strokeWidth={2} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Species Comparison Charts */}
            <div className="chart-row">
              <div className="chart-container">
                <h3 className="chart-title">Species Distribution</h3>
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={speciesData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                    <XAxis dataKey="name" stroke="#525252" />
                    <YAxis stroke="#525252" />
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                    />
                    <Legend />
                    <Bar dataKey="count" name="Total Count">
                      {speciesData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.color} />
                      ))}
                    </Bar>
                    <Bar dataKey="density" name="Density" fill={GREY_COLORS.light}>
                      {speciesData.map((entry, index) => (
                        <Cell key={`density-${index}`} fill={GREY_COLORS.medium} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {pieData.length > 0 && (
                <div className="chart-container">
                  <h3 className="chart-title">Species Proportion</h3>
                  <ResponsiveContainer width="100%" height={300}>
                    <PieChart>
                      <Pie
                        data={pieData}
                        cx="50%"
                        cy="50%"
                        labelLine={false}
                        label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(0)}%`}
                        outerRadius={100}
                        fill="#8884d8"
                        dataKey="value"
                      >
                        {pieData.map((entry, index) => (
                          <Cell key={`cell-${index}`} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Confidence Analysis */}
            {confidenceData.length > 0 && (
              <div className="chart-row">
                <div className="chart-container">
                  <h3 className="chart-title">Confidence Score Distribution</h3>
                  <ResponsiveContainer width="100%" height={300}>
                    <ComposedChart data={confidenceData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                      <XAxis dataKey="range" stroke="#525252" />
                      <YAxis stroke="#525252" />
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                      />
                      <Legend />
                      <Bar dataKey="count" fill={GREY_COLORS.medium} name="Total" />
                      <Line type="monotone" dataKey="Cestrum" stroke={GREY_COLORS.Cestrum} strokeWidth={2} />
                      <Line type="monotone" dataKey="Parthenium" stroke={GREY_COLORS.Parthenium} strokeWidth={2} />
                      <Line type="monotone" dataKey="Solanum" stroke={GREY_COLORS.Solanum} strokeWidth={2} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>

                {speciesMetrics.length > 0 && (
                  <div className="chart-container">
                    <h3 className="chart-title">Species Confidence Comparison</h3>
                    <ResponsiveContainer width="100%" height={300}>
                      <BarChart data={speciesMetrics}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                        <XAxis dataKey="name" stroke="#525252" />
                        <YAxis stroke="#525252" />
                        <Tooltip 
                          contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                        />
                        <Legend />
                        <Bar dataKey="avgConfidence" fill={GREY_COLORS.medium} name="Average" />
                        <Bar dataKey="medianConfidence" fill={GREY_COLORS.light} name="Median" />
                        <Bar dataKey="minConfidence" fill={GREY_COLORS.dark} name="Minimum" />
                        <Bar dataKey="maxConfidence" fill={GREY_COLORS.default} name="Maximum" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            )}

            {/* Geographic Distribution */}
            {geographicData.latitude && geographicData.latitude.length > 0 && (
              <div className="chart-row">
                <div className="chart-container">
                  <h3 className="chart-title">Latitude Distribution</h3>
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart data={geographicData.latitude}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                      <XAxis dataKey="bin" stroke="#525252" />
                      <YAxis stroke="#525252" />
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                      />
                      <Bar dataKey="count" fill={GREY_COLORS.medium} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                <div className="chart-container">
                  <h3 className="chart-title">Longitude Distribution</h3>
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart data={geographicData.longitude}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                      <XAxis dataKey="bin" stroke="#525252" />
                      <YAxis stroke="#525252" />
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                      />
                      <Bar dataKey="count" fill={GREY_COLORS.medium} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Hotspot Analysis */}
            {hotspotAnalysis && hotspotAnalysis.densityData.length > 0 && (
              <div className="chart-row">
                <div className="chart-container">
                  <h3 className="chart-title">Hotspot Density Analysis</h3>
                  <ResponsiveContainer width="100%" height={300}>
                    <ScatterChart data={hotspotAnalysis.densityData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                      <XAxis type="number" dataKey="density" name="Density" stroke="#525252" />
                      <YAxis type="number" dataKey="count" name="Count" stroke="#525252" />
                      <Tooltip 
                        cursor={{ strokeDasharray: '3 3' }}
                        contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                      />
                      <Scatter name="Hotspots" data={hotspotAnalysis.densityData} fill={GREY_COLORS.medium} />
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>

                {Object.keys(hotspotAnalysis.speciesBreakdown).length > 0 && (
                  <div className="chart-container">
                    <h3 className="chart-title">Hotspot Species Breakdown</h3>
                    <ResponsiveContainer width="100%" height={300}>
                      <BarChart data={Object.entries(hotspotAnalysis.speciesBreakdown).map(([name, value]) => ({
                        name,
                        count: value,
                        color: GREY_COLORS[name] || GREY_COLORS.default,
                      }))}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                        <XAxis dataKey="name" stroke="#525252" />
                        <YAxis stroke="#525252" />
                        <Tooltip 
                          contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                        />
                        <Bar dataKey="count">
                          {Object.entries(hotspotAnalysis.speciesBreakdown).map(([name], index) => (
                            <Cell key={`cell-${index}`} fill={GREY_COLORS[name] || GREY_COLORS.default} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            )}

            {/* Session Performance */}
            {sessionAnalysis && sessionAnalysis.length > 0 && (
              <div className="chart-row">
                <div className="chart-container large">
                  <h3 className="chart-title">Flight Session Performance</h3>
                  <ResponsiveContainer width="100%" height={350}>
                    <ComposedChart data={sessionAnalysis}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                      <XAxis dataKey="name" stroke="#525252" />
                      <YAxis yAxisId="left" stroke="#525252" />
                      <YAxis yAxisId="right" orientation="right" stroke="#525252" />
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#f5f5f5', border: '1px solid #d4d4d4' }}
                      />
                      <Legend />
                      <Bar yAxisId="left" dataKey="detections" fill={GREY_COLORS.medium} name="Detections" />
                      <Bar yAxisId="left" dataKey="frames" fill={GREY_COLORS.light} name="Frames" />
                      <Line yAxisId="right" type="monotone" dataKey="efficiency" stroke={GREY_COLORS.dark} strokeWidth={2} name="Efficiency %" />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Statistical Summary Table */}
            {statistics && (
              <div className="stats-table-container">
                <h3 className="chart-title">Statistical Summary</h3>
                <div className="stats-table">
                  <div className="stats-table-row header">
                    <div className="stats-table-cell">Metric</div>
                    <div className="stats-table-cell">Value</div>
                    <div className="stats-table-cell">Description</div>
                  </div>
                  <div className="stats-table-row">
                    <div className="stats-table-cell"><strong>Total Instances</strong></div>
                    <div className="stats-table-cell">{statistics.total}</div>
                    <div className="stats-table-cell">Total weed detections across all frames</div>
                  </div>
                  <div className="stats-table-row">
                    <div className="stats-table-cell"><strong>Mean Confidence</strong></div>
                    <div className="stats-table-cell">{statistics.mean}</div>
                    <div className="stats-table-cell">Average confidence score across all detections</div>
                  </div>
                  <div className="stats-table-row">
                    <div className="stats-table-cell"><strong>Median Confidence</strong></div>
                    <div className="stats-table-cell">{statistics.median}</div>
                    <div className="stats-table-cell">Middle value of confidence scores</div>
                  </div>
                  <div className="stats-table-row">
                    <div className="stats-table-cell"><strong>Std Deviation</strong></div>
                    <div className="stats-table-cell">{statistics.stdDev}</div>
                    <div className="stats-table-cell">Measure of confidence score variability</div>
                  </div>
                  <div className="stats-table-row">
                    <div className="stats-table-cell"><strong>Min Confidence</strong></div>
                    <div className="stats-table-cell">{statistics.min}</div>
                    <div className="stats-table-cell">Lowest confidence score detected</div>
                  </div>
                  <div className="stats-table-row">
                    <div className="stats-table-cell"><strong>Max Confidence</strong></div>
                    <div className="stats-table-cell">{statistics.max}</div>
                    <div className="stats-table-cell">Highest confidence score detected</div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};

export default Dashboard;
