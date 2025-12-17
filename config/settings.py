"""
Configuration settings for the trading analytics application.
"""
from typing import List, Dict, Any
from dataclasses import dataclass
from datetime import timedelta

@dataclass
class SymbolConfig:
    """Configuration for a trading symbol."""
    symbol: str
    base_asset: str
    quote_asset: str

@dataclass
class WindowConfig:
    """Configuration for rolling windows."""
    tick_window: int = 10000  # Last 10k ticks
    seconds_window: int = 300  # 5 minutes of 1s bars
    minutes_1_window: int = 60  # 1 hour of 1m bars
    minutes_5_window: int = 24  # 2 hours of 5m bars

# Default symbols to track
DEFAULT_SYMBOLS: List[str] = [
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT"
]

# Binance WebSocket configuration
# Using Binance Futures endpoint (fstream.binance.com) instead of Spot (stream.binance.com)
# Previous URL was incorrect: used Spot market combined stream endpoint which returns 404 for Futures
BINANCE_WS_BASE_URL: str = "wss://fstream.binance.com/ws/"

# Resampling intervals
RESAMPLE_1S: str = "1s"
RESAMPLE_1M: str = "1min"
RESAMPLE_5M: str = "5min"

# Analytics defaults
DEFAULT_CORRELATION_WINDOW: int = 100  # Ticks for correlation
DEFAULT_ZSCORE_WINDOW: int = 100  # Ticks for z-score
DEFAULT_ADF_LAGS: int = 1  # ADF test lags
DEFAULT_KALMAN_OBSERVATION_COV: float = 0.1
DEFAULT_KALMAN_TRANSITION_COV: float = 0.1

# Alert thresholds
ALERT_ZSCORE_THRESHOLD: float = 2.5
ALERT_SPREAD_THRESHOLD_PCT: float = 0.5  # 0.5% spread threshold
ALERT_CORRELATION_THRESHOLD: float = 0.95

# SQLite configuration
SQLITE_DB_PATH: str = "exports/trading_data.db"
SQLITE_MAX_AGE_DAYS: int = 1

# Frontend defaults
FRONTEND_PORT: int = 8050
FRONTEND_HOST: str = "127.0.0.1"
FRONTEND_REFRESH_INTERVAL_MS: int = 1000  # 1 second

# Logging
LOG_LEVEL: str = "INFO"
LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# Export paths
EXPORT_DIR: str = "exports"

