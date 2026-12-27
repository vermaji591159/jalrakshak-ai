/**
 * JalRakshak API Client Service Layer
 * Strongly typed interface matching FastAPI Pydantic v2 schemas.
 */

import type {
  RegionSummary,
  RegionDetail,
  RegionHazardsResponse,
  RegionListResponse,
  EnvironmentalLiveResponse,
  EnvironmentalRefreshResponse,
  EnvironmentalSystemStatusResponse,
} from '../types';

export type {
  RegionSummary,
  RegionDetail,
  RegionHazardsResponse,
  RegionListResponse,
  EnvironmentalLiveResponse,
  EnvironmentalRefreshResponse,
  EnvironmentalSystemStatusResponse,
};

const API_BASE_URL = (((import.meta as any).env?.VITE_API_BASE_URL as string) || '/api/v1').replace(/\/+$/, '');

export type DataMode =
  | 'LIVE_VERIFIED'
  | 'CACHED_VERIFIED'
  | 'DEMONSTRATION'
  | 'DATA_PENDING'
  | 'DATA_STALE'
  | 'LIVE_MODEL'
  | 'PROVIDER_ERROR'
  | 'MANUAL_UPLOAD'
  | 'FORECAST'
  | 'HISTORICAL_MODEL_ESTIMATE'
  | 'LIVE_MODEL_ESTIMATE'
  | 'MIXED_MODEL_ESTIMATE'
  | 'MODEL_DERIVED'
  | 'CACHED';

export interface SourceMetadata {
  source_id: string;
  source_name: string;
  spatial_resolution: string;
  temporal_resolution: string;
  dataset_version?: string;
  access_url?: string;
  units: string;
  data_mode?: DataMode;
  retrieval_timestamp?: string;
  license?: string;
}

export interface RiskIndicator {
  indicator_id: string;
  name: string;
  value: number | null;
  units: string;
  category: 'observed_measurement' | 'derived_indicator' | 'validated_model' | 'official_alert' | 'model_derived';
  calculation_window: string;
  reference_baseline: string;
  observation_timestamp: string;
  retrieval_timestamp: string;
  quality_status:
    | 'verified'
    | 'provisional'
    | 'stale'
    | 'missing'
    | 'simulated_demo'
    | 'forecast'
    | 'observed_estimate'
    | 'historical_model_estimate'
    | 'live_model_estimate'
    | 'mixed_model_estimate';
  data_mode?: DataMode;
  dataset_version?: string;
  spatial_resolution?: string;
  methodology_version: string;
  limitations: string;
  observed_days?: number | null;
  expected_days?: number | null;
  coverage_pct?: number | null;
  is_demo_data: boolean;
  is_data_available?: boolean;
}

export interface LocationReference {
  location_id: string;
  name: string;
  hindi_name: string;
  latitude: number;
  longitude: number;
  elevation_m: number;
  river_basin: string;
  region: string;
  is_pilot: boolean;
}

export type DataCompleteness = 'complete' | 'partial' | 'pending';

export interface OfficialAdvisoryReference {
  authority: string;
  bulletin_id?: string | null;
  alert_level: string;
  is_valid: boolean;
  is_currently_active?: boolean;
  valid_from?: string | null;
  valid_to?: string | null;
  advisory_text?: string | null;
  status?: string | null;
  verification_status?: string | null;
}

export interface HazardAssessmentResponse {
  location: LocationReference;
  hazard: 'flood' | 'drought' | 'multi_hazard' | 'rainfall';
  risk_level: 'high' | 'moderate' | 'low' | 'nodata' | 'pending';
  assessment_period: string;
  generated_at: string;
  assessment_timestamp?: string | null;
  is_historical_replay?: boolean;
  data_mode?: DataMode;
  is_demo_data: boolean;
  is_data_available?: boolean;
  disclaimer: string;
  indicators: RiskIndicator[];
  sources: SourceMetadata[];
  scientific_notes: string[];
  primary_risk_driver?: string | null;
  data_completeness?: DataCompleteness;
  official_advisory?: OfficialAdvisoryReference | null;
}

