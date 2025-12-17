# Real-Time Trading Analytics Application

A production-grade prototype for real-time statistical arbitrage and market microstructure analysis using live Binance WebSocket tick data.

## Overview

This application provides a complete end-to-end real-time analytical trading helper system designed for quantitative traders and researchers. It ingests live market data, performs statistical analysis, generates alerts, and provides an interactive dashboard for monitoring trading opportunities.

### Key Features

- **Real-Time Data Ingestion**: Binance WebSocket integration with automatic reconnection
- **Tick-Level & Resampled Analytics**: 1s, 1min, and 5min bar aggregation
- **Comprehensive Analytics Engine**:
  - Price statistics (mean, volatility, skewness, kurtosis)
  - OLS and robust regression for hedge ratio estimation
  - Kalman filter for dynamic hedge ratios
  - Augmented Dickey-Fuller (ADF) stationarity tests
  - Rolling correlation analysis
  - Mean-reversion backtesting
- **Rule-Based Alerting**: Non-blocking alert system for trading signals
- **Interactive Dashboard**: Real-time visualization with Dash/Plotly
- **Data Persistence**: SQLite storage for historical data and exports

## Architecture

### System Design

The application follows a single-process, modular, event-driven architecture:

```
Binance WebSocket Ingestion
        ↓
Tick Normalization + Sampling
        ↓
In-Memory Rolling Store + SQLite
        ↓
Analytics Engine (Pure Functions)
        ↓
Alert Engine
        ↓
Dash Frontend (Plotly)
```

### Component Breakdown

#### 1. **Ingestion Layer** (`ingestion/`)
- **`binance_ws.py`**: WebSocket client with graceful reconnection and heartbeat handling
- **`normalizer.py`**: Schema normalization for consistent tick format across data sources
- **`sampler.py`**: Time-based sampling hooks for bar creation events

#### 2. **Storage Layer** (`storage/`)
- **`memory_store.py`**: In-memory rolling buffers (deque) for ticks and bars
- **`sqlite_store.py`**: Persistent storage for historical data (≤ 1 day)
- **`resampler.py`**: Incremental OHLC bar construction from ticks

#### 3. **Analytics Engine** (`analytics/`)
All analytics are implemented as pure, stateless functions:

- **`price_stats.py`**: Basic price statistics, spread, z-score
- **`regression.py`**: OLS and robust regression (Huber) for hedge ratios
- **`kalman.py`**: Kalman filter for time-varying hedge ratios
- **`stationarity.py`**: ADF test for unit root detection
- **`correlation.py`**: Rolling correlation and correlation matrices
- **`backtest.py`**: Mini mean-reversion strategy backtest

#### 4. **Alert Engine** (`alerts/`)
- **`engine.py`**: Rule-based, non-blocking alert system
- Supports z-score, spread, and correlation alerts
- Extensible for Slack, email, execution system integration

#### 5. **Frontend** (`frontend/`)
- **`dashboard.py`**: Dash application with Plotly charts
- Real-time price, spread, z-score, hedge ratio, and correlation visualizations
- Controls for symbol selection, timeframe, regression type, ADF testing
- CSV export functionality

#### 6. **Utilities** (`utils/`)
- **`time.py`**: Timestamp conversion and UTC handling
- **`logging.py`**: Structured logging configuration

### Design Principles

1. **Separation of Concerns**: Each module has a single, well-defined responsibility
2. **Stateless Analytics**: All analytics functions are pure and testable
3. **Non-Blocking Operations**: Alerts and I/O operations don't block the main data flow
4. **Extensibility**: Architecture supports adding new data sources, analytics, and alert channels
5. **Production-Ready**: Error handling, logging, and graceful degradation throughout

## Setup Instructions

### Prerequisites

- Python 3.10 or higher
- Internet connection for Binance WebSocket

### Installation

1. **Clone or navigate to the project directory:**
   ```bash
   cd quant_app
   ```

2. **Create a virtual environment (recommended):**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the application:**
   ```bash
   python app.py
   ```

5. **Access the dashboard:**
   - Open your browser to `http://127.0.0.1:8050`
   - The WebSocket will automatically connect to Binance and start ingesting data

### Configuration

Edit `config/settings.py` to customize:
- Default symbols to track (`DEFAULT_SYMBOLS`)
- Rolling window sizes
- Alert thresholds
- Frontend port and host
- SQLite database path

## Analytics Explanations

### Price Statistics
**Mathematical Intuition**: Central tendency (mean/median), dispersion (std dev), shape (skewness/kurtosis), and volatility measures.

**When Traders Use It**: Understanding price distribution, volatility estimation, outlier detection.

**Assumptions**: Prices are stationary enough for meaningful statistics, no structural breaks.

**Failure Modes**: Too few samples → unreliable stats; non-stationary data → misleading moments.

