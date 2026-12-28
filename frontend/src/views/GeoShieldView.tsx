import React, { useEffect, useRef, useState } from 'react';
import {
  Shield,
  Database,
  Droplets,
  SunMedium,
  Map as MapIcon,
  Users,
  Route,
  MessageSquareText,
  AlertTriangle,
  RefreshCw,
  Info,
  Loader2,
  Volume2,
  Pause,
  Square,
  Languages,
  CheckCircle2,
  XCircle,
  Send,
  BellRing,
  Lock,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { Card } from '../components/common/Card';
import { Badge } from '../components/common/Badge';
import {
  apiService,
  GeoShieldStatusResponse,
  GeoShieldProvenanceAuditReport,
  GeoShieldFloodReport,
  GeoShieldDroughtReport,
  GeoShieldGisCatalogReport,
  GeoShieldHumanImpactAssessment,
  GeoShieldEvacuationPlanResult,
  GeoShieldCommunicationDraft,
  GeoShieldOutboxRecord,
  GeoShieldProviderCapabilitiesResponse,
  GeoShieldTranslationResult,
  GeoShieldInputGap,
  PopulationEstimate,
  RiverDischargeEstimate,
  SatelliteNdviStatus,
  HistoricalReplayReport,
  OfficialAlertsFeedResponse,
  SoilMoisture,
} from '../services/api';

type GeoShieldTab =
  | 'status'
  | 'alerts'
  | 'provenance'
  | 'hazards'
  | 'gis'
  | 'impact'
  | 'evacuation'
  | 'drafts'
  | 'coming_soon';

const TAB_ITEMS: Array<{ id: GeoShieldTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'status', label: 'Status', icon: Shield },
  { id: 'alerts', label: 'Official Alerts', icon: BellRing },
  { id: 'provenance', label: 'Provenance', icon: Database },
  { id: 'hazards', label: 'Flood & Drought', icon: Droplets },
  { id: 'gis', label: 'GIS Layers', icon: MapIcon },
  { id: 'impact', label: 'Human Impact', icon: Users },
  { id: 'evacuation', label: 'Evacuation', icon: Route },
  { id: 'drafts', label: 'Local Drafts', icon: MessageSquareText },
  { id: 'coming_soon', label: 'Coming Soon', icon: Lock },
];

const COMING_SOON_FEATURES = [
  {
    id: 'sms_ivr_dispatch',
    title: 'Real SMS, IVR & WhatsApp Dispatch',
    category: 'Paid API / Telecom',
    dependency: 'Paid messaging gateway (e.g., Twilio/NIC SMS/DND-compliant templates) and formal authority sign-off.',
    description: 'Automated outbound delivery to citizens and responders. Currently replaced by the local simulated outbox.',
  },
  {
    id: 'authorized_gateway',
    title: 'Authorized Government Alerting Gateway',
    category: 'Institution Authorization',
    dependency: 'Official District Magistrate, UPSDMA, or NDMA SACHET publishing credentials and SOP approval.',
    description: 'Direct publication of statutory CAP alerts. Currently only public incoming alerts are read.',
  },
  {
    id: 'certified_translation',
    title: 'Certified Multi-Language Translation',
    category: 'Paid / Human Review',
    dependency: 'Certified bilingual emergency communicators or licensed translation API.',
    description: 'Verified Hindi/English/regional-dialect public warnings. Currently uses an uncertified local glossary fallback.',
  },
  {
    id: 'official_shelters_closures',
    title: 'Official Live Relief Shelter & Road Closure Feeds',
    category: 'Official Dataset',
    dependency: 'Authoritative District Relief Commissioner shelter registry and live PWD/traffic closure feed.',
    description: 'Real-time operational shelter capacity and passable evacuation routing. Community OSM tags are never treated as official.',
  },
  {
    id: 'independent_flood_validation',
    title: 'Independent Flood-Depth & Inundation Validation',
    category: 'Official Dataset / EO',
    dependency: 'CWC river stage gauges, upstream Nepal discharge releases, validated Sentinel-1 SAR flood masks, and field loss surveys.',
    description: 'Ground-truth flood depths and predictive skill metrics (Brier score, ROC-AUC). Replay currently checks zero leakage only.',
  },
  {
    id: 'durable_object_storage',
    title: 'Durable Multi-Host Cloud Object Storage',
    category: 'Paid Infrastructure',
    dependency: 'S3, GCS, or self-hosted MinIO credentials for persistent cross-host raster and upload storage.',
    description: 'Currently uses local filesystem storage (EPHEMERAL_LOCAL durability) via the ScientificStorageAdapter protocol.',
  },
];

const GapList: React.FC<{ title: string; gaps: GeoShieldInputGap[] }> = ({ title, gaps }) => (
  <div className="space-y-2">
    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">{title}</h4>
    <div className="space-y-2">
      {gaps.map((gap) => (
        <div key={gap.input_id} className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-slate-900">{gap.name}</span>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-amber-100 text-amber-800 border border-amber-200">
              {gap.status.replace('_', ' ')}
            </span>
          </div>
          <p className="text-slate-600 mt-1">{gap.impact}</p>
        </div>
      ))}
    </div>
  </div>
);

const ErrorBanner: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex flex-wrap items-center justify-between gap-3">
    <div className="flex items-center space-x-2">
      <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
      <span>{message}</span>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="px-3 py-1 rounded-lg bg-rose-600 text-white font-semibold hover:bg-rose-700 transition"
      >
        Retry
      </button>
    )}
  </div>
);

const LoadingPanel: React.FC<{ label: string }> = ({ label }) => (
  <div className="p-8 rounded-2xl bg-white border border-slate-200 flex items-center justify-center space-x-2.5 text-xs text-slate-600">
    <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
    <span>{label}</span>
  </div>
);

