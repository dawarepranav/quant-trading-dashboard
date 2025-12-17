"""
Mini mean-reversion backtest for strategy validation.
"""
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from utils.logging import setup_logger

logger = setup_logger(__name__)


def mean_reversion_backtest(
    spread: List[float],
    zscore: List[float],
    entry_threshold: float = 2.0,
    exit_threshold: float = 0.0,
    stop_loss: Optional[float] = None,
    transaction_cost: float = 0.001  # 0.1% per trade
) -> Dict[str, Any]:
    """
    Simple mean-reversion backtest on spread.
    
    Strategy:
    - Enter long spread when z-score < -entry_threshold
    - Enter short spread when z-score > entry_threshold
    - Exit when z-score crosses exit_threshold
    - Stop loss if specified
    
    Mathematical intuition:
    - Assumes spread is mean-reverting
    - Z-score measures deviation from mean
    - Profit when spread reverts
    
    When traders use it:
    - Strategy validation
    - Parameter optimization
    - Risk assessment
    
    Assumptions:
    - Spread is stationary (mean-reverting)
    - Z-score is predictive
    - Transaction costs are known
    
    Failure modes:
    - Non-stationary spread → losses
    - Wrong entry/exit → poor timing
    - Overfitting to historical data
    
    Args:
        spread: Spread series
        zscore: Z-score series (must align with spread)
        entry_threshold: Z-score threshold for entry
        exit_threshold: Z-score threshold for exit
        stop_loss: Optional stop loss (as multiple of std)
        transaction_cost: Cost per trade (fraction)
    
    Returns:
        Dictionary with trades, pnl, sharpe, win_rate, etc.
    """
    if len(spread) != len(zscore) or len(spread) < 2:
        return {
            "trades": [],
            "total_pnl": 0.0,
            "num_trades": 0,
            "win_rate": 0.0,
            "sharpe_ratio": 0.0,
            "max_drawdown": 0.0
        }
    
    trades = []
    position = 0  # 0 = flat, 1 = long, -1 = short
    entry_price = 0.0
    entry_idx = 0
    pnl_series = []
    equity_curve = [0.0]
    
    for i in range(1, len(spread)):
        current_z = zscore[i]
        current_spread = spread[i]
        prev_z = zscore[i - 1]
        
        # Entry logic
        if position == 0:
            if current_z < -entry_threshold and prev_z >= -entry_threshold:
                # Enter long (spread is too low, expect reversion up)
                position = 1
                entry_price = current_spread
                entry_idx = i
            elif current_z > entry_threshold and prev_z <= entry_threshold:
                # Enter short (spread is too high, expect reversion down)
                position = -1
                entry_price = current_spread
                entry_idx = i
        
        # Exit logic
        elif position != 0:
            exit_signal = False
            exit_reason = ""
            
            # Exit on mean reversion
            if position == 1 and current_z >= exit_threshold:
                exit_signal = True
                exit_reason = "mean_reversion"
            elif position == -1 and current_z <= -exit_threshold:
                exit_signal = True
                exit_reason = "mean_reversion"
            
            # Stop loss check
            if stop_loss is not None:
                spread_std = np.std(spread[max(0, entry_idx - 100):i + 1])
                if spread_std > 0:
                    pnl_pct = (current_spread - entry_price) / spread_std if position == 1 else (entry_price - current_spread) / spread_std
                    if abs(pnl_pct) >= stop_loss:
                        exit_signal = True
                        exit_reason = "stop_loss"
            
            if exit_signal:
                # Calculate PnL
                if position == 1:
                    pnl = (current_spread - entry_price) - transaction_cost * abs(entry_price + current_spread)
                else:
                    pnl = (entry_price - current_spread) - transaction_cost * abs(entry_price + current_spread)
                
                trades.append({
                    "entry_idx": entry_idx,
                    "exit_idx": i,
                    "entry_price": entry_price,
                    "exit_price": current_spread,
                    "position": position,
                    "pnl": pnl,
                    "exit_reason": exit_reason
                })
                
                pnl_series.append(pnl)
                equity_curve.append(equity_curve[-1] + pnl)
                
                position = 0
        
        # Update equity curve even if no trade
        if position != 0:
            # Unrealized PnL
            if position == 1:
                unrealized = current_spread - entry_price
            else:
                unrealized = entry_price - current_spread
            equity_curve.append(equity_curve[-1] + unrealized)
        else:
            equity_curve.append(equity_curve[-1])
    
    # Close any open position at end
    if position != 0:
        final_spread = spread[-1]
        if position == 1:
            pnl = (final_spread - entry_price) - transaction_cost * abs(entry_price + final_spread)
        else:
            pnl = (entry_price - final_spread) - transaction_cost * abs(entry_price + final_spread)
        
        trades.append({
            "entry_idx": entry_idx,
            "exit_idx": len(spread) - 1,
            "entry_price": entry_price,
            "exit_price": final_spread,
            "position": position,
            "pnl": pnl,
            "exit_reason": "end_of_data"
        })
        pnl_series.append(pnl)
    
    # Compute statistics
    total_pnl = sum(pnl_series) if pnl_series else 0.0
    num_trades = len(trades)
    winning_trades = [t for t in trades if t["pnl"] > 0]
    win_rate = len(winning_trades) / num_trades if num_trades > 0 else 0.0
    
    # Sharpe ratio (annualized, assuming daily returns)
    if len(pnl_series) > 1:
        returns = np.array(pnl_series)
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0.0
    else:
        sharpe = 0.0
    
    # Max drawdown
    if equity_curve:
        equity_arr = np.array(equity_curve)
        running_max = np.maximum.accumulate(equity_arr)
        drawdown = equity_arr - running_max
        max_drawdown = float(np.min(drawdown)) if len(drawdown) > 0 else 0.0
    else:
        max_drawdown = 0.0
    
    return {
        "trades": trades,
        "total_pnl": total_pnl,
        "num_trades": num_trades,
        "win_rate": win_rate,
        "sharpe_ratio": sharpe,
        "max_drawdown": max_drawdown,
        "equity_curve": equity_curve
    }