### OLS Hedge Ratio
**Mathematical Intuition**: Linear regression `y = α + βx + ε` where β is the hedge ratio (sensitivity of y to x).

**When Traders Use It**: Pairs trading hedge ratio, beta estimation, risk factor exposure.

**Assumptions**: Linear relationship, homoscedastic errors.

**Failure Modes**: Non-linear relationships → biased β; structural breaks → unstable ratio; spurious regression.

### Kalman Filter Hedge Ratio
**Mathematical Intuition**: State-space model where hedge ratio follows a random walk: `β_t = β_{t-1} + w_t`, with observations `y_t = β_t * x_t + ε_t`.

**When Traders Use It**: Dynamic hedge ratios for non-stationary relationships, pairs trading with regime changes.

**Assumptions**: Hedge ratio follows random walk, observation/transition noise is Gaussian.

**Failure Modes**: Too much noise → unstable estimates; wrong initial conditions → slow convergence.

### ADF Test
**Mathematical Intuition**: Tests null hypothesis that series has a unit root (non-stationary). Reject H0 if p-value < 0.05 and ADF statistic < critical value.

**When Traders Use It**: Cointegration testing for pairs trading, model selection, risk management.

**Assumptions**: Linear trend (if applicable), no structural breaks, sufficient sample size.

**Failure Modes**: Structural breaks → false non-stationary; non-linear trends → poor test power.

### Rolling Correlation
**Mathematical Intuition**: `ρ = Cov(X,Y) / (σ_X * σ_Y)`, measures linear relationship strength (-1 to 1).

**When Traders Use It**: Pairs selection (high correlation), diversification (low correlation), regime detection.

**Assumptions**: Linear relationship, stationary correlation.

**Failure Modes**: Non-linear relationships → missed; non-stationary → misleading; too small window → noisy.

### Mean-Reversion Backtest
**Mathematical Intuition**: Assumes spread is mean-reverting. Enter when z-score is extreme, exit when it reverts to mean.

**When Traders Use It**: Strategy validation, parameter optimization, risk assessment.

**Assumptions**: Spread is stationary (mean-reverting), z-score is predictive, transaction costs are known.

**Failure Modes**: Non-stationary spread → losses; wrong entry/exit → poor timing; overfitting.

## Design Decisions

### Why Single-Process?
- Simplicity: No inter-process communication overhead
- Sufficient for prototype: Handles real-time tick data efficiently
- Easier debugging and deployment

### Why In-Memory + SQLite?
- **In-Memory (deque)**: Fast access for real-time analytics, bounded memory
- **SQLite**: Persistence for exports, restart safety, historical queries (≤ 1 day)

### Why Pure Functions for Analytics?
- **Testability**: Easy to unit test without mocking
- **Determinism**: Same inputs → same outputs
- **Independence**: No side effects, can run in parallel if needed

### Why Non-Blocking Alerts?
- **Performance**: Don't slow down data ingestion
- **Reliability**: Alert failures don't crash the system
- **Extensibility**: Can add async alert channels (Slack, email) later

### Why Dash Over Streamlit?
- More control over update behavior (partial redraws)
- Better performance for real-time updates
- More suitable for production dashboards

## Scaling Limits

### Current Constraints
- **Single-process**: Limited by Python GIL for CPU-bound analytics
- **In-memory storage**: Bounded by available RAM (configurable window sizes)
- **SQLite**: Not designed for high-frequency writes (acceptable for ≤ 1 day data)
- **WebSocket**: Single connection, limited by Binance rate limits

### Future Scaling Options
1. **Multi-threading**: Move analytics to separate threads/processes
2. **Message Queue**: Use Redis/RabbitMQ for decoupled components
3. **Distributed Storage**: PostgreSQL/TimescaleDB for historical data
4. **Multiple WebSocket Connections**: Load balance across symbols
5. **Microservices**: Split ingestion, analytics, and frontend into separate services

## Architecture Diagram Instructions

