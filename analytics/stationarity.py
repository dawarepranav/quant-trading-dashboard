"""
Stationarity tests for time series analysis.
"""
from typing import List, Dict, Any, Optional
import numpy as np
from statsmodels.tsa.stattools import adfuller
from utils.logging import setup_logger

logger = setup_logger(__name__)


def compute_adf_test(
    values: List[float],
    max_lags: Optional[int] = None,
    regression: str = "c"
) -> Dict[str, Any]:
    """
    Augmented Dickey-Fuller test for unit root (stationarity).
    
    Mathematical intuition:
    - Tests H0: series has unit root (non-stationary)
    - H1: series is stationary
    - ADF statistic < critical value → reject H0 (stationary)
    - p-value < 0.05 → likely stationary
    
    When traders use it:
    - Cointegration testing (for pairs trading)
    - Model selection (ARIMA vs ARMA)
    - Risk management (stationary vs trending)
    
    Assumptions:
    - Linear trend (if regression="ct")
    - No structural breaks
    - Sufficient sample size
    
    Failure modes:
    - Structural breaks → false non-stationary
    - Non-linear trends → poor test power
    - Too few observations → unreliable
    
    Args:
        values: Time series values
        max_lags: Maximum lags for ADF (None = auto)
        regression: "c" (constant), "ct" (constant+trend), "nc" (none)
    
    Returns:
        Dictionary with adf_stat, p_value, critical_values, is_stationary
    """
    if len(values) < 10:
        return {
            "adf_stat": 0.0,
            "p_value": 1.0,
            "critical_values": {},
            "is_stationary": False,
            "lags_used": 0
        }
    
    values_arr = np.array(values)
    
    try:
        result = adfuller(values_arr, maxlag=max_lags, regression=regression)
        
        adf_stat = float(result[0])
        p_value = float(result[1])
        critical_values = {
            "1%": float(result[4]["1%"]),
            "5%": float(result[4]["5%"]),
            "10%": float(result[4]["10%"])
        }
        lags_used = int(result[2])
        
        # Stationary if p-value < 0.05 and ADF stat < critical value
        is_stationary = p_value < 0.05 and adf_stat < critical_values["5%"]
        
        return {
            "adf_stat": adf_stat,
            "p_value": p_value,
            "critical_values": critical_values,
            "is_stationary": is_stationary,
            "lags_used": lags_used
        }
    
    except Exception as e:
        logger.error(f"ADF test failed: {e}")
        return {
            "adf_stat": 0.0,
            "p_value": 1.0,
            "critical_values": {},
            "is_stationary": False,
            "lags_used": 0
        }

