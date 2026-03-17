/**
 * API Service for Weed Detection System
 */

import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api';

class APIService {
  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
      timeout: 30000,
      headers: {
        'Content-Type': 'application/json',
      },
    });
  }

  /**
   * Upload drone video for processing
   */
  async uploadVideo(file, referenceLat = 11.4102, referenceLon = 76.6950) {
    const formData = new FormData();
    formData.append('video', file);

    const response = await this.client.post('/upload-video', formData, {
      params: {
        reference_lat: referenceLat,
        reference_lon: referenceLon,
      },
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });

    return response.data;
  }

  /**
   * Get all detections
   */
  async getDetections(skip = 0, limit = 100, species = null) {
    const params = { skip, limit };
    if (species) params.species = species;

    const response = await this.client.get('/detections', { params });
    return response.data;
  }

  /**
   * Get hotspots
   */
  async getHotspots(limit = 10) {
    const response = await this.client.get('/hotspots', {
      params: { limit },
    });
    return response.data;
  }

  /**
   * Get most invaded area
   */
  async getMostInvadedArea() {
    const response = await this.client.get('/most-invaded');
    return response.data;
  }

  /**
   * Get statistics
   */
  async getStatistics() {
    const response = await this.client.get('/stats');
    return response.data;
  }

  /**
   * Get flight sessions
   */
  async getFlightSessions(skip = 0, limit = 10) {
    const response = await this.client.get('/sessions', {
      params: { skip, limit },
    });
    return response.data;
  }

  /**
   * Get detections by location
   */
  async getDetectionsByLocation(lat, lon, radius = 0.01) {
    const response = await this.client.get('/detections/by-location', {
      params: { lat, lon, radius },
    });
    return response.data;
  }
}

export default new APIService();
