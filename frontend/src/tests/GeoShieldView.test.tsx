import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import React from 'react';
import App from '../App';
import { GeoShieldView } from '../views/GeoShieldView';
import { AppProvider } from '../context/AppContext';
import { apiService } from '../services/api';

describe('GeoShieldView — UI, Navigation & Honest States', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiService, 'fetchRegions').mockResolvedValue([]);
    vi.spyOn(apiService, 'fetchGeoShieldProviders').mockResolvedValue({
      generated_at: '2026-12-27T12:00:00Z',
      external_dispatch_enabled: false,
      paid_services_enabled: false,
      providers: [
        {
          domain: 'notifications',
          protocol: 'NotificationProvider',
          provider_name: 'local_outbox_simulated',
          status: 'simulated_local',
          is_external_enabled: false,
          is_simulated: true,
          notes: 'Local simulated outbox only.',
          external_dependency: 'Official DM gateway disabled.',
        },
        {
          domain: 'satellite',
          protocol: 'SatelliteDataProvider',
          provider_name: 'satellite_unavailable_local',
          status: 'unavailable',
          is_external_enabled: false,
          is_simulated: false,
          notes: 'No satellite feed bundled.',
          external_dependency: 'Copernicus credentials.',
        },
      ],
    });
    vi.spyOn(apiService, 'fetchGeoShieldOutbox').mockResolvedValue([]);
    vi.spyOn(apiService, 'fetchGeoShieldOfficialAlerts').mockResolvedValue({
      source_name: 'NDMA SACHET (CAP v1.2 Public Portal)',
      source_url: 'https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml',
      portal_url: 'https://sachet.ndma.gov.in/',
      feed_status: 'live',
      is_official_source: true,
      is_model_estimate: false,
      scope: 'district_or_state',
      location_filter: 'gorakhpur',
      last_checked_at: '2026-12-27T13:40:00+00:00',
      newest_alert_at: '2026-12-27T12:10:03+00:00',
      total_feed_items: 100,
      matched_count: 1,
      active_count: 1,
      expired_count: 0,
      alerts: [
        {
          identifier: 'IN-1798360742231013_13',
          event: 'Dense Fog',
          headline: 'Dense Fog possible over Gorakhpur in next 24 hours.',
          issuing_authority: 'Uttar-Pradesh-SDMA',
          area_desc: '14 districts of Uttar Pradesh',
          sent_at: '2026-12-27T14:12:44+05:30',
          effective_at: '2026-12-27T13:52:00+05:30',
          expires_at: '2026-12-28T13:52:00+05:30',
          is_expired: false,
          language: 'en-IN',
          severity: 'Severe',
          instructions: 'Please follow SDMA guidelines.',
          source_url: 'https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=1798360742231013',
          detail_parsed: true,
          is_official_incoming: true,
          matches_location: true,
        },
      ],
      disclaimer: 'Incoming official public alerts retrieved directly from NDMA SACHET (CAP v1.2).',
    });
    vi.spyOn(apiService, 'fetchGeoShieldSatellite').mockResolvedValue({
      location_id: 'gorakhpur',
      status: 'available',
      is_imagery_available: true,
      is_flood_mask_available: false,
      ndwi_mean: null,
      product: 'MOD13Q1',
      ndvi_value: 0.2155,
      ndvi_raw: 2155,
      ndvi_scale_factor: 0.0001,
      composite_date: '2026-11-17',
      modis_date: 'A2026321',
      tile: 'h25v06',
      cell_size_m: 231.66,
      pixel_reliability: 1,
      pixel_reliability_label: 'marginal',
      vi_quality_raw: 37013,
      modland_qa: 1,
      quality_label: 'marginal_check_qa',
      is_quality_reliable: true,
      source: 'ORNL DAAC MODIS Global Subset Web Service (MOD13Q1 Terra 16-day)',
      source_url: 'https://modis.ornl.gov/rst/globalsubset_ui/',
      provider_name: 'ornl_daac_modis_mod13q1',
      limitation: 'Single 250 m representative-point MODIS MOD13Q1 16-day composite NDVI only.',
    });
    vi.spyOn(apiService, 'fetchGeoShieldReplay').mockResolvedValue({
      location_id: 'gorakhpur',
      hazard: 'flood',
      generated_at: '2026-12-27T12:00:00Z',
      replay_mode: 'historical_replay',
      data_mode: 'CACHED_VERIFIED',
      future_data_leakage_checked: true,
      any_future_leakage_detected: false,
      independent_validation_available: false,
      observed_events_supplied: false,
      skill_metrics: null,
      replays: [
        {
          as_of_date: '2024-08-15',
          risk_level: 'moderate',
          data_completeness: 'complete',
          data_mode: 'CACHED_VERIFIED',
          key_indicators: {},
          latest_observation_used: '2024-08-15',
          future_leakage_detected: false,
          validation_notes: [],
        },
      ],
      limitations: [],
      validation_boundary_note: 'HISTORICAL REPLAY ONLY — NOT INDEPENDENT VALIDATION.',
    });
    vi.spyOn(apiService, 'fetchGeoShieldStatus').mockResolvedValue({
      project: 'JalRakshak GeoShield',
      generated_at: '2026-12-27T12:00:00Z',
      external_dispatch_enabled: false,
      phases: [
        { phase: '1A', title: 'Rainfall Provider', status: 'completed', notes: 'Protocol ready.' },
        { phase: '3', title: 'Flood Intelligence', status: 'foundation_only', notes: 'Missing river gauges.' },
        { phase: '7', title: 'Evacuation Planning', status: 'blocked_by_data', notes: 'No shelter registry.' },
      ],
    });
    vi.spyOn(apiService, 'fetchGeoShieldProvenance').mockResolvedValue({
      generated_at: '2026-12-27T12:00:00Z',
      staleness_threshold_hours: 24,
      registered_sources_count: 5,
      source_ids: ['open_meteo_archive'],
      live_data_enabled: false,
      limitations: ['Date extents reflect observation days.'],
      datasets: [
        {
          filename: 'gorakhpur_chirps_daily_verified.csv',
          district_id: 'gorakhpur',
          data_role: 'cached_point_series',
          exists: true,
          size_bytes: 487464,
          sha256_prefix: 'abc123def456',
          row_count: 4319,
          missing_rainfall_count: 0,
          date_start: '2015-01-01',
          date_end: '2026-10-28',
          data_age_hours: 1440,
          is_stale: true,
          attribution_note: 'Cached point series.',
        },
      ],
    });
    vi.spyOn(apiService, 'fetchGeoShieldFlood').mockResolvedValue({
      location_id: 'gorakhpur',
      data_completeness: 'complete',
      meteorological_loading_available: true,
      hydrological_inundation_available: false,
      missing_inputs: [
        { input_id: 'river_stage_gauge_m', name: 'CWC River Stage Gauge Telemetry (m)', status: 'unintegrated', impact: 'No stage depth.' },
      ],
      validation_notes: [],
      assessment: {
        location: {
          location_id: 'gorakhpur',
          name: 'Gorakhpur',
          hindi_name: 'गोरखपुर',
          latitude: 26.76,
          longitude: 83.37,
          elevation_m: 77.7,
          river_basin: 'Rapti',
          region: 'Eastern UP',
          is_pilot: true,
        },
        hazard: 'flood',
        risk_level: 'low',
        assessment_period: '7d & 30d',
        generated_at: '2026-12-27T12:00:00Z',
        data_mode: 'CACHED_VERIFIED',
        is_demo_data: false,
        is_data_available: true,
        disclaimer: '',
        indicators: [],
        sources: [],
        scientific_notes: [],
      },
    });
    vi.spyOn(apiService, 'fetchGeoShieldDrought').mockResolvedValue({
      location_id: 'gorakhpur',
      data_completeness: 'complete',
      meteorological_deficit_available: true,
      agricultural_drought_confirmed: false,
      missing_inputs: [
        { input_id: 'root_zone_soil_moisture', name: 'Root-Zone Soil Moisture', status: 'missing', impact: 'Unmeasured.' },
      ],
      validation_notes: [],
      assessment: {
        location: {
          location_id: 'gorakhpur',
          name: 'Gorakhpur',
          hindi_name: 'गोरखपुर',
          latitude: 26.76,
          longitude: 83.37,
          elevation_m: 77.7,
          river_basin: 'Rapti',
          region: 'Eastern UP',
          is_pilot: true,
        },
        hazard: 'drought',
        risk_level: 'low',
        assessment_period: '90d',
        generated_at: '2026-12-27T12:00:00Z',
        data_mode: 'CACHED_VERIFIED',
        is_demo_data: false,
        is_data_available: true,
        disclaimer: '',
        indicators: [],
        sources: [],
        scientific_notes: [],
      },
    });
    vi.spyOn(apiService, 'fetchGeoShieldGisLayers').mockResolvedValue({
      generated_at: '2026-12-27T12:00:00Z',
      crs: 'EPSG:4326',
      boundary_layers: [
        {
          layer_id: 'district-gorakhpur',
          district_id: 'gorakhpur',
          filename: 'district-gorakhpur.geojson',
          crs: 'EPSG:4326',
          feature_count: 1,
          geometry_types: ['Polygon'],
          bbox: { min_lng: 83.0, min_lat: 26.4, max_lng: 83.6, max_lat: 27.0 },
          size_bytes: 447328,
          is_polygon_available: true,
        },
      ],
      missing_layers: [
        { input_id: 'road_network_graph', name: 'Verified Road Network', status: 'missing', impact: 'No routing.' },
      ],
      local_input_layers: [
        {
          layer_id: 'gorakhpur:osm_roads_major',
          district_id: 'gorakhpur',
          filename: 'gorakhpur/osm_roads_major.geojson',
          crs: 'EPSG:4326',
          feature_count: 1889,
          geometry_types: ['LineString'],
          bbox: { min_lng: 83.07, min_lat: 26.22, max_lng: 83.67, max_lat: 27.12 },
          size_bytes: 1687132,
          is_polygon_available: false,
          layer_role: 'informational_osm',
          is_informational_only: true,
          license: 'ODbL-1.0',
          attribution: '© OpenStreetMap contributors',
          retrieved_at: '2026-12-27T12:56:00+00:00',
          coverage_limitation: 'Major roads only; not passability verified.',
        },
      ],
      disclaimer: 'Local GeoJSON only.',
    });
    vi.spyOn(apiService, 'fetchGeoShieldImpact').mockResolvedValue({
      location_id: 'gorakhpur',
      hazard: 'flood',
      status: 'data_unavailable',
      data_mode: 'DATA_PENDING',
      affected_population: null,
      exposed_households: null,
      exposed_hospitals: null,
      exposed_schools: null,
      exposed_roads_km: null,
      exposed_cropland_ha: null,
      missing_datasets: [
        { input_id: 'population_grid_census', name: 'Census Population Grid', status: 'missing', impact: 'No counts.' },
      ],
      disclaimer: 'Exposure datasets unavailable.',
    });
    vi.spyOn(apiService, 'fetchGeoShieldPopulation').mockResolvedValue({
      district_id: 'gorakhpur',
      status: 'modeled_estimate',
      estimated_population: 4440000,
      year: 2025,
      cell_count: 4407,
      source: 'WorldPop R2024B v1',
      source_sha256: 'b57caf2949106743',
      boundary_source: 'OpenStreetMap',
      limitation: 'Modeled population estimate, not a census count or affected population.',
    });
    vi.spyOn(apiService, 'fetchGeoShieldSoil').mockResolvedValue({
      district_id: 'gorakhpur',
      status: 'modeled_estimate',
      values_m3_m3: { soil_moisture_0_to_1cm: 0.25 },
      units: 'm³/m³',
      valid_time_utc: '2026-12-27T12:00:00+00:00',
      retrieved_at: '2026-12-27T12:05:00+00:00',
      latitude: 26.76,
      longitude: 83.37,
      spatial_coverage: 'representative_point',
      source: 'Open-Meteo forecast model',
      source_url: 'https://open-meteo.com/en/docs',
      limitation: 'Representative-point model estimate, not an in-situ measurement or drought declaration.',
    });
    vi.spyOn(apiService, 'fetchGeoShieldHydrology').mockResolvedValue({
      district_id: 'gorakhpur',
      status: 'modeled_estimate',
      values_m3_s: { river_discharge: 145.2, river_discharge_mean: 130.0 },
      units: 'm³/s',
      valid_date_utc: '2026-12-27',
      retrieved_at: '2026-12-27T12:05:00+00:00',
      latitude: 26.76,
      longitude: 83.37,
      grid_latitude: 26.775,
      grid_longitude: 83.375,
      grid_elevation_m: 83,
      spatial_coverage: 'Nearest GloFAS gridded cell (~0.05° / 5 km)',
      model_name: 'GloFAS v4 via Open-Meteo Flood API',
      is_official_gauge: false,
      source: 'Open-Meteo Flood API (GloFAS v4)',
      source_url: 'https://open-meteo.com/en/docs/flood-api',
      limitation: 'Global gridded modeled river discharge estimate; NOT a CWC gauge stage.',
    });
    vi.spyOn(apiService, 'fetchGeoShieldEvacuation').mockResolvedValue({
      location_id: 'gorakhpur',
      status: 'unavailable',
      data_mode: 'DATA_PENDING',
      is_operational_route: false,
      shelters: [],
      routes: [],
      missing_inputs: [
        { input_id: 'verified_shelter_registry', name: 'Official Relief Shelter Registry', status: 'missing', impact: 'No shelters.' },
      ],
      official_guidance: 'Consult official District Magistrate and UPSDMA advisories.',
      disclaimer: 'Automated routing unavailable.',
    });
  });

  it('navigates to GeoShield from sidebar and renders phase status table', async () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: /GeoShield/i }));

    await waitFor(() => {
      expect(screen.getByText('GeoShield Reliability & Readiness')).toBeInTheDocument();
      expect(screen.getByText('Rainfall Provider')).toBeInTheDocument();
      expect(screen.getByText('Disabled (Local Drafts Only)')).toBeInTheDocument();
    });
  });

  it('walks through provenance, hazards, GIS, impact, and evacuation tabs with honest unavailable states', async () => {
    render(
      <AppProvider>
        <GeoShieldView />
      </AppProvider>
    );

    await waitFor(() => expect(screen.getByText('Rainfall Provider')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: /^Provenance$/i }));
    await waitFor(() => {
      expect(screen.getByText('gorakhpur_chirps_daily_verified.csv')).toBeInTheDocument();
      expect(screen.getByText('abc123def456')).toBeInTheDocument();
      expect(screen.getByText('Stale')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Flood & Drought/i }));
    await waitFor(() => {
      expect(screen.getByText('CWC River Stage Gauge Telemetry (m)')).toBeInTheDocument();
      expect(screen.getByText('Root-Zone Soil Moisture')).toBeInTheDocument();
      expect(screen.getByText('Not Confirmed')).toBeInTheDocument();
      expect(screen.getByText('River discharge model (GloFAS v4)')).toBeInTheDocument();
      expect(screen.getByText(/145.2 m³\/s/)).toBeInTheDocument();
      expect(screen.getByText(/Grid cell: 26.7750, 83.3750 \(83 m\)/)).toBeInTheDocument();
      expect(screen.getByText(/NOT a CWC gauge stage/i)).toBeInTheDocument();
      expect(screen.getByText('Soil moisture model')).toBeInTheDocument();
      expect(screen.getByText(/0.25 m³\/m³/)).toBeInTheDocument();
      expect(screen.getByText('Satellite NDVI (MODIS MOD13Q1)')).toBeInTheDocument();
      expect(screen.getByText(/NDVI 0.2155/)).toBeInTheDocument();
      expect(screen.getByText(/qa=marginal_check_qa/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Replay Flood/i }));
    await waitFor(() => {
      expect(screen.getByText(/Future Leakage: None/i)).toBeInTheDocument();
      expect(screen.getByText(/Independent Validation: Unavailable/i)).toBeInTheDocument();
      expect(screen.getAllByText('2024-08-15').length).toBeGreaterThanOrEqual(2);
    });

    fireEvent.click(screen.getByRole('button', { name: /GIS Layers/i }));
    await waitFor(() => {
      expect(screen.getByText('district-gorakhpur.geojson')).toBeInTheDocument();
      expect(screen.getByText('gorakhpur/osm_roads_major.geojson')).toBeInTheDocument();
      expect(screen.getByText('informational osm')).toBeInTheDocument();
      expect(screen.getByText('ODbL-1.0')).toBeInTheDocument();
      expect(screen.getByText(/Retrieved: 2026-12-27/)).toBeInTheDocument();
      expect(screen.getByText(/Major roads only; not passability verified/)).toBeInTheDocument();
      expect(screen.getByText('Verified Road Network')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Human Impact/i }));
    await waitFor(() => {
      expect(screen.getByText('Census Population Grid')).toBeInTheDocument();
      expect(screen.getAllByText('Unavailable').length).toBeGreaterThanOrEqual(6);
    });

    fireEvent.click(screen.getByRole('button', { name: /Evacuation/i }));
    await waitFor(() => {
      expect(screen.getByText('Official Relief Shelter Registry')).toBeInTheDocument();
      expect(screen.getByText(/No verified shelter registry records/i)).toBeInTheDocument();
      expect(screen.getByText(/Consult official District Magistrate/i)).toBeInTheDocument();
    });
  });

  it('generates local-only communication draft and surfaces error states with retry', async () => {
    const draftSpy = vi.spyOn(apiService, 'createGeoShieldCommunicationDraft').mockResolvedValue({
      draft_id: 'draft-123',
      location_id: 'gorakhpur',
      hazard: 'flood',
      audience: 'district_officer',
      language: 'en',
      data_mode: 'CACHED_VERIFIED',
      delivery_mode: 'local_draft_only',
      external_dispatch_enabled: false,
      requires_human_approval: true,
      is_official_warning: false,
      ai_provider_used: 'deterministic_local',
      ai_runtime_available: false,
      subject: '[DRAFT] Gorakhpur Flood Assessment Summary',
      body: '[LOCAL DRAFT ONLY] Grounded test body.',
      grounding_indicators: {},
      limitations: ['Local draft only.'],
      generated_at: '2026-12-27T12:00:00Z',
    });

    vi.spyOn(apiService, 'fetchGeoShieldStatus').mockRejectedValueOnce(new Error('Status endpoint offline'));

    render(
      <AppProvider>
        <GeoShieldView />
      </AppProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Status endpoint offline')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    await waitFor(() => {
      expect(screen.getByText('Rainfall Provider')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Local Drafts/i }));
    fireEvent.click(screen.getByRole('button', { name: /Generate Local Draft/i }));

    await waitFor(() => {
      expect(draftSpy).toHaveBeenCalledWith({
        location_id: 'gorakhpur',
        hazard: 'flood',
        audience: 'district_officer',
        language: 'en',
        mode: 'verified',
      });
      expect(screen.getByText('[DRAFT] Gorakhpur Flood Assessment Summary')).toBeInTheDocument();
      expect(screen.getByText('Not Official Warning')).toBeInTheDocument();
    });
  });

  it('ignores stale in-flight draft response after district switch or setting change', async () => {
    let resolveGorakhpur!: (value: any) => void;
    const gorakhpurPromise = new Promise((resolve) => {
      resolveGorakhpur = resolve;
    });
    const draftSpy = vi
      .spyOn(apiService, 'createGeoShieldCommunicationDraft')
      .mockReturnValueOnce(gorakhpurPromise as any);

    render(
      <AppProvider>
        <GeoShieldView />
      </AppProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /Local Drafts/i }));
    fireEvent.click(screen.getByRole('button', { name: /Generate Local Draft/i }));

    expect(draftSpy).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button', { name: /Generating…/i })).toBeDisabled();

    // Switch district while Gorakhpur draft request is still in flight
    fireEvent.change(screen.getByLabelText(/GeoShield district selector/i), {
      target: { value: 'mahoba' },
    });

    // Loading state must immediately reset and button must be re-enabled
    expect(screen.getByRole('button', { name: /Generate Local Draft/i })).not.toBeDisabled();

    // Now resolve the stale Gorakhpur draft promise
    resolveGorakhpur({
      draft_id: 'draft-stale-gkp',
      location_id: 'gorakhpur',
      hazard: 'flood',
      audience: 'district_officer',
      language: 'en',
      data_mode: 'CACHED_VERIFIED',
      delivery_mode: 'local_draft_only',
      external_dispatch_enabled: false,
      requires_human_approval: true,
      is_official_warning: false,
      ai_provider_used: 'deterministic_local',
      ai_runtime_available: false,
      subject: '[DRAFT] STALE Gorakhpur Draft',
      body: 'Stale Gorakhpur body must not render.',
      grounding_indicators: {},
      limitations: [],
      generated_at: '2026-12-27T12:00:00Z',
    });

    await waitFor(() => {
      expect(screen.queryByText('[DRAFT] STALE Gorakhpur Draft')).not.toBeInTheDocument();
      expect(screen.queryByText('Stale Gorakhpur body must not render.')).not.toBeInTheDocument();
    });

    // Also verify changing a draft setting invalidates an in-flight request
    let resolveMahoba!: (value: any) => void;
    const mahobaPromise = new Promise((resolve) => {
      resolveMahoba = resolve;
    });
    draftSpy.mockReturnValueOnce(mahobaPromise as any);

    fireEvent.click(screen.getByRole('button', { name: /Generate Local Draft/i }));
    expect(screen.getByRole('button', { name: /Generating…/i })).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/^Language$/i), { target: { value: 'hi' } });
    expect(screen.getByRole('button', { name: /Generate Local Draft/i })).not.toBeDisabled();

    resolveMahoba({
      draft_id: 'draft-stale-mhb',
      location_id: 'mahoba',
      hazard: 'drought',
      audience: 'district_officer',
      language: 'en',
      data_mode: 'CACHED_VERIFIED',
      delivery_mode: 'local_draft_only',
      external_dispatch_enabled: false,
      requires_human_approval: true,
      is_official_warning: false,
      ai_provider_used: 'deterministic_local',
      ai_runtime_available: false,
      subject: '[DRAFT] STALE English Mahoba Draft',
      body: 'Stale English draft must not render after switching to Hindi.',
      grounding_indicators: {},
      limitations: [],
      generated_at: '2026-12-27T12:00:00Z',
    });

    await waitFor(() => {
      expect(screen.queryByText('[DRAFT] STALE English Mahoba Draft')).not.toBeInTheDocument();
    });
  });

  it('clears previous district tab data while loading new district', async () => {
    let resolveMahobaImpact!: (value: any) => void;
    const mahobaImpactPromise = new Promise((resolve) => {
      resolveMahobaImpact = resolve;
    });
    const impactSpy = vi.spyOn(apiService, 'fetchGeoShieldImpact');
    impactSpy.mockResolvedValueOnce({
      location_id: 'gorakhpur',
      hazard: 'flood',
      status: 'data_unavailable',
      data_mode: 'DATA_PENDING',
      affected_population: null,
      exposed_households: null,
      exposed_hospitals: null,
      exposed_schools: null,
      exposed_roads_km: null,
      exposed_cropland_ha: null,
      missing_datasets: [
        { input_id: 'gkp_gap', name: 'Gorakhpur Only Dataset Gap', status: 'missing', impact: 'Missing.' },
      ],
      disclaimer: 'Gorakhpur unavailable notice.',
    });
    impactSpy.mockReturnValueOnce(mahobaImpactPromise as any);

    render(
      <AppProvider>
        <GeoShieldView />
      </AppProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /Human Impact/i }));
    await waitFor(() => {
      expect(screen.getByText('Gorakhpur Only Dataset Gap')).toBeInTheDocument();
    });

    // Switch district while Mahoba impact fetch is still pending
    fireEvent.change(screen.getByLabelText(/GeoShield district selector/i), {
      target: { value: 'mahoba' },
    });

    // Old Gorakhpur data must be cleared immediately while loading
    expect(screen.queryByText('Gorakhpur Only Dataset Gap')).not.toBeInTheDocument();
    expect(screen.getByText(/Loading impact data…/i)).toBeInTheDocument();

    resolveMahobaImpact({
      location_id: 'mahoba',
      hazard: 'drought',
      status: 'data_unavailable',
      data_mode: 'DATA_PENDING',
      affected_population: null,
      exposed_households: null,
      exposed_hospitals: null,
      exposed_schools: null,
      exposed_roads_km: null,
      exposed_cropland_ha: null,
      missing_datasets: [
        { input_id: 'mhb_gap', name: 'Mahoba Specific Dataset Gap', status: 'missing', impact: 'Missing.' },
      ],
      disclaimer: 'Mahoba unavailable notice.',
    });

    await waitFor(() => {
      expect(screen.getByText('Mahoba Specific Dataset Gap')).toBeInTheDocument();
      expect(screen.queryByText('Gorakhpur Only Dataset Gap')).not.toBeInTheDocument();
    });
  });

  it('renders non-operational candidate routes, synthetic badges, and excluded counts honestly', async () => {
    vi.spyOn(apiService, 'fetchGeoShieldEvacuation').mockResolvedValueOnce({
      location_id: 'gorakhpur',
      status: 'candidate_available',
      data_mode: 'DEMONSTRATION',
      is_operational_route: false,
      closures_integrated: false,
      is_synthetic_input: true,
      origin_node_id: 'origin',
      unverified_shelters_excluded: 1,
      excluded_unverified_edges: 1,
      excluded_closed_edges: 1,
      excluded_hazard_edges: 1,
      shelters: [
        {
          shelter_id: 'sh-verified',
          name: 'Synthetic Relief Center',
          latitude: 26.9,
          longitude: 83.5,
          capacity: 120,
          source: 'SYNTHETIC_SHELTERS',
          verified: true,
        },
      ],
      routes: [
        {
          route_id: 'cand-origin-to-sh-verified',
          origin_label: 'origin',
          destination_shelter_id: 'sh-verified',
          distance_km: 8.5,
          path_node_ids: ['origin', 'detour', 'shelter_node'],
          source: 'SYNTHETIC_ROADS',
          verified: true,
          is_operational: false,
        },
      ],
      data_sources_used: ['SYNTHETIC_SHELTERS', 'SYNTHETIC_ROADS'],
      validation_errors: [],
      missing_inputs: [],
      official_guidance: 'Consult official District Magistrate and UPSDMA advisories.',
      disclaimer: 'NON-OPERATIONAL CANDIDATE ROUTES ONLY — NOT VERIFIED AS SAFE OR OFFICIAL.',
    });

    render(
      <AppProvider>
        <GeoShieldView />
      </AppProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /Evacuation/i }));
    await waitFor(() => {
      expect(screen.getByText(/CANDIDATE ONLY \(NON-OPERATIONAL\)/i)).toBeInTheDocument();
      expect(screen.getByText('Synthetic Test Input')).toBeInTheDocument();
      expect(screen.getByText('Synthetic Relief Center')).toBeInTheDocument();
      expect(screen.getByText(/origin → detour → shelter_node/)).toBeInTheDocument();
      expect(screen.getByText(/Excluded: closed edges=1, unverified edges=1, hazard-intersecting edges=1, unverified shelters=1/)).toBeInTheDocument();
      expect(screen.getByText(/Candidate only • Not verified as safe or official/i)).toBeInTheDocument();
    });

    // Submitting an explicit origin node passes origin_node_id to the API
    const evacSpy = vi.spyOn(apiService, 'fetchGeoShieldEvacuation');
    fireEvent.change(screen.getByLabelText(/Origin Graph Node ID/i), {
      target: { value: 'origin' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Query Routes/i }));
    await waitFor(() => {
      expect(evacSpy).toHaveBeenCalledWith('gorakhpur', 'origin');
    });
  });

  it('supports provider inventory, draft translation fallback, speech controls, and simulated outbox lifecycle', async () => {
    const speakMock = vi.fn();
    const cancelMock = vi.fn();
    const pauseMock = vi.fn();
    const resumeMock = vi.fn();
    class FakeUtterance {
      text: string;
      lang = '';
      rate = 1;
      onend: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(text: string) {
        this.text = text;
      }
    }
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: { speak: speakMock, cancel: cancelMock, pause: pauseMock, resume: resumeMock },
    });
    (globalThis as any).SpeechSynthesisUtterance = FakeUtterance;

    vi.spyOn(apiService, 'createGeoShieldCommunicationDraft').mockResolvedValue({
      draft_id: 'draft-outbox-1',
      location_id: 'gorakhpur',
      hazard: 'flood',
      audience: 'district_officer',
      language: 'en',
      data_mode: 'CACHED_VERIFIED',
      delivery_mode: 'local_draft_only',
      external_dispatch_enabled: false,
      requires_human_approval: true,
      is_official_warning: false,
      ai_provider_used: 'deterministic_local',
      ai_runtime_available: false,
      speech_locale: 'en-IN',
      subject: '[DRAFT] Gorakhpur Outbox Test',
      body: 'District: Gorakhpur | data unavailable',
      grounding_indicators: {},
      limitations: ['Local draft only.'],
      generated_at: '2026-12-27T12:00:00Z',
    });

    const translateSpy = vi.spyOn(apiService, 'translateGeoShieldDraft').mockResolvedValue({
      source_language: 'en',
      target_language: 'hi',
      translated_text: 'जिला: गोरखपुर | डेटा उपलब्ध नहीं',
      provider_name: 'local_glossary_fallback',
      translation_mode: 'local_glossary_fallback',
      is_certified_translation: false,
      replaced_phrases_count: 2,
      notice: 'Uncertified offline glossary/template translation fallback.',
    });

    const baseRec = {
      draft_id: 'draft-outbox-1',
      location_id: 'gorakhpur',
      hazard: 'flood',
      audience: 'district_officer',
      language: 'en' as const,
      subject: '[DRAFT] Gorakhpur Outbox Test',
      body: 'District: Gorakhpur | data unavailable',
      data_mode: 'CACHED_VERIFIED',
      status: 'draft' as const,
      delivery_channel: 'local_outbox_simulated' as const,
      is_simulated: true,
      external_dispatch_enabled: false,
      is_official_warning: false,
      requires_human_approval: true,
      ai_provider_used: 'deterministic_local',
      grounding_indicators: {},
      limitations: [],
      created_at: '2026-12-27T12:00:00Z',
    };

    const outboxSpy = vi.spyOn(apiService, 'fetchGeoShieldOutbox')
      .mockResolvedValueOnce([baseRec])
      .mockResolvedValueOnce([baseRec])
      .mockResolvedValueOnce([{ ...baseRec, status: 'approved', reviewer_name: 'Officer Test' }])
      .mockResolvedValueOnce([
        { ...baseRec, status: 'simulated_delivered', reviewer_name: 'Officer Test', simulated_delivered_at: '2026-12-27T12:05:00Z' },
      ]);

    const reviewSpy = vi.spyOn(apiService, 'reviewGeoShieldOutbox').mockResolvedValue({
      ...baseRec,
      status: 'approved',
      reviewer_name: 'Officer Test',
    });
    const simSpy = vi.spyOn(apiService, 'simulateGeoShieldDelivery').mockResolvedValue({
      ...baseRec,
      status: 'simulated_delivered',
      reviewer_name: 'Officer Test',
      simulated_delivered_at: '2026-12-27T12:05:00Z',
    });

    render(
      <AppProvider>
        <GeoShieldView />
      </AppProvider>
    );

    // Status tab renders provider architecture readiness table
    await waitFor(() => {
      expect(screen.getByText('Provider-Independent Domain Interfaces')).toBeInTheDocument();
      expect(screen.getByText('local_outbox_simulated')).toBeInTheDocument();
      expect(screen.getByText('simulated local')).toBeInTheDocument();
    });

    // Move to Local Drafts tab
    fireEvent.click(screen.getByRole('button', { name: /Local Drafts/i }));
    await waitFor(() => {
      expect(screen.getByText('Local Notification Outbox (Simulated Delivery Only)')).toBeInTheDocument();
      expect(outboxSpy).toHaveBeenCalled();
    });

    // Generate draft, translate EN -> HI, and play accessible speech
    fireEvent.click(screen.getByRole('button', { name: /Generate Local Draft/i }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Translate Draft \(EN → HI\)/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Translate Draft \(EN → HI\)/i }));
    await waitFor(() => {
      expect(translateSpy).toHaveBeenCalled();
      expect(screen.getByText('Uncertified Local Fallback')).toBeInTheDocument();
      expect(screen.getByText('जिला: गोरखपुर | डेटा उपलब्ध नहीं')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Play draft audio/i }));
    expect(speakMock).toHaveBeenCalledTimes(1);
    expect(speakMock.mock.calls[0][0].lang).toBe('hi-IN');

    fireEvent.click(screen.getByRole('button', { name: /Pause draft audio/i }));
    expect(pauseMock).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: /Stop draft audio/i }));
    expect(cancelMock).toHaveBeenCalled();

    // Simulate Delivery button must be disabled before human approval
    expect(screen.getByRole('button', { name: /Simulate Local Delivery/i })).toBeDisabled();

    // Approve draft with reviewer name, then trigger simulated delivery
    fireEvent.change(screen.getByLabelText(/Reviewer Name/i), { target: { value: 'Officer Test' } });
    fireEvent.click(screen.getByRole('button', { name: /^Approve$/i }));
    await waitFor(() => {
      expect(reviewSpy).toHaveBeenCalledWith('draft-outbox-1', {
        decision: 'approved',
        reviewer_name: 'Officer Test',
        note: undefined,
      });
      expect(screen.getByRole('button', { name: /Simulate Local Delivery/i })).not.toBeDisabled();
    });

    fireEvent.click(screen.getByRole('button', { name: /Simulate Local Delivery/i }));
    await waitFor(() => {
      expect(simSpy).toHaveBeenCalledWith('draft-outbox-1');
      expect(screen.getByText(/SIMULATED — NO REAL MESSAGE SENT/i)).toBeInTheDocument();
    });

    // Clean up speechSynthesis mock
    delete (window as any).speechSynthesis;
    delete (globalThis as any).SpeechSynthesisUtterance;
  });

  it('renders Official Alerts from NDMA SACHET separately from Coming Soon paid/institutional features', async () => {
    const alertsSpy = vi.spyOn(apiService, 'fetchGeoShieldOfficialAlerts');

    render(
      <AppProvider>
        <GeoShieldView />
      </AppProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /Official Alerts/i }));
    await waitFor(() => {
      expect(alertsSpy).toHaveBeenCalledWith('gorakhpur', 'district_or_state');
      expect(screen.getByText(/Incoming Official Public Alerts — NDMA SACHET/i)).toBeInTheDocument();
      expect(screen.getByText('Dense Fog')).toBeInTheDocument();
      expect(screen.getByText('Uttar-Pradesh-SDMA')).toBeInTheDocument();
      expect(screen.getByText('Please follow SDMA guidelines.')).toBeInTheDocument();
      expect(screen.getByText('en-IN')).toBeInTheDocument();
      expect(screen.getByText('Official Incoming')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /All India/i }));
    await waitFor(() => {
      expect(alertsSpy).toHaveBeenCalledWith('gorakhpur', 'all_india');
    });

    fireEvent.click(screen.getByRole('button', { name: /Coming Soon/i }));
    await waitFor(() => {
      expect(screen.getByText(/NOT LIVE — COMING SOON/i)).toBeInTheDocument();
      expect(screen.getByText('Real SMS, IVR & WhatsApp Dispatch')).toBeInTheDocument();
      expect(screen.getByText('Authorized Government Alerting Gateway')).toBeInTheDocument();
      expect(screen.getByText('Certified Multi-Language Translation')).toBeInTheDocument();
      expect(screen.getByText('Official Live Relief Shelter & Road Closure Feeds')).toBeInTheDocument();
      expect(screen.getByText('Independent Flood-Depth & Inundation Validation')).toBeInTheDocument();
    });
  });
});