const RealDataPanel: React.FC<{ location: string; kind: 'population' | 'soil' | 'hydrology' | 'satellite' }> = ({ location, kind }) => {
  const [population, setPopulation] = useState<PopulationEstimate | null>(null);
  const [soil, setSoil] = useState<SoilMoisture | null>(null);
  const [hydrology, setHydrology] = useState<RiverDischargeEstimate | null>(null);
  const [satellite, setSatellite] = useState<SatelliteNdviStatus | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let current = true;
    setPopulation(null);
    setSoil(null);
    setHydrology(null);
    setSatellite(null);
    setFailed(false);
    const request = kind === 'population'
      ? apiService.fetchGeoShieldPopulation(location).then(data => { if (current) setPopulation(data); })
      : kind === 'soil'
        ? apiService.fetchGeoShieldSoil(location).then(data => { if (current) setSoil(data); })
        : kind === 'hydrology'
          ? apiService.fetchGeoShieldHydrology(location).then(data => { if (current) setHydrology(data); })
          : apiService.fetchGeoShieldSatellite(location).then(data => { if (current) setSatellite(data); });
    request.catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [location, kind]);
  const title = kind === 'population'
    ? 'WorldPop district estimate'
    : kind === 'soil'
      ? 'Soil moisture model'
      : kind === 'hydrology'
        ? 'River discharge model (GloFAS v4)'
        : 'Satellite NDVI (MODIS MOD13Q1)';
  return (
    <Card className="p-4 space-y-2">
      <h3 className="text-sm font-bold text-slate-900">{title}</h3>
      {failed && <p className="text-xs text-slate-600">Source unavailable.</p>}
      {!failed && !population && !soil && !hydrology && !satellite && <p className="text-xs text-slate-600">Loading source data…</p>}
      {population && <>
        <p className="text-lg font-bold">{population.estimated_population?.toLocaleString() ?? 'Unavailable'} {population.year && `· ${population.year}`}</p>
        <p className="text-xs text-slate-600">{population.limitation} {population.cell_count} grid cells.</p>
        {population.source && <a className="text-xs text-blue-700 underline" href="https://data.worldpop.org/GIS/Population/Global_2015_2030/R2024B/2025/IND/v1/1km_ua/constrained/ind_pop_2025_CN_1km_R2024B_UA_v1.tif" target="_blank" rel="noreferrer">WorldPop R2024B data</a>}
        <p className="text-xs text-slate-500">Boundary source: {population.boundary_source ?? 'Unknown'}</p>
      </>}
      {soil && <>
        <p className="text-xs text-slate-600">{soil.limitation}</p>
        {soil.status === 'unavailable' && <p className="text-xs text-slate-600">Model data unavailable.</p>}
        {Object.entries(soil.values_m3_m3).map(([depth, value]) =>
          <div key={depth} className="text-xs">{depth.replace('soil_moisture_', '').replace('_to_', '–')} · {value === null ? 'Unavailable' : `${value} ${soil.units ?? 'm³/m³'}`}</div>)}
        <p className="text-xs text-slate-500">
          {soil.valid_time_utc ?? 'No valid time'}
          {soil.grid_latitude != null && soil.grid_longitude != null
            ? ` · Grid cell: ${soil.grid_latitude.toFixed(4)}, ${soil.grid_longitude.toFixed(4)}${soil.grid_elevation_m != null ? ` (${soil.grid_elevation_m} m)` : ''}`
            : ` · ${soil.spatial_coverage ?? 'representative point'}`}
          {' · '}<a className="text-blue-700 underline" href={soil.source_url} target="_blank" rel="noreferrer">{soil.source}</a>
        </p>
      </>}
      {hydrology && <>
        <p className="text-xs text-slate-600">{hydrology.limitation}</p>
        {hydrology.status === 'unavailable' && <p className="text-xs text-slate-600">Model data unavailable.</p>}
        {Object.entries(hydrology.values_m3_s).map(([metric, value]) =>
          <div key={metric} className="text-xs">{metric.replace(/_/g, ' ')} · {value === null ? 'Unavailable' : `${value} ${hydrology.units}`}</div>)}
        <p className="text-xs text-slate-500">
          {hydrology.valid_date_utc ?? 'No valid date'}
          {hydrology.grid_latitude != null && hydrology.grid_longitude != null
            ? ` · Grid cell: ${hydrology.grid_latitude.toFixed(4)}, ${hydrology.grid_longitude.toFixed(4)}${hydrology.grid_elevation_m != null ? ` (${hydrology.grid_elevation_m} m)` : ''}`
            : ` · ${hydrology.spatial_coverage}`}
          {' · '}<a className="text-blue-700 underline" href={hydrology.source_url} target="_blank" rel="noreferrer">{hydrology.source}</a>
        </p>
      </>}
      {satellite && <>
        <p className="text-lg font-bold">
          {satellite.status === 'available' && satellite.ndvi_value != null
            ? `NDVI ${satellite.ndvi_value.toFixed(4)}`
            : satellite.status === 'low_quality_excluded'
              ? 'Excluded (Cloudy / Unreliable QA)'
              : 'Unavailable'}
          {satellite.composite_date ? ` · ${satellite.composite_date}` : ''}
        </p>
        <p className="text-xs text-slate-600">{satellite.limitation}</p>
        <p className="text-[11px] font-mono text-slate-500">
          {satellite.product ?? 'MOD13Q1'}
          {satellite.tile ? ` · Tile ${satellite.tile}` : ''}
          {satellite.cell_size_m != null ? ` · ~${satellite.cell_size_m} m` : ''}
          {satellite.ndvi_raw != null ? ` · raw=${satellite.ndvi_raw} (×${satellite.ndvi_scale_factor ?? 0.0001})` : ''}
          {satellite.pixel_reliability_label ? ` · reliability=${satellite.pixel_reliability_label}` : ''}
          {satellite.quality_label ? ` · qa=${satellite.quality_label}` : ''}
        </p>
        {satellite.source_url && (
          <p className="text-xs text-slate-500">
            <a className="text-blue-700 underline" href={satellite.source_url} target="_blank" rel="noreferrer">
              {satellite.source ?? 'ORNL DAAC MODIS'}
            </a>
          </p>
        )}
      </>}
    </Card>
  );
};

