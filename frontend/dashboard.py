"""
Dash frontend dashboard for real-time trading analytics.

Trader-focused research terminal with regime detection, pair health monitoring,
and alert explanations. All analytics are read-only from backend state.
"""
import dash
from dash import dcc, html, Input, Output, State, callback_context
import plotly.graph_objs as go
import plotly.express as px
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from config.settings import (
    FRONTEND_PORT,
    FRONTEND_HOST,
    FRONTEND_REFRESH_INTERVAL_MS,
    DEFAULT_SYMBOLS,
    DEFAULT_CORRELATION_WINDOW,
    DEFAULT_ZSCORE_WINDOW,
    DEFAULT_ADF_LAGS,
    ALERT_ZSCORE_THRESHOLD
)
from utils.logging import setup_logger

logger = setup_logger(__name__)

# Dark theme colors
DARK_BG = "#1e1e1e"
DARK_CARD = "#2d2d2d"
DARK_BORDER = "#404040"
TEXT_LIGHT = "#e0e0e0"
TEXT_MUTED = "#a0a0a0"
ACCENT_BLUE = "#4a9eff"
ACCENT_ORANGE = "#ff9500"
ACCENT_GREEN = "#4caf50"
ACCENT_RED = "#f44336"
ACCENT_YELLOW = "#ffc107"


