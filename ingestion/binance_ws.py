"""
Binance WebSocket client for real-time trade data ingestion.
"""
import asyncio
import json
import websockets
from typing import Callable, Optional, Dict
from ingestion.normalizer import TickNormalizer, NormalizedTick
from config.settings import BINANCE_WS_BASE_URL, DEFAULT_SYMBOLS
from utils.logging import setup_logger

logger = setup_logger(__name__)


class BinanceWebSocketClient:
    """
    Binance Futures WebSocket client with automatic reconnection and error handling.
    
    Creates one WebSocket connection per symbol for robustness.
    Subscribes to trade streams and normalizes ticks for downstream processing.
    """
    
    def __init__(
        self,
        symbols: Optional[list[str]] = None,
        on_tick: Optional[Callable[[NormalizedTick], None]] = None
    ):
        """
        Initialize WebSocket client.
        
        Args:
            symbols: List of symbols to subscribe to (defaults to config)
            on_tick: Callback function for each normalized tick
        """
        self.symbols = symbols or DEFAULT_SYMBOLS
        self.on_tick = on_tick
        self.normalizer = TickNormalizer()
        self._running = False
        # Store one WebSocket connection per symbol
        self._connections: Dict[str, Optional[websockets.WebSocketClientProtocol]] = {
            symbol: None for symbol in self.symbols
        }
        self._reconnect_delays: Dict[str, float] = {
            symbol: 1.0 for symbol in self.symbols
        }
        self._max_reconnect_delay = 60.0
    
    def _build_stream_url(self, symbol: str) -> str:
        """
        Build WebSocket URL for a single symbol.
        
        Binance Futures format: wss://fstream.binance.com/ws/<symbol>@trade
        Previous URL was incorrect: used Spot market (stream.binance.com) combined stream
        endpoint which returns 404 for Futures. Futures requires individual connections.
        
        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
        
        Returns:
            WebSocket URL string
        """
        symbol_lower = symbol.lower()
        return f"{BINANCE_WS_BASE_URL}{symbol_lower}@trade"
    
    async def _connect_symbol(self, symbol: str) -> websockets.WebSocketClientProtocol:
        """
        Establish WebSocket connection for a single symbol.
        
        Args:
            symbol: Trading symbol
        
        Returns:
            WebSocket connection
        
        Raises:
            ConnectionError: If connection fails
        """
        url = self._build_stream_url(symbol)
        logger.info(f"Connecting to Binance Futures WebSocket for {symbol}: {url}")
        
        try:
            ws = await websockets.connect(
                url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=10
            )
            logger.info(f"Successfully connected to Binance Futures WebSocket for {symbol}")
            return ws
        except Exception as e:
            logger.error(f"Failed to connect to Binance WebSocket for {symbol}: {e}")
            raise ConnectionError(f"WebSocket connection failed for {symbol}: {e}") from e
    
    async def _handle_message(self, message: str, symbol: str) -> None:
        """
        Process incoming WebSocket message.
        
        Binance Futures sends direct trade messages (not wrapped in stream/data):
        {
            "e": "trade",
            "E": 123456789,
            "s": "BTCUSDT",
            "p": "50000.00",
            "q": "0.1",
            "T": 123456785,
            ...
        }
        
        Args:
            message: Raw JSON message from Binance
            symbol: Trading symbol (for logging)
        """
        try:
            data = json.loads(message)
            
            # Binance Futures sends direct trade messages (not wrapped)
            # Previous code expected combined stream format with "stream"/"data" wrapper
            # which doesn't exist for individual Futures connections
            trade_data = data
            
            normalized = self.normalizer.normalize_binance_trade(trade_data)
            if normalized and self.on_tick:
                self.on_tick(normalized)
        
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse WebSocket message for {symbol}: {e}, message: {message[:100]}")
        except Exception as e:
            logger.error(f"Error handling WebSocket message for {symbol}: {e}")
    
    async def _run_symbol(self, symbol: str) -> None:
        """
        Run WebSocket connection for a single symbol with reconnection logic.
        
        Args:
            symbol: Trading symbol to connect for
        """
        while self._running:
            try:
                self._connections[symbol] = await self._connect_symbol(symbol)
                self._reconnect_delays[symbol] = 1.0  # Reset delay on successful connection
                
                async for message in self._connections[symbol]:
                    if not self._running:
                        break
                    await self._handle_message(message, symbol)
            
            except websockets.exceptions.ConnectionClosed:
                if self._running:
                    logger.warning(f"WebSocket connection closed for {symbol}, reconnecting...")
                    await asyncio.sleep(self._reconnect_delays[symbol])
                    self._reconnect_delays[symbol] = min(
                        self._reconnect_delays[symbol] * 2,
                        self._max_reconnect_delay
                    )
            
            except Exception as e:
                if self._running:
                    logger.error(f"WebSocket error for {symbol}: {e}, reconnecting...")
                    await asyncio.sleep(self._reconnect_delays[symbol])
                    self._reconnect_delays[symbol] = min(
                        self._reconnect_delays[symbol] * 2,
                        self._max_reconnect_delay
                    )
            
            finally:
                if self._connections[symbol]:
                    try:
                        await self._connections[symbol].close()
                    except Exception:
                        pass
                    self._connections[symbol] = None
    
    async def start(self) -> None:
        """Start WebSocket client for all symbols."""
        if self._running:
            logger.warning("WebSocket client already running")
            return
        
        self._running = True
        logger.info(f"Starting Binance Futures WebSocket client for {len(self.symbols)} symbols: {', '.join(self.symbols)}")
        
        # Create one connection task per symbol
        tasks = [self._run_symbol(symbol) for symbol in self.symbols]
        await asyncio.gather(*tasks)
    
    async def stop(self) -> None:
        """Stop WebSocket client for all symbols."""
        logger.info("Stopping Binance WebSocket client")
        self._running = False
        for symbol, ws in self._connections.items():
            if ws:
                try:
                    await ws.close()
                except Exception:
                    pass
                self._connections[symbol] = None