export const GeoShieldView: React.FC = () => {
  const { selectedLocation, setSelectedLocation, activeLocationData, backendReconnectVersion } = useApp();
  const effectiveLocation = selectedLocation === 'all' ? 'gorakhpur' : selectedLocation;

  const [activeTab, setActiveTab] = useState<GeoShieldTab>('status');
  const [reloadNonce, setReloadNonce] = useState(0);

  const [statusData, setStatusData] = useState<GeoShieldStatusResponse | null>(null);
  const [providersData, setProvidersData] = useState<GeoShieldProviderCapabilitiesResponse | null>(null);
  const [alertsData, setAlertsData] = useState<OfficialAlertsFeedResponse | null>(null);
  const [alertsScope, setAlertsScope] = useState<'district_or_state' | 'all_india'>('district_or_state');
  const [provenanceData, setProvenanceData] = useState<GeoShieldProvenanceAuditReport | null>(null);
  const [floodData, setFloodData] = useState<GeoShieldFloodReport | null>(null);
  const [droughtData, setDroughtData] = useState<GeoShieldDroughtReport | null>(null);
  const [gisData, setGisData] = useState<GeoShieldGisCatalogReport | null>(null);
  const [impactData, setImpactData] = useState<GeoShieldHumanImpactAssessment | null>(null);
  const [evacuationData, setEvacuationData] = useState<GeoShieldEvacuationPlanResult | null>(null);

  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [originNodeInput, setOriginNodeInput] = useState('');
  const [appliedOriginNodeId, setAppliedOriginNodeId] = useState('');

  // Local communication draft state (draft-only; external dispatch disabled)
  const [draftHazard, setDraftHazard] = useState<'flood' | 'drought'>(
    effectiveLocation === 'mahoba' ? 'drought' : 'flood'
  );
  const [draftAudience, setDraftAudience] = useState<'district_officer' | 'community_summary' | 'press_note'>('district_officer');
  const [draftLanguage, setDraftLanguage] = useState<'en' | 'hi'>('en');
  const [draftMode, setDraftMode] = useState<'verified' | 'demo' | 'live'>('verified');
  const [draftResult, setDraftResult] = useState<GeoShieldCommunicationDraft | null>(null);
  const [isDraftLoading, setIsDraftLoading] = useState(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [translationResult, setTranslationResult] = useState<GeoShieldTranslationResult | null>(null);
  const [isTranslating, setIsTranslating] = useState(false);
  const [speechState, setSpeechState] = useState<'idle' | 'playing' | 'paused' | 'unsupported'>('idle');
  const [outboxRecords, setOutboxRecords] = useState<GeoShieldOutboxRecord[]>([]);
  const [outboxError, setOutboxError] = useState<string | null>(null);
  const [isOutboxLoading, setIsOutboxLoading] = useState(false);
  const [reviewerName, setReviewerName] = useState('');
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [outboxBusyId, setOutboxBusyId] = useState<string | null>(null);
  const [replayData, setReplayData] = useState<HistoricalReplayReport | null>(null);
  const [isReplayLoading, setIsReplayLoading] = useState(false);
  const [replayError, setReplayError] = useState<string | null>(null);
  const draftRequestIdRef = useRef(0);

  const stopSpeech = () => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window && window.speechSynthesis) {
      window.speechSynthesis.cancel();
      setSpeechState('idle');
    }
  };

  useEffect(() => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window) || !window.speechSynthesis) {
      setSpeechState('unsupported');
    }
    return () => {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window && window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  const loadOutbox = async (locId: string) => {
    setIsOutboxLoading(true);
    setOutboxError(null);
    try {
      const rows = await apiService.fetchGeoShieldOutbox(locId);
      setOutboxRecords(rows);
    } catch (err: any) {
      setOutboxError(err?.message || 'Unable to load local notification outbox.');
    } finally {
      setIsOutboxLoading(false);
    }
  };

  // Changing district clears district-scoped tab payloads and invalidates any in-flight draft.
  useEffect(() => {
    stopSpeech();
    setFloodData(null);
    setDroughtData(null);
    setAlertsData(null);
    setReplayData(null);
    setReplayError(null);
    setImpactData(null);
    setEvacuationData(null);
    setOriginNodeInput('');
    setAppliedOriginNodeId('');
    setDraftHazard(effectiveLocation === 'mahoba' ? 'drought' : 'flood');
    draftRequestIdRef.current += 1;
    setDraftResult(null);
    setTranslationResult(null);
    setDraftError(null);
    setIsDraftLoading(false);
    setIsTranslating(false);
  }, [effectiveLocation]);

  // Changing any draft setting invalidates any in-flight draft and clears stale output.
  useEffect(() => {
    stopSpeech();
    draftRequestIdRef.current += 1;
    setDraftResult(null);
    setTranslationResult(null);
    setDraftError(null);
    setIsDraftLoading(false);
    setIsTranslating(false);
  }, [draftHazard, draftAudience, draftLanguage, draftMode]);

  useEffect(() => {
    if (activeTab === 'drafts') {
      setIsLoading(false);
      setErrorMsg(null);
      loadOutbox(effectiveLocation);
      return;
    }

    if (activeTab === 'coming_soon') {
      setIsLoading(false);
      setErrorMsg(null);
      return;
    }

    let isCurrent = true;
    setIsLoading(true);
    setErrorMsg(null);
    if (activeTab === 'hazards') {
      setFloodData(null);
      setDroughtData(null);
    } else if (activeTab === 'alerts') {
      setAlertsData(null);
    } else if (activeTab === 'impact') {
      setImpactData(null);
    } else if (activeTab === 'evacuation') {
      setEvacuationData(null);
    }

    const run = async () => {
      try {
        if (activeTab === 'status') {
          const data = await apiService.fetchGeoShieldStatus();
          if (isCurrent) setStatusData(data);
          try {
            const prov = await apiService.fetchGeoShieldProviders();
            if (isCurrent) setProvidersData(prov);
          } catch {
            if (isCurrent) setProvidersData(null);
          }
        } else if (activeTab === 'alerts') {
          const data = await apiService.fetchGeoShieldOfficialAlerts(effectiveLocation, alertsScope);
          if (isCurrent) setAlertsData(data);
        } else if (activeTab === 'provenance') {
          const data = await apiService.fetchGeoShieldProvenance();
          if (isCurrent) setProvenanceData(data);
        } else if (activeTab === 'hazards') {
          const [f, d] = await Promise.all([
            apiService.fetchGeoShieldFlood(effectiveLocation, 'verified'),
            apiService.fetchGeoShieldDrought(effectiveLocation, 'verified'),
          ]);
          if (isCurrent) {
            setFloodData(f);
            setDroughtData(d);
          }
        } else if (activeTab === 'gis') {
          const data = await apiService.fetchGeoShieldGisLayers();
          if (isCurrent) setGisData(data);
        } else if (activeTab === 'impact') {
          const hazard = effectiveLocation === 'mahoba' ? 'drought' : 'flood';
          const data = await apiService.fetchGeoShieldImpact(effectiveLocation, hazard);
          if (isCurrent) setImpactData(data);
        } else if (activeTab === 'evacuation') {
          const data = await apiService.fetchGeoShieldEvacuation(
            effectiveLocation,
            appliedOriginNodeId || undefined
          );
          if (isCurrent) setEvacuationData(data);
        }
      } catch (err: any) {
        if (isCurrent) {
          setErrorMsg(err?.message || 'Unable to load GeoShield data from backend.');
        }
      } finally {
        if (isCurrent) setIsLoading(false);
      }
    };

    run();
    return () => {
      isCurrent = false;
    };
  }, [activeTab, effectiveLocation, reloadNonce, appliedOriginNodeId, alertsScope, backendReconnectVersion]);

  const handleGenerateDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    stopSpeech();
    const requestId = draftRequestIdRef.current + 1;
    draftRequestIdRef.current = requestId;
    setIsDraftLoading(true);
    setDraftError(null);
    setDraftResult(null);
    setTranslationResult(null);
    try {
      const draft = await apiService.createGeoShieldCommunicationDraft({
        location_id: effectiveLocation,
        hazard: draftHazard,
        audience: draftAudience,
        language: draftLanguage,
        mode: draftMode,
      });
      if (requestId === draftRequestIdRef.current) {
        setDraftResult(draft);
        loadOutbox(effectiveLocation);
      }
    } catch (err: any) {
      if (requestId === draftRequestIdRef.current) {
        setDraftError(err?.message || 'Failed to generate local communication draft.');
      }
    } finally {
      if (requestId === draftRequestIdRef.current) {
        setIsDraftLoading(false);
      }
    }
  };

  const handleTranslateDraft = async () => {
    if (!draftResult) return;
    const requestId = draftRequestIdRef.current;
    const srcLang: 'en' | 'hi' = draftResult.language === 'hi' ? 'hi' : 'en';
    const tgtLang: 'en' | 'hi' = srcLang === 'en' ? 'hi' : 'en';
    setIsTranslating(true);
    setDraftError(null);
    try {
      const res = await apiService.translateGeoShieldDraft({
        text: draftResult.body,
        source_language: srcLang,
        target_language: tgtLang,
      });
      if (requestId === draftRequestIdRef.current) {
        setTranslationResult(res);
      }
    } catch (err: any) {
      if (requestId === draftRequestIdRef.current) {
        setDraftError(err?.message || 'Translation fallback failed.');
      }
    } finally {
      if (requestId === draftRequestIdRef.current) {
        setIsTranslating(false);
      }
    }
  };

  const handleSpeak = (text: string, lang: string) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') {
      setSpeechState('unsupported');
      return;
    }
    const synth = window.speechSynthesis;
    if (speechState === 'paused') {
      synth.resume();
      setSpeechState('playing');
      return;
    }
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = lang === 'hi' ? 'hi-IN' : 'en-IN';
    utterance.rate = 0.95;
    utterance.onend = () => setSpeechState('idle');
    utterance.onerror = () => setSpeechState('idle');
    synth.speak(utterance);
    setSpeechState('playing');
  };

  const handlePauseSpeech = () => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window && window.speechSynthesis) {
      window.speechSynthesis.pause();
      setSpeechState('paused');
    }
  };

  const handleReviewOutbox = async (draftId: string, decision: 'approved' | 'rejected') => {
    if (!reviewerName.trim()) {
      setOutboxError('Enter a reviewer name before approving or rejecting a draft.');
      return;
    }
    setOutboxBusyId(draftId);
    setOutboxError(null);
    try {
      await apiService.reviewGeoShieldOutbox(draftId, {
        decision,
        reviewer_name: reviewerName.trim(),
        note: reviewNotes[draftId] || undefined,
      });
      await loadOutbox(effectiveLocation);
    } catch (err: any) {
      setOutboxError(err?.message || 'Failed to record human review decision.');
    } finally {
      setOutboxBusyId(null);
    }
  };

  const handleSimulateDelivery = async (draftId: string) => {
    setOutboxBusyId(draftId);
    setOutboxError(null);
    try {
      await apiService.simulateGeoShieldDelivery(draftId);
      await loadOutbox(effectiveLocation);
    } catch (err: any) {
      setOutboxError(err?.message || 'Failed to record simulated local delivery.');
    } finally {
      setOutboxBusyId(null);
    }
  };

  const outboxBadgeClass = (status: string) => {
    if (status === 'simulated_delivered') return 'bg-sky-50 text-sky-800 border-sky-200';
    if (status === 'approved') return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    if (status === 'rejected') return 'bg-rose-50 text-rose-700 border-rose-200';
    return 'bg-amber-50 text-amber-800 border-amber-200';
  };

  const providerBadgeClass = (status: string) => {
    if (status === 'local_ready') return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    if (status === 'fallback_local' || status === 'benchmark_only') return 'bg-sky-50 text-sky-700 border-sky-200';
    if (status === 'simulated_local') return 'bg-purple-50 text-purple-800 border-purple-200';
    return 'bg-amber-50 text-amber-800 border-amber-200';
  };

  const phaseBadgeClass = (status: string) => {
    if (status === 'completed') return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    if (status === 'foundation_only') return 'bg-sky-50 text-sky-700 border-sky-200';
    return 'bg-amber-50 text-amber-800 border-amber-200';
  };

  return (
    <div className="space-y-6">
      {/* Honesty Notice Banner */}
      <div className="p-3.5 rounded-2xl bg-blue-50 border border-blue-200 text-xs text-blue-900 flex items-start space-x-3 shadow-sm">
        <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
        <div className="leading-relaxed">
          <strong className="text-slate-900">GeoShield Foundation Console:</strong> Displays verified backend readiness,
          local artifact provenance, and explicit data-gap disclosures for <strong>{activeLocationData.name}</strong>.
          Unavailable datasets (river gauges, census exposure, shelter registries, road routing) are never fabricated,
          and external alert dispatch is disabled.
        </div>
      </div>

      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-2 border-b border-slate-200">
        <div>
          <div className="flex items-center space-x-2">
            <span className="text-xs font-bold uppercase tracking-wider text-sky-700 bg-sky-100 px-2 py-0.5 rounded border border-sky-200">
              GeoShield Foundations
            </span>
            <span className="text-xs text-slate-500 font-mono">District: {effectiveLocation}</span>
          </div>
          <h1 className="text-2xl lg:text-3xl font-extrabold text-slate-900 mt-1">
            GeoShield Reliability & Readiness
          </h1>
          <p className="text-xs lg:text-sm text-slate-600">
            Status, dataset provenance, honest hazard gaps, GIS inventory, impact/evacuation unavailability, and local-only drafts.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <select
            aria-label="GeoShield district selector"
            value={effectiveLocation}
            onChange={(e) => setSelectedLocation(e.target.value)}
            className="bg-white border border-slate-200 text-xs font-semibold text-slate-800 rounded-xl px-3 py-2 shadow-sm focus:outline-none focus:border-blue-500"
          >
            <option value="gorakhpur">Gorakhpur (Flood Pilot)</option>
            <option value="mahoba">Mahoba (Drought Pilot)</option>
            <option value="lucknow">Lucknow (Candidate)</option>
            {effectiveLocation !== 'gorakhpur' && effectiveLocation !== 'mahoba' && effectiveLocation !== 'lucknow' && (
              <option value={effectiveLocation}>{activeLocationData.name} (Selected)</option>
            )}
          </select>
          {activeTab !== 'drafts' && (
            <button
              type="button"
              onClick={() => setReloadNonce((n) => n + 1)}
              className="flex items-center space-x-1.5 px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 shadow-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 border-b border-slate-200 text-xs">
        {TAB_ITEMS.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center space-x-1.5 px-3.5 py-2.5 font-semibold border-b-2 transition-all ${
                active
                  ? 'border-blue-600 text-blue-700 bg-blue-50/60'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Content */}
      {isLoading && <LoadingPanel label={`Loading ${activeTab} data…`} />}
      {!isLoading && errorMsg && (
        <ErrorBanner message={errorMsg} onRetry={() => setReloadNonce((n) => n + 1)} />
      )}

      {!isLoading && !errorMsg && activeTab === 'status' && statusData && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Card className="p-4">
              <span className="text-xs text-slate-500 font-medium">Completed Foundations</span>
              <div className="mt-1 text-2xl font-black text-emerald-700">
                {statusData.phases.filter((p) => p.status === 'completed').length}
              </div>
            </Card>
            <Card className="p-4">
              <span className="text-xs text-slate-500 font-medium">Foundation Only (Data Gaps)</span>
              <div className="mt-1 text-2xl font-black text-sky-700">
                {statusData.phases.filter((p) => p.status === 'foundation_only').length}
              </div>
            </Card>
            <Card className="p-4">
              <span className="text-xs text-slate-500 font-medium">External Dispatch</span>
              <div className="mt-1 text-lg font-black text-slate-900">
                {statusData.external_dispatch_enabled ? 'Enabled' : 'Disabled (Local Drafts Only)'}
              </div>
            </Card>
          </div>

          <Card className="p-4 overflow-x-auto">
            <h3 className="text-sm font-bold text-slate-900 pb-3 border-b border-slate-100">
              Implementation Roadmap Status
            </h3>
            <table className="w-full text-left text-xs mt-2">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                  <th className="py-2 px-3">Phase</th>
                  <th className="py-2 px-3">Capability</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3">Notes & Gaps</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {statusData.phases.map((item) => (
                  <tr key={item.phase}>
                    <td className="py-2.5 px-3 font-mono font-bold text-slate-900">{item.phase}</td>
                    <td className="py-2.5 px-3 font-semibold text-slate-900">{item.title}</td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${phaseBadgeClass(item.status)}`}>
                        {item.status.replace(/_/g, ' ')}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-600">{item.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          {providersData && providersData.providers.length > 0 && (
            <Card className="p-4 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <h3 className="text-sm font-bold text-slate-900">
                  Provider-Independent Domain Interfaces
                </h3>
                <span className="text-[11px] font-mono text-slate-500">
                  Paid Services: {providersData.paid_services_enabled ? 'Enabled' : 'Disabled'} • External Dispatch: {providersData.external_dispatch_enabled ? 'Enabled' : 'Disabled'}
                </span>
              </div>
              <table className="w-full text-left text-xs mt-2">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                    <th className="py-2 px-3">Domain / Protocol</th>
                    <th className="py-2 px-3">Active Adapter</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3">Notes & External Dependencies</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {providersData.providers.map((prov) => (
                    <tr key={prov.domain}>
                      <td className="py-2 px-3">
                        <div className="font-semibold text-slate-900">{prov.domain.replace(/_/g, ' ')}</div>
                        <div className="font-mono text-[10px] text-slate-500">{prov.protocol}</div>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-700">{prov.provider_name}</td>
                      <td className="py-2 px-3">
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${providerBadgeClass(prov.status)}`}>
                          {prov.status.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-600">
                        <div>{prov.notes}</div>
                        {prov.external_dependency && (
                          <div className="text-[10px] text-amber-800 mt-0.5">
                            Dependency: {prov.external_dependency}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}

      {!isLoading && !errorMsg && activeTab === 'alerts' && alertsData && (
        <div className="space-y-4">
          <div className="p-3.5 rounded-2xl bg-sky-50 border border-sky-200 text-xs text-sky-900 space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <strong>Incoming Official Public Alerts — {alertsData.source_name}</strong>
              <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${
                alertsData.feed_status === 'live'
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : alertsData.feed_status === 'no_active_alerts'
                    ? 'bg-slate-100 text-slate-700 border-slate-300'
                    : 'bg-amber-100 text-amber-800 border-amber-200'
              }`}>
                {alertsData.feed_status.replace(/_/g, ' ')}
              </span>
            </div>
            <p>{alertsData.disclaimer}</p>
            <div className="font-mono text-[11px] flex flex-wrap gap-x-4 gap-y-1 pt-1">
              <span>Last checked: {alertsData.last_checked_at}</span>
              <span>Active: {alertsData.active_count}</span>
              <span>Expired: {alertsData.expired_count}</span>
              <span>Total in feed: {alertsData.total_feed_items}</span>
              <a className="text-blue-700 underline" href={alertsData.source_url} target="_blank" rel="noreferrer">
                Feed URL
              </a>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-xl border border-slate-200 bg-white p-0.5 text-xs">
              {([
                { id: 'district_or_state', label: `${activeLocationData.name} / UP` },
                { id: 'all_india', label: 'All India' },
              ] as const).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setAlertsScope(opt.id)}
                  className={`px-3 py-1.5 rounded-lg font-semibold transition ${
                    alertsScope === opt.id ? 'bg-blue-600 text-white' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <span className="text-[11px] text-slate-500">
              Official incoming CAP alerts (distinct from model estimates & local simulated outbox)
            </span>
          </div>

          {alertsData.feed_status === 'unavailable' && (
            <Card className="p-4 text-xs text-amber-900 bg-amber-50 border-amber-200 space-y-1">
              <div className="font-bold">Official NDMA SACHET Feed Unavailable</div>
              <p>
                Unable to retrieve public alerts right now. No alerts have been invented.
                {alertsData.error_detail ? ` Reason: ${alertsData.error_detail}` : ''}
              </p>
              <a className="text-blue-700 underline font-semibold" href={alertsData.portal_url} target="_blank" rel="noreferrer">
                Open NDMA SACHET Portal directly
              </a>
            </Card>
          )}

          {alertsData.feed_status !== 'unavailable' && alertsData.alerts.length === 0 && (
            <Card className="p-4 text-xs text-slate-600">
              No matching official SACHET alerts found in the current snapshot for{' '}
              <strong>{alertsScope === 'all_india' ? 'All India' : `${activeLocationData.name} / Uttar Pradesh`}</strong>.
            </Card>
          )}

          {alertsData.alerts.length > 0 && (
            <div className="space-y-3">
              {alertsData.alerts.map((al) => (
                <Card key={al.identifier} className="p-4 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-bold text-slate-900 text-sm">
                      {al.event ?? 'Public Weather / Disaster Alert'}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200 text-[10px] font-bold uppercase">
                        Official Incoming
                      </span>
                      {al.severity && (
                        <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-200 text-[10px] font-bold uppercase">
                          {al.severity}
                        </span>
                      )}
                      {al.is_expired === true && (
                        <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-700 border border-slate-300 text-[10px] font-bold uppercase">
                          Expired
                        </span>
                      )}
                      {al.is_expired === false && (
                        <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold uppercase">
                          Active
                        </span>
                      )}
                    </div>
                  </div>
                  {al.headline && <p className="text-slate-800 leading-relaxed">{al.headline}</p>}
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-[11px] text-slate-600 bg-slate-50 border border-slate-200 rounded-xl p-2.5">
                    <div><strong>Authority:</strong> {al.issuing_authority ?? 'Unavailable'}</div>
                    <div><strong>Area:</strong> {al.area_desc ?? 'Unavailable'}</div>
                    <div><strong>Language:</strong> {al.language ?? 'Unavailable'}</div>
                    <div><strong>Sent:</strong> {al.sent_at ?? 'Unavailable'}</div>
                    <div><strong>Effective:</strong> {al.effective_at ?? 'Unavailable'}</div>
                    <div><strong>Expires:</strong> {al.expires_at ?? 'Unavailable'}</div>
                  </div>
                  {al.instructions && (
                    <div className="text-[11px] text-slate-800">
                      <strong>Instructions:</strong> {al.instructions}
                    </div>
                  )}
                  <div className="text-[10px] font-mono text-slate-500 flex flex-wrap items-center gap-3">
                    <span>ID: {al.identifier}</span>
                    {!al.detail_parsed && <span>(Index summary only — CAP detail unavailable)</span>}
                    <a className="text-blue-700 underline" href={al.source_url} target="_blank" rel="noreferrer">
                      Source CAP XML
                    </a>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {!isLoading && !errorMsg && activeTab === 'provenance' && provenanceData && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Card className="p-4">
              <span className="text-xs text-slate-500 font-medium">Local CSV Artifacts</span>
              <div className="mt-1 text-2xl font-black text-slate-900">{provenanceData.datasets.length}</div>
            </Card>
            <Card className="p-4">
              <span className="text-xs text-slate-500 font-medium">Registered Sources</span>
              <div className="mt-1 text-2xl font-black text-blue-700">{provenanceData.registered_sources_count}</div>
            </Card>
            <Card className="p-4">
              <span className="text-xs text-slate-500 font-medium">Live External Ingestion</span>
              <div className="mt-1 text-lg font-black text-slate-900">
                {provenanceData.live_data_enabled ? 'Enabled' : 'Disabled'}
              </div>
            </Card>
          </div>

          <Card className="p-4 overflow-x-auto">
            <h3 className="text-sm font-bold text-slate-900 pb-3 border-b border-slate-100">
              On-Disk Dataset Integrity & Freshness Audit
            </h3>
            <table className="w-full text-left text-xs mt-2">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                  <th className="py-2 px-3">File</th>
                  <th className="py-2 px-3">Role</th>
                  <th className="py-2 px-3">Rows / Missing</th>
                  <th className="py-2 px-3">Extent</th>
                  <th className="py-2 px-3">SHA-256</th>
                  <th className="py-2 px-3">Freshness</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {provenanceData.datasets.map((ds) => (
                  <tr key={ds.filename}>
                    <td className="py-2.5 px-3 font-mono font-semibold text-slate-900">{ds.filename}</td>
                    <td className="py-2.5 px-3 text-slate-600">{ds.data_role}</td>
                    <td className="py-2.5 px-3 font-mono">
                      {ds.row_count ?? '—'} / {ds.missing_rainfall_count ?? '—'}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-600">
                      {ds.date_start && ds.date_end ? `${ds.date_start} → ${ds.date_end}` : 'Unavailable'}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-500">{ds.sha256_prefix || '—'}</td>
                    <td className="py-2.5 px-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          ds.is_stale
                            ? 'bg-amber-50 text-amber-800 border border-amber-200'
                            : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        }`}
                      >
                        {ds.is_stale ? 'Stale' : 'Fresh'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card className="p-4 space-y-1.5">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">Provenance Limitations</h4>
            <ul className="list-disc list-inside text-xs text-slate-700 space-y-1">
              {provenanceData.limitations.map((lim, i) => (
                <li key={i}>{lim}</li>
              ))}
            </ul>
          </Card>

          {providersData && providersData.providers.length > 0 && (
            <Card className="p-4 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <h3 className="text-sm font-bold text-slate-900">
                  Provider-Independent Domain Interfaces
                </h3>
                <span className="text-[11px] font-mono text-slate-500">
                  Paid Services: {providersData.paid_services_enabled ? 'Enabled' : 'Disabled'} • External Dispatch: {providersData.external_dispatch_enabled ? 'Enabled' : 'Disabled'}
                </span>
              </div>
              <table className="w-full text-left text-xs mt-2">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                    <th className="py-2 px-3">Domain / Protocol</th>
                    <th className="py-2 px-3">Active Adapter</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3">Notes & External Dependencies</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {providersData.providers.map((prov) => (
                    <tr key={prov.domain}>
                      <td className="py-2 px-3">
                        <div className="font-semibold text-slate-900">{prov.domain.replace(/_/g, ' ')}</div>
                        <div className="font-mono text-[10px] text-slate-500">{prov.protocol}</div>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-700">{prov.provider_name}</td>
                      <td className="py-2 px-3">
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${providerBadgeClass(prov.status)}`}>
                          {prov.status.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-600">
                        <div>{prov.notes}</div>
                        {prov.external_dependency && (
                          <div className="text-[10px] text-amber-800 mt-0.5">
                            Dependency: {prov.external_dependency}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}

      {!isLoading && !errorMsg && activeTab === 'hazards' && (floodData || droughtData) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {floodData && (
            <Card variant="flood" className="p-4 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                  <Droplets className="w-4 h-4 text-blue-600" />
                  <span>Flood Intelligence — {floodData.assessment.location.name}</span>
                </h3>
                <Badge
                  label={floodData.assessment.risk_level.toUpperCase()}
                  riskLevel={
                    floodData.assessment.risk_level === 'high' ||
                    floodData.assessment.risk_level === 'moderate' ||
                    floodData.assessment.risk_level === 'low'
                      ? floodData.assessment.risk_level
                      : 'nodata'
                  }
                  dot
                />
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">Meteorological Loading</div>
                  <div className="font-bold text-slate-900">
                    {floodData.meteorological_loading_available ? 'Available' : 'Unavailable'}
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200">
                  <div className="text-amber-800">Hydrological Inundation</div>
                  <div className="font-bold text-amber-900">
                    {floodData.hydrological_inundation_available ? 'Available' : 'Unavailable'}
                  </div>
                </div>
              </div>
              <div className="text-xs text-slate-600">
                Completeness: <span className="font-mono font-semibold text-slate-900">{floodData.data_completeness}</span>
              </div>
              <GapList title="Missing Hydrological Inputs" gaps={floodData.missing_inputs} />
            </Card>
          )}

          {droughtData && (
            <Card variant="drought" className="p-4 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                  <SunMedium className="w-4 h-4 text-amber-600" />
                  <span>Drought Intelligence — {droughtData.assessment.location.name}</span>
                </h3>
                <Badge
                  label={droughtData.assessment.risk_level.toUpperCase()}
                  riskLevel={
                    droughtData.assessment.risk_level === 'high' ||
                    droughtData.assessment.risk_level === 'moderate' ||
                    droughtData.assessment.risk_level === 'low'
                      ? droughtData.assessment.risk_level
                      : 'nodata'
                  }
                  dot
                />
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">Meteorological Deficit</div>
                  <div className="font-bold text-slate-900">
                    {droughtData.meteorological_deficit_available ? 'Available' : 'Unavailable'}
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200">
                  <div className="text-amber-800">Agricultural Drought</div>
                  <div className="font-bold text-amber-900">
                    {droughtData.agricultural_drought_confirmed ? 'Confirmed' : 'Not Confirmed'}
                  </div>
                </div>
              </div>
              <div className="text-xs text-slate-600">
                Completeness: <span className="font-mono font-semibold text-slate-900">{droughtData.data_completeness}</span>
              </div>
              <GapList title="Missing Agronomic & Groundwater Inputs" gaps={droughtData.missing_inputs} />
            </Card>
          )}
        </div>
      )}

      {!isLoading && !errorMsg && activeTab === 'gis' && gisData && (
        <div className="space-y-4">
          {gisData.validation_errors && gisData.validation_errors.length > 0 && (
            <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 space-y-1">
              <div className="font-bold">Local Layer Validation Errors</div>
              {gisData.validation_errors.map((err, i) => (
                <div key={i}>• {err}</div>
              ))}
            </div>
          )}

          <Card className="p-4 overflow-x-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="text-sm font-bold text-slate-900">Verified Local GeoJSON Boundary Layers</h3>
              <span className="text-xs font-mono text-slate-500">CRS: {gisData.crs}</span>
            </div>
            <table className="w-full text-left text-xs mt-2">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                  <th className="py-2 px-3">Layer ID</th>
                  <th className="py-2 px-3">Role / License</th>
                  <th className="py-2 px-3">File</th>
                  <th className="py-2 px-3">Features</th>
                  <th className="py-2 px-3">Geometry</th>
                  <th className="py-2 px-3">Bounding Box (WGS84)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {[...gisData.boundary_layers, ...(gisData.local_input_layers ?? [])].map((layer) => (
                  <tr key={layer.layer_id}>
                    <td className="py-2.5 px-3 font-semibold text-slate-900">
                      <div>{layer.layer_id}</div>
                      {layer.retrieved_at && (
                        <div className="text-[10px] font-mono font-normal text-slate-500">
                          Retrieved: {layer.retrieved_at.slice(0, 10)}
                        </div>
                      )}
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border ${
                        layer.layer_role === 'informational_osm'
                          ? 'bg-amber-50 text-amber-800 border-amber-200'
                          : layer.layer_role === 'modeled_population'
                            ? 'bg-sky-50 text-sky-700 border-sky-200'
                            : 'bg-slate-50 text-slate-700 border-slate-200'
                      }`}>
                        {(layer.layer_role ?? 'boundary').replace(/_/g, ' ')}
                      </span>
                      {layer.license && (
                        <div className="text-[10px] text-slate-500 mt-0.5">{layer.license}</div>
                      )}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-600">{layer.filename}</td>
                    <td className="py-2.5 px-3 font-mono">{layer.feature_count}</td>
                    <td className="py-2.5 px-3">{layer.geometry_types.join(', ')}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-600">
                      {layer.bbox
                        ? `[${layer.bbox.min_lng}, ${layer.bbox.min_lat}, ${layer.bbox.max_lng}, ${layer.bbox.max_lat}]`
                        : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {(gisData.local_input_layers ?? []).some((l) => l.coverage_limitation || l.attribution) && (
              <div className="mt-3 p-3 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900 space-y-1.5">
                <div className="font-bold">Informational Layer Attribution & Coverage Limitations</div>
                {(gisData.local_input_layers ?? [])
                  .filter((l) => l.coverage_limitation || l.attribution)
                  .map((l) => (
                    <div key={`${l.layer_id}-lim`}>
                      <strong>{l.layer_id}</strong>
                      {l.attribution ? ` — ${l.attribution}` : ''}
                      {l.coverage_limitation ? `: ${l.coverage_limitation}` : ''}
                    </div>
                  ))}
              </div>
            )}
            <p className="mt-3 text-[11px] text-slate-500">{gisData.disclaimer}</p>
          </Card>

          <Card className="p-4">
            <GapList title="Missing Geospatial Layers" gaps={gisData.missing_layers} />
          </Card>

          {providersData && providersData.providers.length > 0 && (
            <Card className="p-4 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <h3 className="text-sm font-bold text-slate-900">
                  Provider-Independent Domain Interfaces
                </h3>
                <span className="text-[11px] font-mono text-slate-500">
                  Paid Services: {providersData.paid_services_enabled ? 'Enabled' : 'Disabled'} • External Dispatch: {providersData.external_dispatch_enabled ? 'Enabled' : 'Disabled'}
                </span>
              </div>
              <table className="w-full text-left text-xs mt-2">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                    <th className="py-2 px-3">Domain / Protocol</th>
                    <th className="py-2 px-3">Active Adapter</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3">Notes & External Dependencies</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {providersData.providers.map((prov) => (
                    <tr key={prov.domain}>
                      <td className="py-2 px-3">
                        <div className="font-semibold text-slate-900">{prov.domain.replace(/_/g, ' ')}</div>
                        <div className="font-mono text-[10px] text-slate-500">{prov.protocol}</div>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-700">{prov.provider_name}</td>
                      <td className="py-2 px-3">
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${providerBadgeClass(prov.status)}`}>
                          {prov.status.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-600">
                        <div>{prov.notes}</div>
                        {prov.external_dependency && (
                          <div className="text-[10px] text-amber-800 mt-0.5">
                            Dependency: {prov.external_dependency}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}

      {!isLoading && !errorMsg && activeTab === 'hazards' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <RealDataPanel location={effectiveLocation} kind="hydrology" />
            <RealDataPanel location={effectiveLocation} kind="soil" />
            <RealDataPanel location={effectiveLocation} kind="satellite" />
          </div>

          <Card className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Historical Assessment Replay (Not Independent Validation)
                </h3>
                <p className="text-[11px] text-slate-500">
                  Checks internal determinism and zero future-data leakage on cached meteorological records. No observed flood/drought event labels or skill metrics are fabricated.
                </p>
              </div>
              <div className="flex items-center gap-2">
                {(['flood', 'drought'] as const).map((hz) => (
                  <button
                    key={hz}
                    type="button"
                    disabled={isReplayLoading}
                    onClick={async () => {
                      const targetLoc = effectiveLocation;
                      setIsReplayLoading(true);
                      setReplayError(null);
                      try {
                        const rep = await apiService.fetchGeoShieldReplay(targetLoc, hz);
                        setReplayData(rep);
                      } catch (err: any) {
                        setReplayError(err?.message || 'Replay request failed.');
                      } finally {
                        setIsReplayLoading(false);
                      }
                    }}
                    className="px-3 py-1.5 rounded-lg bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-800 hover:bg-slate-200 disabled:opacity-60"
                  >
                    {isReplayLoading ? 'Running…' : `Replay ${hz === 'flood' ? 'Flood' : 'Drought'}`}
                  </button>
                ))}
              </div>
            </div>

            {replayError && <ErrorBanner message={replayError} />}
            {replayData && (
              <div className="space-y-2 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold uppercase">
                    Future Leakage: {replayData.any_future_leakage_detected ? 'DETECTED' : 'None'}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200 text-[10px] font-bold uppercase">
                    Independent Validation: Unavailable
                  </span>
                </div>
                <p className="text-[11px] text-amber-900 bg-amber-50 border border-amber-200 rounded-lg p-2">
                  {replayData.validation_boundary_note}
                </p>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                        <th className="py-1.5 px-2">As-Of Date</th>
                        <th className="py-1.5 px-2">Risk Level</th>
                        <th className="py-1.5 px-2">Completeness</th>
                        <th className="py-1.5 px-2">Latest Obs Used</th>
                        <th className="py-1.5 px-2">Leakage</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {replayData.replays.map((row) => (
                        <tr key={row.as_of_date}>
                          <td className="py-1.5 px-2 font-mono">{row.as_of_date}</td>
                          <td className="py-1.5 px-2 font-semibold uppercase">{row.risk_level}</td>
                          <td className="py-1.5 px-2 font-mono">{row.data_completeness}</td>
                          <td className="py-1.5 px-2 font-mono">{row.latest_observation_used ?? '—'}</td>
                          <td className="py-1.5 px-2">{row.future_leakage_detected ? 'YES' : 'No'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Card>
        </div>
      )}

      {!isLoading && !errorMsg && activeTab === 'impact' && impactData && (
        <div className="space-y-4">
          <RealDataPanel location={effectiveLocation} kind="population" />
          <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <strong>Status: {impactData.status.toUpperCase()} ({impactData.data_mode})</strong>
              {impactData.is_synthetic_input && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-purple-100 text-purple-800 border border-purple-200">
                  Synthetic Test Input
                </span>
              )}
              {(impactData.unverified_features_excluded ?? 0) > 0 && (
                <span className="text-[11px] font-mono">
                  Unverified excluded: {impactData.unverified_features_excluded}
                </span>
              )}
            </div>
            <p>{impactData.disclaimer}</p>
          </div>

          {impactData.validation_errors && impactData.validation_errors.length > 0 && (
            <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 space-y-1">
              <div className="font-bold">Validation Errors</div>
              {impactData.validation_errors.map((err, i) => (
                <div key={i}>• {err}</div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {[
              { label: 'Affected Population', value: impactData.affected_population },
              { label: 'Exposed Households', value: impactData.exposed_households },
              { label: 'Exposed Hospitals', value: impactData.exposed_hospitals },
              { label: 'Exposed Schools', value: impactData.exposed_schools },
              { label: 'Exposed Roads (km)', value: impactData.exposed_roads_km },
              { label: 'Exposed Cropland (ha)', value: impactData.exposed_cropland_ha },
            ].map((item) => (
              <Card key={item.label} className="p-4">
                <span className="text-xs text-slate-500 font-medium">{item.label}</span>
                <div className={`mt-1 text-xl font-black ${item.value === null || item.value === undefined ? 'text-slate-400' : 'text-slate-900'}`}>
                  {item.value === null || item.value === undefined ? 'Unavailable' : item.value.toLocaleString()}
                </div>
              </Card>
            ))}
          </div>

          <Card className="p-4">
            <GapList title="Missing Exposure Datasets" gaps={impactData.missing_datasets} />
          </Card>

          {providersData && providersData.providers.length > 0 && (
            <Card className="p-4 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <h3 className="text-sm font-bold text-slate-900">
                  Provider-Independent Domain Interfaces
                </h3>
                <span className="text-[11px] font-mono text-slate-500">
                  Paid Services: {providersData.paid_services_enabled ? 'Enabled' : 'Disabled'} • External Dispatch: {providersData.external_dispatch_enabled ? 'Enabled' : 'Disabled'}
                </span>
              </div>
              <table className="w-full text-left text-xs mt-2">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                    <th className="py-2 px-3">Domain / Protocol</th>
                    <th className="py-2 px-3">Active Adapter</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3">Notes & External Dependencies</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {providersData.providers.map((prov) => (
                    <tr key={prov.domain}>
                      <td className="py-2 px-3">
                        <div className="font-semibold text-slate-900">{prov.domain.replace(/_/g, ' ')}</div>
                        <div className="font-mono text-[10px] text-slate-500">{prov.protocol}</div>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-700">{prov.provider_name}</td>
                      <td className="py-2 px-3">
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${providerBadgeClass(prov.status)}`}>
                          {prov.status.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-600">
                        <div>{prov.notes}</div>
                        {prov.external_dependency && (
                          <div className="text-[10px] text-amber-800 mt-0.5">
                            Dependency: {prov.external_dependency}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}

      {!isLoading && !errorMsg && activeTab === 'evacuation' && evacuationData && (
        <div className="space-y-4">
          <Card className="p-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setAppliedOriginNodeId(originNodeInput.trim());
                setReloadNonce((n) => n + 1);
              }}
              className="flex flex-wrap items-end gap-3"
            >
              <div className="flex-1 min-w-[200px]">
                <label
                  htmlFor="gs-origin-node"
                  className="block text-[11px] font-bold text-slate-600 mb-1"
                >
                  Origin Graph Node ID (required for candidate routes)
                </label>
                <input
                  id="gs-origin-node"
                  type="text"
                  value={originNodeInput}
                  onChange={(e) => setOriginNodeInput(e.target.value)}
                  placeholder="e.g. origin"
                  className="w-full bg-white border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 focus:outline-none focus:border-blue-500"
                />
              </div>
              <button
                type="submit"
                className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-bold hover:bg-blue-700 transition"
              >
                Query Routes
              </button>
            </form>
          </Card>

          <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <strong>
                Status: {evacuationData.status === 'candidate_available' ? 'CANDIDATE ONLY (NON-OPERATIONAL)' : evacuationData.status.toUpperCase()} ({evacuationData.data_mode})
              </strong>
              <span>• Operational Route: <strong>{evacuationData.is_operational_route ? 'Yes' : 'No'}</strong></span>
              <span>• Live Closures Integrated: <strong>{evacuationData.closures_integrated ? 'Yes' : 'No'}</strong></span>
              {evacuationData.is_synthetic_input && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-purple-100 text-purple-800 border border-purple-200">
                  Synthetic Test Input
                </span>
              )}
            </div>
            <p>{evacuationData.disclaimer}</p>
            <p className="font-semibold">{evacuationData.official_guidance}</p>
            {((evacuationData.excluded_closed_edges ?? 0) > 0 ||
              (evacuationData.excluded_unverified_edges ?? 0) > 0 ||
              (evacuationData.excluded_hazard_edges ?? 0) > 0 ||
              (evacuationData.unverified_shelters_excluded ?? 0) > 0) && (
              <div className="font-mono text-[11px] pt-1">
                Excluded: closed edges={evacuationData.excluded_closed_edges ?? 0}, unverified edges={evacuationData.excluded_unverified_edges ?? 0}, hazard-intersecting edges={evacuationData.excluded_hazard_edges ?? 0}, unverified shelters={evacuationData.unverified_shelters_excluded ?? 0}
              </div>
            )}
          </div>

          {evacuationData.validation_errors && evacuationData.validation_errors.length > 0 && (
            <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 space-y-1">
              <div className="font-bold">Validation & Connectivity Notices</div>
              {evacuationData.validation_errors.map((err, i) => (
                <div key={i}>• {err}</div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card className="p-4 space-y-2">
              <h3 className="text-sm font-bold text-slate-900">Verified Relief Shelters</h3>
              {evacuationData.shelters.length === 0 ? (
                <p className="text-xs text-slate-500">No verified shelter registry records available locally.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {evacuationData.shelters.map((sh) => (
                    <li key={sh.shelter_id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="font-bold text-slate-900">{sh.name}</div>
                      <div className="font-mono text-[11px] text-slate-600">
                        {sh.latitude.toFixed(4)}, {sh.longitude.toFixed(4)} • Capacity: {sh.capacity ?? 'Unknown'}
                      </div>
                      <div className="text-[11px] text-slate-500">Source: {sh.source}</div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card className="p-4 space-y-2">
              <h3 className="text-sm font-bold text-slate-900">Non-Operational Candidate Routes</h3>
              {evacuationData.routes.length === 0 ? (
                <p className="text-xs text-slate-500">No verified evacuation routes available locally.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {evacuationData.routes.map((rt) => (
                    <li key={rt.route_id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="font-bold text-slate-900">
                        {rt.origin_label} → {rt.destination_shelter_id} ({rt.distance_km ?? '—'} km)
                      </div>
                      <div className="font-mono text-[11px] text-slate-600">
                        Nodes: {(rt.path_node_ids ?? []).join(' → ')}
                      </div>
                      <div className="text-[11px] text-amber-800 font-semibold">
                        Candidate only • Not verified as safe or official
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          <Card className="p-4">
            <GapList title="Missing Evacuation & Routing Inputs" gaps={evacuationData.missing_inputs} />
          </Card>

          {providersData && providersData.providers.length > 0 && (
            <Card className="p-4 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <h3 className="text-sm font-bold text-slate-900">
                  Provider-Independent Domain Interfaces
                </h3>
                <span className="text-[11px] font-mono text-slate-500">
                  Paid Services: {providersData.paid_services_enabled ? 'Enabled' : 'Disabled'} • External Dispatch: {providersData.external_dispatch_enabled ? 'Enabled' : 'Disabled'}
                </span>
              </div>
              <table className="w-full text-left text-xs mt-2">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 bg-slate-50 text-[11px] uppercase">
                    <th className="py-2 px-3">Domain / Protocol</th>
                    <th className="py-2 px-3">Active Adapter</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3">Notes & External Dependencies</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {providersData.providers.map((prov) => (
                    <tr key={prov.domain}>
                      <td className="py-2 px-3">
                        <div className="font-semibold text-slate-900">{prov.domain.replace(/_/g, ' ')}</div>
                        <div className="font-mono text-[10px] text-slate-500">{prov.protocol}</div>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-700">{prov.provider_name}</td>
                      <td className="py-2 px-3">
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${providerBadgeClass(prov.status)}`}>
                          {prov.status.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-600">
                        <div>{prov.notes}</div>
                        {prov.external_dependency && (
                          <div className="text-[10px] text-amber-800 mt-0.5">
                            Dependency: {prov.external_dependency}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}

      {activeTab === 'drafts' && (
        <div className="space-y-4">
          <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
            <strong>LOCAL DRAFT ONLY — REQUIRES HUMAN REVIEW — NOT AN OFFICIAL WARNING.</strong> External delivery
            (SMS/WhatsApp/email/push) is disabled. Drafts are grounded strictly in backend assessment data.
          </div>

          <Card className="p-4">
            <form onSubmit={handleGenerateDraft} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1" htmlFor="gs-hazard">Hazard</label>
                <select
                  id="gs-hazard"
                  value={draftHazard}
                  onChange={(e) => setDraftHazard(e.target.value as 'flood' | 'drought')}
                  className="w-full bg-white border border-slate-200 rounded-xl px-3 py-2 text-xs font-semibold text-slate-800"
                >
                  <option value="flood">Flood</option>
                  <option value="drought">Drought</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1" htmlFor="gs-audience">Audience</label>
                <select
                  id="gs-audience"
                  value={draftAudience}
                  onChange={(e) => setDraftAudience(e.target.value as any)}
                  className="w-full bg-white border border-slate-200 rounded-xl px-3 py-2 text-xs font-semibold text-slate-800"
                >
                  <option value="district_officer">District Officer</option>
                  <option value="community_summary">Community Summary</option>
                  <option value="press_note">Press Note</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1" htmlFor="gs-language">Language</label>
                <select
                  id="gs-language"
                  value={draftLanguage}
                  onChange={(e) => setDraftLanguage(e.target.value as 'en' | 'hi')}
                  className="w-full bg-white border border-slate-200 rounded-xl px-3 py-2 text-xs font-semibold text-slate-800"
                >
                  <option value="en">English</option>
                  <option value="hi">Hindi (हिन्दी)</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1" htmlFor="gs-mode">Data Mode</label>
                <select
                  id="gs-mode"
                  value={draftMode}
                  onChange={(e) => setDraftMode(e.target.value as any)}
                  className="w-full bg-white border border-slate-200 rounded-xl px-3 py-2 text-xs font-semibold text-slate-800"
                >
                  <option value="verified">Cached Verified</option>
                  <option value="demo">Demo Fixture</option>
                  <option value="live">Live Model</option>
                </select>
              </div>
              <button
                type="submit"
                disabled={isDraftLoading}
                className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-bold hover:bg-blue-700 disabled:opacity-60 transition"
              >
                {isDraftLoading ? 'Generating…' : 'Generate Local Draft'}
              </button>
            </form>
          </Card>

          {draftError && <ErrorBanner message={draftError} />}

          {draftResult && (
            <Card className="p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{draftResult.subject}</h3>
                  <div className="text-[11px] text-slate-500 font-mono">
                    Provider: {draftResult.ai_provider_used} • Delivery: {draftResult.delivery_mode} • Human Approval Required
                  </div>
                </div>
                <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200 text-[10px] font-bold uppercase">
                  Not Official Warning
                </span>
              </div>
              <pre className="whitespace-pre-wrap font-sans text-xs text-slate-800 bg-slate-50 border border-slate-200 rounded-xl p-3 leading-relaxed">
                {draftResult.body}
              </pre>
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={handleTranslateDraft}
                  disabled={isTranslating}
                  className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-800 hover:bg-slate-200 disabled:opacity-60 transition"
                >
                  <Languages className="w-3.5 h-3.5" />
                  <span>
                    {isTranslating
                      ? 'Translating…'
                      : `Translate Draft (${draftResult.language === 'hi' ? 'HI → EN' : 'EN → HI'})`}
                  </span>
                </button>

                {speechState === 'unsupported' ? (
                  <span className="text-[11px] text-slate-500 italic">
                    Speech playback is not supported in this browser.
                  </span>
                ) : (
                  <div className="inline-flex items-center gap-1.5" role="group" aria-label="Draft speech playback controls">
                    <button
                      type="button"
                      onClick={() => handleSpeak(translationResult ? translationResult.translated_text : draftResult.body, translationResult ? translationResult.target_language : draftResult.language)}
                      aria-label={speechState === 'paused' ? 'Resume draft audio playback' : 'Play draft audio'}
                      className="inline-flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-blue-50 border border-blue-200 text-xs font-semibold text-blue-800 hover:bg-blue-100 transition"
                    >
                      <Volume2 className="w-3.5 h-3.5" />
                      <span>{speechState === 'paused' ? 'Resume Audio' : 'Play Draft Audio'}</span>
                    </button>
                    {speechState === 'playing' && (
                      <button
                        type="button"
                        onClick={handlePauseSpeech}
                        aria-label="Pause draft audio playback"
                        className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        <Pause className="w-3.5 h-3.5" />
                        <span>Pause</span>
                      </button>
                    )}
                    {(speechState === 'playing' || speechState === 'paused') && (
                      <button
                        type="button"
                        onClick={stopSpeech}
                        aria-label="Stop draft audio playback"
                        className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        <Square className="w-3.5 h-3.5" />
                        <span>Stop</span>
                      </button>
                    )}
                    <span role="status" className="sr-only">
                      Speech playback status: {speechState}
                    </span>
                  </div>
                )}
              </div>

              {translationResult && (
                <div className="p-3 rounded-xl bg-sky-50 border border-sky-200 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="font-bold text-sky-900">
                      Fallback Translation ({translationResult.source_language.toUpperCase()} → {translationResult.target_language.toUpperCase()})
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200 text-[10px] font-bold uppercase">
                      Uncertified Local Fallback
                    </span>
                  </div>
                  <pre className="whitespace-pre-wrap font-sans text-xs text-slate-800 leading-relaxed">
                    {translationResult.translated_text}
                  </pre>
                  <p className="text-[10px] text-sky-900">{translationResult.notice}</p>
                </div>
              )}

              <div className="text-[11px] text-slate-600 space-y-1">
                {draftResult.limitations.map((lim, i) => (
                  <div key={i}>• {lim}</div>
                ))}
              </div>
            </Card>
          )}

          {/* Local Notification Outbox (Simulated Delivery Only) */}
          <Card className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Local Notification Outbox (Simulated Delivery Only)
                </h3>
                <p className="text-[11px] text-slate-500">
                  Lifecycle: Draft → Human Review (Approved / Rejected) → Simulated Local Delivery. Zero real SMS, WhatsApp, email, or push messages are sent.
                </p>
              </div>
              <button
                type="button"
                onClick={() => loadOutbox(effectiveLocation)}
                className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Refresh Outbox
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <label htmlFor="gs-reviewer-name" className="font-semibold text-slate-700">
                Reviewer Name:
              </label>
              <input
                id="gs-reviewer-name"
                type="text"
                value={reviewerName}
                onChange={(e) => setReviewerName(e.target.value)}
                placeholder="e.g. District Analyst"
                className="bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800 w-56"
              />
            </div>

            {outboxError && <ErrorBanner message={outboxError} />}

            {isOutboxLoading ? (
              <p className="text-xs text-slate-500">Loading local outbox…</p>
            ) : outboxRecords.length === 0 ? (
              <p className="text-xs text-slate-500">
                No local outbox drafts for {effectiveLocation}. Generate a draft above to enqueue it for human review.
              </p>
            ) : (
              <div className="space-y-3">
                {outboxRecords.map((rec) => (
                  <div key={rec.draft_id} className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="font-bold text-slate-900">{rec.subject}</div>
                        <div className="font-mono text-[10px] text-slate-500">
                          {rec.draft_id} • {rec.language.toUpperCase()} • {rec.audience} • Channel: {rec.delivery_channel}
                        </div>
                      </div>
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${outboxBadgeClass(rec.status)}`}>
                        {rec.status.replace(/_/g, ' ')}
                      </span>
                    </div>

                    {rec.reviewer_name && (
                      <div className="text-[11px] text-slate-600">
                        Reviewed by <strong>{rec.reviewer_name}</strong>
                        {rec.reviewed_at ? ` at ${rec.reviewed_at}` : ''}
                        {rec.review_note ? ` — "${rec.review_note}"` : ''}
                      </div>
                    )}

                    {rec.status === 'simulated_delivered' && (
                      <div className="p-2 rounded-lg bg-sky-50 border border-sky-200 text-[11px] text-sky-900 font-semibold">
                        SIMULATED — NO REAL MESSAGE SENT. Recorded at {rec.simulated_delivered_at ?? 'local timestamp'}.
                      </div>
                    )}

                    {rec.status !== 'simulated_delivered' && (
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <input
                          type="text"
                          aria-label={`Review note for ${rec.draft_id}`}
                          placeholder="Optional review note"
                          value={reviewNotes[rec.draft_id] ?? ''}
                          onChange={(e) =>
                            setReviewNotes((prev) => ({ ...prev, [rec.draft_id]: e.target.value }))
                          }
                          className="bg-white border border-slate-200 rounded-lg px-2.5 py-1 text-xs text-slate-800 flex-1 min-w-[160px]"
                        />
                        <button
                          type="button"
                          disabled={outboxBusyId === rec.draft_id}
                          onClick={() => handleReviewOutbox(rec.draft_id, 'approved')}
                          className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-bold hover:bg-emerald-700 disabled:opacity-60"
                        >
                          <CheckCircle2 className="w-3 h-3" />
                          <span>Approve</span>
                        </button>
                        <button
                          type="button"
                          disabled={outboxBusyId === rec.draft_id}
                          onClick={() => handleReviewOutbox(rec.draft_id, 'rejected')}
                          className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg bg-rose-600 text-white text-[11px] font-bold hover:bg-rose-700 disabled:opacity-60"
                        >
                          <XCircle className="w-3 h-3" />
                          <span>Reject</span>
                        </button>
                        <button
                          type="button"
                          disabled={outboxBusyId === rec.draft_id || rec.status !== 'approved'}
                          onClick={() => handleSimulateDelivery(rec.draft_id)}
                          className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg bg-sky-600 text-white text-[11px] font-bold hover:bg-sky-700 disabled:opacity-40"
                        >
                          <Send className="w-3 h-3" />
                          <span>Simulate Local Delivery</span>
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}

      {activeTab === 'coming_soon' && (
        <div className="space-y-4">
          <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
            <strong>NOT LIVE — COMING SOON (PAID OR INSTITUTION-DEPENDENT).</strong> The capabilities below require
            paid APIs, cloud subscriptions, authoritative datasets, or formal government authorization. Do not rely on
            them for emergency response in this free-first local prototype.
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {COMING_SOON_FEATURES.map((feat) => (
              <Card key={feat.id} className="p-4 space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-1.5">
                    <Lock className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                    <span>{feat.title}</span>
                  </h3>
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-300 text-[10px] font-bold uppercase">
                    Coming Soon · Not Live
                  </span>
                </div>
                <div className="text-[11px] font-semibold text-amber-800">
                  Dependency ({feat.category}): <span className="font-normal text-slate-700">{feat.dependency}</span>
                </div>
                <p className="text-xs text-slate-600">{feat.description}</p>
              </Card>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
