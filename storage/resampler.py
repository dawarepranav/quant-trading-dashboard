"""
Incremental OHLC resampling from ticks.
"""
from typing import Optional
from ingestion.normalizer import NormalizedTick
from storage.memory_store import MemoryStore, OHLCBar
from utils.logging import setup_logger

logger = setup_logger(__name__)


class Resampler:
    """
    Handles incremental resampling of ticks into OHLC bars.
    
    Integrates with MemoryStore to update bars as ticks arrive.
    """
    
    def __init__(self, memory_store: MemoryStore):
        """
        Initialize resampler.
        
        Args:
            memory_store: Memory store instance to update
        """
        self.memory_store = memory_store
    
    def process_tick(self, tick: NormalizedTick) -> None:
        """
        Process a tick and update all relevant bars.
        
        Args:
            tick: Normalized tick to process
        """
        # Update bars for all timeframes
        for timeframe in ["1s", "1min", "5min"]:
            completed_bar = self.memory_store.update_bar(
                symbol=tick.symbol,
                timeframe=timeframe,
                tick=tick
            )
            
            # If a bar just completed, we could trigger analytics here
            # For now, we just update the store
            if completed_bar:
                logger.debug(
                    f"Completed {timeframe} bar for {tick.symbol} at {completed_bar.timestamp}"
                )

