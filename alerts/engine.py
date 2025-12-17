"""
Rule-based alert engine for trading signals.
"""
from typing import Dict, List, Callable, Optional, Any
from datetime import datetime
from collections import deque
from config.settings import (
    ALERT_ZSCORE_THRESHOLD,
    ALERT_SPREAD_THRESHOLD_PCT,
    ALERT_CORRELATION_THRESHOLD
)
from utils.logging import setup_logger

logger = setup_logger(__name__)


class Alert:
    """Alert data structure."""
    
    def __init__(
        self,
        alert_type: str,
        symbol: str,
        message: str,
        severity: str = "info",
        data: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize alert.
        
        Args:
            alert_type: Type of alert (e.g., "zscore", "spread", "correlation")
            symbol: Trading symbol
            message: Human-readable message
            severity: "info", "warning", "critical"
            data: Additional data dictionary
        """
        self.timestamp = datetime.utcnow()
        self.alert_type = alert_type
        self.symbol = symbol
        self.message = message
        self.severity = severity
        self.data = data or {}
    
    def __repr__(self) -> str:
        return f"Alert({self.alert_type}, {self.symbol}, {self.severity})"


class AlertEngine:
    """
    Non-blocking alert engine for rule-based notifications.
    
    Designed to be extensible for Slack, email, execution systems.
    """
    
    def __init__(self, max_alerts: int = 1000):
        """
        Initialize alert engine.
        
        Args:
            max_alerts: Maximum number of alerts to keep in memory
        """
        self.max_alerts = max_alerts
        self._alerts: deque = deque(maxlen=max_alerts)
        self._callbacks: List[Callable[[Alert], None]] = []
        self._alert_history: Dict[str, datetime] = {}  # Track last alert per type+symbol
    
    def register_callback(self, callback: Callable[[Alert], None]) -> None:
        """
        Register a callback for alerts.
        
        Args:
            callback: Function to call when alert is triggered
        """
        if callback not in self._callbacks:
            self._callbacks.append(callback)
            logger.debug(f"Registered alert callback: {callback.__name__}")
    
    def _trigger_alert(self, alert: Alert) -> None:
        """
        Trigger an alert (internal method).
        
        Args:
            alert: Alert to trigger
        """
        self._alerts.append(alert)
        
        # Call registered callbacks (non-blocking)
        for callback in self._callbacks:
            try:
                callback(alert)
            except Exception as e:
                logger.error(f"Error in alert callback {callback.__name__}: {e}")
        
        # Log alert
        logger.info(f"ALERT [{alert.severity.upper()}] {alert.symbol}: {alert.message}")
    
    def check_zscore_alert(
        self,
        symbol: str,
        zscore: float,
        threshold: Optional[float] = None
    ) -> Optional[Alert]:
        """
        Check if z-score exceeds threshold.
        
        Args:
            symbol: Trading symbol
            zscore: Current z-score
            threshold: Alert threshold (defaults to config)
        
        Returns:
            Alert if triggered, None otherwise
        """
        threshold = threshold or ALERT_ZSCORE_THRESHOLD
        
        if abs(zscore) >= threshold:
            alert = Alert(
                alert_type="zscore",
                symbol=symbol,
                message=f"Z-score extreme: {zscore:.2f} (threshold: ±{threshold})",
                severity="warning" if abs(zscore) < threshold * 1.5 else "critical",
                data={"zscore": zscore, "threshold": threshold}
            )
            self._trigger_alert(alert)
            return alert
        
        return None
    
    def check_spread_alert(
        self,
        symbol1: str,
        symbol2: str,
        spread: float,
        spread_pct: float,
        threshold_pct: Optional[float] = None
    ) -> Optional[Alert]:
        """
        Check if spread exceeds threshold.
        
        Args:
            symbol1: First symbol
            symbol2: Second symbol
            spread: Absolute spread value
            spread_pct: Spread as percentage
            threshold_pct: Alert threshold percentage (defaults to config)
        
        Returns:
            Alert if triggered, None otherwise
        """
        threshold_pct = threshold_pct or ALERT_SPREAD_THRESHOLD_PCT
        
        if abs(spread_pct) >= threshold_pct:
            pair = f"{symbol1}/{symbol2}"
            alert = Alert(
                alert_type="spread",
                symbol=pair,
                message=f"Spread wide: {spread_pct:.2f}% (threshold: ±{threshold_pct}%)",
                severity="warning" if abs(spread_pct) < threshold_pct * 1.5 else "critical",
                data={
                    "spread": spread,
                    "spread_pct": spread_pct,
                    "threshold_pct": threshold_pct
                }
            )
            self._trigger_alert(alert)
            return alert
        
        return None
    
    def check_correlation_alert(
        self,
        symbol1: str,
        symbol2: str,
        correlation: float,
        threshold: Optional[float] = None
    ) -> Optional[Alert]:
        """
        Check if correlation breaks threshold.
        
        Args:
            symbol1: First symbol
            symbol2: Second symbol
            correlation: Current correlation
            threshold: Alert threshold (defaults to config)
        
        Returns:
            Alert if triggered, None otherwise
        """
        threshold = threshold or ALERT_CORRELATION_THRESHOLD
        
        if abs(correlation) < threshold:
            pair = f"{symbol1}/{symbol2}"
            alert = Alert(
                alert_type="correlation",
                symbol=pair,
                message=f"Correlation breakdown: {correlation:.2f} (threshold: {threshold})",
                severity="warning",
                data={"correlation": correlation, "threshold": threshold}
            )
            self._trigger_alert(alert)
            return alert
        
        return None
    
    def get_recent_alerts(self, limit: int = 100) -> List[Alert]:
        """
        Get recent alerts.
        
        Args:
            limit: Maximum number of alerts to return
        
        Returns:
            List of recent alerts (most recent last)
        """
        alerts = list(self._alerts)
        return alerts[-limit:]
    
    def get_alerts_by_type(self, alert_type: str) -> List[Alert]:
        """
        Get alerts of a specific type.
        
        Args:
            alert_type: Type of alert to filter
        
        Returns:
            List of matching alerts
        """
        return [a for a in self._alerts if a.alert_type == alert_type]
    
    def get_alerts_by_symbol(self, symbol: str) -> List[Alert]:
        """
        Get alerts for a specific symbol.
        
        Args:
            symbol: Trading symbol
        
        Returns:
            List of matching alerts
        """
        return [a for a in self._alerts if a.symbol == symbol]

