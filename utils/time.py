"""
Time utility functions for timestamp handling and conversion.
"""
from datetime import datetime, timezone
from typing import Optional
import pandas as pd


def now_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


def timestamp_to_datetime(ts: float) -> datetime:
    """Convert Unix timestamp (seconds) to datetime."""
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def datetime_to_timestamp(dt: datetime) -> float:
    """Convert datetime to Unix timestamp (seconds)."""
    return dt.timestamp()


def ensure_utc(dt: datetime) -> datetime:
    """Ensure datetime is timezone-aware and in UTC."""
    if dt.tzinfo is None:
        # Assume naive datetime is UTC
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def pandas_timestamp_to_datetime(ts: pd.Timestamp) -> datetime:
    """Convert pandas Timestamp to datetime."""
    if ts.tz is None:
        return ts.to_pydatetime().replace(tzinfo=timezone.utc)
    return ts.to_pydatetime()


def format_timestamp(dt: datetime, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """Format datetime as string."""
    return dt.strftime(fmt)

