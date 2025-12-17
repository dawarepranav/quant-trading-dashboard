"""
Time-based sampling hooks for resampling ticks into bars.
"""
from typing import Callable, Optional
from datetime import datetime, timedelta
from collections import defaultdict
from ingestion.normalizer import NormalizedTick
from utils.logging import setup_logger

logger = setup_logger(__name__)


class TickSampler:
    """
    Manages time-based sampling hooks for resampling ticks.
    
    Calls registered callbacks when a new bar should be created
    for a given timeframe (1s, 1m, 5m).
    """
    
    def __init__(self):
        """Initialize sampler with empty callback registry."""
        # Map: (symbol, timeframe) -> list of callbacks
        self._callbacks: dict[tuple[str, str], list[Callable]] = defaultdict(list)
        # Map: (symbol, timeframe) -> last bar timestamp
        self._last_bar_time: dict[tuple[str, str], Optional[datetime]] = {}
    
    def register_callback(
        self,
        symbol: str,
        timeframe: str,
        callback: Callable[[NormalizedTick], None]
    ) -> None:
        """
        Register a callback for bar creation events.
        
        Args:
            symbol: Trading symbol
            timeframe: One of "1s", "1min", "5min"
            callback: Function to call when new bar starts
        """
        key = (symbol, timeframe)
        if callback not in self._callbacks[key]:
            self._callbacks[key].append(callback)
            logger.debug(f"Registered {timeframe} callback for {symbol}")
    
    def process_tick(self, tick: NormalizedTick) -> None:
        """
        Process a tick and trigger callbacks if new bars are needed.
        
        Args:
            tick: Normalized tick to process
        """
        for timeframe in ["1s", "1min", "5min"]:
            key = (tick.symbol, timeframe)
            
            # Determine if we need a new bar
            bar_time = self._get_bar_timestamp(tick.timestamp, timeframe)
            last_bar = self._last_bar_time.get(key)
            
            if last_bar is None or bar_time > last_bar:
                # New bar started - trigger callbacks
                self._last_bar_time[key] = bar_time
                for callback in self._callbacks[key]:
                    try:
                        callback(tick)
                    except Exception as e:
                        logger.error(
                            f"Error in sampler callback for {tick.symbol} {timeframe}: {e}"
                        )
    
    @staticmethod
    def _get_bar_timestamp(timestamp: datetime, timeframe: str) -> datetime:
        """
        Get the bar start timestamp for a given tick timestamp.
        
        Args:
            timestamp: Tick timestamp
            timeframe: "1s", "1min", or "5min"
        
        Returns:
            Bar start timestamp (floored to interval)
        """
        if timeframe == "1s":
            # Floor to second
            return timestamp.replace(microsecond=0)
        elif timeframe == "1min":
            # Floor to minute
            return timestamp.replace(second=0, microsecond=0)
        elif timeframe == "5min":
            # Floor to 5-minute interval
            minute = (timestamp.minute // 5) * 5
            return timestamp.replace(minute=minute, second=0, microsecond=0)
        else:
            raise ValueError(f"Unknown timeframe: {timeframe}")

