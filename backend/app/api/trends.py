from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List
import pandas as pd
from datetime import datetime

from ..pipeline.ingestion import DataIngestionService
from ..pipeline.chirps_pipeline import CHIRPSPipeline
from ..pipeline.spatial_aggregation import SpatialAggregationError
from ..providers.rainfall import CachedRainfallDatasetProvider
from ..schemas.trends import RainfallTrendsResponse, RainfallSeriesPoint
from ..engine.indicators import count_wet_days

router = APIRouter(prefix="/trends", tags=["Rainfall Trends"])
ingestion_service = DataIngestionService()
rainfall_provider = CachedRainfallDatasetProvider(ingestion_service=ingestion_service)

@router.get("/rainfall", response_model=RainfallTrendsResponse)
def get_rainfall_trends(
    location: str = Query("gorakhpur", description="District identifier (gorakhpur or mahoba)"),
    range: str = Query("30", description="Time window days: 7, 30, 90, 365, 1825 (5y), or 3650 (10y)"),
    aggregation: str = Query("daily", description="Time aggregation: daily, weekly, monthly"),
    mode: str = Query("demo", description="Data mode: 'demo' or 'verified'")
) -> RainfallTrendsResponse:
    try:
        district_info = ingestion_service.get_district_info(location)
        df = rainfall_provider.get_dataframe(location, mode=mode)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    df["date"] = pd.to_datetime(df["date"])

    # Determine slice by range (accepts numeric days, 'd'-suffixed days, and '1y'/'5y'/'10y' aliases)
    days_map = {
        "7": 7,
        "30": 30,
        "90": 90,
        "365": 365,
        "1825": 1825,
        "3650": 3650,
        "1y": 365,
        "5y": 1825,
        "10y": 3650,
    }
    raw_range = range.strip().lower()
    normalized_range = raw_range if raw_range in days_map else raw_range.rstrip("d")
    if normalized_range not in days_map:
        raise HTTPException(
            status_code=400,
            detail="Unsupported range. Use 7, 30, 90, 365 (1y), 1825 (5y), or 3650 (10y).",
        )
    n_days = days_map[normalized_range]

    # Slice recent N days
    sub_df = df.sort_values(by="date").tail(n_days).copy()
    available_days = len(sub_df)
    if not sub_df.empty:
        win_start = sub_df["date"].min().strftime("%Y-%m-%d")
        win_end = sub_df["date"].max().strftime("%Y-%m-%d")
        observation_window = f"{win_start} to {win_end} ({available_days} days available of {n_days} requested)"
    else:
        observation_window = f"No observations available ({n_days} days requested)"

    # Load 1991-2020 climatological monthly baselines from the single source of truth
    clean_location = location.lower().replace("district-", "").strip()
    region_id = f"district-{clean_location}"
    try:
        # Validate that a calibrated climatological baseline exists for this district
        CHIRPSPipeline.get_district_monthly_normal(region_id, 1)
    except SpatialAggregationError:
        raise HTTPException(status_code=400, detail="Historical baseline unavailable for this district.")

    def _month_baseline(month_num: int) -> float:
        return CHIRPSPipeline.get_district_monthly_normal(region_id, month_num)

    # Multi-year and 1-year windows are aggregated monthly for readable, consistent comparisons.
    effective_aggregation = "monthly" if (aggregation == "monthly" or n_days >= 365) else aggregation

    series_points: List[RainfallSeriesPoint] = []

    if effective_aggregation == "monthly":
        # Group chronologically by (year, month) to avoid merging different years of the same month
        sub_df["year_month"] = sub_df["date"].dt.to_period("M")
        monthly_grp = (
            sub_df.groupby("year_month", sort=True)["rainfall_mm"]
            .agg(total=lambda s: s.sum(min_count=1), observed_days="count")
            .reset_index()
        )

        for _, row in monthly_grp.iterrows():
            period = row["year_month"]
            m_num = int(period.month)
            raw_obs = row["total"]
            observed_days = int(row["observed_days"])
            full_month_days = int(period.days_in_month)
            month_normal = float(_month_baseline(m_num))
            # Prorate baseline for partial boundary months (or months with missing days)
            if observed_days > 0 and observed_days < full_month_days:
                hist = round(month_normal * (observed_days / full_month_days), 1)
            else:
                hist = month_normal
            label = period.strftime("%b %Y")
            if pd.isna(raw_obs):
                series_points.append(
                    RainfallSeriesPoint(
                        date=label,
                        observed_rainfall_mm=None,
                        historical_avg_mm=month_normal,
                        anomaly_percentage=None,
                        is_zero_measured=False,
                        is_missing=True,
                        data_quality="missing",
                    )
                )
            else:
                obs = float(raw_obs)
                diff = round(((obs - hist) / hist) * 100.0, 1) if hist > 0 else 0.0
                is_zero = obs == 0.0
                series_points.append(
                    RainfallSeriesPoint(
                        date=label,
                        observed_rainfall_mm=round(obs, 1),
                        historical_avg_mm=hist,
                        anomaly_percentage=diff,
                        is_zero_measured=is_zero,
                        is_missing=False,
                        data_quality="zero_precipitation" if is_zero else "observed",
                    )
                )
    elif effective_aggregation == "weekly":
        # Resample by 7 days
        weekly = sub_df.set_index("date")["rainfall_mm"].resample("W").sum(min_count=1).reset_index()
        for idx, row in weekly.iterrows():
            raw_obs = row["rainfall_mm"]
            month_num = int(row["date"].month)
            daily_mean = _month_baseline(month_num) / 30.0
            hist = round(daily_mean * 7.0, 1)
            if pd.isna(raw_obs):
                series_points.append(
                    RainfallSeriesPoint(
                        date=row["date"].strftime("%b %d"),
                        observed_rainfall_mm=None,
                        historical_avg_mm=hist,
                        is_zero_measured=False,
                        is_missing=True,
                        data_quality="missing",
                    )
                )
            else:
                obs = float(raw_obs)
                is_zero = obs == 0.0
                series_points.append(
                    RainfallSeriesPoint(
                        date=row["date"].strftime("%b %d"),
                        observed_rainfall_mm=round(obs, 1),
                        historical_avg_mm=hist,
                        is_zero_measured=is_zero,
                        is_missing=False,
                        data_quality="zero_precipitation" if is_zero else "observed",
                    )
                )
    else:
        # Daily
        for idx, row in sub_df.iterrows():
            raw_obs = row["rainfall_mm"]
            m_num = int(row["date"].month)
            daily_hist = round(_month_baseline(m_num) / 30.0, 1)
            if pd.isna(raw_obs):
                series_points.append(
                    RainfallSeriesPoint(
                        date=row["date"].strftime("%b %d"),
                        observed_rainfall_mm=None,
                        historical_avg_mm=daily_hist,
                        is_zero_measured=False,
                        is_missing=True,
                        data_quality="missing",
                    )
                )
            else:
                obs = float(raw_obs)
                is_zero = obs == 0.0
                series_points.append(
                    RainfallSeriesPoint(
                        date=row["date"].strftime("%b %d"),
                        observed_rainfall_mm=round(obs, 1),
                        historical_avg_mm=daily_hist,
                        is_zero_measured=is_zero,
                        is_missing=False,
                        data_quality="zero_precipitation" if is_zero else "observed",
                    )
                )

    valid_sub = sub_df["rainfall_mm"].dropna()
    observed_baseline_sum = sum(p.historical_avg_mm for p in series_points if not p.is_missing)

    if valid_sub.empty:
        total_rain = None
        wet_days = None
        max_daily_val = None
        max_daily_dt = None
        departure_pct = None
        data_coverage_pct = 0.0
        is_data_avail = False
        baseline_avg_out = None
    else:
        total_rain = round(float(valid_sub.sum()), 1)
        wet_days = count_wet_days(sub_df, threshold_mm=2.5)
        max_idx = valid_sub.idxmax()
        max_daily_val = float(valid_sub.loc[max_idx])
        max_daily_dt = sub_df.loc[max_idx, "date"].strftime("%Y-%m-%d")
        departure_pct = (
            round(((total_rain - observed_baseline_sum) / observed_baseline_sum) * 100.0, 1)
            if observed_baseline_sum > 0
            else None
        )
        data_coverage_pct = round((len(valid_sub) / len(sub_df)) * 100.0, 1) if not sub_df.empty else 0.0
        is_data_avail = True
        baseline_avg_out = round(observed_baseline_sum, 1)

    is_demo = (mode == "demo")
    if mode == "live":
        data_mode = "LIVE_MODEL"
        sources_list = ["Open-Meteo Weather Forecast (NWP)", "ECMWF IFS / GFS Blended", "CHIRPS Baseline Normals"]
    elif is_demo:
        data_mode = "DEMONSTRATION"
        sources_list = ["Local demonstration fixture (simulated daily series)"]
    else:
        data_mode = "CACHED_VERIFIED"
        sources_list = ["Open-Meteo historical archive (cached point series)"]

    return RainfallTrendsResponse(
        location_id=district_info["id"],
        location_name=district_info["name"],
        aggregation=effective_aggregation,
        time_period=f"{n_days} days",
        total_rainfall_mm=total_rain,
        historical_baseline_avg_mm=baseline_avg_out,
        wet_days_count=wet_days,
        max_daily_rainfall_mm=round(max_daily_val, 1) if max_daily_val is not None else None,
        max_daily_date=max_daily_dt,
        departure_percentage=departure_pct,
        data_coverage_pct=data_coverage_pct,
        is_data_available=is_data_avail,
        requested_days=n_days,
        available_days=available_days,
        observation_window=observation_window,
        data_mode=data_mode,
        is_demo_data=is_demo,
        sources=sources_list,
        series=series_points,
    )