### Component List
1. **Binance WebSocket Client** (ingestion/binance_ws.py)
2. **Tick Normalizer** (ingestion/normalizer.py)
3. **Tick Sampler** (ingestion/sampler.py)
4. **Memory Store** (storage/memory_store.py)
5. **SQLite Store** (storage/sqlite_store.py)
6. **Resampler** (storage/resampler.py)
7. **Analytics Engine** (analytics/*.py)
8. **Alert Engine** (alerts/engine.py)
9. **Dash Frontend** (frontend/dashboard.py)

### Data Flow Arrows
```
Binance WS → Normalizer → Sampler
                ↓
         Memory Store ← Resampler
                ↓
         SQLite Store
                ↓
         Analytics Engine
                ↓
         Alert Engine
                ↓
         Dash Frontend
```

### Suggested Draw.io Layout
1. Create a vertical flow diagram
2. Group components by layer (Ingestion, Storage, Analytics, Alerts, Frontend)
3. Use arrows to show data flow direction
4. Label each component with its module name
5. Add annotations for key design decisions (e.g., "Non-blocking", "Pure functions")

### Labels Per Module
- **Ingestion**: "Real-time tick ingestion with reconnection"
- **Storage**: "Rolling buffers + SQLite persistence"
- **Analytics**: "Stateless, pure functions"
- **Alerts**: "Non-blocking rule engine"
- **Frontend**: "Read-only visualization"

## AI Usage Transparency

### Where AI Helped
- **Initial Architecture Design**: AI suggested the modular, event-driven structure
- **Code Generation**: AI generated boilerplate for all modules following the architecture
- **Documentation**: AI created comprehensive docstrings with mathematical intuition
- **Error Handling**: AI added try-except blocks and logging throughout
- **Type Hints**: AI added type annotations for better code clarity

### What Was Manually Reasoned
- **Analytics Selection**: Manual selection of which analytics to implement (OLS, Kalman, ADF, etc.)
- **Architecture Refinements**: Manual decisions on single-process vs. microservices, in-memory vs. Redis
- **Frontend Design**: Manual layout decisions for dashboard controls and charts
- **Alert Thresholds**: Manual configuration of default alert thresholds
- **Testing Strategy**: Manual reasoning about what needs testing (not implemented in this prototype)

### How Outputs Were Verified
- **Code Review**: Manual review of all generated code for correctness
- **Import Checks**: Verified all imports are correct and dependencies are available
- **Type Checking**: Ensured type hints are consistent
- **Architecture Compliance**: Verified code follows the specified architecture constraints
- **Documentation Accuracy**: Cross-checked documentation against actual implementation

## File Structure

```
quant_app/
│
├── app.py                      # Single entry point
├── requirements.txt             # Python dependencies
├── README.md                    # This file
│
├── config/
│   └── settings.py              # Configuration constants
│
├── ingestion/
│   ├── __init__.py
│   ├── binance_ws.py            # WebSocket client
│   ├── normalizer.py            # Tick normalization
│   └── sampler.py               # Time-based sampling
│
├── storage/
│   ├── __init__.py
│   ├── memory_store.py          # Rolling buffers
│   ├── sqlite_store.py          # Persistence
│   └── resampler.py             # Incremental OHLC
│
├── analytics/
│   ├── __init__.py
│   ├── price_stats.py           # Price statistics
│   ├── regression.py            # OLS, robust regression
│   ├── kalman.py                # Kalman filter
│   ├── stationarity.py          # ADF test
│   ├── correlation.py           # Correlation analysis
│   └── backtest.py              # Mean-reversion backtest
│
├── alerts/
│   ├── __init__.py
│   └── engine.py                 # Alert engine
│
├── frontend/
│   ├── __init__.py
│   └── dashboard.py             # Dash app
│
├── utils/
│   ├── __init__.py
│   ├── time.py                  # Time utilities
│   └── logging.py                # Logging setup
│
└── exports/                     # Generated CSVs and SQLite DB (created automatically)
```

## Usage Examples

### Running the Application
```bash
python app.py
```

### Accessing the Dashboard
1. Open browser to `http://127.0.0.1:8050`
2. Select symbols from the dropdown
3. Choose timeframe (1s, 1min, 5min)
4. Adjust rolling window size
5. Select regression type (OLS, Robust, Kalman)
6. Set z-score threshold for alerts
7. Click "Run ADF Test" to test stationarity
8. Click "Export CSV" to export data

### Monitoring Alerts
- Alerts appear in the "Recent Alerts" panel
- Color-coded by severity (info, warning, critical)
- Logged to console with timestamps

### Exporting Data
- Click "Export CSV" button
- Files saved to `exports/` directory (relative to app.py)
- Format: `{symbol}_{timeframe}_{timestamp}.csv`

## Troubleshooting

### WebSocket Connection Issues
- Check internet connection
- Verify Binance WebSocket is accessible
- Check firewall settings
- Review logs for connection errors

### Dashboard Not Loading
- Verify port 8050 is not in use
- Check browser console for errors
- Ensure all dependencies are installed

### Analytics Not Updating
- Wait for sufficient data (need at least 10 ticks)
- Check symbol selection in dashboard
- Verify WebSocket is receiving data (check logs)

### SQLite Errors
- Ensure `exports/` directory exists and is writable
- Check disk space
- Review SQLite file permissions

## License

This is a prototype application for educational and research purposes.

## Contributing

This is a production-grade prototype. For production use, consider:
- Adding comprehensive unit tests
- Implementing proper error recovery
- Adding monitoring and alerting infrastructure
- Performance optimization for high-frequency data
- Security hardening for production deployment

