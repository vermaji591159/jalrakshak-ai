import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, render, screen, fireEvent, waitFor } from '@testing-library/react';
import React from 'react';
import App from '../App';
import { DroughtAssessmentView } from '../views/DroughtAssessmentView';
import { FloodAssessmentView } from '../views/FloodAssessmentView';
import { RainfallTrendsView } from '../views/RainfallTrendsView';
import { SystemMonitoringView } from '../views/SystemMonitoringView';
import { AppProvider } from '../context/AppContext';
import { apiService, HazardAssessmentResponse, HealthResponse } from '../services/api';

async function renderReady(element: React.ReactElement) {
  await act(async () => {
    render(element);
  });
}

async function clickReady(element: HTMLElement) {
  await act(async () => {
    fireEvent.click(element);
  });
}

const makeDroughtResponse = (overrides: Partial<HazardAssessmentResponse> = {}): HazardAssessmentResponse => ({
  location: {
    location_id: 'mahoba',
    name: 'Mahoba',
    hindi_name: 'महोबा',
    latitude: 25.2953,
    longitude: 79.863,
    elevation_m: 197.1,
    river_basin: 'Ken & Betwa',
    region: 'Bundelkhand Plateau',
    is_pilot: true,
  },
  hazard: 'drought',
  risk_level: 'low',
  assessment_period: '90-Day Seasonal Deficit & SPI-3 Window',
  generated_at: '2026-11-04T15:00:00Z',
  assessment_timestamp: '2026-10-28T00:00:00Z',
  is_historical_replay: false,
  data_mode: 'CACHED_VERIFIED',
  is_demo_data: false,
  is_data_available: true,
  disclaimer: 'Test disclaimer',
  indicators: [
    {
      indicator_id: 'drought_precip_90d_accum',
      name: '90-Day Cumulative Rainfall',
      value: 520.0,
      units: 'mm',
      category: 'model_derived',
      calculation_window: '90 days',
      reference_baseline: '453.6 mm',
      observation_timestamp: '2026-10-28',
      retrieval_timestamp: '2026-11-04T15:00:00Z',
      quality_status: 'historical_model_estimate',
      data_mode: 'CACHED_VERIFIED',
      dataset_version: 'Archive API',
      spatial_resolution: 'Representative point',
      methodology_version: 'v2.0',
      limitations: '',
      is_demo_data: false,
      is_data_available: true,
    },
    {
      indicator_id: 'drought_precip_90d_anomaly',
      name: '90-Day Rainfall Departure',
      value: 14.6,
      units: 'percentage',
      category: 'derived_indicator',
      calculation_window: '90 days',
      reference_baseline: '453.6 mm',
      observation_timestamp: '2026-10-28',
      retrieval_timestamp: '2026-11-04T15:00:00Z',
      quality_status: 'historical_model_estimate',
      data_mode: 'CACHED_VERIFIED',
      dataset_version: 'Archive API',
      spatial_resolution: 'Representative point',
      methodology_version: 'v2.0',
      limitations: '',
      is_demo_data: false,
      is_data_available: true,
    },
    {
      indicator_id: 'drought_seasonal_deficit',
      name: 'Seasonal Monsoon Departure',
      value: 11.6,
      units: 'percentage',
      category: 'derived_indicator',
      calculation_window: 'Kharif Monsoon',
      reference_baseline: '845.4 mm',
      observation_timestamp: '2026-10-28',
      retrieval_timestamp: '2026-11-04T15:00:00Z',
      quality_status: 'verified',
      data_mode: 'CACHED_VERIFIED',
      dataset_version: 'IMD',
      spatial_resolution: 'District',
      methodology_version: 'v2.0',
      limitations: '',
      is_demo_data: false,
      is_data_available: true,
    },
    {
      indicator_id: 'drought_spi_3',
      name: 'SPI-3',
      value: 0.42,
      units: 'index',
      category: 'derived_indicator',
      calculation_window: '3-Month',
      reference_baseline: 'WMO',
      observation_timestamp: '2026-10-28',
      retrieval_timestamp: '2026-11-04T15:00:00Z',
      quality_status: 'verified',
      data_mode: 'CACHED_VERIFIED',
      dataset_version: 'WMO',
      spatial_resolution: 'Representative point',
      methodology_version: 'v2.0',
      limitations: '',
      is_demo_data: false,
      is_data_available: true,
    },
  ],
  sources: [],
  scientific_notes: [],
  primary_risk_driver: 'Normal antecedent precipitation',
  data_completeness: 'complete',
  ...overrides,
});

