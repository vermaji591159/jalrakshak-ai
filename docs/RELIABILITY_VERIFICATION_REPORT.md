# JalRakshak AI — Product Reliability Verification & Reproducibility Report

Date: 2026-12-27  
Workspace: `/Users/ashish/JalRakshak/JalRakshak A.I.`  
Branch: `feature/phase-3c5-risk-attribution`  
HEAD: `2ae5a4e2210e8106d4cc9a6ee561809bd733aedd` (`origin/main` delta: `0 / 0`)

---

## 1. Phase 0 Baseline & Environment Reproducibility

| Check | Command | Exit Code | Result / Warnings |
| :--- | :--- | :---: | :--- |
| Git status & baseline | `git status -sb && git branch -vv && git rev-list --left-right --count HEAD...origin/main` | `0` | On `feature/phase-3c5-risk-attribution`, even with `origin/main` (`0 0`). No commits/tags matching `3C.5.1`. 29 modified tracked files + untracked `backend/tests/test_restart_data_truthfulness.py`. |
| Whitespace check (before) | `git diff --check` | `0` (with warning output) | Trailing whitespace at `frontend/src/tests/Phase5Interactions.test.tsx:125`. |
| Backend pytest via `backend/.venv/bin/pytest` | `backend/.venv/bin/pytest -v` | `126` | Broken hardcoded shebang pointing to old folder `/Users/ashish/Downloads/JalRakshak A.I./backend/.venv/bin/python`. |
| Backend pytest via `backend/.venv/bin/python` | `backend/.venv/bin/python -m pytest` | `2` | 22 collection errors (`shapely`, `sqlalchemy` missing from `.venv`). |
| Backend pytest via `backend/venv/bin/python` (isolated copy) | `backend/venv/bin/python -m pytest -q` | `0` | **248 passed, 1 warning** in 8.41s (`SAWarning` in `tests/test_timeseries_db.py:85`, intentional duplicate PK test). |
| Frontend Vitest (isolated copy) | `/Users/ashish/.local/node-v22/bin/npm test` | `0` | **11 test files passed, 47 passed** in 3.32s. 85 React `act(...)` warnings on stderr. |
| Frontend production build (isolated copy) | `/Users/ashish/.local/node-v22/bin/npm run build` | `0` | Built cleanly in 1.53s (2392 modules, no warnings). |

### Reproducible Commands (Corrected Folder)

- Backend tests (from an isolated copy without modifying the repo tree):
  ```bash
  "/Users/ashish/JalRakshak/JalRakshak A.I./backend/venv/bin/python" -m pytest -q
  ```
- Frontend tests & build (from an isolated copy with `node_modules` symlinked):
  ```bash
  npm test
  npm run build
  ```
- Local data audit summary:
  - All 4 CSV files (`gorakhpur_chirps_daily.csv`, `gorakhpur_chirps_daily_verified.csv`, `mahoba_chirps_daily.csv`, `mahoba_chirps_daily_verified.csv`) have **4,319 daily rows** (`2015-01-01` to `2026-10-28`), **0 nulls**, **0 duplicate dates**, **0 negative values**, range `0.0–138.1 mm`.
  - `backend/data/jalrakshak_demo.db` row counts: `daily_precipitation: 0`, `hazard_types: 2`, `region_boundaries: 113`, `region_hazards: 226`, `regions: 116`.

---

## 2. Key Reliability Fixes Applied

### Backend (Phases 1–2)
- `backend/app/api/health.py`: Removed duplicate `DATA_DIR` import.
- `backend/app/api/map_layers.py`: Derived `last_updated` from actual latest valid observation date (not hardcoded `"2026-10-28"`) and returned `data_mode="LIVE_MODEL"` when `mode="live"`.
- `backend/app/api/trends.py`:
  - Normalized `range` parameter to accept both `'30'` and `'30d'` formats (`7`/`7d`, `30`/`30d`, `90`/`90d`, `365`/`365d`).
  - Replaced hardcoded approximate integer monthly baselines with `CHIRPSPipeline.get_district_monthly_normal(...)` (`climatological_normals_1991_2020.json` single source of truth).
  - Grouped monthly aggregation chronologically by year-month (`to_period("M")`) instead of merging Oct 2025 + Oct 2026 and sorting Jan–Dec.
  - Corrected demo mode `sources` label so fixtures are not attributed to Open-Meteo archive.