export interface QuickMetricCard {
  title: string;
  location: string;
  value: number | null;
  units: string;
  delta_percentage?: number | null;
  is_positive_delta?: boolean | null;
  hazard_type: string;
  context_note: string;
  is_data_available?: boolean;
}

export interface AlertNotice {
  id: string;
  title: string;
  location: string;
  severity: string;
  description: string;
  issued_at: string;
  is_official_warning: boolean;
  source_agency: string;
}

export interface DashboardOverviewResponse {
  title: string;
  timestamp: string;
  data_freshness_status: string;
  data_mode?: DataMode;
  is_demo_data: boolean;
  is_data_available?: boolean;
  disclaimer: string;
  pilot_locations: LocationReference[];
  metric_cards: QuickMetricCard[];
  recent_alerts: AlertNotice[];
  active_sources: SourceMetadata[];
}

export interface RainfallSeriesPoint {
  date: string;
  observed_rainfall_mm: number | null;
  historical_avg_mm: number;
  anomaly_percentage?: number | null;
  is_zero_measured?: boolean;
  is_missing?: boolean;
  data_quality?: 'observed' | 'zero_precipitation' | 'missing';
}

export interface RainfallTrendsResponse {
  location_id: string;
  location_name: string;
  aggregation: string;
  time_period: string;
  total_rainfall_mm?: number | null;
  historical_baseline_avg_mm?: number | null;
  wet_days_count?: number | null;
  max_daily_rainfall_mm?: number | null;
  max_daily_date?: string | null;
  departure_percentage?: number | null;
  data_coverage_pct?: number;
  is_data_available?: boolean;
  requested_days?: number | null;
  available_days?: number | null;
  data_mode?: DataMode;
  observation_window?: string;
  disclaimer?: string;
  is_demo_data: boolean;
  sources: string[];
  series: RainfallSeriesPoint[];
}

export interface DistrictMapFeature {
  district_id: string;
  name: string;
  hindi_name: string;
  latitude: number;
  longitude: number;
  elevation_m: number;
  river_basin: string;
  is_pilot: boolean;
  flood_risk: string;
  drought_risk: string;
  rainfall_anomaly_pct?: number | null;
  spi3?: number | null;
  is_data_available?: boolean;
  observation_window?: string;
  source_timestamp?: string;
  data_quality?: string;
  geometry_type?: string;
  geometry_available?: boolean;
  last_updated: string;
}

export interface MapLayersResponse {
  layer_type: string;
  generated_at: string;
  is_demo_data: boolean;
  data_mode?: DataMode;
  geometry_status?: string;
  geometry_available?: boolean;
  geometry_disclaimer?: string;
  districts: DistrictMapFeature[];
  metadata: Record<string, any>;
}

export interface HealthResponse {
  status: string;
  api_status?: string;
  project: string;
  version: string;
  timestamp?: string;
  uptime_seconds: number;
  data_staleness_hours?: number;
  stale_detected?: boolean;
  ingestion_status?: string;
  system_time?: string;
  data_ingestion?: {
    status: string;
    active_pipelines: number;
    last_ingestion: string | null;
    pipeline_mode: string;
  };
  data_freshness?: {
    last_observation_timestamp: string | null;
    staleness_threshold_hours: number;
    data_age_hours: number | null;
    is_stale: boolean;
    source_type: string;
  };
  model_runtime?: {
    configured_model: string;
    runtime_adapter: string;
    endpoint_configured: string;
    fallback_engine: string;
    runtime_disclaimer: string;
  };
  is_demo_data: boolean;
  disclaimer?: string;
}

export interface GroundedEvidenceItem {
  indicator_id: string;
  name: string;
  value: number;
  units: string;
  category: string;
  observation_period: string;
  quality_status: string;
}

export interface AssistantChatResponse {
  answer: string;
  runtime_status: 'available' | 'unavailable' | 'offline_demo';
  model_name: string;
  evidence_used: GroundedEvidenceItem[];
  citations: string[];
  relevant_indicators: Record<string, any>[];
  data_timestamps: Record<string, string>;
  is_demo_data: boolean;
  limitations: string[];
  disclaimer: string;
}

