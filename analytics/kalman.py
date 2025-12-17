"""
Kalman filter for dynamic hedge ratio estimation.
"""
from typing import List, Dict, Any, Optional
import numpy as np
from config.settings import (
    DEFAULT_KALMAN_OBSERVATION_COV,
    DEFAULT_KALMAN_TRANSITION_COV
)
from utils.logging import setup_logger

logger = setup_logger(__name__)


class KalmanHedgeRatio:
    """
    Kalman filter for time-varying hedge ratio estimation.
    
    Mathematical intuition:
    - State: hedge ratio β_t
    - Observation: y_t = β_t * x_t + ε_t
    - Transition: β_t = β_{t-1} + w_t (random walk)
    - Adapts to changing relationships
    
    When traders use it:
    - Dynamic hedge ratios (non-stationary relationships)
    - Pairs trading with regime changes
    - Adaptive strategies
    
    Assumptions:
    - Hedge ratio follows random walk
    - Observation noise is Gaussian
    - Transition noise is Gaussian
    
    Failure modes:
    - Too much noise → unstable estimates
    - Wrong initial conditions → slow convergence
    - Non-linear relationships → poor fit
    """
    
    def __init__(
        self,
        initial_hedge_ratio: float = 1.0,
        initial_covariance: float = 1.0,
        observation_cov: Optional[float] = None,
        transition_cov: Optional[float] = None
    ):
        """
        Initialize Kalman filter.
        
        Args:
            initial_hedge_ratio: Initial hedge ratio estimate
            initial_covariance: Initial state covariance
            observation_cov: Observation noise covariance
            transition_cov: Transition noise covariance
        """
        self.hedge_ratio = initial_hedge_ratio
        self.covariance = initial_covariance
        
        self.observation_cov = (
            observation_cov or DEFAULT_KALMAN_OBSERVATION_COV
        )
        self.transition_cov = (
            transition_cov or DEFAULT_KALMAN_TRANSITION_COV
        )
    
    def update(self, y: float, x: float) -> float:
        """
        Update Kalman filter with new observation.
        
        Kalman filter steps:
        1. Predict: β_pred = β_{t-1}, P_pred = P_{t-1} + Q
        2. Update: K = P_pred * x / (x² * P_pred + R)
        3. Correct: β = β_pred + K * (y - β_pred * x)
        4. Update covariance: P = (1 - K * x) * P_pred
        
        Args:
            y: Dependent variable observation
            x: Independent variable observation
        
        Returns:
            Updated hedge ratio
        """
        # Prediction step
        predicted_cov = self.covariance + self.transition_cov
        
        # Innovation (prediction error)
        innovation = y - self.hedge_ratio * x
        
        # Innovation covariance
        innovation_cov = x * predicted_cov * x + self.observation_cov
        
        if innovation_cov == 0:
            return self.hedge_ratio
        
        # Kalman gain
        kalman_gain = (predicted_cov * x) / innovation_cov
        
        # Update step
        self.hedge_ratio = self.hedge_ratio + kalman_gain * innovation
        self.covariance = (1 - kalman_gain * x) * predicted_cov
        
        return self.hedge_ratio
    
    def get_hedge_ratio(self) -> float:
        """Get current hedge ratio estimate."""
        return self.hedge_ratio
    
    def get_uncertainty(self) -> float:
        """Get current uncertainty (standard deviation)."""
        return np.sqrt(self.covariance)


def compute_kalman_hedge_ratio(
    y: List[float],
    x: List[float],
    initial_hedge_ratio: float = 1.0
) -> Dict[str, Any]:
    """
    Compute Kalman filter hedge ratio over time series.
    
    Args:
        y: Dependent variable series
        x: Independent variable series
        initial_hedge_ratio: Initial hedge ratio guess
    
    Returns:
        Dictionary with final hedge_ratio, history, uncertainty
    """
    if len(y) != len(x) or len(y) < 1:
        return {
            "hedge_ratio": 1.0,
            "history": [],
            "uncertainty": 0.0
        }
    
    filter_obj = KalmanHedgeRatio(initial_hedge_ratio=initial_hedge_ratio)
    history = []
    
    for yi, xi in zip(y, x):
        if xi != 0:  # Avoid division issues
            ratio = filter_obj.update(yi, xi)
            history.append(ratio)
        else:
            history.append(filter_obj.get_hedge_ratio())
    
    return {
        "hedge_ratio": filter_obj.get_hedge_ratio(),
        "history": history,
        "uncertainty": filter_obj.get_uncertainty()
    }