- `backend/app/api/dashboard.py`: Sourced Gorakhpur October baseline from `CHIRPSPipeline.get_district_monthly_normal("district-gorakhpur", 10)`.
- `backend/app/engine/flood_engine.py` & `backend/app/engine/drought_engine.py`:
  - Added missing `Literal` import.
  - Preserved `is_pilot=district_info.get("is_pilot", False)` when a pilot district receives empty rainfall data.
  - Filtered series to `date <= reference_date` sorted chronologically before computing `heavy_rainfall_days`, `wet_days_7d`, `rolling_7d_historical`, `dry_spell_days`, `dry_day_frequency_pct`, and `SPI-3`.
  - Fixed inclusive window bounds (`days=29` for 30-day window, `days=89` for 90-day window).
  - Derived drought 3-month normal window dynamically from `reference_date` month (evaluates Aug–Oct = `453.6 mm` for Oct reference dates).
- `backend/app/engine/assistant_engine.py`: Preserved `data_mode="LIVE_MODEL"` when `mode="live"`.

### Frontend (Phase 3)
- `frontend/src/context/AppContext.tsx`: Added cancellation guard on `fetchRegions` effect to prevent stale state overwrites during rapid state switching.
- `frontend/src/services/api.ts`: Changed default `fetchRainfallTrends` `range` from `'30d'` to `'30'` and added optional `aggregation` parameter.
- `frontend/src/views/MainDashboardView.tsx`:
  - Passed raw numeric `trendRange` (`'7'`, `'30'`, `'90'`, `'365'`) instead of `'7d'`/`'30d'` (previously collapsed all selections to 30 days).
  - Cleared `liveEnvironmental` / `backendTrends` on district/range change with cancellation guard.
  - Aligned `CACHED_VERIFIED` provenance badge text with backend archive attribution.
- `frontend/src/views/FloodAssessmentView.tsx`:
  - Cleared `fetchError` on switch/retry, reset `isLoading` for non-pilot districts, and surfaced both assessment and trends fetch errors in the UI.
  - Colored risk level heading/icon dynamically by risk level instead of hardcoded rose.
  - Used neutral/appropriate anomaly coloring and backend observation timestamp.
- `frontend/src/views/DroughtAssessmentView.tsx`:
  - Removed hardcoded fallback `22` for consecutive dry days (`null` when absent).
  - Replaced hardcoded `"Severe"`, `"(Severely Dry)"`, `"820 mm"` Kharif normal, and `"Scanty / Large Deficient"` labels with values computed from backend indicators and `845.4 mm` climatology.
  - Replaced static mock chart series with live `apiService.fetchRainfallTrends('mahoba', '365', 'verified', viewMode)` plus cancellation guard and error display.
  - Replaced fabricated `"Soil Moisture Stress Proxy"` and `"Groundwater Dependency"` values with honest `"Not Measured"` labels.
- `frontend/src/views/RainfallTrendsView.tsx`:
  - Passed `aggregation` and `mode='verified'`, added cancellation guard, preserved `null` rainfall instead of coercing to `0`, and removed silent mock fallback.
  - Exported JSON/CSV from actual `backendTrends` metadata/rows and preserved missing values.
- `frontend/src/views/RiskMapView.tsx`:
  - Hydrated table rows from `backendMapLayers.districts` instead of always rendering mock `UP_DISTRICTS_DATA`, preserving `null` anomaly/SPI values as `—` and styling `pending`/`nodata` neutrally.
  - Aligned provenance badge limitations with backend `centroid_coordinates_only` contract.
- `frontend/src/views/SystemMonitoringView.tsx`:
  - Fixed stale freshness indicator coloring (`amber` when stale).
  - Added honest empty-state row when per-pipeline records are unavailable from `/api/v1/health`.
- `frontend/src/views/DataSourcesView.tsx`: Aligned reference-only `operationalStatus` descriptions with `retrieval` notices and removed stray debug `console.log`.

---

## 3. Post-Fix Verification Results (Isolated Copy)

### Round 1 — Initial Reliability Pass
| Check | Command | Exit Code | Result / Warnings |
| :--- | :--- | :---: | :--- |
| Whitespace check (after) | `git diff --check` | `0` | Clean (no warnings). |
| Backend pytest | `backend/venv/bin/python -m pytest -q` | `0` | **253 passed, 1 warning** in 6.81s (`SAWarning` in `tests/test_timeseries_db.py:85`). |
| Frontend Vitest | `/Users/ashish/.local/node-v22/bin/npm test` | `0` | **12 test files passed, 51 passed** in 3.27s (existing React `act(...)` warnings in stderr). |
| Frontend production build | `/Users/ashish/.local/node-v22/bin/npm run build` | `0` | **Built cleanly** in 1.53s (2392 modules, no TypeScript errors). |

