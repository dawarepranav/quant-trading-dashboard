"""
Correlation analytics for pairs and portfolio analysis.
"""
from typing import List, Dict, Any, Optional
import numpy as np
import pandas as pd
from utils.logging import setup_logger

logger = setup_logger(__name__)


def compute_rolling_correlation(
    x: List[float],
    y: List[float],
    window: int
) -> List[float]:
    """
    Compute rolling correlation between two series.
    
    Mathematical intuition:
    ρ = Cov(X,Y) / (σ_X * σ_Y)
    Measures linear relationship strength (-1 to 1)
    
    When traders use it:
    - Pairs selection (high correlation)
    - Diversification (low correlation)
    - Regime detection (correlation breaks)
    
    Assumptions:
    - Linear relationship
    - Stationary correlation
    
    Failure modes:
    - Non-linear relationships → missed
    - Non-stationary → misleading
    - Too small window → noisy
    
    Args:
        x: First series
        y: Second series
        window: Rolling window size
    
    Returns:
        List of rolling correlations
    """
    if len(x) != len(y) or len(x) < window:
        return [0.0] * len(x)
    
    x_arr = np.array(x)
    y_arr = np.array(y)
    correlations = []
    
    for i in range(len(x_arr)):
        if i < window - 1:
            correlations.append(0.0)
        else:
            x_window = x_arr[i - window + 1:i + 1]
            y_window = y_arr[i - window + 1:i + 1]
            
            if np.std(x_window) == 0 or np.std(y_window) == 0:
                correlations.append(0.0)
            else:
                corr = np.corrcoef(x_window, y_window)[0, 1]
                correlations.append(float(corr))
    
    return correlations


def compute_correlation_matrix(
    price_series: Dict[str, List[float]],
    window: Optional[int] = None
) -> Dict[str, Dict[str, float]]:
    """
    Compute correlation matrix across multiple symbols.
    
    Args:
        price_series: Dictionary of symbol -> price list
        window: Optional rolling window (None = use all data)
    
    Returns:
        Nested dictionary: symbol1 -> symbol2 -> correlation
    """
    if not price_series:
        return {}
    
    symbols = list(price_series.keys())
    
    # Prepare data
    data_dict = {}
    min_length = min(len(series) for series in price_series.values())
    
    if window:
        min_length = min(min_length, window)
    
    for symbol, series in price_series.items():
        if window:
            data_dict[symbol] = series[-window:]
        else:
            data_dict[symbol] = series[-min_length:]
    
    # Ensure all series have same length
    min_len = min(len(s) for s in data_dict.values())
    for symbol in data_dict:
        data_dict[symbol] = data_dict[symbol][-min_len:]
    
    # Compute correlation matrix
    df = pd.DataFrame(data_dict)
    corr_matrix = df.corr().to_dict()
    
    return corr_matrix

