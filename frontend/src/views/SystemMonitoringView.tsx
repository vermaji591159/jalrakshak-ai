import React, { useState, useEffect } from 'react';
import {
  Activity,
  RefreshCw,
  Database,
  Info,
} from 'lucide-react';
import { Card } from '../components/common/Card';
import { apiService, HealthResponse } from '../services/api';

interface PipelineItem {
  id: string;
  name: string;
  source: string;
  status: 'success' | 'running' | 'idle' | 'failed';
  lastRun: string;
  records: string;
}

// Runtime diagnostics are populated from the health response.
const INITIAL_PIPELINES: PipelineItem[] = [];
const INITIAL_LOGS: { id: string; time: string; level: string; msg: string }[] = [];

export const SystemMonitoringView: React.FC = () => {
  const [pipelines] = useState<PipelineItem[]>(INITIAL_PIPELINES);
  const [logs, setLogs] = useState(INITIAL_LOGS);
  const [selectedLogLevel, setSelectedLogLevel] = useState<'ALL' | 'INFO' | 'WARN' | 'ERROR'>('ALL');
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [healthData, setHealthData] = useState<HealthResponse | null>(null);
  const [apiLatency, setApiLatency] = useState<number>(14);

  const checkHealth = () => {
    setIsRefreshing(true);
    const start = performance.now();
    apiService
      .fetchHealth()
      .then((h) => {
        const elapsed = Math.round(performance.now() - start);
        setApiLatency(elapsed);
        setHealthData(h);
        const newLog = {
          id: Date.now().toString(),
          time: new Date().toLocaleTimeString(),
          level: 'INFO',
          msg: `Health ping: status=${h.status}, uptime=${Math.round(h.uptime_seconds)}s, pipelines=${h.data_ingestion?.active_pipelines ?? 'unavailable'}`,
        };
        setLogs((prev) => [newLog, ...prev]);
      })
      .catch((err) => {
        const newLog = {
          id: Date.now().toString(),
          time: new Date().toLocaleTimeString(),
          level: 'WARN',
          msg: `Health ping connecting: ${err.message}`,
        };
        setLogs((prev) => [newLog, ...prev]);
      })
      .finally(() => {
        setIsRefreshing(false);
      });
  };

  useEffect(() => {
    let isMounted = true;
    const start = performance.now();
    apiService
      .fetchHealth()
      .then((h) => {
        if (isMounted) {
          const elapsed = Math.round(performance.now() - start);
          setApiLatency(elapsed);
          setHealthData(h);
        }
      })
      .catch(() => {});

    return () => {
      isMounted = false;
    };
  }, []);

  const handleRefresh = () => {
    checkHealth();
  };

  const filteredLogs = logs.filter((l) =>
    selectedLogLevel === 'ALL' ? true : l.level === selectedLogLevel
  );

  return (
    <div className="space-y-6">
      {/* 4-Tier Monitoring Integrity Disclosure */}
      <div className="p-3.5 rounded-2xl bg-white border border-slate-200 text-xs text-slate-700 flex items-start space-x-3 shadow-sm">
        <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
        <div className="leading-relaxed">
          <strong className="text-slate-900">Observability & Separation of Concerns:</strong> (1) FastAPI backend health,
          (2) Gemma 4 neural runtime status, (3) Data ingestion freshness, and (4) Stale telemetry detection are
          tracked independently. Live neural AI is never falsely reported as healthy merely because the backend HTTP server responds.
        </div>
      </div>

      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-2 border-b border-slate-200">
        <div>
          <div className="flex items-center space-x-2">
            <span className="text-xs font-bold uppercase tracking-wider text-blue-700 bg-blue-100 px-2 py-0.5 rounded border border-blue-200">
              Operations & Observability
            </span>
            <span className="text-xs text-slate-500 font-mono">Infrastructure Diagnostics</span>
          </div>
          <h1 className="text-2xl lg:text-3xl font-extrabold text-slate-900 mt-1">
            System Monitoring & Health
          </h1>
          <p className="text-xs lg:text-sm text-slate-600">
            Real-time status of backend services, geospatial ingestion pipelines, and ML model runtimes.
          </p>
        </div>

        <button
          onClick={handleRefresh}
          className="flex items-center space-x-2 px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs shadow-sm transition interactive-btn cursor-pointer"
        >
          <RefreshCw className={`w-4 h-4 ${isRefreshing ? 'animate-spin' : ''}`} />
          <span>Refresh Diagnostics</span>
        </button>
      </div>

      {/* 4 Distinct Diagnostic Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Tier 1: FastAPI Backend Web Server */}
        <Card className="p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-500 font-medium">FastAPI Backend</span>
            <div className="flex items-center space-x-1.5 text-xs text-emerald-700 font-bold">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              <span>{healthData?.status ? 'ONLINE' : 'UNCONFIRMED'}</span>
            </div>
          </div>
          <div className="mt-2 text-2xl font-black text-slate-900">
            {healthData?.version ?? 'Awaiting response'}
          </div>
          <span className="text-xs text-slate-500 font-mono mt-1 block">
            Latency: {healthData ? `${apiLatency}ms` : 'Unavailable'}
          </span>
        </Card>

        {/* Tier 2: Gemma 4 Neural Runtime Adapter */}
        <Card className="p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-500 font-medium">Gemma 4 Runtime</span>
            <div className="flex items-center space-x-1.5 text-xs text-amber-800 font-bold">
              <span className="w-2 h-2 rounded-full bg-amber-500 animate-pulse" />
              <span>RUNTIME UNCONFIRMED</span>
            </div>
          </div>
          <div className="mt-2 text-lg font-black text-amber-800">Grounded adapter</div>
          <span className="text-[11px] text-slate-500 font-mono mt-1 block truncate">
            Runtime availability is reported per assistant response
          </span>
        </Card>

        {/* Tier 3: Data Freshness & Age */}
        <Card className="p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-500 font-medium">Data Freshness</span>
            <div className={`flex items-center space-x-1.5 text-xs font-bold ${
              healthData?.data_freshness?.is_stale ? 'text-amber-700' : 'text-blue-700'
            }`}>
              <span className={`w-2 h-2 rounded-full ${
                healthData?.data_freshness?.is_stale ? 'bg-amber-500' : 'bg-blue-600'
              }`} />
              <span>{healthData?.data_freshness ? (healthData.data_freshness.is_stale ? 'STALE SERIES' : 'CACHED SERIES') : 'UNCONFIRMED'}</span>
            </div>
          </div>
          <div className="mt-2 text-xl font-bold text-slate-900 font-mono">{healthData?.data_freshness?.data_age_hours != null ? `${healthData.data_freshness.data_age_hours} hours old` : 'Unavailable'}</div>
          <span className={`text-xs font-mono mt-1 block font-semibold ${
            healthData?.data_freshness ? (healthData.data_freshness.is_stale ? 'text-amber-700' : 'text-emerald-700') : 'text-slate-500'
          }`}>
            {healthData?.data_freshness ? (healthData.data_freshness.is_stale ? 'Stale' : 'Within threshold') : 'Unconfirmed'}
          </span>
        </Card>

        {/* Tier 4: Pipeline Ingestion Status */}
        <Card className="p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-500 font-medium">Pipeline Mode</span>
            <Database className="w-4 h-4 text-blue-600" />
          </div>
          <div className="mt-2 text-xl font-bold text-blue-700 font-mono">{healthData?.data_ingestion?.active_pipelines ?? '—'} pipelines</div>
          <span className="text-xs text-slate-500 font-mono mt-1 block">
            {healthData?.data_ingestion?.pipeline_mode ?? 'Status unavailable'}
          </span>
        </Card>
      </div>

      {/* Main Grid: Pipelines Table & Live Logs */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Pipelines Table (8 cols) */}
        <div className="lg:col-span-8 flex flex-col">
          <Card className="flex-1 flex flex-col justify-between shadow-sm">
            <div>
              <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                  <Database className="w-4 h-4 text-blue-600" />
                  <span>Geospatial Data Pipeline Status</span>
                </h3>
                <span className="text-[10px] text-amber-800 font-mono px-2 py-0.5 rounded bg-amber-50 border border-amber-200 font-semibold">
                  STATUS FROM HEALTH
                </span>
              </div>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500 font-semibold uppercase text-[10px] tracking-wider bg-slate-50">
                      <th className="py-2.5 px-3">Pipeline Name</th>
                      <th className="py-2.5 px-3">Status</th>
                      <th className="py-2.5 px-3">Volume / Rows</th>
                      <th className="py-2.5 px-3">Execution Mode</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {pipelines.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="py-6 px-3 text-center text-slate-500">
                          Per-pipeline execution records are not exposed by the /api/v1/health endpoint.
                        </td>
                      </tr>
                    ) : pipelines.map((p) => (
                      <tr key={p.id} className="hover:bg-slate-50 transition">
                        <td className="py-3 px-3">
                          <div className="font-bold text-slate-900">{p.name}</div>
                          <div className="text-[11px] text-slate-500 font-mono">{p.source}</div>
                        </td>
                        <td className="py-3 px-3">
                          <span
                            className={`px-2 py-0.5 rounded-full font-bold uppercase text-[10px] ${
                              p.status === 'success'
                                ? 'bg-emerald-50 text-emerald-700 border border-emerald-300'
                                : p.status === 'running'
                                ? 'bg-blue-50 text-blue-700 border border-blue-300'
                                : 'bg-slate-100 text-slate-600'
                            }`}
                          >
                            {p.status}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-slate-700 font-mono">{p.records}</td>
                        <td className="py-3 px-3 text-slate-500 font-mono">{p.lastRun}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
              <span>Summary counts reflect the backend /api/v1/health payload.</span>
              <span className="font-mono text-blue-700 font-semibold">FastAPI Ingestion Engine</span>
            </div>
          </Card>
        </div>

        {/* Live System Logs (4 cols) */}
        <div className="lg:col-span-4 flex flex-col">
          <Card className="flex-1 flex flex-col justify-between shadow-sm">
            <div>
              <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                  <Activity className="w-4 h-4 text-emerald-600" />
                  <span>Pipeline & Diagnostic Logs</span>
                </h3>
                {/* Filter pill */}
                <select
                  value={selectedLogLevel}
                  onChange={(e) => setSelectedLogLevel(e.target.value as any)}
                  className="bg-slate-50 border border-slate-200 text-slate-700 text-[10px] rounded px-2 py-0.5 focus:outline-none"
                >
                  <option value="ALL">ALL LOGS</option>
                  <option value="INFO">INFO ONLY</option>
                  <option value="WARN">WARN ONLY</option>
                </select>
              </div>

              <div className="mt-3 space-y-2 max-h-[380px] overflow-y-auto pr-1">
                {filteredLogs.map((log) => (
                  <div
                    key={log.id}
                    className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 font-mono text-[11px] space-y-0.5"
                  >
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="text-slate-500">{log.time}</span>
                      <span
                        className={`font-bold px-1.5 py-0.2 rounded text-[9px] ${
                          log.level === 'WARN'
                            ? 'bg-amber-50 text-amber-800 border border-amber-200'
                            : 'bg-blue-50 text-blue-700 border border-blue-200'
                        }`}
                      >
                        {log.level}
                      </span>
                    </div>
                    <div className="text-slate-800 leading-snug">{log.msg}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-100 text-[11px] text-slate-500 font-mono">
              Diagnostics auto-refresh on request • No secrets exposed
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
};