class TradingDashboard:
    """
    Dash dashboard for real-time trading analytics.
    
    Rules:
    - Frontend never computes analytics (reads from state)
    - Partial redraws only (no full reruns)
    - UI reads state, never writes analytics
    """
    
    def __init__(
        self,
        memory_store,
        sqlite_store,
        alert_engine,
        analytics_state: Dict[str, Any]
    ):
        """
        Initialize dashboard.
        
        Args:
            memory_store: MemoryStore instance
            sqlite_store: SQLiteStore instance
            alert_engine: AlertEngine instance
            analytics_state: Shared state dictionary for analytics results
        """
        self.memory_store = memory_store
        self.sqlite_store = sqlite_store
        self.alert_engine = alert_engine
        self.analytics_state = analytics_state
        
        self.app = dash.Dash(__name__)
        self._setup_layout()
        self._setup_callbacks()
    
    # ========== HELPER FUNCTIONS FOR NEW FEATURES ==========
    
    def _apply_dark_theme(self, fig: go.Figure, title: str) -> go.Figure:
        """Apply dark theme styling to a chart."""
        fig.update_layout(
            title=dict(text=title, font=dict(color=TEXT_LIGHT, size=16)),
            xaxis=dict(
                gridcolor=DARK_BORDER,
                showgrid=True,
                color=TEXT_MUTED
            ),
            yaxis=dict(
                gridcolor=DARK_BORDER,
                showgrid=True,
                color=TEXT_MUTED
            ),
            hovermode="x unified",
            height=400,
            plot_bgcolor=DARK_CARD,
            paper_bgcolor=DARK_CARD,
            font=dict(color=TEXT_LIGHT, size=12),
            dragmode="pan"
        )
        return fig
    
    def _compute_liquidity(self, symbol: str) -> Tuple[str, float]:
        """Compute liquidity metric from memory_store (read-only)."""
        ticks = self.memory_store.get_ticks(symbol, limit=1000)
        if not ticks or len(ticks) < 2:
            return ("LOW", 0.0)
        
        time_span = (ticks[-1].timestamp - ticks[0].timestamp).total_seconds() / 60.0
        if time_span < 0.1:
            return ("LOW", 0.0)
        
        trades_per_min = len(ticks) / time_span
        
        if trades_per_min > 50:
            return ("HIGH", trades_per_min)
        elif trades_per_min > 10:
            return ("MEDIUM", trades_per_min)
        else:
            return ("LOW", trades_per_min)
    
    def _determine_regime(self, symbol1: str, symbol2: str, zscore_threshold: float) -> Tuple[str, str]:
        """Determine market regime from analytics_state (read-only)."""
        adf_key1 = f"adf_{symbol1}"
        adf_key2 = f"adf_{symbol2}"
        adf_p1 = self.analytics_state.get(adf_key1, {}).get("p_value", 1.0)
        adf_p2 = self.analytics_state.get(adf_key2, {}).get("p_value", 1.0)
        adf_p = min(adf_p1, adf_p2)
        
        corr_key = f"correlation_{symbol1}_{symbol2}"
        correlation = abs(self.analytics_state.get(corr_key, 0.0))
        
        if adf_p < 0.05 and correlation > 0.7:
            return ("Mean-Reverting", ACCENT_GREEN)
        elif correlation < 0.4:
            return ("Uncertain", ACCENT_YELLOW)
        else:
            return ("Trending", ACCENT_RED)
    
    def _get_suggested_action(self, regime: str, zscore: float, zscore_threshold: float, liquidity: str) -> Tuple[str, str]:
        """Get suggested trading action based on regime and z-score."""
        if regime == "Mean-Reverting":
            if abs(zscore) > zscore_threshold:
                if liquidity == "LOW":
                    return ("Watch (Low Liquidity)", ACCENT_YELLOW)
                return ("Watch / Trade Setup", ACCENT_GREEN)
            return ("Monitor", TEXT_MUTED)
        elif regime == "Uncertain":
            return ("Ignore", TEXT_MUTED)
        else:
            return ("Avoid", ACCENT_RED)
    
    def _create_regime_card(self, symbol1: str, symbol2: str, zscore_threshold: float) -> html.Div:
        """Create market regime indicator card."""
        regime, color = self._determine_regime(symbol1, symbol2, zscore_threshold)
        
        adf_key1 = f"adf_{symbol1}"
        adf_key2 = f"adf_{symbol2}"
        adf_p1 = self.analytics_state.get(adf_key1, {}).get("p_value", None)
        adf_p2 = self.analytics_state.get(adf_key2, {}).get("p_value", None)
        adf_p = min(adf_p1, adf_p2) if adf_p1 is not None and adf_p2 is not None else None
        
        corr_key = f"correlation_{symbol1}_{symbol2}"
        correlation = self.analytics_state.get(corr_key, None)
        
        # Format values safely to avoid None formatting errors
        adf_str = f"{adf_p:.4f}" if adf_p is not None else "N/A"
        corr_str = f"{correlation:.2f}" if correlation is not None else "N/A"
        
        tooltip_text = f"ADF p-value: {adf_str}, Correlation: {corr_str}"
        if regime == "Mean-Reverting":
            tooltip_text += ". Stationary spread with strong correlation - good for pairs trading."
        elif regime == "Uncertain":
            tooltip_text += ". Weak correlation - relationship may not hold."
        else:
            tooltip_text += ". Non-stationary - avoid mean-reversion strategies."
        
        return html.Div([
            html.Div([
                html.Span("Market Regime", style={"fontSize": "12px", "color": TEXT_MUTED}),
                html.Br(),
                html.Span(regime, style={"fontSize": "18px", "fontWeight": "bold", "color": color, "marginTop": "5px"})
            ], style={"padding": "15px"}),
            html.Div(tooltip_text, style={"fontSize": "10px", "color": TEXT_MUTED, "padding": "5px 15px", "borderTop": f"1px solid {DARK_BORDER}"})
        ], style={"backgroundColor": DARK_CARD, "border": f"1px solid {DARK_BORDER}", "borderRadius": "8px", "margin": "10px"})
    
    def _create_liquidity_badge(self, symbol: str) -> html.Div:
        """Create liquidity badge for a symbol."""
        liquidity, trades_per_min = self._compute_liquidity(symbol)
        
        color_map = {"HIGH": ACCENT_GREEN, "MEDIUM": ACCENT_YELLOW, "LOW": ACCENT_RED}
        color = color_map.get(liquidity, TEXT_MUTED)
        
        return html.Div([
            html.Span(f"{liquidity}", style={"fontSize": "12px", "fontWeight": "bold", "color": color, "padding": "5px 10px", "backgroundColor": DARK_BG, "border": f"1px solid {color}", "borderRadius": "4px"}),
            html.Span(f" ({trades_per_min:.1f}/min)", style={"fontSize": "10px", "color": TEXT_MUTED, "marginLeft": "5px"})
        ])
    
    def _create_pair_health_table(self, symbols: List[str], zscore_threshold: float) -> html.Div:
        """Create pair health table for trader scan."""
        if len(symbols) < 2:
            return html.Div("Need at least 2 symbols for pair analysis", style={"color": TEXT_MUTED})
        
        symbol1, symbol2 = symbols[0], symbols[1]
        
        corr_key = f"correlation_{symbol1}_{symbol2}"
        correlation = self.analytics_state.get(corr_key, None)
        
        zscore_key1 = f"zscore_{symbol1}"
        zscore_key2 = f"zscore_{symbol2}"
        zscore1 = self.analytics_state.get(zscore_key1, None)
        zscore2 = self.analytics_state.get(zscore_key2, None)
        zscore = (zscore1 + zscore2) / 2 if zscore1 is not None and zscore2 is not None else None
        
        adf_key1 = f"adf_{symbol1}"
        adf_key2 = f"adf_{symbol2}"
        adf_p1 = self.analytics_state.get(adf_key1, {}).get("p_value", None)
        adf_p2 = self.analytics_state.get(adf_key2, {}).get("p_value", None)
        adf_p = min(adf_p1, adf_p2) if adf_p1 is not None and adf_p2 is not None else None
        
        liquidity1, _ = self._compute_liquidity(symbol1)
        liquidity2, _ = self._compute_liquidity(symbol2)
        liquidity = liquidity1 if liquidity1 == liquidity2 else "MIXED"
        
        regime, _ = self._determine_regime(symbol1, symbol2, zscore_threshold)
        action, action_color = self._get_suggested_action(regime, zscore or 0.0, zscore_threshold, liquidity)
        
        corr_str = f"{correlation:.3f}" if correlation is not None else "N/A"
        zscore_str = f"{zscore:.2f}" if zscore is not None else "N/A"
        adf_str = f"{adf_p:.4f}" if adf_p is not None else "N/A"
        
        pair_name = f"{symbol1}/{symbol2}"
        
        bg_color = "#2d3d2d" if regime == "Mean-Reverting" else "#3d3d2d" if regime == "Uncertain" else "#3d2d2d"
        
        return html.Div([
            html.Table([
                html.Thead([html.Tr([
                    html.Th("Pair", style={"padding": "8px", "textAlign": "left"}),
                    html.Th("Correlation", style={"padding": "8px", "textAlign": "center"}),
                    html.Th("Z-Score", style={"padding": "8px", "textAlign": "center"}),
                    html.Th("ADF p-value", style={"padding": "8px", "textAlign": "center"}),
                    html.Th("Liquidity", style={"padding": "8px", "textAlign": "center"}),
                    html.Th("Regime", style={"padding": "8px", "textAlign": "center"}),
                    html.Th("Suggested Action", style={"padding": "8px", "textAlign": "center"})
                ], style={"backgroundColor": DARK_BORDER})]),
                html.Tbody([html.Tr([
                    html.Td(pair_name, style={"padding": "8px"}),
                    html.Td(corr_str, style={"padding": "8px", "textAlign": "center"}),
                    html.Td(zscore_str, style={"padding": "8px", "textAlign": "center"}),
                    html.Td(adf_str, style={"padding": "8px", "textAlign": "center"}),
                    html.Td(self._create_liquidity_badge(symbol1), style={"padding": "8px", "textAlign": "center"}),
                    html.Td(regime, style={"padding": "8px", "textAlign": "center", "color": action_color}),
                    html.Td(action, style={"padding": "8px", "textAlign": "center", "color": action_color})
                ], style={"backgroundColor": bg_color})])
            ], style={"width": "100%", "borderCollapse": "collapse", "fontSize": "12px"})
        ], style={"backgroundColor": DARK_CARD, "border": f"1px solid {DARK_BORDER}", "borderRadius": "8px", "padding": "10px", "margin": "10px"})
    
    def _create_alert_explanation_panel(self, alert) -> html.Div:
        """Create alert explanation panel explaining why alert fired."""
        symbol = alert.symbol
        
        zscore_key = f"zscore_{symbol}"
        zscore = self.analytics_state.get(zscore_key, None)
        
        if "/" in symbol:
            parts = symbol.split("/")
            if len(parts) == 2:
                corr_key = f"correlation_{parts[0]}_{parts[1]}"
                correlation = self.analytics_state.get(corr_key, None)
            else:
                correlation = None
        else:
            correlation = None
        
        adf_key = f"adf_{symbol}"
        adf_p = self.analytics_state.get(adf_key, {}).get("p_value", None)
        
        explanation_items = []
        
        if alert.alert_type == "zscore":
            explanation_items.append(html.Div([html.Strong("Trigger: "), f"Z-score exceeded threshold ({alert.data.get('threshold', 'N/A')})"], style={"marginBottom": "5px"}))
            if zscore is not None:
                explanation_items.append(html.Div([html.Strong("Current Z-Score: "), f"{zscore:.2f}"], style={"marginBottom": "5px"}))
        elif alert.alert_type == "spread":
            explanation_items.append(html.Div([html.Strong("Trigger: "), f"Spread exceeded {alert.data.get('threshold_pct', 'N/A')}%"], style={"marginBottom": "5px"}))
            if correlation is not None:
                explanation_items.append(html.Div([html.Strong("Current Correlation: "), f"{correlation:.3f}"], style={"marginBottom": "5px"}))
        elif alert.alert_type == "correlation":
            explanation_items.append(html.Div([html.Strong("Trigger: "), f"Correlation dropped below {alert.data.get('threshold', 'N/A')}"], style={"marginBottom": "5px"}))
            if correlation is not None:
                explanation_items.append(html.Div([html.Strong("Current Correlation: "), f"{correlation:.3f}"], style={"marginBottom": "5px"}))
        
        if adf_p is not None:
            explanation_items.append(html.Div([html.Strong("ADF p-value: "), f"{adf_p:.4f}", " (stationary)" if adf_p < 0.05 else " (non-stationary)"], style={"marginBottom": "5px"}))
        
        if not explanation_items:
            return html.Div("No additional context available", style={"color": TEXT_MUTED})
        
        return html.Div([
            html.Div([html.Strong("Alert Explanation", style={"color": ACCENT_ORANGE}), html.Hr(style={"borderColor": DARK_BORDER, "margin": "5px 0"})]),
            html.Div(explanation_items, style={"fontSize": "11px"})
        ], style={"backgroundColor": DARK_BG, "border": f"1px solid {DARK_BORDER}", "borderRadius": "4px", "padding": "10px", "marginTop": "5px"})
    
    def _setup_layout(self) -> None:
        """Set up dashboard layout with dark theme and trader-focused components."""
        # Add global CSS via app.index_string
        self.app.index_string = '''
<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        {%css%}
        <style>
            body {
                background-color: #1e1e1e;
                color: #e0e0e0;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            .dash-dropdown {
                background-color: #2d2d2d;
                color: #e0e0e0;
            }
            .Select-control {
                background-color: #2d2d2d !important;
                border-color: #404040 !important;
            }
            .Select-menu-outer {
                background-color: #2d2d2d !important;
            }
            .Select-option {
                background-color: #2d2d2d !important;
                color: #e0e0e0 !important;
            }
            .Select-option.is-focused {
                background-color: #404040 !important;
            }
            input {
                background-color: #2d2d2d !important;
                color: #e0e0e0 !important;
                border-color: #404040 !important;
            }
            button {
                background-color: #4a9eff !important;
                color: white !important;
                border: none !important;
                padding: 8px 16px !important;
                border-radius: 4px !important;
                cursor: pointer !important;
            }
            button:hover {
                background-color: #3a8eef !important;
            }
        </style>
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>
'''
        
        self.app.layout = html.Div([
            # Header
            html.Div([
                html.H1("Real-Time Trading Analytics", style={"textAlign": "center", "color": TEXT_LIGHT, "marginBottom": "5px"}),
                html.P(
                    "Live Binance Futures | Statistical Arbitrage Research Terminal",
                    style={"textAlign": "center", "color": TEXT_MUTED, "fontSize": "14px"}
                )
            ], style={"marginBottom": "30px", "padding": "20px", "backgroundColor": DARK_CARD, "borderRadius": "8px", "border": f"1px solid {DARK_BORDER}"}),
            
            # Main layout: Left (Controls) + Right (Charts/Analytics)
            html.Div([
                # Left Column: Controls and Status Cards
                html.Div([
                    # Control Panel Card
                    html.Div([
                        html.H3("Controls", style={"color": TEXT_LIGHT, "marginTop": "0"}),
                        html.Div([
                            html.Label("Symbols (multi-select):", style={"color": TEXT_LIGHT, "fontSize": "12px"}),
                            dcc.Dropdown(
                                id="symbol-selector",
                                options=[{"label": s, "value": s} for s in DEFAULT_SYMBOLS],
                                value=DEFAULT_SYMBOLS[:2] if len(DEFAULT_SYMBOLS) >= 2 else DEFAULT_SYMBOLS,
                                multi=True,
                                style={"width": "100%", "marginBottom": "15px"}
                            ),
                            html.Label("Timeframe:", style={"color": TEXT_LIGHT, "fontSize": "12px"}),
                            dcc.Dropdown(
                                id="timeframe-selector",
                                options=[
                                    {"label": "1 Second", "value": "1s"},
                                    {"label": "1 Minute", "value": "1min"},
                                    {"label": "5 Minutes", "value": "5min"}
                                ],
                                value="1min",
                                style={"width": "100%", "marginBottom": "15px"}
                            ),
                            html.Label("Rolling Window:", style={"color": TEXT_LIGHT, "fontSize": "12px"}),
                            dcc.Input(
                                id="window-input",
                                type="number",
                                value=100,
                                min=10,
                                max=1000,
                                style={"width": "100%", "marginBottom": "15px"}
                            ),
                            html.Label("Regression Type:", style={"color": TEXT_LIGHT, "fontSize": "12px"}),
                            dcc.Dropdown(
                                id="regression-type",
                                options=[
                                    {"label": "OLS", "value": "ols"},
                                    {"label": "Robust (Huber)", "value": "robust"},
                                    {"label": "Kalman", "value": "kalman"}
                                ],
                                value="ols",
                                style={"width": "100%", "marginBottom": "15px"}
                            ),
                            html.Label("Z-Score Threshold:", style={"color": TEXT_LIGHT, "fontSize": "12px"}),
                            dcc.Input(
                                id="zscore-threshold",
                                type="number",
                                value=2.5,
                                min=0.5,
                                max=5.0,
                                step=0.1,
                                style={"width": "100%", "marginBottom": "15px"}
                            ),
                            html.Div([
                                html.Button("Run ADF Test", id="adf-button", n_clicks=0),
                                html.Button("Export CSV", id="export-button", n_clicks=0, style={"marginLeft": "10px"})
                            ], style={"marginTop": "10px"}),
                            html.Div([
                                dcc.Checklist(
                                    id="liquidity-filter",
                                    options=[{"label": " Hide low-liquidity signals", "value": "hide_low"}],
                                    value=[],
                                    style={"marginTop": "15px", "color": TEXT_LIGHT}
                                )
                            ])
                        ])
                    ], style={"backgroundColor": DARK_CARD, "border": f"1px solid {DARK_BORDER}", "borderRadius": "8px", "padding": "20px", "marginBottom": "20px"}),
                    
                    # Regime Indicator Card
                    html.Div([
                        html.H3("Market Regime", style={"color": TEXT_LIGHT, "marginTop": "0"}),
                        html.Div(id="regime-card")
                    ], style={"backgroundColor": DARK_CARD, "border": f"1px solid {DARK_BORDER}", "borderRadius": "8px", "padding": "20px", "marginBottom": "20px"}),
                    
                    # Pair Health Table
                    html.Div([
                        html.H3("Pair Health Scan", style={"color": TEXT_LIGHT, "marginTop": "0"}),
                        html.Div(id="pair-health-table")
                    ], style={"backgroundColor": DARK_CARD, "border": f"1px solid {DARK_BORDER}", "borderRadius": "8px", "padding": "20px", "marginBottom": "20px"})
                ], style={"width": "25%", "display": "inline-block", "verticalAlign": "top", "paddingRight": "20px"}),
                
                # Right Column: Charts and Analytics
                html.Div([
                    # Alerts Panel with Explanation
                    html.Div([
                        html.H3("Recent Alerts", style={"color": TEXT_LIGHT, "marginTop": "0"}),
                        html.Div(id="alerts-panel"),
                        html.Div(id="alert-explanation", style={"marginTop": "15px"})
                    ], style={"backgroundColor": DARK_CARD, "border": f"1px solid {DARK_BORDER}", "borderRadius": "8px", "padding": "20px", "marginBottom": "20px", "maxHeight": "300px", "overflowY": "auto"}),
            
                    # Charts row 1: Price and Spread
                    html.Div([
                        html.Div([dcc.Graph(id="price-chart")], style={"width": "48%", "display": "inline-block"}),
                        html.Div([dcc.Graph(id="spread-chart")], style={"width": "48%", "display": "inline-block", "marginLeft": "4%"})
                    ], style={"marginBottom": "20px"}),
                    
                    # Charts row 2: Z-Score and Hedge Ratio
                    html.Div([
                        html.Div([dcc.Graph(id="zscore-chart")], style={"width": "48%", "display": "inline-block"}),
                        html.Div([dcc.Graph(id="hedge-ratio-chart")], style={"width": "48%", "display": "inline-block", "marginLeft": "4%"})
                    ], style={"marginBottom": "20px"}),
                    
                    # Charts row 3: Correlation
                    html.Div([dcc.Graph(id="correlation-chart")], style={"width": "100%", "marginBottom": "20px"}),
                    
                    # Analytics table
                    html.Div([
                        html.H3("Analytics Summary", style={"color": TEXT_LIGHT, "marginTop": "0"}),
                        html.Div(id="analytics-table")
                    ], style={"backgroundColor": DARK_CARD, "border": f"1px solid {DARK_BORDER}", "borderRadius": "8px", "padding": "20px", "marginBottom": "20px"})
                ], style={"width": "74%", "display": "inline-block", "verticalAlign": "top"})
            ]),
            
            # Auto-refresh interval
            dcc.Interval(
                id="interval-component",
                interval=FRONTEND_REFRESH_INTERVAL_MS,
                n_intervals=0
            ),
            
            # Hidden divs for storing state
            html.Div(id="adf-result", style={"display": "none"}),
            html.Div(id="export-status", style={"display": "none"})
        ], style={"padding": "20px", "backgroundColor": DARK_BG, "minHeight": "100vh", "fontFamily": "'Segoe UI', Arial, sans-serif"})
    
    def _setup_callbacks(self) -> None:
        """Set up Dash callbacks."""
        
        @self.app.callback(
            [Output("price-chart", "figure"),
             Output("spread-chart", "figure"),
             Output("zscore-chart", "figure"),
             Output("hedge-ratio-chart", "figure"),
             Output("correlation-chart", "figure"),
             Output("alerts-panel", "children"),
             Output("analytics-table", "children"),
             Output("regime-card", "children"),
             Output("pair-health-table", "children"),
             Output("alert-explanation", "children")],
            [Input("interval-component", "n_intervals"),
             Input("symbol-selector", "value"),
             Input("timeframe-selector", "value"),
             Input("window-input", "value"),
             Input("regression-type", "value"),
             Input("zscore-threshold", "value"),
             Input("liquidity-filter", "value")],
            prevent_initial_call=False
        )
        def update_charts(n_intervals, symbols, timeframe, window, regression_type, zscore_threshold, liquidity_filter):
            """Update all charts and new components based on current state."""
            if not symbols or len(symbols) == 0:
                empty_fig = go.Figure()
                empty_fig.add_annotation(
                    text="No symbols selected",
                    xref="paper",
                    yref="paper",
                    x=0.5,
                    y=0.5,
                    font=dict(color=TEXT_MUTED, size=14)
                )
                # Apply dark theme to empty figures
                empty_fig = self._apply_dark_theme(empty_fig, "No Data")
                return (empty_fig, empty_fig, empty_fig, empty_fig, empty_fig, 
                       html.Div("No symbols selected", style={"color": TEXT_MUTED}),
                       html.Div("No data available", style={"color": TEXT_MUTED}),
                       html.Div("Select symbols to view regime", style={"color": TEXT_MUTED}),
                       html.Div("Select at least 2 symbols for pair analysis", style={"color": TEXT_MUTED}),
                       html.Div())
            
            # Get data from memory store - CHARTS MUST WORK
            price_fig = self._create_price_chart(symbols, timeframe)
            spread_fig = self._create_spread_chart(symbols, window)
            zscore_fig = self._create_zscore_chart(symbols, window, zscore_threshold)
            hedge_fig = self._create_hedge_ratio_chart(symbols, regression_type, window)
            corr_fig = self._create_correlation_chart(symbols, window)
            alerts_html = self._create_alerts_panel(liquidity_filter or [])
            analytics_html = self._create_analytics_table(symbols)
            
            # New components
            regime_card = html.Div()
            pair_health = html.Div()
            alert_explanation = html.Div()
            
            if len(symbols) >= 2:
                regime_card = self._create_regime_card(symbols[0], symbols[1], zscore_threshold)
                pair_health = self._create_pair_health_table(symbols, zscore_threshold)
            
            # Get most recent alert for explanation
            alerts = self.alert_engine.get_recent_alerts(limit=10)
            if alerts:
                alert_explanation = self._create_alert_explanation_panel(alerts[-1])
            
            return (price_fig, spread_fig, zscore_fig, hedge_fig, corr_fig, 
                   alerts_html, analytics_html, regime_card, pair_health, alert_explanation)
        
        @self.app.callback(
            Output("adf-result", "children"),
            Input("adf-button", "n_clicks"),
            State("symbol-selector", "value"),
            State("window-input", "value"),
            prevent_initial_call=True
        )
        def run_adf_test(n_clicks, symbols, window):
            """Run ADF test on selected symbols."""
            if not symbols:
                return "No symbols selected"
            
            results = []
            for symbol in symbols:
                ticks = self.memory_store.get_ticks(symbol, limit=window or 1000)
                if len(ticks) < 10:
                    continue
                
                prices = [t.price for t in ticks]
                from analytics.stationarity import compute_adf_test
                adf_result = compute_adf_test(prices)
                
                # Store in analytics state
                key = f"adf_{symbol}"
                self.analytics_state[key] = adf_result
                
                results.append(f"{symbol}: p-value={adf_result['p_value']:.4f}, "
                             f"stationary={adf_result['is_stationary']}")
            
            return " | ".join(results) if results else "Insufficient data"
        
        @self.app.callback(
            Output("export-status", "children"),
            Input("export-button", "n_clicks"),
            State("symbol-selector", "value"),
            State("timeframe-selector", "value"),
            prevent_initial_call=True
        )
        def export_csv(n_clicks, symbols, timeframe):
            """Export data to CSV."""
            if not symbols:
                return "No symbols selected"
            
            try:
                from pathlib import Path
                export_dir = Path("exports")
                export_dir.mkdir(parents=True, exist_ok=True)
                
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                
                # Export bars
                for symbol in symbols:
                    bars = self.memory_store.get_bars(symbol, timeframe, limit=1000)
                    if bars:
                        df = pd.DataFrame([{
                            "timestamp": b.timestamp,
                            "symbol": b.symbol,
                            "open": b.open,
                            "high": b.high,
                            "low": b.low,
                            "close": b.close,
                            "volume": b.volume,
                            "vwap": b.vwap
                        } for b in bars])
                        
                        filename = export_dir / f"{symbol}_{timeframe}_{timestamp}.csv"
                        df.to_csv(filename, index=False)
                        logger.info(f"Exported {len(df)} bars to {filename}")
                
                return f"Exported {len(symbols)} symbols to {export_dir}"
            except Exception as e:
                logger.error(f"Export failed: {e}")
                return f"Export failed: {e}"
    
    def _create_price_chart(self, symbols: List[str], timeframe: str) -> go.Figure:
        """Create price chart with dark theme - MUST PLOT DATA."""
        fig = go.Figure()
        
        for symbol in symbols:
            bars = self.memory_store.get_bars(symbol, timeframe, limit=200)
            if not bars:
                # Try to get current bar if no completed bars
                current_bar = self.memory_store.get_current_bar(symbol, timeframe)
                if current_bar:
                    bars = [current_bar]
            
            if not bars:
                continue
            
            timestamps = [b.timestamp for b in bars]
            closes = [b.close for b in bars]
            
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=closes,
                mode="lines",
                name=symbol,
                line=dict(width=2, color=ACCENT_BLUE),
                hovertemplate=f"{symbol}<br>%{{x}}<br>Price: %{{y}}<extra></extra>"
            ))
        
        return self._apply_dark_theme(fig, "Live Price Chart")
    
    def _create_spread_chart(self, symbols: List[str], window: int) -> go.Figure:
        """Create spread chart with dark theme - MUST PLOT DATA."""
        fig = go.Figure()
        
        if len(symbols) < 2:
            fig.add_annotation(text="Need at least 2 symbols for spread", xref="paper", yref="paper", x=0.5, y=0.5, font=dict(color=TEXT_MUTED))
            return self._apply_dark_theme(fig, "Spread")
        
        symbol1, symbol2 = symbols[0], symbols[1]
        ticks1 = self.memory_store.get_ticks(symbol1, limit=window or 1000)
        ticks2 = self.memory_store.get_ticks(symbol2, limit=window or 1000)
        
        if not ticks1 or not ticks2:
            return self._apply_dark_theme(fig, "Spread")
        
        prices1 = [t.price for t in ticks1[-min(len(ticks1), len(ticks2)):]]
        prices2 = [t.price for t in ticks2[-min(len(ticks1), len(ticks2)):]]
        
        if len(prices1) != len(prices2):
            min_len = min(len(prices1), len(prices2))
            prices1 = prices1[-min_len:]
            prices2 = prices2[-min_len:]
        
        spread = [p1 - p2 for p1, p2 in zip(prices1, prices2)]
        timestamps = [t.timestamp for t in ticks1[-len(spread):]]
        
        fig.add_trace(go.Scatter(
            x=timestamps,
            y=spread,
            mode="lines",
            name=f"{symbol1} - {symbol2}",
            line=dict(color=ACCENT_ORANGE, width=2),
            hovertemplate=f"Spread<br>%{{x}}<br>%{{y}}<extra></extra>"
        ))
        
        fig.add_hline(y=0, line_dash="dash", line_color=TEXT_MUTED, line_width=1)
        
        return self._apply_dark_theme(fig, "Spread")
    
    def _create_zscore_chart(self, symbols: List[str], window: int, threshold: float) -> go.Figure:
        """Create z-score chart with reference lines and dark theme - MUST PLOT DATA."""
        fig = go.Figure()
        
        for symbol in symbols:
            ticks = self.memory_store.get_ticks(symbol, limit=window or 1000)
            if not ticks:
                continue
            
            prices = [t.price for t in ticks]
            if len(prices) < 2:
                continue
            
            from analytics.price_stats import compute_rolling_zscore
            zscores = compute_rolling_zscore(prices, min(window or 100, len(prices)))
            timestamps = [t.timestamp for t in ticks[-len(zscores):]]
            
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=zscores,
                mode="lines",
                name=symbol,
                line=dict(width=2, color=TEXT_LIGHT),
                hovertemplate=f"{symbol}<br>%{{x}}<br>Z-Score: %{{y:.2f}}<extra></extra>"
            ))
        
        # Add reference lines
        fig.add_hline(y=0, line_dash="dash", line_color=TEXT_MUTED, line_width=1, annotation_text="0")
        fig.add_hline(y=1, line_dash="dot", line_color=TEXT_MUTED, line_width=0.5, opacity=0.5)
        fig.add_hline(y=-1, line_dash="dot", line_color=TEXT_MUTED, line_width=0.5, opacity=0.5)
        fig.add_hline(y=threshold, line_dash="dash", line_color=ACCENT_RED, line_width=2, annotation_text=f"+{threshold}", annotation_position="right")
        fig.add_hline(y=-threshold, line_dash="dash", line_color=ACCENT_RED, line_width=2, annotation_text=f"-{threshold}", annotation_position="right")
        
        fig.update_layout(
            title=dict(text="Z-Score", font=dict(color=TEXT_LIGHT, size=16)),
            xaxis=dict(title="Time", gridcolor=DARK_BORDER, showgrid=True, color=TEXT_MUTED),
            yaxis=dict(title="Z-Score", gridcolor=DARK_BORDER, showgrid=True, color=TEXT_MUTED, range=[-4, 4]),
            hovermode="x unified",
            height=400,
            plot_bgcolor=DARK_CARD,
            paper_bgcolor=DARK_CARD,
            font=dict(color=TEXT_LIGHT, size=12),
            dragmode="pan"
        )
        return fig
    
    def _create_hedge_ratio_chart(self, symbols: List[str], regression_type: str, window: int) -> go.Figure:
        """Create hedge ratio chart with dark theme - MUST PLOT DATA."""
        fig = go.Figure()
        
        if len(symbols) < 2:
            fig.add_annotation(text="Need at least 2 symbols for hedge ratio", xref="paper", yref="paper", x=0.5, y=0.5, font=dict(color=TEXT_MUTED))
            return self._apply_dark_theme(fig, "Hedge Ratio")
        
        symbol1, symbol2 = symbols[0], symbols[1]
        ticks1 = self.memory_store.get_ticks(symbol1, limit=window or 1000)
        ticks2 = self.memory_store.get_ticks(symbol2, limit=window or 1000)
        
        if not ticks1 or not ticks2:
            return self._apply_dark_theme(fig, f"Hedge Ratio: {symbol1} vs {symbol2}")
        
        prices1 = [t.price for t in ticks1]
        prices2 = [t.price for t in ticks2]
        
        if len(prices1) != len(prices2):
            min_len = min(len(prices1), len(prices2))
            prices1 = prices1[-min_len:]
            prices2 = prices2[-min_len:]
        
        # Compute hedge ratio based on type
        if regression_type == "ols":
            from analytics.regression import compute_ols_hedge_ratio
            result = compute_ols_hedge_ratio(prices1, prices2)
            ratio = result["hedge_ratio"]
        elif regression_type == "robust":
            from analytics.regression import compute_robust_regression
            result = compute_robust_regression(prices1, prices2)
            ratio = result["hedge_ratio"]
        else:  # kalman
            from analytics.kalman import compute_kalman_hedge_ratio
            result = compute_kalman_hedge_ratio(prices1, prices2)
            ratio = result["hedge_ratio"]
        
        # Store in analytics state
        key = f"hedge_ratio_{symbol1}_{symbol2}"
        self.analytics_state[key] = {"ratio": ratio, "type": regression_type}
        
        # For chart, show rolling hedge ratio
        ratios = []
        rolling_window = min(50, len(prices1))
        for i in range(rolling_window, len(prices1) + 1):
            p1_window = prices1[i - rolling_window:i]
            p2_window = prices2[i - rolling_window:i]
            if regression_type == "ols":
                from analytics.regression import compute_ols_hedge_ratio
                r = compute_ols_hedge_ratio(p1_window, p2_window)["hedge_ratio"]
            else:
                r = ratio
            ratios.append(r)
        
        timestamps = [t.timestamp for t in ticks1[-len(ratios):]]
        
        fig.add_trace(go.Scatter(
            x=timestamps,
            y=ratios,
            mode="lines",
            name=f"Hedge Ratio ({regression_type})",
            line=dict(color=ACCENT_GREEN, width=2),
            hovertemplate=f"Hedge Ratio<br>%{{x}}<br>%{{y:.4f}}<extra></extra>"
        ))
        
        return self._apply_dark_theme(fig, f"Hedge Ratio: {symbol1} vs {symbol2}")
    
    def _create_correlation_chart(self, symbols: List[str], window: int) -> go.Figure:
        """Create correlation heatmap with dark theme - MUST PLOT DATA."""
        if len(symbols) < 2:
            fig = go.Figure()
            fig.add_annotation(text="Need at least 2 symbols for correlation", xref="paper", yref="paper", x=0.5, y=0.5, font=dict(color=TEXT_MUTED))
            return self._apply_dark_theme(fig, "Correlation Matrix")
        
        price_dict = {}
        min_length = float('inf')
        
        for symbol in symbols:
            ticks = self.memory_store.get_ticks(symbol, limit=window or 1000)
            if ticks:
                prices = [t.price for t in ticks]
                price_dict[symbol] = prices
                min_length = min(min_length, len(prices))
        
        if not price_dict:
            fig = go.Figure()
            return self._apply_dark_theme(fig, "Correlation Matrix")
        
        for symbol in price_dict:
            price_dict[symbol] = price_dict[symbol][-int(min_length):]
        
        from analytics.correlation import compute_correlation_matrix
        corr_matrix = compute_correlation_matrix(price_dict)
        
        matrix_data = []
        for s1 in symbols:
            row = []
            for s2 in symbols:
                if s1 in corr_matrix and s2 in corr_matrix[s1]:
                    row.append(corr_matrix[s1][s2])
                else:
                    row.append(0.0)
            matrix_data.append(row)
        
        fig = go.Figure(data=go.Heatmap(
            z=matrix_data,
            x=symbols,
            y=symbols,
            colorscale="RdBu",
            zmid=0,
            text=[[f"{val:.2f}" for val in row] for row in matrix_data],
            texttemplate="%{text}",
            textfont={"size": 10, "color": TEXT_LIGHT}
        ))
        
        return self._apply_dark_theme(fig, "Correlation Matrix")
    
    def _create_alerts_panel(self, liquidity_filter: List[str]) -> html.Div:
        """Create alerts panel with liquidity filtering."""
        alerts = self.alert_engine.get_recent_alerts(limit=10)
        
        if not alerts:
            return html.Div("No recent alerts", style={"color": TEXT_MUTED})
        
        alert_items = []
        hide_low = "hide_low" in liquidity_filter
        
        for alert in reversed(alerts):
            if hide_low:
                symbol = alert.symbol.split("/")[0] if "/" in alert.symbol else alert.symbol
                liquidity, _ = self._compute_liquidity(symbol)
                if liquidity == "LOW":
                    continue
            
            color_map = {"info": ACCENT_BLUE, "warning": ACCENT_ORANGE, "critical": ACCENT_RED}
            color = color_map.get(alert.severity, TEXT_LIGHT)
            
            symbol = alert.symbol.split("/")[0] if "/" in alert.symbol else alert.symbol
            liquidity, _ = self._compute_liquidity(symbol)
            liquidity_note = ""
            if liquidity == "LOW":
                liquidity_note = html.Span(" [Low Liquidity]", style={"color": ACCENT_YELLOW, "fontSize": "10px"})
            
            alert_items.append(html.Div([
                html.Span(f"[{alert.timestamp.strftime('%H:%M:%S')}] ", style={"color": TEXT_MUTED}),
                html.Span(f"{alert.symbol}: ", style={"fontWeight": "bold", "color": TEXT_LIGHT}),
                html.Span(alert.message, style={"color": color}),
                liquidity_note
            ], style={"marginBottom": "8px", "padding": "8px", "backgroundColor": DARK_BG, "borderRadius": "4px", "border": f"1px solid {DARK_BORDER}"}))
        
        return html.Div(alert_items)
    
    def _create_analytics_table(self, symbols: List[str]) -> html.Div:
        """Create analytics summary table with dark theme."""
        rows = []
        
        for symbol in symbols:
            ticks = self.memory_store.get_ticks(symbol, limit=100)
            if not ticks:
                continue
            
            prices = [t.price for t in ticks]
            from analytics.price_stats import compute_price_statistics
            stats = compute_price_statistics(prices)
            
            rows.append(html.Tr([
                html.Td(symbol, style={"padding": "8px", "color": TEXT_LIGHT}),
                html.Td(f"{stats['mean']:.2f}", style={"padding": "8px", "color": TEXT_LIGHT}),
                html.Td(f"{stats['std']:.2f}", style={"padding": "8px", "color": TEXT_LIGHT}),
                html.Td(f"{stats['volatility']:.4f}", style={"padding": "8px", "color": TEXT_LIGHT}),
                html.Td(f"{stats['min']:.2f}", style={"padding": "8px", "color": TEXT_LIGHT}),
                html.Td(f"{stats['max']:.2f}", style={"padding": "8px", "color": TEXT_LIGHT})
            ], style={"backgroundColor": DARK_BG}))
        
        if not rows:
            return html.Div("No data available", style={"color": TEXT_MUTED})
        
        table = html.Table([
            html.Thead([html.Tr([
                html.Th("Symbol", style={"padding": "8px", "textAlign": "left"}),
                html.Th("Mean", style={"padding": "8px", "textAlign": "center"}),
                html.Th("Std Dev", style={"padding": "8px", "textAlign": "center"}),
                html.Th("Volatility", style={"padding": "8px", "textAlign": "center"}),
                html.Th("Min", style={"padding": "8px", "textAlign": "center"}),
                html.Th("Max", style={"padding": "8px", "textAlign": "center"})
            ], style={"backgroundColor": DARK_BORDER})]),
            html.Tbody(rows)
        ], style={"width": "100%", "borderCollapse": "collapse", "fontSize": "12px"})
        
        return table
    
    def run(self, debug: bool = False) -> None:
        """
        Run the Dash server.
        
        Args:
            debug: Enable debug mode
        """
        logger.info(f"Starting Dash server on {FRONTEND_HOST}:{FRONTEND_PORT}")
        self.app.run(host=FRONTEND_HOST, port=FRONTEND_PORT, debug=debug)

