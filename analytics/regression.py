"""
Regression analytics for hedge ratio estimation.
"""
from typing import List, Tuple, Dict, Any, Optional
import numpy as np
from scipy import stats
from statsmodels.regression.linear_model import OLS
from statsmodels.tools.tools import add_constant
from statsmodels.robust.robust_linear_model import RLM
from utils.logging import setup_logger

logger = setup_logger(__name__)


def compute_ols_hedge_ratio(
    y: List[float],
    x: List[float]
) -> Dict[str, Any]:
    """
    Compute OLS hedge ratio: y = α + βx + ε
    
    Mathematical intuition:
    - β (hedge ratio): Sensitivity of y to x
    - R²: Proportion of variance explained
    - p-value: Statistical significance
    
    When traders use it:
    - Pairs trading hedge ratio
    - Beta estimation
    - Risk factor exposure
    
    Assumptions:
    - Linear relationship
    - Homoscedastic errors
    - No multicollinearity (for multivariate)
    
    Failure modes:
    - Non-linear relationship → biased β
    - Structural breaks → unstable ratio
    - Spurious regression (non-stationary)
    
    Args:
        y: Dependent variable (e.g., price1)
        x: Independent variable (e.g., price2)
    
    Returns:
        Dictionary with hedge_ratio, intercept, r_squared, p_value, std_err
    """
    if len(y) != len(x) or len(y) < 2:
        return {
            "hedge_ratio": 1.0,
            "intercept": 0.0,
            "r_squared": 0.0,
            "p_value": 1.0,
            "std_err": 0.0,
            "t_stat": 0.0
        }
    
    y_arr = np.array(y)
    x_arr = np.array(x)
    
    try:
        # Add constant for intercept
        x_with_const = add_constant(x_arr)
        model = OLS(y_arr, x_with_const).fit()
        
        hedge_ratio = float(model.params[1])
        intercept = float(model.params[0])
        r_squared = float(model.rsquared)
        p_value = float(model.pvalues[1])
        std_err = float(model.bse[1])
        t_stat = float(model.tvalues[1])
        
        return {
            "hedge_ratio": hedge_ratio,
            "intercept": intercept,
            "r_squared": r_squared,
            "p_value": p_value,
            "std_err": std_err,
            "t_stat": t_stat
        }
    
    except Exception as e:
        logger.error(f"OLS regression failed: {e}")
        return {
            "hedge_ratio": 1.0,
            "intercept": 0.0,
            "r_squared": 0.0,
            "p_value": 1.0,
            "std_err": 0.0,
            "t_stat": 0.0
        }


def compute_robust_regression(
    y: List[float],
    x: List[float],
    method: str = "huber"
) -> Dict[str, Any]:
    """
    Compute robust regression hedge ratio (less sensitive to outliers).
    
    Mathematical intuition:
    - Uses M-estimators (Huber, Tukey) instead of OLS
    - Downweights outliers automatically
    - More stable in presence of fat tails
    
    When traders use it:
    - When data has outliers
    - Fat-tailed distributions
    - More robust hedge ratios
    
    Assumptions:
    - Linear relationship (but robust to violations)
    - Errors have heavy tails
    
    Failure modes:
    - Still assumes linearity
    - May be less efficient than OLS if data is clean
    
    Args:
        y: Dependent variable
        x: Independent variable
        method: Robust method ("huber", "ramsay", "andrew", "hampel", "tukey")
    
    Returns:
        Dictionary with hedge_ratio, intercept, r_squared
    """
    if len(y) != len(x) or len(y) < 2:
        return {
            "hedge_ratio": 1.0,
            "intercept": 0.0,
            "r_squared": 0.0
        }
    
    y_arr = np.array(y)
    x_arr = np.array(x)
    
    try:
        x_with_const = add_constant(x_arr)
        model = RLM(y_arr, x_with_const, M=method).fit()
        
        hedge_ratio = float(model.params[1])
        intercept = float(model.params[0])
        
        # Compute pseudo R²
        y_pred = model.fittedvalues
        ss_res = np.sum((y_arr - y_pred) ** 2)
        ss_tot = np.sum((y_arr - np.mean(y_arr)) ** 2)
        r_squared = float(1 - (ss_res / ss_tot)) if ss_tot > 0 else 0.0
        
        return {
            "hedge_ratio": hedge_ratio,
            "intercept": intercept,
            "r_squared": r_squared
        }
    
    except Exception as e:
        logger.error(f"Robust regression failed: {e}")
        return {
            "hedge_ratio": 1.0,
            "intercept": 0.0,
            "r_squared": 0.0
        }

