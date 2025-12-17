"""
Price statistics analytics.
"""
from typing import List, Dict, Any, Optional
import numpy as np
import pandas as pd
from storage.memory_store import OHLCBar
from ingestion.normalizer import NormalizedTick
from utils.logging import setup_logger

logger = setup_logger(__name__)


def compute_price_statistics(
    prices: List[float],
    returns: Optional[List[float]] = None
) -> Dict[str, float]:
    """
    Compute basic price statistics.
    
    Mathematical intuition:
    - Mean/median: Central tendency
    - Std dev: Volatility measure
    - Min/max: Range bounds
    - Skewness: Asymmetry (positive = right tail)
    - Kurtosis: Tail heaviness (normal = 3)
    
    When traders use it:
    - Understanding price distribution
    - Volatility estimation
    - Outlier detection
    
    Assumptions:
    - Prices are stationary enough for meaningful stats
    - No structural breaks in window
    
    Failure modes:
    - Too few samples → unreliable stats
    - Non-stationary data → misleading moments
    
    Args:
        prices: List of prices
        returns: Optional pre-computed returns (for efficiency)
    
    Returns:
        Dictionary of statistics
    """
    if len(prices) < 2:
        return {
            "mean": prices[0] if prices else 0.0,
            "median": prices[0] if prices else 0.0,
            "std": 0.0,
            "min": prices[0] if prices else 0.0,
            "max": prices[0] if prices else 0.0,
            "skewness": 0.0,
            "kurtosis": 0.0,
            "volatility": 0.0
        }
    
    prices_arr = np.array(prices)
    
    if returns is None:
        returns_arr = np.diff(prices_arr) / prices_arr[:-1]
    else:
        returns_arr = np.array(returns)
    
    return {
        "mean": float(np.mean(prices_arr)),
        "median": float(np.median(prices_arr)),
        "std": float(np.std(prices_arr)),
        "min": float(np.min(prices_arr)),
        "max": float(np.max(prices_arr)),
        "skewness": float(pd.Series(prices_arr).skew()),
        "kurtosis": float(pd.Series(prices_arr).kurtosis()),
        "volatility": float(np.std(returns_arr)) if len(returns_arr) > 0 else 0.0
    }


def compute_spread(
    price1: float,
    price2: float,
    hedge_ratio: float = 1.0
) -> float:
    """
    Compute spread between two prices.
    
    Mathematical intuition:
    spread = price1 - hedge_ratio * price2
    
    When traders use it:
    - Pairs trading
    - Relative value analysis
    - Mean reversion signals
    
    Assumptions:
    - Prices are cointegrated (for pairs trading)
    - Hedge ratio is stable
    
    Failure modes:
    - Structural break in relationship
    - Illiquid periods → wide spreads
    
    Args:
        price1: First price
        price2: Second price
        hedge_ratio: Hedge ratio (default 1.0)
    
    Returns:
        Spread value
    """
    return price1 - hedge_ratio * price2


def compute_zscore(
    values: List[float],
    window: Optional[int] = None
) -> float:
    """
    Compute z-score of the most recent value.
    
    Mathematical intuition:
    z = (x - μ) / σ
    Measures how many standard deviations from mean
    
    When traders use it:
    - Mean reversion signals (extreme z-scores)
    - Outlier detection
    - Normalization for comparison
    
    Assumptions:
    - Distribution is approximately normal
    - Mean and std are stable
    
    Failure modes:
    - Non-stationary data → misleading z-scores
    - Too small window → unstable estimates
    
    Args:
        values: List of values
        window: Rolling window size (None = use all)
    
    Returns:
        Z-score of last value
    """
    if len(values) < 2:
        return 0.0
    
    if window:
        values = values[-window:]
    
    if len(values) < 2:
        return 0.0
    
    values_arr = np.array(values)
    mean = np.mean(values_arr)
    std = np.std(values_arr)
    
    if std == 0:
        return 0.0
    
    return float((values_arr[-1] - mean) / std)


def compute_rolling_zscore(
    values: List[float],
    window: int
) -> List[float]:
    """
    Compute rolling z-scores for all values.
    
    Args:
        values: List of values
        window: Rolling window size
    
    Returns:
        List of z-scores
    """
    if len(values) < window:
        return [0.0] * len(values)
    
    values_arr = np.array(values)
    zscores = []
    
    for i in range(len(values_arr)):
        if i < window - 1:
            zscores.append(0.0)
        else:
            window_values = values_arr[i - window + 1:i + 1]
            mean = np.mean(window_values)
            std = np.std(window_values)
            if std == 0:
                zscores.append(0.0)
            else:
                zscores.append(float((window_values[-1] - mean) / std))
    
    return zscores

