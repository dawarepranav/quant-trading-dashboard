# Architecture Diagram Instructions

This document provides detailed instructions for creating the system architecture diagram.

## Component List

### 1. Ingestion Layer
- **Binance WebSocket Client** (`ingestion/binance_ws.py`)
  - Connects to Binance WebSocket API
  - Handles reconnection and heartbeat
  - Streams live trade data

- **Tick Normalizer** (`ingestion/normalizer.py`)
  - Converts raw Binance messages to normalized tick format
  - Extensible for other data sources (CSV, REST, CME)

- **Tick Sampler** (`ingestion/sampler.py`)
  - Time-based sampling hooks
  - Triggers callbacks when new bars should be created

### 2. Storage Layer
- **Memory Store** (`storage/memory_store.py`)
  - In-memory rolling buffers using deque
  - Maintains ticks and bars (1s, 1min, 5min)
  - Bounded memory with configurable window sizes

- **SQLite Store** (`storage/sqlite_store.py`)
  - Persistent storage for historical data
  - Used for exports and restart recovery
  - Auto-cleanup of data older than 1 day

- **Resampler** (`storage/resampler.py`)
  - Incremental OHLC bar construction
  - Updates bars as ticks arrive
  - Avoids recomputation

### 3. Analytics Engine
- **Price Statistics** (`analytics/price_stats.py`)
  - Mean, std dev, skewness, kurtosis
  - Spread and z-score computation

- **Regression** (`analytics/regression.py`)
  - OLS hedge ratio estimation
  - Robust regression (Huber)

- **Kalman Filter** (`analytics/kalman.py`)
  - Dynamic hedge ratio estimation
  - Time-varying relationships

- **Stationarity** (`analytics/stationarity.py`)
  - Augmented Dickey-Fuller (ADF) test
  - Unit root detection

- **Correlation** (`analytics/correlation.py`)
  - Rolling correlation
  - Correlation matrices

- **Backtest** (`analytics/backtest.py`)
  - Mean-reversion strategy backtest
  - PnL, Sharpe ratio, win rate

### 4. Alert Engine
- **Alert Engine** (`alerts/engine.py`)
  - Rule-based alert system
  - Non-blocking operation
  - Z-score, spread, correlation alerts

### 5. Frontend
- **Dash Dashboard** (`frontend/dashboard.py`)
  - Real-time visualization
  - Interactive controls
  - CSV export

## Data Flow Arrows

```
┌─────────────────────┐
│ Binance WebSocket   │
│      (External)     │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Binance WS Client   │
│  (binance_ws.py)    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│  Tick Normalizer    │
│  (normalizer.py)    │
└──────────┬──────────┘
           │
           ├─────────────────┐
           ▼                 ▼
┌──────────────────┐  ┌──────────────┐
│  Tick Sampler    │  │ Memory Store │
│  (sampler.py)    │  │(memory_store)│
└──────────┬───────┘  └──────┬───────┘
           │                  │
           │                  ▼
           │          ┌──────────────┐
           │          │  Resampler   │
           │          │(resampler.py)│
           │          └──────┬───────┘
           │                 │
           │                 ▼
           │          ┌──────────────┐
           │          │ SQLite Store │
           │          │(sqlite_store)│
           │          └──────────────┘
           │
           ▼
┌─────────────────────┐
│  Analytics Engine   │
│  (analytics/*.py)   │
└──────────┬──────────┘
           │
           ├─────────────────┐
           ▼                 ▼
┌──────────────────┐  ┌──────────────┐
│  Alert Engine    │  │ Dash Frontend│
│ (alerts/engine)  │  │(dashboard.py)│
└──────────────────┘  └──────────────┘
```

## Suggested Draw.io Layout

### Step 1: Create Layers
1. **Top Layer**: External Systems (Binance WebSocket)
2. **Second Layer**: Ingestion (WebSocket Client, Normalizer, Sampler)
3. **Third Layer**: Storage (Memory Store, SQLite Store, Resampler)
4. **Fourth Layer**: Analytics (All analytics modules grouped)
5. **Fifth Layer**: Alerts and Frontend (Alert Engine, Dash Dashboard)

### Step 2: Component Placement
- Arrange components left-to-right within each layer
- Use consistent spacing (e.g., 50px between components)
- Group related components visually

### Step 3: Add Arrows
- Use solid arrows for primary data flow
- Use dashed arrows for callbacks/triggers
- Label arrows where necessary (e.g., "normalized ticks", "bars", "alerts")

### Step 4: Add Annotations
- Add callout boxes for key design decisions:
  - "Non-blocking alerts"
  - "Pure functions"
  - "Rolling buffers"
  - "Incremental updates"

## Labels Per Module

### Ingestion Layer
- **Binance WS Client**: "Real-time tick ingestion with automatic reconnection"
- **Normalizer**: "Schema normalization for multi-source support"
- **Sampler**: "Time-based bar creation triggers"

### Storage Layer
- **Memory Store**: "Rolling buffers (deque) for fast access, bounded memory"
- **SQLite Store**: "Persistence for exports and restart recovery (≤ 1 day)"
- **Resampler**: "Incremental OHLC bar construction, avoids recomputation"

### Analytics Engine
- **Price Stats**: "Basic statistics, spread, z-score"
- **Regression**: "OLS and robust hedge ratio estimation"
- **Kalman**: "Dynamic, time-varying hedge ratios"
- **Stationarity**: "ADF test for unit root detection"
- **Correlation**: "Rolling correlation and correlation matrices"
- **Backtest**: "Mean-reversion strategy validation"

### Alert Engine
- **Alert Engine**: "Rule-based, non-blocking alert system"

### Frontend
- **Dash Dashboard**: "Read-only visualization, real-time updates"

## Color Coding Suggestions

- **Blue**: Ingestion components
- **Green**: Storage components
- **Orange**: Analytics components
- **Red**: Alert components
- **Purple**: Frontend components
- **Gray**: External systems

## Additional Notes

- Show that analytics are **stateless** (no arrows back to storage)
- Show that frontend is **read-only** (arrows only from storage/analytics to frontend)
- Show that alerts are **non-blocking** (parallel path from analytics)
- Indicate **bounded memory** for memory store (deque maxlen)
- Show **SQLite cleanup** process (arrow from SQLite to "deleted old data")

## Export Format

- Export as PNG or SVG for documentation
- Recommended size: 1200x800 pixels minimum
- Include legend for arrow types and colors
- Add title: "Real-Time Trading Analytics System Architecture"