New/expanded regression suites (Round 1):
- `backend/tests/test_restart_data_truthfulness.py` (+5 new tests covering range normalization, chronological monthly aggregation, climatology single source of truth, demo source attribution, live/verified map layer metadata, pilot flag preservation, future-date exclusion, exact 30/90-day inclusive windows, and assistant live mode).
- `frontend/src/tests/ProductReliabilityRegression.test.tsx` (4 new tests covering dashboard range params, drought hardcoded-label removal, flood error surfacing, and monitoring stale/empty-pipeline states).

### Round 2 — Missing Rainfall Preservation & 1/5/10-Year Rainfall Trends

Fixes applied:
- `backend/app/pipeline/validation.py`: Removed `.fillna(0.0)` so missing and unparseable rainfall values remain `NaN`/`None` (tracked via `missing_values_count`; `missing_dates_filled` stays `0`); added empty-after-date-parsing guard raising `DataValidationError`.
- `backend/app/engine/indicators.py`: Updated `calculate_max_consecutive_dry_days` so missing (`NaN`) days break dry-spell streaks instead of stitching separated dry periods together.
- `backend/app/engine/spi.py`: Returned `None` (never `0.0`) on insufficient months (`< 3`) or empty 3-month rolling windows.
- `backend/app/engine/drought_engine.py`: Counted non-null months (`monthly_df.notna().sum() < 12`) before computing SPI-3; set `spi_status = "data_pending"` when `spi_val is None`; set `quality_status="missing"` and `is_data_available=False` when `dry_day_frequency_pct` is `None`.
- `backend/app/engine/flood_engine.py`: Set `quality_status="missing"` and explicit `is_data_available` flags when `anomaly_7d`, `r_30d`, `heavy_rainfall_days`, or `percentile_7d` is `None`.
- `backend/app/schemas/trends.py`: Added optional `requested_days` and `available_days` fields.
- `backend/app/api/trends.py`:
  - Extended `range` support to `7`, `30`, `90`, `365` (`1y`), `1825` (`5y`), and `3650` (`10y`), returning HTTP `400` for unsupported values.
  - Returned actual `effective_aggregation` (`"monthly"` for windows `>= 365` days), `requested_days`, `available_days`, and dynamic `observation_window`.
  - Prorated historical monthly baselines for partial months and excluded missing buckets (`is_missing=True`) from `historical_baseline_avg_mm` / `departure_percentage`.
- `frontend/src/services/api.ts`: Updated `RainfallTrendsResponse` with `max_daily_date?: string | null`, `requested_days?: number | null`, `available_days?: number | null`.
- `frontend/src/views/RainfallTrendsView.tsx`:
  - Mapped `1y`/`5y`/`10y` buttons to `365`/`1825`/`3650` days with monthly aggregation (daily/weekly buttons explicitly disabled with explanation).
  - Replaced hardcoded `Coverage: 100%`, `CHIRPS v2.0 + GPM`, and all 4 hardcoded summary stat cards (`1,024`/`230`, `56`/`18`, `128`/`48`, `867`/`820`, hardcoded dates) with live `backendTrends` values and partial-history warnings.
- Tests updated/added:
  - `backend/tests/test_validation.py` (updated missing-value expectation to preserve `NaN`; added unparseable value and all-invalid-date tests).
  - `backend/tests/test_missing_data_semantics.py` (+5 tests: dry-spell break on `NaN`, SPI-3 `None` refusal, drought sparse-month SPI check, 1/5/10-year + invalid range trends API, missing-month preservation & prorated baseline exclusion).
  - `frontend/src/tests/ProductReliabilityRegression.test.tsx` (+2 tests: 1y/5y/10y window requests + live cards + partial-history notice; error state without hardcoded fallbacks).
  - `frontend/src/tests/Phase2Interactions.test.tsx` & `frontend/src/tests/Phase5Interactions.test.tsx` (updated stale assertions for disabled multi-year weekly button and dynamic source/coverage labels).

| Check | Command | Exit Code | Result / Warnings |
| :--- | :--- | :---: | :--- |
| Whitespace check | `git diff --check` | `0` | Clean (no warnings). |
| Backend pytest | `backend/venv/bin/python -m pytest -q` | `0` | **260 passed, 2 warnings** in 6.81s (`SAWarning` in `tests/test_timeseries_db.py:85`; expected pandas `UserWarning` parsing invalid test dates in `test_clean_rainfall_df_all_invalid_dates_raises`). |
| Frontend Vitest | `/Users/ashish/.local/node-v22/bin/npm test` | `0` | **12 test files passed, 53 passed** in 3.23s (pre-existing React `act(...)` warnings in stderr). |
| Frontend production build | `/Users/ashish/.local/node-v22/bin/npm run build` | `0` | **Built cleanly** in 1.54s (2392 modules, no TypeScript errors). |

