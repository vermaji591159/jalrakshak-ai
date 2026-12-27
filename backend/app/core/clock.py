"""
JalRakshak — India Pilot Clock & Dataset Reference-Date Resolution

Uses Asia/Kolkata fixed offset (UTC+05:30; India observes no DST) so behavior is
identical on all Python 3.9+ platforms without requiring external tzdata.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional
import pandas as pd

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def today_ist_iso(now_utc: Optional[datetime] = None) -> str:
    """Returns current YYYY-MM-DD date in Asia/Kolkata."""
    base = now_utc or datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(IST).date().isoformat()


def resolve_reference_date(
    daily_df: pd.DataFrame,
    explicit: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> str:
    """
    Returns explicit reference_date when supplied (preserving replay & unit tests);
    otherwise anchors to the dataset's latest valid observation date, falling back
    to today's Asia/Kolkata date when no valid observations exist.
    """
    if explicit and explicit.strip():
        return explicit.strip()
    if (
        daily_df is not None
        and not daily_df.empty
        and "date" in daily_df.columns
        and "rainfall_mm" in daily_df.columns
    ):
        valid = daily_df.loc[daily_df["rainfall_mm"].notna(), "date"].dropna()
        if not valid.empty:
            return str(valid.max())[:10]
    return today_ist_iso(now_utc=now_utc)
