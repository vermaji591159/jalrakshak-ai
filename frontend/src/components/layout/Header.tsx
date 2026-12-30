import React, { useEffect, useState } from 'react';
import {
  Search,
  Calendar,
  Bell,
  Menu,
  ChevronDown,
  Power,
  RefreshCw,
  Sun,
  Moon,
} from 'lucide-react';
import { useApp, PILOT_LOCATIONS, DataFreshnessMode } from '../../context/AppContext';
import { PilotLocationId } from '../../types';
import { RegionSelector } from '../common/RegionSelector';
import { DataProvenanceBadge } from '../common/DataProvenanceBadge';
import { formatPilotDateTime, PILOT_TIME_ZONE } from '../../utils/clock';

export const Header: React.FC = () => {
  const {
    setIsSidebarOpen,
    setIsSearchOpen,
    setIsNotificationsOpen,
    selectedLocation,
    setSelectedLocation,
    dataMode,
    dataFreshnessMode,
    setDataFreshnessMode,
    backendStatus,
    backendLastChecked,
    wakeBackend,
    colorTheme,
    setColorTheme,
    resolvedTheme,
  } = useApp();

  const toggleTheme = () => {
    setColorTheme(resolvedTheme === 'dark' ? 'light' : 'dark');
  };

  const [showStatusMenu, setShowStatusMenu] = useState(false);
  const [currentTime, setCurrentTime] = useState<Date>(() => new Date());

  useEffect(() => {
    const timerId = window.setInterval(() => {
      setCurrentTime(new Date());
    }, 15000);
    return () => {
      window.clearInterval(timerId);
    };
  }, []);

  return (
    <header
      className={`sticky top-0 z-30 w-full px-2.5 sm:px-4 lg:px-5 py-2.5 backdrop-blur-md border-b shadow-xs flex items-center justify-between gap-1.5 sm:gap-2 min-w-0 transition-colors ${
        resolvedTheme === 'dark'
          ? 'bg-[#091829]/90 border-[#94B8DA]/15'
          : 'bg-white/95 border-slate-200'
      }`}
    >
      {/* Left Section: Mobile Menu + Search bar */}
      <div className="flex items-center space-x-1.5 sm:space-x-2 shrink-0 sm:shrink sm:flex-1 sm:min-w-0 sm:max-w-[230px] lg:max-w-[260px] 2xl:max-w-md">
        <button
          onClick={() => setIsSidebarOpen(true)}
          className="lg:hidden p-1.5 sm:p-2 rounded-lg text-slate-600 hover:text-slate-900 bg-slate-100 hover:bg-slate-200 border border-slate-200 interactive-btn shrink-0"
          aria-label="Open Navigation"
        >
          <Menu className="w-5 h-5" />
        </button>

        {/* Global Search Bar (opens search modal) */}
        <button
          onClick={() => setIsSearchOpen(true)}
          aria-label="Search location"
          className="sm:w-full flex items-center justify-between px-2 sm:px-3 py-1.5 rounded-lg bg-slate-50 hover:bg-white text-slate-500 hover:text-slate-800 border border-slate-200 hover:border-slate-300 shadow-inner transition-all duration-150 group interactive-btn min-w-0"
        >
          <div className="flex items-center sm:space-x-2 text-xs sm:text-sm min-w-0">
            <Search className="w-4 h-4 text-slate-400 group-hover:text-blue-600 transition-colors shrink-0" />
            <span className="hidden sm:inline truncate">Search location...</span>
          </div>
          <kbd className="hidden sm:inline-flex items-center gap-1 text-[10px] font-mono font-medium px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-500 shadow-xs shrink-0">
            ⌘K
          </kbd>
        </button>
      </div>

      {/* Right Section: Multi-Region Selector, Pilot Switcher, Integrity Pill, Profile */}
      <div className="flex items-center space-x-1 sm:space-x-2 shrink-0 min-w-0">
        {/* Dynamic Multi-Region District Selector */}
        <RegionSelector />

        {/* Global Data Mode & Provenance Badge */}
        <div className="hidden 2xl:inline-flex">
          <DataProvenanceBadge mode={dataMode} compact />
        </div>

        {/* Pilot Location Switcher Pill (Visible on 2xl+ screens to prevent 1280–1440px header crowding) */}
        <div className="hidden 2xl:flex items-center p-0.5 rounded-lg bg-slate-100 border border-slate-200">
          {(['gorakhpur', 'mahoba', 'all'] as PilotLocationId[]).map((locId) => {
            const loc = PILOT_LOCATIONS[locId];
            const isSelected = selectedLocation === locId;
            return (
              <button
                key={locId}
                onClick={() => setSelectedLocation(locId)}
                className={`px-2.5 py-1 text-xs font-semibold rounded-md transition-all duration-150 ${
                  isSelected
                    ? loc.focusType === 'flood'
                      ? 'bg-sky-600 text-white shadow-xs'
                      : loc.focusType === 'drought'
                      ? 'bg-amber-600 text-white shadow-xs'
                      : 'bg-slate-800 text-white shadow-xs'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-200/60'
                }`}
              >
                {loc.name.split(' ')[0]}
              </button>
            );
          })}
        </div>

        {/* Demo Data / Integrity Pill with Dropdown state simulator */}
        <div className="relative">
          <button
            onClick={() => setShowStatusMenu((prev) => !prev)}
            className="flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700 hover:border-slate-300 transition interactive-btn"
            title="Simulate interface status states"
          >
            <span
              className={`w-2 h-2 rounded-full ${
                dataFreshnessMode === 'fresh'
                  ? 'bg-emerald-500 animate-pulse'
                  : dataFreshnessMode === 'stale'
                  ? 'bg-amber-500'
                  : dataFreshnessMode === 'loading'
                  ? 'bg-sky-500 animate-ping'
                  : 'bg-rose-500'
              }`}
            />
            <span className="font-mono text-[11px] text-slate-700 capitalize hidden 2xl:inline">
              {dataFreshnessMode === 'fresh'
                ? 'Status simulation'
                : dataFreshnessMode === 'stale'
                ? 'Stale (>24h)'
                : dataFreshnessMode === 'loading'
                ? 'Fetching...'
                : 'Data Error'}
            </span>
            <ChevronDown className="w-3 h-3 text-slate-400" />
          </button>

          {showStatusMenu && (
            <div className="absolute right-0 mt-2 w-56 p-2 rounded-xl bg-white border border-slate-200 shadow-xl z-50 text-xs">
              <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-500 border-b border-slate-100">
                Data Pipeline State Simulation
              </div>
              <div className="mt-1 space-y-1">
                {(
                  [
                    { mode: 'fresh', label: 'Fresh Data (Simulated)', desc: 'Simulate normal verified operational state' },
                    { mode: 'stale', label: 'Stale Data State', desc: 'Simulate delayed ingest (>24h lag)' },
                    { mode: 'loading', label: 'Loading / Ingesting', desc: 'Simulate telemetry ingestion state' },
                    { mode: 'error', label: 'Pipeline Error State', desc: 'Simulate missing or degraded feed' },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.mode}
                    onClick={() => {
                      setDataFreshnessMode(opt.mode as DataFreshnessMode);
                      setShowStatusMenu(false);
                    }}
                    className={`w-full text-left p-2 rounded-lg transition ${
                      dataFreshnessMode === opt.mode
                        ? 'bg-blue-50 text-blue-700 font-semibold'
                        : 'text-slate-700 hover:bg-slate-100'
                    }`}
                  >
                    <div className="font-medium">{opt.label}</div>
                    <div className="text-[10px] text-slate-500 leading-tight">{opt.desc}</div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* One-Click Render Backend Wake / Reconnect Button */}
        <button
          type="button"
          data-testid="backend-wake-button"
          onClick={() => {
            void wakeBackend();
          }}
          disabled={backendStatus === 'waking' || backendStatus === 'checking'}
          title={
            backendStatus === 'online'
              ? `Backend connected${backendLastChecked ? ` (checked ${new Date(backendLastChecked).toLocaleTimeString()})` : ''}. Click to refresh live data.`
              : backendStatus === 'waking'
              ? 'Waking Render free-tier backend (~30–60s)…'
              : 'Render free-tier backend may be asleep. Click to wake it and reload live data.'
          }
          className={`flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-semibold transition interactive-btn disabled:opacity-70 ${
            backendStatus === 'online'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100'
              : backendStatus === 'waking'
              ? 'bg-amber-50 border-amber-200 text-amber-800'
              : backendStatus === 'checking'
              ? 'bg-slate-50 border-slate-200 text-slate-600'
              : 'bg-rose-50 border-rose-300 text-rose-800 hover:bg-rose-100 animate-pulse'
          }`}
          aria-label={
            backendStatus === 'online'
              ? 'Backend Live — click to refresh'
              : backendStatus === 'waking'
              ? 'Waking backend'
              : 'Wake Backend'
          }
        >
          {backendStatus === 'waking' || backendStatus === 'checking' ? (
            <RefreshCw className="w-3.5 h-3.5 animate-spin shrink-0" />
          ) : backendStatus === 'online' ? (
            <span className="w-2 h-2 rounded-full bg-emerald-500 shrink-0" />
          ) : (
            <Power className="w-3.5 h-3.5 shrink-0" />
          )}
          <span className="hidden sm:inline font-mono text-[11px] whitespace-nowrap">
            {backendStatus === 'online'
              ? 'Backend Live'
              : backendStatus === 'waking'
              ? 'Waking…'
              : backendStatus === 'checking'
              ? 'Checking…'
              : 'Wake Backend'}
          </span>
        </button>

        {/* Live Date / Timestamp Badge (Asia/Kolkata) */}
        <div
          className="hidden xl:flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-600"
          title={`Live clock (${PILOT_TIME_ZONE})`}
          aria-label="Current India Standard Time"
        >
          <Calendar className="w-3.5 h-3.5 text-blue-600" />
          <span className="font-mono text-[11px]" data-testid="header-live-clock">
            {formatPilotDateTime(currentTime)}
          </span>
        </div>

        {/* Dedicated Visible Light / Dark Mode Switch Button */}
        <button
          type="button"
          data-testid="theme-toggle-button"
          onClick={toggleTheme}
          title={`Theme: ${colorTheme} (${resolvedTheme}). Click to switch to ${resolvedTheme === 'dark' ? 'light' : 'dark'} mode.`}
          aria-label={`Switch to ${resolvedTheme === 'dark' ? 'light' : 'dark'} mode`}
          className={`flex items-center space-x-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg border text-xs font-semibold transition interactive-btn shrink-0 shadow-xs ${
            resolvedTheme === 'dark'
              ? 'bg-slate-800 hover:bg-slate-700 border-amber-400/40 text-amber-300'
              : 'bg-slate-900 hover:bg-slate-800 border-slate-700 text-white'
          }`}
        >
          {resolvedTheme === 'dark' ? (
            <Sun className="w-4 h-4 text-amber-300 shrink-0" />
          ) : (
            <Moon className="w-4 h-4 text-sky-300 shrink-0" />
          )}
          <span className="hidden sm:inline text-[11px] whitespace-nowrap">
            {resolvedTheme === 'dark' ? 'Light Mode' : 'Dark Mode'}
          </span>
        </button>

        {/* Notifications Alert Bell */}
        <button
          onClick={() => setIsNotificationsOpen(true)}
          className="relative p-2 rounded-lg bg-slate-50 hover:bg-slate-100 text-slate-600 hover:text-slate-900 border border-slate-200 interactive-btn"
          aria-label="Alerts & Updates"
        >
          <Bell className="w-4 h-4" />
          <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-rose-500 ring-2 ring-white dark:ring-[#091829] animate-pulse" />
        </button>

        {/* Role Badge */}
        <div className="hidden sm:flex items-center pl-1">
          <div
            className="w-8 h-8 rounded-lg bg-blue-600 text-white font-bold text-xs flex items-center justify-center shadow-xs cursor-default"
            title="Role: Environmental Intelligence Officer"
          >
            R
          </div>
        </div>
      </div>
    </header>
  );
};