---

### Round 3 — Window Completeness Tracking in Flood & Drought Engines

Fixes applied:
- `backend/app/schemas/common.py` & `frontend/src/services/api.ts`: Added optional `observed_days`, `expected_days`, and `coverage_pct` fields on `RiskIndicator`.
- `backend/app/engine/indicators.py`: Added `count_valid_days_in_window(...)` to count distinct non-null calendar days in inclusive windows `[ref - (window_days - 1), ref]`.
- `backend/app/engine/flood_engine.py`:
  - Enforced `min_days=7` for `r_7d` and `min_days=30` for `r_30d` so incomplete sums are suppressed (`None`, `quality_status="missing"`, `is_data_available=False`) with exact `observed_days` / `expected_days` / `coverage_pct`.
  - Distinguished pilot districts with partial data (`data_completeness="partial"`, `risk_level="pending"` unless a high trigger fires) from completely empty/candidate districts (`data_completeness="pending"`).
  - Propagated `provisional` quality and partial-window limitation notes on `flood_heavy_rainfall_days` when `0 < observed_30d_days < 30`.
  - Required full 7/7 and 30/30 valid days for `data_completeness="complete"`, while preserving complete legitimate `0.0 mm` windows as `0.0` / `-100.0%` / `complete`.
- `backend/app/engine/drought_engine.py`:
  - Tracked exact `observed_days` / `expected_days` / `coverage_pct` for 90-day (`90`), 60-day (`60`), and Kharif monsoon (`122`) windows.
  - Marked `drought_seasonal_deficit` (`100 <= observed < 122`), `drought_consecutive_dry_days` (`0 < observed < 60`), and `drought_dry_day_frequency` (`0 < observed < 90`) as `provisional` with explicit partial-window notes.
  - Required `observed_90d_days == 90` and `observed_monsoon_days == 122` (plus non-null `r_90d`, `seasonal_deficit_pct`, `spi_val`) for `data_completeness="complete"`, while preserving legitimate `0.0 mm` windows.
  - Preserved established limitation contract phrases alongside exact `(X/Y valid days observed)` counts.
- Tests updated/added:
  - `backend/tests/test_missing_data_semantics.py` (+4 tests: flood sparse partial window, flood complete all-zero window, drought partial monsoon/90d/60d window, drought complete all-zero window).
  - `backend/tests/test_live_environmental.py` & `backend/tests/test_provenance_semantics.py` (updated live flood provenance tests to supply a full 30-day window when asserting `quality_status="provisional"`).

| Check | Command | Exit Code | Result / Warnings |
| :--- | :--- | :---: | :--- |
| Whitespace check | `git diff --check` | `0` | Clean (no warnings). |
| Backend pytest | `backend/venv/bin/python -m pytest -q` | `0` | **264 passed, 2 warnings** in 6.76s (`SAWarning` in `tests/test_timeseries_db.py:85`; expected pandas `UserWarning` parsing invalid test dates in `test_clean_rainfall_df_all_invalid_dates_raises`). |
| Frontend Vitest | `/Users/ashish/.local/node-v22/bin/npm test` | `0` | **12 test files passed, 53 passed** in 3.18s (pre-existing React `act(...)` warnings in stderr). |
| Frontend production build | `/Users/ashish/.local/node-v22/bin/npm run build` | `0` | **Built cleanly** in 1.42s (2392 modules, no TypeScript errors). |

## 4. Remaining Known Limitations / Follow-Ups

- `backend/.venv` is broken/incomplete after the folder move; `backend/venv` is the working environment. Consolidating to one recreated virtualenv is recommended.
- `RainfallTrendsView` uses monthly aggregation for all three multi-year buttons (`1y`/`5y`/`10y`); weekly/daily slicing is available via the API for shorter windows (`7`/`30`/`90` days) and on `MainDashboardView` / `FloodAssessmentView`.
- Frontend test suite emits pre-existing React `act(...)` warnings on stderr.
- Cached CSV datasets (`2015-01-01`–`2026-10-28`) contain ~11.8 years of daily point-series records; full 10-year requests work cleanly today, while older/sparser district datasets would trigger the partial-history warning.
- No commits, pushes, merges, branch switches, deployments, or production changes were performed.

## Follow-up — Frontend test synchronization

- Await React updates in shell, navigation, district selection, environmental display and end-to-end regression tests.
- Isolated full Vitest run passed all 53 tests across 12 files. React act warnings fell from 85 to 4. The remaining four warnings originate in the scientific uploads test.
- Frontend production build passed in the isolated copy. Expected simulated API errors can still appear on test stderr.
