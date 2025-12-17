"""
SQLite persistence layer for historical data and exports.
"""
import sqlite3
import os
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from pathlib import Path
from storage.memory_store import OHLCBar
from ingestion.normalizer import NormalizedTick
from config.settings import SQLITE_DB_PATH, SQLITE_MAX_AGE_DAYS
from utils.logging import setup_logger
from utils.time import ensure_utc

logger = setup_logger(__name__)


class SQLiteStore:
    """
    SQLite persistence for ticks and bars.
    
    Used for:
    - Export functionality
    - Restart safety (recent data recovery)
    - Historical queries (≤ 1 day)
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """
        Initialize SQLite store.
        
        Args:
            db_path: Path to SQLite database (defaults to config)
        """
        self.db_path = db_path or SQLITE_DB_PATH
        
        # Ensure directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        self._init_schema()
        self._cleanup_old_data()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _init_schema(self) -> None:
        """Initialize database schema."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            
            # Ticks table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ticks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    price REAL NOT NULL,
                    qty REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Bars table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS bars (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL NOT NULL,
                    vwap REAL NOT NULL,
                    tick_count INTEGER NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(symbol, timeframe, timestamp)
                )
            """)
            
            # Indexes for performance
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_ticks_symbol_timestamp 
                ON ticks(symbol, timestamp)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_bars_symbol_timeframe_timestamp 
                ON bars(symbol, timeframe, timestamp)
            """)
            
            conn.commit()
            logger.info("SQLite schema initialized")
        
        except Exception as e:
            logger.error(f"Failed to initialize SQLite schema: {e}")
            raise
        finally:
            conn.close()
    
    def _cleanup_old_data(self) -> None:
        """Remove data older than MAX_AGE_DAYS."""
        cutoff = datetime.now() - timedelta(days=SQLITE_MAX_AGE_DAYS)
        cutoff_str = cutoff.isoformat()
        
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            
            deleted_ticks = cursor.execute(
                "DELETE FROM ticks WHERE timestamp < ?", (cutoff_str,)
            ).rowcount
            
            deleted_bars = cursor.execute(
                "DELETE FROM bars WHERE timestamp < ?", (cutoff_str,)
            ).rowcount
            
            conn.commit()
            
            if deleted_ticks > 0 or deleted_bars > 0:
                logger.info(
                    f"Cleaned up {deleted_ticks} ticks and {deleted_bars} bars "
                    f"older than {SQLITE_MAX_AGE_DAYS} days"
                )
        
        except Exception as e:
            logger.error(f"Failed to cleanup old data: {e}")
        finally:
            conn.close()
    
    def save_tick(self, tick: NormalizedTick) -> None:
        """
        Save a tick to database.
        
        Args:
            tick: Normalized tick to save
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO ticks (timestamp, symbol, price, qty)
                VALUES (?, ?, ?, ?)
            """, (
                ensure_utc(tick.timestamp).isoformat(),
                tick.symbol,
                tick.price,
                tick.qty
            ))
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to save tick: {e}")
        finally:
            conn.close()
    
    def save_bar(self, bar: OHLCBar, timeframe: str) -> None:
        """
        Save a bar to database.
        
        Args:
            bar: OHLC bar to save
            timeframe: Timeframe string ("1s", "1min", "5min")
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO bars 
                (timestamp, symbol, timeframe, open, high, low, close, volume, vwap, tick_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ensure_utc(bar.timestamp).isoformat(),
                bar.symbol,
                timeframe,
                bar.open,
                bar.high,
                bar.low,
                bar.close,
                bar.volume,
                bar.vwap,
                bar.tick_count
            ))
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to save bar: {e}")
        finally:
            conn.close()
    
    def get_recent_ticks(
        self,
        symbol: str,
        limit: int = 1000
    ) -> List[NormalizedTick]:
        """
        Get recent ticks from database.
        
        Args:
            symbol: Trading symbol
            limit: Maximum number of ticks
        
        Returns:
            List of normalized ticks
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT timestamp, symbol, price, qty
                FROM ticks
                WHERE symbol = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (symbol, limit))
            
            rows = cursor.fetchall()
            ticks = []
            for row in reversed(rows):  # Return in chronological order
                ticks.append(NormalizedTick(
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    symbol=row["symbol"],
                    price=row["price"],
                    qty=row["qty"]
                ))
            return ticks
        
        except Exception as e:
            logger.error(f"Failed to get recent ticks: {e}")
            return []
        finally:
            conn.close()
    
    def get_recent_bars(
        self,
        symbol: str,
        timeframe: str,
        limit: int = 1000
    ) -> List[OHLCBar]:
        """
        Get recent bars from database.
        
        Args:
            symbol: Trading symbol
            timeframe: Timeframe string
            limit: Maximum number of bars
        
        Returns:
            List of OHLC bars
        """
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT timestamp, symbol, open, high, low, close, volume, vwap, tick_count
                FROM bars
                WHERE symbol = ? AND timeframe = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (symbol, timeframe, limit))
            
            rows = cursor.fetchall()
            bars = []
            for row in reversed(rows):  # Return in chronological order
                bars.append(OHLCBar(
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    symbol=row["symbol"],
                    open=row["open"],
                    high=row["high"],
                    low=row["low"],
                    close=row["close"],
                    volume=row["volume"],
                    vwap=row["vwap"],
                    tick_count=row["tick_count"]
                ))
            return bars
        
        except Exception as e:
            logger.error(f"Failed to get recent bars: {e}")
            return []
        finally:
            conn.close()