export interface ValidationReport {
  is_valid: boolean;
  file_type: string;
  mime_detected: string;
  file_size_bytes: number;
  sha256_hash: string;
  target_region_id?: string;
  data_mode: string;
  data_classification?: string;
  processing_stage?: string;
  scientific_decoding_status?: string;
  spatial_validation_status?: string;
  spatial_overlap_pct?: number;
  spatial_crs?: string;
  spatial_coverage_status?: string;
  bounding_box?: { min_lng: number; min_lat: number; max_lng: number; max_lat: number };
  raster_dimensions?: { width: number; height: number; bands: number };
  temporal_semantics?: string;
  uncompressed_bytes?: number;
  compression_ratio?: number;
  total_records: number;
  valid_records: number;
  missing_records: number;
  extreme_records: number;
  date_range?: { start: string; end: string };
  mean_value?: number;
  max_value?: number;
  min_value?: number;
  warnings: string[];
  errors: string[];
  metadata: Record<string, any>;
}

export interface DatasetUploadResponse {
  upload_id: string;
  filename: string;
  status: 'VALIDATED' | 'REJECTED' | 'INGESTED' | 'UNSUPPORTED' | 'QUARANTINED';
  processing_stage?: string;
  data_classification?: string;
  message: string;
  validation_report: ValidationReport;
  uploaded_at: string;
}

export interface UploadHistoryItem {
  upload_id: string;
  filename: string;
  file_type: string;
  target_region_id?: string;
  records_count: number;
  status: string;
  processing_stage?: string;
  data_classification?: string;
  spatial_overlap_pct?: number;
  file_size_bytes: number;
  uploaded_at: string;
}

/**
 * Universal JSON fetch helper with timeout and typed error reporting
 */
async function apiFetch<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 25000);

  try {
    const res = await fetch(url, {
      ...options,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });

    if (!res.ok) {
      let errMsg = `API error ${res.status}: ${res.statusText}`;
      try {
        const errJson = await res.json();
        if (errJson.detail) {
          errMsg = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail);
        } else if (errJson.message) {
          errMsg = typeof errJson.message === 'string' ? errJson.message : JSON.stringify(errJson.message);
        }
      } catch {}
      throw new Error(errMsg);
    }

    return (await res.json()) as T;
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      throw new Error(`Request timed out connecting to ${endpoint}.`);
    }
    if (err instanceof TypeError && err.message?.toLowerCase().includes('fetch')) {
      throw new Error(`Network error connecting to FastAPI backend (${url}). Check if server is running.`);
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }
}

export interface PopulationEstimate {
  district_id: string; status: string; estimated_population: number | null;
  year: number | null; cell_count: number; source: string | null;
  source_sha256: string | null; boundary_source: string | null; limitation: string;
}

export interface SoilMoisture {
  district_id: string; status: string; values_m3_m3: Record<string, number | null>;
  units?: string; valid_time_utc: string | null; retrieved_at: string; latitude: number; longitude: number;
  grid_latitude?: number | null; grid_longitude?: number | null; grid_elevation_m?: number | null;
  spatial_coverage?: string; model_name?: string; is_official_measurement?: boolean;
  source: string; source_url: string; limitation: string;
}

export interface RiverDischargeEstimate {
  district_id: string; status: string; values_m3_s: Record<string, number | null>;
  units: string; valid_date_utc: string | null; retrieved_at: string; latitude: number; longitude: number;
  grid_latitude?: number | null; grid_longitude?: number | null; grid_elevation_m?: number | null;
  spatial_coverage: string; model_name: string; is_official_gauge: boolean;
  source: string; source_url: string; limitation: string;
}

export interface SatelliteNdviStatus {
  location_id: string;
  status: 'available' | 'low_quality_excluded' | 'unavailable';
  is_imagery_available: boolean;
  is_flood_mask_available: boolean;
  ndwi_mean?: number | null;
  product?: string | null;
  ndvi_value?: number | null;
  ndvi_raw?: number | null;
  ndvi_scale_factor?: number | null;
  ndvi_valid_range?: string | null;
  composite_date?: string | null;
  modis_date?: string | null;
  tile?: string | null;
  cell_size_m?: number | null;
  pixel_reliability?: number | null;
  pixel_reliability_label?: string | null;
  vi_quality_raw?: number | null;
  modland_qa?: number | null;
  quality_label?: string | null;
  is_quality_reliable?: boolean | null;
  spatial_coverage?: string | null;
  source?: string | null;
  source_url?: string | null;
  retrieved_at?: string | null;
  provider_name: string;
  limitation: string;
}

