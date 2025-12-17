"""
In-memory rolling buffers for tick and bar data.
"""
from collections import deque
from dataclasses import dataclass
from typing import Dict, Deque, Optional, List
from datetime import datetime
from ingestion.normalizer import NormalizedTick
from config.settings import WindowConfig
from utils.logging import setup_logger

logger = setup_logger(__name__)


@dataclass
class OHLCBar:
    """OHLC bar data structure."""
    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    vwap: float  # Volume-weighted average price
    tick_count: int


class MemoryStore:
    """
    In-memory rolling store for ticks and resampled bars.
    
    Maintains fixed-size deques to prevent unbounded memory growth.
    """
    
    def __init__(self, config: Optional[WindowConfig] = None):
        """
        Initialize memory store with rolling buffers.
        
        Args:
            config: Window configuration (defaults to WindowConfig())
        """
        self.config = config or WindowConfig()
        
        # Rolling buffers: symbol -> deque of ticks/bars
        self._ticks: Dict[str, Deque[NormalizedTick]] = {}
        self._bars_1s: Dict[str, Deque[OHLCBar]] = {}
        self._bars_1m: Dict[str, Deque[OHLCBar]] = {}
        self._bars_5m: Dict[str, Deque[OHLCBar]] = {}
        
        # Current bar being built (incremental updates)
        self._current_bars_1s: Dict[str, Optional[OHLCBar]] = {}
        self._current_bars_1m: Dict[str, Optional[OHLCBar]] = {}
        self._current_bars_5m: Dict[str, Optional[OHLCBar]] = {}
    
    def add_tick(self, tick: NormalizedTick) -> None:
        """
        Add a tick to the rolling buffer.
        
        Args:
            tick: Normalized tick to add
        """
        symbol = tick.symbol
        
        # Initialize deque if needed
        if symbol not in self._ticks:
            self._ticks[symbol] = deque(maxlen=self.config.tick_window)
        
        # Add tick
        self._ticks[symbol].append(tick)
    
    def get_ticks(
        self,
        symbol: str,
        limit: Optional[int] = None
    ) -> List[NormalizedTick]:
        """
        Get recent ticks for a symbol.
        
        Args:
            symbol: Trading symbol
            limit: Maximum number of ticks to return (None = all)
        
        Returns:
            List of ticks (most recent last)
        """
        if symbol not in self._ticks:
            return []
        
        ticks = list(self._ticks[symbol])
        if limit:
            return ticks[-limit:]
        return ticks
    
    def update_bar(
        self,
        symbol: str,
        timeframe: str,
        tick: NormalizedTick
    ) -> Optional[OHLCBar]:
        """
        Incrementally update or create a bar for the given timeframe.
        
        Args:
            symbol: Trading symbol
            timeframe: "1s", "1min", or "5min"
            tick: New tick to incorporate
        
        Returns:
            Completed bar if bar just closed, None otherwise
        """
        # Select appropriate storage
        current_bars = self._get_current_bars_dict(timeframe)
        completed_bars = self._get_completed_bars_dict(timeframe)
        
        if symbol not in current_bars:
            current_bars[symbol] = None
        if symbol not in completed_bars:
            completed_bars[symbol] = deque(maxlen=self._get_window_size(timeframe))
        
        current = current_bars[symbol]
        
        # Determine bar timestamp
        from ingestion.sampler import TickSampler
        bar_timestamp = TickSampler._get_bar_timestamp(tick.timestamp, timeframe)
        
        # Check if we need a new bar
        if current is None or current.timestamp < bar_timestamp:
            # Close previous bar if exists
            if current is not None:
                completed_bars[symbol].append(current)
            
            # Start new bar
            current_bars[symbol] = OHLCBar(
                timestamp=bar_timestamp,
                symbol=symbol,
                open=tick.price,
                high=tick.price,
                low=tick.price,
                close=tick.price,
                volume=tick.qty,
                vwap=tick.price,
                tick_count=1
            )
            return None
        
        # Update existing bar
        current.high = max(current.high, tick.price)
        current.low = min(current.low, tick.price)
        current.close = tick.price
        current.volume += tick.qty
        current.tick_count += 1
        
        # Update VWAP incrementally
        total_value = current.vwap * (current.volume - tick.qty) + tick.price * tick.qty
        current.vwap = total_value / current.volume
        
        return None
    
    def get_bars(
        self,
        symbol: str,
        timeframe: str,
        limit: Optional[int] = None
    ) -> List[OHLCBar]:
        """
        Get recent bars for a symbol and timeframe.
        
        Args:
            symbol: Trading symbol
            timeframe: "1s", "1min", or "5min"
            limit: Maximum number of bars to return (None = all)
        
        Returns:
            List of bars (most recent last)
        """
        bars_dict = self._get_completed_bars_dict(timeframe)
        
        if symbol not in bars_dict:
            return []
        
        bars = list(bars_dict[symbol])
        if limit:
            return bars[-limit:]
        return bars
    
    def get_current_bar(
        self,
        symbol: str,
        timeframe: str
    ) -> Optional[OHLCBar]:
        """
        Get the current (incomplete) bar for a symbol and timeframe.
        
        Args:
            symbol: Trading symbol
            timeframe: "1s", "1min", or "5min"
        
        Returns:
            Current bar or None
        """
        current_bars = self._get_current_bars_dict(timeframe)
        return current_bars.get(symbol)
    
    def _get_current_bars_dict(self, timeframe: str) -> Dict[str, Optional[OHLCBar]]:
        """Get dictionary of current bars for timeframe."""
        if timeframe == "1s":
            return self._current_bars_1s
        elif timeframe == "1min":
            return self._current_bars_1m
        elif timeframe == "5min":
            return self._current_bars_5m
        else:
            raise ValueError(f"Unknown timeframe: {timeframe}")
    
    def _get_completed_bars_dict(self, timeframe: str) -> Dict[str, Deque[OHLCBar]]:
        """Get dictionary of completed bars for timeframe."""
        if timeframe == "1s":
            return self._bars_1s
        elif timeframe == "1min":
            return self._bars_1m
        elif timeframe == "5min":
            return self._bars_5m
        else:
            raise ValueError(f"Unknown timeframe: {timeframe}")
    
    def _get_window_size(self, timeframe: str) -> int:
        """Get window size for timeframe."""
        if timeframe == "1s":
            return self.config.seconds_window
        elif timeframe == "1min":
            return self.config.minutes_1_window
        elif timeframe == "5min":
            return self.config.minutes_5_window
        else:
            raise ValueError(f"Unknown timeframe: {timeframe}")
    
    def get_all_symbols(self) -> List[str]:
        """Get list of all symbols with data."""
        symbols = set(self._ticks.keys())
        symbols.update(self._bars_1s.keys())
        symbols.update(self._bars_1m.keys())
        symbols.update(self._bars_5m.keys())
        return sorted(list(symbols))