describe('Product Reliability Regression Tests', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('sends raw numeric range values (not 30d suffix) from MainDashboardView', async () => {
    const trendsSpy = vi.spyOn(apiService, 'fetchRainfallTrends').mockResolvedValue({
      location_id: 'gorakhpur',
      location_name: 'Gorakhpur',
      aggregation: 'daily',
      time_period: '30 days',
      total_rainfall_mm: 16.8,
      historical_baseline_avg_mm: 40.2,
      wet_days_count: 2,
      max_daily_rainfall_mm: 10.0,
      max_daily_date: '2026-10-10',
      departure_percentage: -58.2,
      data_coverage_pct: 100,
      is_data_available: true,
      data_mode: 'CACHED_VERIFIED',
      is_demo_data: false,
      sources: [],
      series: [],
    });

    await renderReady(<App />);

    await waitFor(() => {
      expect(trendsSpy).toHaveBeenCalledWith('gorakhpur', '30', 'verified', 'daily');
    });
  });

  it('does not hardcode Severely Dry, Severe, or 22 dry days in DroughtAssessmentView', async () => {
    vi.spyOn(apiService, 'fetchDroughtRisk').mockResolvedValue(makeDroughtResponse());
    vi.spyOn(apiService, 'fetchRainfallTrends').mockResolvedValue({
      location_id: 'mahoba',
      location_name: 'Mahoba',
      aggregation: 'monthly',
      time_period: '365 days',
      total_rainfall_mm: 520.0,
      historical_baseline_avg_mm: 943.6,
      wet_days_count: 35,
      max_daily_rainfall_mm: 60.0,
      max_daily_date: '2026-08-12',
      departure_percentage: -10.0,
      data_coverage_pct: 100,
      is_data_available: true,
      data_mode: 'CACHED_VERIFIED',
      is_demo_data: false,
      sources: [],
      series: [],
    });

    await renderReady(
      <AppProvider>
        <DroughtAssessmentView />
      </AppProvider>
    );

    // Switch selector to Mahoba so drought pilot view is active
    await clickReady(screen.getByRole('button', { name: /Focus Mahoba/i }));

    await waitFor(() => {
      expect(screen.getByText('520.0')).toBeInTheDocument();
    });

    expect(screen.getByText('Normal')).toBeInTheDocument();
    expect(screen.queryByText(/^Severe$/i)).not.toBeInTheDocument();

    await clickReady(screen.getByRole('button', { name: /Risk Indicators/i }));
    expect(screen.getByText(/0\.42 \(Near Normal\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/Severely Dry/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/22 Days/i)).not.toBeInTheDocument();
  });

  it('surfaces backend fetch error in FloodAssessmentView instead of failing silently', async () => {
    vi.spyOn(apiService, 'fetchFloodRisk').mockRejectedValue(new Error('Flood API offline'));
    vi.spyOn(apiService, 'fetchRainfallTrends').mockRejectedValue(new Error('Trends API offline'));

    await renderReady(
      <AppProvider>
        <FloodAssessmentView />
      </AppProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/Error: Flood API offline/i)).toBeInTheDocument();
      expect(screen.getByText(/Rainfall trend unavailable: Trends API offline/i)).toBeInTheDocument();
    });
  });

  it('shows honest stale state and empty pipeline table notice in SystemMonitoringView', async () => {
    const staleHealth: HealthResponse = {
      status: 'healthy',
      api_status: 'online',
      project: 'JalRakshak',
      version: '1.0.0-prototype',
      timestamp: '2026-12-27T08:00:00Z',
      uptime_seconds: 120,
      data_ingestion: {
        status: 'synchronized',
        active_pipelines: 4,
        last_ingestion: null,
        pipeline_mode: 'local_reproducible_fixtures',
      },
      data_freshness: {
        last_observation_timestamp: '2026-10-28T00:00:00+00:00',
        staleness_threshold_hours: 24,
        data_age_hours: 1440.0,
        is_stale: true,
        source_type: 'local_cached_daily_series',
      },
      is_demo_data: true,
      disclaimer: 'Prototype backend',
    };
    vi.spyOn(apiService, 'fetchHealth').mockResolvedValue(staleHealth);

    await renderReady(<SystemMonitoringView />);

    await waitFor(() => {
      expect(screen.getByText('STALE SERIES')).toBeInTheDocument();
    });
    expect(screen.getByText('Stale')).toHaveClass('text-amber-700');
    expect(
      screen.getByText(/Per-pipeline execution records are not exposed/i)
    ).toBeInTheDocument();
  });

  it('requests 1y/5y/10y windows consistently and displays live summary metrics in RainfallTrendsView', async () => {
    const trendsSpy = vi.spyOn(apiService, 'fetchRainfallTrends').mockImplementation(async (_loc, range) => ({
      location_id: 'gorakhpur',
      location_name: 'Gorakhpur',
      aggregation: 'monthly',
      time_period: `${range} days`,
      total_rainfall_mm: range === '365' ? 1111.1 : range === '1825' ? 5555.5 : 9999.9,
      historical_baseline_avg_mm: 1000.0,
      wet_days_count: 42,
      max_daily_rainfall_mm: 95.4,
      max_daily_date: '2026-08-19',
      departure_percentage: 11.1,
      data_coverage_pct: 96.5,
      is_data_available: true,
      requested_days: Number(range),
      available_days: range === '3650' ? 3200 : Number(range),
      observation_window: `window-${range}`,
      data_mode: 'CACHED_VERIFIED',
      is_demo_data: false,
      sources: ['Open-Meteo historical archive (cached point series)'],
      series: [],
    }));

    await renderReady(
      <AppProvider>
        <RainfallTrendsView />
      </AppProvider>
    );

    await waitFor(() => {
      expect(trendsSpy).toHaveBeenCalledWith('gorakhpur', '365', 'verified', 'monthly');
      expect(screen.getByText(/1,111\.1/)).toBeInTheDocument();
      expect(screen.getByText(/Coverage: 96\.5%/i)).toBeInTheDocument();
      expect(screen.getByText(/42 days/)).toBeInTheDocument();
      expect(screen.getByText(/95\.4/)).toBeInTheDocument();
      expect(screen.getByText(/Recorded 2026-08-19/)).toBeInTheDocument();
    });

    // Daily and weekly buttons must be disabled on multi-year monthly views
    expect(screen.getByRole('button', { name: /^daily$/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /^weekly$/i })).toBeDisabled();

    await clickReady(screen.getByRole('button', { name: /5 Years/i }));
    await waitFor(() => {
      expect(trendsSpy).toHaveBeenCalledWith('gorakhpur', '1825', 'verified', 'monthly');
      expect(screen.getByText(/5,555\.5/)).toBeInTheDocument();
    });

    await clickReady(screen.getByRole('button', { name: /10 Years/i }));
    await waitFor(() => {
      expect(trendsSpy).toHaveBeenCalledWith('gorakhpur', '3650', 'verified', 'monthly');
      expect(screen.getByText(/9,999\.9/)).toBeInTheDocument();
      expect(screen.getByText(/Partial history: showing 3200 available days out of 3650 requested/i)).toBeInTheDocument();
    });
  });

  it('shows -- instead of hardcoded fallback totals when RainfallTrendsView API fails', async () => {
    vi.spyOn(apiService, 'fetchRainfallTrends').mockRejectedValue(new Error('Trends offline'));

    await renderReady(
      <AppProvider>
        <RainfallTrendsView />
      </AppProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/Trends unavailable: Trends offline/i)).toBeInTheDocument();
    });
    expect(screen.queryByText('1,024')).not.toBeInTheDocument();
    expect(screen.queryByText('56 days')).not.toBeInTheDocument();
    expect(screen.queryByText('128')).not.toBeInTheDocument();
    expect(screen.queryByText('867')).not.toBeInTheDocument();
  });
});