export interface HistoricalReplayReport {
  location_id: string;
  hazard: 'flood' | 'drought';
  generated_at: string;
  replay_mode: 'historical_replay';
  data_mode: string;
  future_data_leakage_checked: boolean;
  any_future_leakage_detected: boolean;
  independent_validation_available: boolean;
  observed_events_supplied: boolean;
  skill_metrics?: Record<string, number> | null;
  replays: Array<{
    as_of_date: string;
    risk_level: string;
    data_completeness: string;
    data_mode: string;
    primary_driver?: string | null;
    key_indicators: Record<string, any>;
    latest_observation_used?: string | null;
    future_leakage_detected: boolean;
    validation_notes: string[];
  }>;
  limitations: string[];
  validation_boundary_note: string;
}

export interface OfficialAlertItem {
  identifier: string;
  event?: string | null;
  headline?: string | null;
  issuing_authority?: string | null;
  area_desc?: string | null;
  sent_at?: string | null;
  effective_at?: string | null;
  expires_at?: string | null;
  is_expired?: boolean | null;
  language?: string | null;
  severity?: string | null;
  urgency?: string | null;
  certainty?: string | null;
  category?: string | null;
  instructions?: string | null;
  description?: string | null;
  lgd_district_codes?: string[];
  source_url: string;
  detail_parsed: boolean;
  is_official_incoming: boolean;
  matches_location: boolean;
}

export interface OfficialAlertsFeedResponse {
  source_name: string;
  source_url: string;
  portal_url: string;
  feed_status: 'live' | 'no_active_alerts' | 'stale' | 'unavailable';
  is_official_source: boolean;
  is_model_estimate: boolean;
  scope: 'district_or_state' | 'all_india';
  location_filter?: string | null;
  last_checked_at: string;
  newest_alert_at?: string | null;
  total_feed_items: number;
  matched_count: number;
  active_count: number;
  expired_count: number;
  alerts: OfficialAlertItem[];
  error_detail?: string | null;
  disclaimer: string;
}

