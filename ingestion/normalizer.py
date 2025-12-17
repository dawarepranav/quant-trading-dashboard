"""
Tick data normalization for consistent schema across data sources.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Any, Optional
from utils.time import timestamp_to_datetime, ensure_utc
from utils.logging import setup_logger

logger = setup_logger(__name__)


@dataclass
class NormalizedTick:
    """
    Normalized tick data structure.
    
    All ticks from any source should conform to this schema.
    """
    timestamp: datetime
    symbol: str
    price: float
    qty: float
    
    def __post_init__(self):
        """Ensure timestamp is UTC-aware."""
        self.timestamp = ensure_utc(self.timestamp)


class TickNormalizer:
    """
    Normalizes tick data from various sources to a common schema.
    
    Designed to be extensible for future data sources (CSV, REST, CME, etc.).
    """
    
    @staticmethod
    def normalize_binance_trade(trade_data: Dict[str, Any]) -> Optional[NormalizedTick]:
        """
        Normalize Binance WebSocket trade message.
        
        Binance trade message format:
        {
            "e": "trade",
            "E": 123456789,
            "s": "BTCUSDT",
            "t": 12345,
            "p": "0.001",
            "q": "100",
            "b": 88,
            "a": 90,
            "T": 123456785,
            "m": true,
            "M": true
        }
        
        Args:
            trade_data: Raw trade message from Binance
        
        Returns:
            NormalizedTick or None if normalization fails
        """
        try:
            if trade_data.get("e") != "trade":
                return None
            
            symbol = trade_data.get("s")
            if not symbol:
                return None
            
            # Binance provides timestamp in milliseconds
            # For Futures, "T" is trade time (more accurate), "E" is event time
            # Prioritize "T" for trade execution time
            timestamp_ms = trade_data.get("T", trade_data.get("E", 0))
            timestamp = timestamp_to_datetime(timestamp_ms / 1000.0)
            
            price = float(trade_data.get("p", 0))
            qty = float(trade_data.get("q", 0))
            
            if price <= 0 or qty <= 0:
                logger.warning(f"Invalid price or qty in trade: {trade_data}")
                return None
            
            return NormalizedTick(
                timestamp=timestamp,
                symbol=symbol,
                price=price,
                qty=qty
            )
        
        except (ValueError, KeyError, TypeError) as e:
            logger.error(f"Failed to normalize Binance trade: {e}, data: {trade_data}")
            return None
    
    @staticmethod
    def normalize_generic(
        timestamp: datetime,
        symbol: str,
        price: float,
        qty: float
    ) -> NormalizedTick:
        """
        Create normalized tick from generic parameters.
        
        Useful for testing or future CSV/REST sources.
        
        Args:
            timestamp: Trade timestamp
            symbol: Trading symbol
            price: Trade price
            qty: Trade quantity
        
        Returns:
            NormalizedTick
        """
        return NormalizedTick(
            timestamp=ensure_utc(timestamp),
            symbol=symbol,
            price=price,
            qty=qty
        )

