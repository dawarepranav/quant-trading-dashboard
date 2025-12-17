"""
Main entry point for the real-time trading analytics application.

Run with: python app.py
"""
import asyncio
import threading
from typing import Dict, Any
from config.settings import DEFAULT_SYMBOLS
from ingestion.binance_ws import BinanceWebSocketClient
from ingestion.sampler import TickSampler
from storage.memory_store import MemoryStore
from storage.sqlite_store import SQLiteStore
from storage.resampler import Resampler
from analytics.price_stats import compute_zscore, compute_spread
from analytics.regression import compute_ols_hedge_ratio
from analytics.correlation import compute_rolling_correlation
from alerts.engine import AlertEngine
from frontend.dashboard import TradingDashboard
from utils.logging import setup_logger

logger = setup_logger(__name__)


class TradingApplication:
    """
    Main application orchestrator.
    
    Coordinates:
    - WebSocket ingestion
    - Data storage
    - Analytics computation
    - Alert generation
    - Frontend display
    """
    
    def __init__(self):
        """Initialize application components."""
        # Storage
        self.memory_store = MemoryStore()
        self.sqlite_store = SQLiteStore()
        self.resampler = Resampler(self.memory_store)
        
        # Sampling
        self.sampler = TickSampler()
        self._setup_sampler_callbacks()
        
        # Analytics state (shared between threads)
        self.analytics_state: Dict[str, Any] = {}
        
        # Alerts
        self.alert_engine = AlertEngine()
        
        # WebSocket client
        self.ws_client = BinanceWebSocketClient(
            symbols=DEFAULT_SYMBOLS,
            on_tick=self._handle_tick
        )
        
        # Frontend
        self.dashboard = TradingDashboard(
            memory_store=self.memory_store,
            sqlite_store=self.sqlite_store,
            alert_engine=self.alert_engine,
            analytics_state=self.analytics_state
        )
        
        # Control flags
        self._running = False
    
    def _setup_sampler_callbacks(self) -> None:
        """Set up sampler callbacks for bar creation."""
        for symbol in DEFAULT_SYMBOLS:
            for timeframe in ["1s", "1min", "5min"]:
                self.sampler.register_callback(
                    symbol=symbol,
                    timeframe=timeframe,
                    callback=lambda tick, tf=timeframe, s=symbol: self._on_new_bar(tick, tf, s)
                )
    
    def _on_new_bar(self, tick, timeframe: str, symbol: str) -> None:
        """
        Callback when a new bar starts.
        
        Args:
            tick: Tick that triggered new bar
            timeframe: Timeframe of the bar
            symbol: Trading symbol
        """
        # Get current bar from memory store
        current_bar = self.memory_store.get_current_bar(symbol, timeframe)
        if current_bar:
            # Save completed bar to SQLite
            self.sqlite_store.save_bar(current_bar, timeframe)
    
    def _handle_tick(self, tick) -> None:
        """
        Handle incoming normalized tick.
        
        This is the main data flow entry point.
        
        Args:
            tick: Normalized tick
        """
        try:
            # Store tick in memory
            self.memory_store.add_tick(tick)
            
            # Save to SQLite (async, non-blocking)
            self.sqlite_store.save_tick(tick)
            
            # Update resampled bars
            self.resampler.process_tick(tick)
            
            # Process for sampling (triggers bar callbacks)
            self.sampler.process_tick(tick)
            
            # Compute analytics (non-blocking, periodic)
            self._compute_analytics(tick)
        
        except Exception as e:
            logger.error(f"Error handling tick: {e}", exc_info=True)
    
    def _compute_analytics(self, tick) -> None:
        """
        Compute analytics for the tick.
        
        This runs synchronously but is designed to be fast.
        For production, could be moved to a separate thread/queue.
        
        Args:
            tick: Latest tick
        """
        try:
            symbol = tick.symbol
            
            # Get recent ticks
            ticks = self.memory_store.get_ticks(symbol, limit=1000)
            if len(ticks) < 10:
                return
            
            prices = [t.price for t in ticks]
            
            # Compute z-score
            zscore = compute_zscore(prices, window=100)
            
            # Check z-score alert
            self.alert_engine.check_zscore_alert(symbol, zscore)
            
            # Store in analytics state
            self.analytics_state[f"zscore_{symbol}"] = zscore
            
            # If we have multiple symbols, compute pairs analytics
            symbols = self.memory_store.get_all_symbols()
            if len(symbols) >= 2:
                symbol1, symbol2 = symbols[0], symbols[1]
                
                ticks1 = self.memory_store.get_ticks(symbol1, limit=1000)
                ticks2 = self.memory_store.get_ticks(symbol2, limit=1000)
                
                if len(ticks1) >= 10 and len(ticks2) >= 10:
                    prices1 = [t.price for t in ticks1]
                    prices2 = [t.price for t in ticks2]
                    
                    # Align lengths
                    min_len = min(len(prices1), len(prices2))
                    prices1 = prices1[-min_len:]
                    prices2 = prices2[-min_len:]
                    
                    # Compute hedge ratio
                    hedge_result = compute_ols_hedge_ratio(prices1, prices2)
                    self.analytics_state[f"hedge_ratio_{symbol1}_{symbol2}"] = hedge_result
                    
                    # Compute spread
                    current_spread = compute_spread(
                        prices1[-1],
                        prices2[-1],
                        hedge_result["hedge_ratio"]
                    )
                    spread_pct = (current_spread / prices1[-1]) * 100 if prices1[-1] > 0 else 0
                    
                    # Check spread alert
                    self.alert_engine.check_spread_alert(
                        symbol1, symbol2, current_spread, spread_pct
                    )
                    
                    # Compute correlation
                    if len(prices1) >= 50:
                        corr = compute_rolling_correlation(prices1, prices2, window=50)
                        if corr:
                            self.analytics_state[f"correlation_{symbol1}_{symbol2}"] = corr[-1]
                            
                            # Check correlation alert
                            self.alert_engine.check_correlation_alert(
                                symbol1, symbol2, corr[-1]
                            )
        
        except Exception as e:
            logger.error(f"Error computing analytics: {e}", exc_info=True)
    
    async def _run_websocket(self) -> None:
        """Run WebSocket client in asyncio event loop."""
        await self.ws_client.start()
    
    def _run_websocket_thread(self) -> None:
        """Run WebSocket in a separate thread."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self._run_websocket())
    
    def start(self) -> None:
        """Start the application."""
        if self._running:
            logger.warning("Application already running")
            return
        
        self._running = True
        logger.info("Starting Trading Analytics Application")
        
        # Start WebSocket in background thread
        ws_thread = threading.Thread(target=self._run_websocket_thread, daemon=True)
        ws_thread.start()
        logger.info("WebSocket client started")
        
        # Start frontend (blocks)
        logger.info("Starting Dash frontend...")
        self.dashboard.run(debug=False)
    
    def stop(self) -> None:
        """Stop the application."""
        logger.info("Stopping application")
        self._running = False
        # WebSocket will stop when event loop ends
        # Frontend stops on Ctrl+C


def main():
    """Main entry point."""
    app = TradingApplication()
    
    try:
        app.start()
    except KeyboardInterrupt:
        logger.info("Received interrupt signal")
        app.stop()
    except Exception as e:
        logger.error(f"Application error: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()