export const apiService = {
  fetchGeoShieldOfficialAlerts: (
    location?: string,
    scope: 'district_or_state' | 'all_india' = 'district_or_state'
  ): Promise<OfficialAlertsFeedResponse> => {
    const params = new URLSearchParams({ scope });
    if (location?.trim()) params.set('location', location.trim());
    return apiFetch<OfficialAlertsFeedResponse>(`/geoshield/official-alerts?${params.toString()}`);
  },
  fetchGeoShieldPopulation: (location: string): Promise<PopulationEstimate> =>
    apiFetch<PopulationEstimate>(`/geoshield/population/${encodeURIComponent(location)}`),
  fetchGeoShieldSoil: (location: string): Promise<SoilMoisture> =>
    apiFetch<SoilMoisture>(`/geoshield/soil/${encodeURIComponent(location)}`),
  fetchGeoShieldHydrology: (location: string): Promise<RiverDischargeEstimate> =>
    apiFetch<RiverDischargeEstimate>(`/geoshield/hydrology/${encodeURIComponent(location)}`),
  fetchGeoShieldSatellite: (location: string): Promise<SatelliteNdviStatus> =>
    apiFetch<SatelliteNdviStatus>(`/geoshield/satellite/${encodeURIComponent(location)}`),
  fetchGeoShieldReplay: (location: string, hazard: 'flood' | 'drought' = 'flood'): Promise<HistoricalReplayReport> =>
    apiFetch<HistoricalReplayReport>(`/geoshield/replay/${encodeURIComponent(location)}?hazard=${encodeURIComponent(hazard)}`),
  fetchDashboard: (location: string = 'gorakhpur', mode: string = 'verified'): Promise<DashboardOverviewResponse> => {
    return apiFetch<DashboardOverviewResponse>(`/dashboard?location=${encodeURIComponent(location)}&mode=${encodeURIComponent(mode)}`);
  },

  fetchFloodRisk: (location: string = 'gorakhpur', days: number = 7, mode: string = 'verified'): Promise<HazardAssessmentResponse> => {
    return apiFetch<HazardAssessmentResponse>(`/risk/flood?location=${encodeURIComponent(location)}&mode=${encodeURIComponent(mode)}`);
  },

  fetchDroughtRisk: (location: string = 'mahoba', mode: string = 'verified'): Promise<HazardAssessmentResponse> => {
    return apiFetch<HazardAssessmentResponse>(`/risk/drought?location=${encodeURIComponent(location)}&mode=${encodeURIComponent(mode)}`);
  },

  fetchRainfallTrends: (
    location: string = 'gorakhpur',
    range: string = '30',
    mode: string = 'verified',
    aggregation: string = 'daily'
  ): Promise<RainfallTrendsResponse> => {
    return apiFetch<RainfallTrendsResponse>(
      `/trends/rainfall?location=${encodeURIComponent(location)}&range=${encodeURIComponent(range)}&aggregation=${encodeURIComponent(aggregation)}&mode=${encodeURIComponent(mode)}`
    );
  },

  fetchMapLayers: (hazard: string = 'all', mode: string = 'verified'): Promise<MapLayersResponse> => {
    return apiFetch<MapLayersResponse>(`/map/layers?layer=${encodeURIComponent(hazard)}&mode=${encodeURIComponent(mode)}`);
  },

  fetchSources: (): Promise<SourceMetadata[]> => {
    return apiFetch<SourceMetadata[]>('/sources');
  },

  fetchHealth: (): Promise<HealthResponse> => {
    return apiFetch<HealthResponse>('/health');
  },

  sendAssistantChat: (query: string, location: string = 'gorakhpur', mode: 'verified' | 'demo' = 'verified'): Promise<AssistantChatResponse> => {
    return apiFetch<AssistantChatResponse>('/assistant/chat', {
      method: 'POST',
      body: JSON.stringify({ query, location, mode }),
    });
  },

  fetchRegions: (params?: {
    region_type?: string;
    parent_id?: string;
    state?: string;
    hazard_type?: string;
    is_active?: boolean;
  }): Promise<RegionListResponse> => {
    const query = new URLSearchParams();
    if (params) {
      if (params.region_type) query.set('region_type', params.region_type);
      if (params.parent_id) query.set('parent_id', params.parent_id);
      if (params.state) query.set('state', params.state);
      if (params.hazard_type) query.set('hazard_type', params.hazard_type);
      if (params.is_active !== undefined) query.set('is_active', String(params.is_active));
    }
    const qs = query.toString();
    return apiFetch<RegionListResponse>(`/regions${qs ? `?${qs}` : ''}`);
  },

  fetchRegionById: (regionId: string): Promise<RegionDetail> => {
    return apiFetch<RegionDetail>(`/regions/${encodeURIComponent(regionId)}`);
  },

  fetchRegionHazards: (regionId: string): Promise<RegionHazardsResponse> => {
    return apiFetch<RegionHazardsResponse>(`/regions/${encodeURIComponent(regionId)}/hazards`);
  },

  fetchRegionChildren: (regionId: string): Promise<RegionListResponse> => {
    return apiFetch<RegionListResponse>(`/regions/${encodeURIComponent(regionId)}/children`);
  },

  uploadScientificDataset: async (file: File, targetRegionId?: string): Promise<DatasetUploadResponse> => {
    const formData = new FormData();
    formData.append('file', file);
    if (targetRegionId) {
      formData.append('target_region_id', targetRegionId);
    }
    const res = await fetch(`${API_BASE_URL}/uploads/scientific-dataset`, {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || 'Dataset upload failed.');
    }
    return res.json();
  },

  fetchUploadHistory: (): Promise<UploadHistoryItem[]> => {
    return apiFetch<UploadHistoryItem[]>('/uploads/history');
  },

  cleanupQuarantine: (maxAgeHours: number = 24.0): Promise<{ deleted_files_count: number; reclaimed_bytes: number; current_storage_bytes: number }> => {
    return apiFetch<{ deleted_files_count: number; reclaimed_bytes: number; current_storage_bytes: number }>(
      `/uploads/cleanup?max_age_hours=${maxAgeHours}`,
      { method: 'POST' }
    );
  },

  fetchEnvironmentalLive: (location: string = 'gorakhpur', refresh: boolean = false): Promise<EnvironmentalLiveResponse> => {
    return apiFetch<EnvironmentalLiveResponse>(`/environmental/live?location=${encodeURIComponent(location)}&refresh=${refresh}`);
  },

  fetchEnvironmentalStatus: (): Promise<EnvironmentalSystemStatusResponse> => {
    return apiFetch<EnvironmentalSystemStatusResponse>('/environmental/status');
  },

  refreshEnvironmentalData: (location: string = 'gorakhpur'): Promise<EnvironmentalRefreshResponse> => {
    return apiFetch<EnvironmentalRefreshResponse>(`/environmental/refresh?location=${encodeURIComponent(location)}`, {
      method: 'POST',
    });
  },

  fetchGeoShieldStatus: (): Promise<GeoShieldStatusResponse> => {
    return apiFetch<GeoShieldStatusResponse>('/geoshield/status');
  },

  fetchGeoShieldProvenance: (): Promise<GeoShieldProvenanceAuditReport> => {
    return apiFetch<GeoShieldProvenanceAuditReport>('/geoshield/provenance');
  },

  fetchGeoShieldFlood: (
    location: string = 'gorakhpur',
    mode: string = 'verified',
    referenceDate?: string
  ): Promise<GeoShieldFloodReport> => {
    const refParam = referenceDate ? `&reference_date=${encodeURIComponent(referenceDate)}` : '';
    return apiFetch<GeoShieldFloodReport>(
      `/geoshield/flood/${encodeURIComponent(location)}?mode=${encodeURIComponent(mode)}${refParam}`
    );
  },

  fetchGeoShieldDrought: (
    location: string = 'mahoba',
    mode: string = 'verified',
    referenceDate?: string
  ): Promise<GeoShieldDroughtReport> => {
    const refParam = referenceDate ? `&reference_date=${encodeURIComponent(referenceDate)}` : '';
    return apiFetch<GeoShieldDroughtReport>(
      `/geoshield/drought/${encodeURIComponent(location)}?mode=${encodeURIComponent(mode)}${refParam}`
    );
  },

  fetchGeoShieldGisLayers: (): Promise<GeoShieldGisCatalogReport> => {
    return apiFetch<GeoShieldGisCatalogReport>('/geoshield/gis/layers');
  },

  fetchGeoShieldImpact: (
    location: string = 'gorakhpur',
    hazard: string = 'flood'
  ): Promise<GeoShieldHumanImpactAssessment> => {
    return apiFetch<GeoShieldHumanImpactAssessment>(
      `/geoshield/impact/${encodeURIComponent(location)}?hazard=${encodeURIComponent(hazard)}`
    );
  },

  fetchGeoShieldEvacuation: (
    location: string = 'gorakhpur',
    originNodeId?: string
  ): Promise<GeoShieldEvacuationPlanResult> => {
    const cleanOrigin = originNodeId?.trim();
    const qs = cleanOrigin ? `?origin_node_id=${encodeURIComponent(cleanOrigin)}` : '';
    return apiFetch<GeoShieldEvacuationPlanResult>(
      `/geoshield/evacuation/${encodeURIComponent(location)}${qs}`
    );
  },

  createGeoShieldCommunicationDraft: (
    payload: GeoShieldCommunicationDraftRequest
  ): Promise<GeoShieldCommunicationDraft> => {
    return apiFetch<GeoShieldCommunicationDraft>('/geoshield/communications/draft', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  fetchGeoShieldProviders: (): Promise<GeoShieldProviderCapabilitiesResponse> => {
    return apiFetch<GeoShieldProviderCapabilitiesResponse>('/geoshield/providers');
  },

  translateGeoShieldDraft: (payload: {
    text: string;
    source_language: 'en' | 'hi';
    target_language: 'en' | 'hi';
  }): Promise<GeoShieldTranslationResult> => {
    return apiFetch<GeoShieldTranslationResult>('/geoshield/communications/translate', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  fetchGeoShieldOutbox: (locationId?: string): Promise<GeoShieldOutboxRecord[]> => {
    const qs = locationId?.trim() ? `?location_id=${encodeURIComponent(locationId.trim())}` : '';
    return apiFetch<GeoShieldOutboxRecord[]>(`/geoshield/communications/outbox${qs}`);
  },

  reviewGeoShieldOutbox: (
    draftId: string,
    payload: { decision: 'approved' | 'rejected'; reviewer_name: string; note?: string }
  ): Promise<GeoShieldOutboxRecord> => {
    return apiFetch<GeoShieldOutboxRecord>(
      `/geoshield/communications/outbox/${encodeURIComponent(draftId)}/review`,
      { method: 'POST', body: JSON.stringify(payload) }
    );
  },

  simulateGeoShieldDelivery: (draftId: string): Promise<GeoShieldOutboxRecord> => {
    return apiFetch<GeoShieldOutboxRecord>(
      `/geoshield/communications/outbox/${encodeURIComponent(draftId)}/simulate-delivery`,
      { method: 'POST' }
    );
  },
};

// GeoShield Foundation Types (Phases 1A–9)
export interface GeoShieldInputGap {
  input_id: string;
  name: string;
  status: 'missing' | 'unintegrated' | 'manual_only';
  impact: string;
}

export interface GeoShieldPhaseReadinessItem {
  phase: string;
  title: string;
  status: 'completed' | 'foundation_only' | 'blocked_by_data';
  notes: string;
}

export interface GeoShieldStatusResponse {
  project: string;
  generated_at: string;
  external_dispatch_enabled: boolean;
  phases: GeoShieldPhaseReadinessItem[];
}

export interface GeoShieldDatasetArtifactAudit {
  filename: string;
  district_id?: string | null;
  data_role: string;
  exists: boolean;
  size_bytes?: number | null;
  sha256_prefix?: string | null;
  row_count?: number | null;
  missing_rainfall_count?: number | null;
  date_start?: string | null;
  date_end?: string | null;
  data_age_hours?: number | null;
  is_stale: boolean;
  attribution_note: string;
}

export interface GeoShieldProvenanceAuditReport {
  generated_at: string;
  staleness_threshold_hours: number;
  datasets: GeoShieldDatasetArtifactAudit[];
  registered_sources_count: number;
  source_ids: string[];
  live_data_enabled: boolean;
  limitations: string[];
}

export interface GeoShieldFloodReport {
  location_id: string;
  assessment: HazardAssessmentResponse;
  data_completeness: DataCompleteness;
  meteorological_loading_available: boolean;
  hydrological_inundation_available: boolean;
  missing_inputs: GeoShieldInputGap[];
  validation_notes: string[];
}

export interface GeoShieldDroughtReport {
  location_id: string;
  assessment: HazardAssessmentResponse;
  data_completeness: DataCompleteness;
  meteorological_deficit_available: boolean;
  agricultural_drought_confirmed: boolean;
  missing_inputs: GeoShieldInputGap[];
  validation_notes: string[];
}

export interface GeoShieldGisBoundarySummary {
  layer_id: string;
  district_id: string;
  filename: string;
  crs: string;
  feature_count: number;
  geometry_types: string[];
  bbox?: {
    min_lng: number;
    min_lat: number;
    max_lng: number;
    max_lat: number;
  } | null;
  size_bytes: number;
  is_polygon_available: boolean;
  layer_role?: string;
  is_informational_only?: boolean;
  license?: string | null;
  attribution?: string | null;
  source?: string | null;
  retrieved_at?: string | null;
  source_sha256?: string | null;
  feature_counts_by_class?: Record<string, number> | null;
  coverage_limitation?: string | null;
}

export interface GeoShieldGisCatalogReport {
  generated_at: string;
  crs: string;
  boundary_layers: GeoShieldGisBoundarySummary[];
  local_input_layers?: GeoShieldGisBoundarySummary[];
  validation_errors?: string[];
  missing_layers: GeoShieldInputGap[];
  disclaimer: string;
}

export interface GeoShieldHumanImpactAssessment {
  location_id: string;
  hazard: string;
  status: 'available' | 'partial' | 'data_unavailable';
  data_mode: DataMode;
  affected_population?: number | null;
  exposed_households?: number | null;
  exposed_hospitals?: number | null;
  exposed_schools?: number | null;
  exposed_roads_km?: number | null;
  exposed_cropland_ha?: number | null;
  is_synthetic_input?: boolean;
  verified_features_used?: number;
  unverified_features_excluded?: number;
  data_sources_used?: string[];
  validation_errors?: string[];
  missing_datasets: GeoShieldInputGap[];
  disclaimer: string;
}

export interface GeoShieldEvacuationPlanResult {
  location_id: string;
  status: 'available' | 'candidate_available' | 'unavailable';
  data_mode: DataMode;
  is_operational_route: boolean;
  closures_integrated?: boolean;
  is_synthetic_input?: boolean;
  origin_node_id?: string | null;
  unverified_shelters_excluded?: number;
  excluded_unverified_edges?: number;
  excluded_closed_edges?: number;
  excluded_hazard_edges?: number;
  shelters: Array<{
    shelter_id: string;
    name: string;
    latitude: number;
    longitude: number;
    capacity?: number | null;
    source: string;
    verified: boolean;
  }>;
  routes: Array<{
    route_id: string;
    origin_label: string;
    destination_shelter_id: string;
    distance_km?: number | null;
    path_node_ids?: string[];
    source: string;
    verified: boolean;
    is_operational?: boolean;
  }>;
  data_sources_used?: string[];
  validation_errors?: string[];
  missing_inputs: GeoShieldInputGap[];
  official_guidance: string;
  disclaimer: string;
}

export interface GeoShieldCommunicationDraftRequest {
  location_id: string;
  hazard: 'flood' | 'drought';
  audience: 'district_officer' | 'community_summary' | 'press_note';
  language: 'en' | 'hi';
  mode: 'verified' | 'demo' | 'live';
}

export interface GeoShieldCommunicationDraft {
  draft_id: string;
  location_id: string;
  hazard: string;
  audience: string;
  language: string;
  data_mode: DataMode;
  delivery_mode: 'local_draft_only';
  external_dispatch_enabled: boolean;
  requires_human_approval: boolean;
  is_official_warning: boolean;
  ai_provider_used: string;
  ai_runtime_available: boolean;
  translation_provider_used?: string | null;
  translation_mode?: string | null;
  outbox_status?: 'draft' | 'approved' | 'rejected' | 'simulated_delivered';
  is_simulated_delivery?: boolean;
  speech_locale?: 'en-IN' | 'hi-IN';
  subject: string;
  body: string;
  grounding_indicators: Record<string, any>;
  limitations: string[];
  generated_at: string;
}

export interface GeoShieldTranslationResult {
  source_language: 'en' | 'hi';
  target_language: 'en' | 'hi';
  translated_text: string;
  provider_name: string;
  translation_mode: string;
  is_certified_translation: boolean;
  replaced_phrases_count: number;
  notice: string;
}

export interface GeoShieldOutboxRecord {
  draft_id: string;
  location_id: string;
  hazard: string;
  audience: string;
  language: 'en' | 'hi';
  subject: string;
  body: string;
  data_mode: string;
  status: 'draft' | 'approved' | 'rejected' | 'simulated_delivered';
  delivery_channel: 'local_outbox_simulated';
  is_simulated: boolean;
  external_dispatch_enabled: boolean;
  is_official_warning: boolean;
  requires_human_approval: boolean;
  ai_provider_used: string;
  translation_provider_used?: string | null;
  translation_mode?: string | null;
  grounding_indicators: Record<string, any>;
  limitations: string[];
  created_at: string;
  reviewed_at?: string | null;
  reviewer_name?: string | null;
  review_note?: string | null;
  simulated_delivered_at?: string | null;
}

export interface GeoShieldProviderCapabilityItem {
  domain: string;
  protocol: string;
  provider_name: string;
  status: 'local_ready' | 'fallback_local' | 'benchmark_only' | 'simulated_local' | 'unavailable';
  is_external_enabled: boolean;
  is_simulated: boolean;
  notes: string;
  external_dependency?: string | null;
}

export interface GeoShieldProviderCapabilitiesResponse {
  generated_at: string;
  external_dispatch_enabled: boolean;
  paid_services_enabled: boolean;
  providers: GeoShieldProviderCapabilityItem[];
}
