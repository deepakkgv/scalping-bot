"""
Improved EMA-RSI Trend Scalp Strategy (1m) - V2

Key Features:
1. 5m EMA-50 trend filter (direction gate)
2. Continuation mode (no fresh crossover required)
3. Pullback entries on EMA rejection
4. Refined RSI zones (48-70 long, 30-52 short)
5. ATR volatility filter (0.08% minimum)
6. EMA slope filter (trend momentum)
7. ATR-based TP/SL with 1:1 RR
8. Trade cooldown (3 candles after close)
"""
import pandas as pd
import numpy as np
from typing import Optional, Tuple, Dict, List
from dataclasses import dataclass
from enum import Enum


class Signal(Enum):
    """Trading signal types."""
    LONG = "LONG"
    SHORT = "SHORT"
    NONE = "NONE"


@dataclass
class TradeSetup:
    """Trade setup with entry, TP, and SL prices."""
    signal: Signal
    entry_price: float
    take_profit: float
    stop_loss: float
    atr_value: float
    reason: str


def calculate_ema(series: pd.Series, period: int) -> pd.Series:
    """Calculate Exponential Moving Average."""
    return series.ewm(span=period, adjust=False).mean()


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Calculate Relative Strength Index."""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    
    avg_gain = gain.ewm(com=period - 1, min_periods=period).mean()
    avg_loss = loss.ewm(com=period - 1, min_periods=period).mean()
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calculate_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """Calculate Average True Range."""
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return true_range.ewm(span=period, adjust=False).mean()


class ImprovedEmaRsiStrategy:
    """
    Improved EMA-RSI Trend Scalp Strategy V2.
    
    Key fixes applied:
    - Looser ATR filter (0.08% instead of 0.15%)
    - Continuation mode (don't require fresh crossover)
    - Expanded RSI ranges (48-70 / 30-52)
    - Looser EMA proximity (0.2% / 0.3%)
    - EMA slope filter
    - Trade cooldown
    """
    
    def __init__(
        self,
        ema_fast: int = 9,
        ema_slow: int = 21,
        ema_trend: int = 50,
        rsi_period: int = 14,
        atr_period: int = 14,
        rsi_long_min: int = 48,      # CHANGE 4: Expanded from 50
        rsi_long_max: int = 70,      # CHANGE 4: Expanded from 65
        rsi_short_min: int = 30,     # CHANGE 4: Expanded from 35
        rsi_short_max: int = 52,     # CHANGE 4: Expanded from 50
        atr_multiplier: float = 1.5,
        rr_ratio: float = 1.0,
        min_atr_pct: float = 0.0008,  # CHANGE 1: Relaxed from 0.0015
        cooldown_candles: int = 3,    # CHANGE 7: Trade cooldown
        maker_fee: float = 0.0002,
        taker_fee: float = 0.0004
    ):
        self.ema_fast = ema_fast
        self.ema_slow = ema_slow
        self.ema_trend = ema_trend
        self.rsi_period = rsi_period
        self.atr_period = atr_period
        self.rsi_long_min = rsi_long_min
        self.rsi_long_max = rsi_long_max
        self.rsi_short_min = rsi_short_min
        self.rsi_short_max = rsi_short_max
        self.atr_multiplier = atr_multiplier
        self.rr_ratio = rr_ratio
        self.min_atr_pct = min_atr_pct
        self.cooldown_candles = cooldown_candles
        self.maker_fee = maker_fee
        self.taker_fee = taker_fee
        
        # Track signal states per symbol
        self.signal_states: Dict[str, Dict] = {}
    
    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """Calculate all indicators for 1m data."""
        df = df.copy()
        
        # EMAs
        df['ema_fast'] = calculate_ema(df['close'], self.ema_fast)
        df['ema_slow'] = calculate_ema(df['close'], self.ema_slow)
        
        # CHANGE 6: Add EMA slope filter
        df['ema_fast_slope'] = df['ema_fast'] - df['ema_fast'].shift(1)
        
        # RSI
        df['rsi'] = calculate_rsi(df['close'], self.rsi_period)
        df['rsi_prev'] = df['rsi'].shift(1)
        df['rsi_rising'] = df['rsi'] > df['rsi_prev']
        df['rsi_falling'] = df['rsi'] < df['rsi_prev']
        
        # ATR
        df['atr'] = calculate_atr(df['high'], df['low'], df['close'], self.atr_period)
        df['atr_pct'] = df['atr'] / df['close']
        
        # EMA Crossovers
        df['ema_cross_up'] = (
            (df['ema_fast'] > df['ema_slow']) & 
            (df['ema_fast'].shift(1) <= df['ema_slow'].shift(1))
        )
        df['ema_cross_down'] = (
            (df['ema_fast'] < df['ema_slow']) & 
            (df['ema_fast'].shift(1) >= df['ema_slow'].shift(1))
        )
        
        # CHANGE 5: Looser EMA proximity (0.2% and 0.3%)
        df['price_near_ema9'] = abs(df['close'] - df['ema_fast']) / df['close'] < 0.002
        df['price_near_ema21'] = abs(df['close'] - df['ema_slow']) / df['close'] < 0.003
        
        # Swing high/low detection
        df['swing_high'] = df['high'].rolling(5, center=True).max()
        df['swing_low'] = df['low'].rolling(5, center=True).min()
        
        return df
    
    def calculate_5m_trend(self, df_5m: pd.DataFrame) -> Tuple[bool, bool, float]:
        """
        Calculate 5m trend using EMA-50.
        Uses LAST FULLY CLOSED 5m candle (iloc[-2]).
        """
        if len(df_5m) < self.ema_trend + 10:
            return True, True, 0.0
        
        df = df_5m.copy()
        df['ema_50'] = calculate_ema(df['close'], self.ema_trend)
        
        # Use LAST FULLY CLOSED candle
        last_closed_price = df['close'].iloc[-2]
        ema_50 = df['ema_50'].iloc[-2]
        
        allow_long = last_closed_price > ema_50
        allow_short = last_closed_price < ema_50
        
        return allow_long, allow_short, ema_50
    
    def _get_signal_state(self, symbol: str) -> Dict:
        """Get or initialize signal state for symbol."""
        if symbol not in self.signal_states:
            self.signal_states[symbol] = {
                'cooldown': 0
            }
        return self.signal_states[symbol]
    
    def generate_signal(
        self, 
        symbol: str,
        df_1m: pd.DataFrame, 
        allow_long: bool = True, 
        allow_short: bool = True
    ) -> Signal:
        """
        Generate trading signal with CONTINUATION MODE.
        
        Key logic:
        - No fresh crossover required
        - Trade pullbacks as long as EMA-9 > EMA-21 (trend intact)
        - ATR filter checked FIRST to prevent stale states
        """
        if len(df_1m) < max(self.ema_slow, self.rsi_period, self.atr_period) + 10:
            return Signal.NONE
        
        current = df_1m.iloc[-1]
        prev = df_1m.iloc[-2]
        state = self._get_signal_state(symbol)
        
        # CHANGE 7: Check cooldown first
        if state.get('cooldown', 0) > 0:
            state['cooldown'] -= 1
            return Signal.NONE
        
        # CHANGE 2: ATR filter FIRST (before any crossover detection)
        if current['atr_pct'] < self.min_atr_pct:
            return Signal.NONE
        
        # CHANGE 6: EMA slope filter - reject if EMA is flat/wrong direction
        ema_slope = current.get('ema_fast_slope', 0)
        
        # CHANGE 3: CONTINUATION MODE - No fresh crossover required!
        # Trade pullbacks as long as trend is intact (EMA-9 > EMA-21 for long)
        
        # LONG: EMA-9 above EMA-21, price pulls back to EMA, RSI valid, slope positive
        if allow_long and current['ema_fast'] > current['ema_slow']:
            # Check EMA slope is positive for longs
            if ema_slope <= 0:
                return Signal.NONE
            
            rsi_valid = (
                self.rsi_long_min <= current['rsi'] <= self.rsi_long_max
                and current['rsi_rising']
            )
            
            pullback = (
                (current['price_near_ema9'] or current['price_near_ema21'])
                and current['close'] > current['open']  # Bullish candle
            )
            
            if rsi_valid and pullback:
                return Signal.LONG
        
        # SHORT: EMA-9 below EMA-21, price pulls back to EMA, RSI valid, slope negative
        if allow_short and current['ema_fast'] < current['ema_slow']:
            # Check EMA slope is negative for shorts
            if ema_slope >= 0:
                return Signal.NONE
            
            rsi_valid = (
                self.rsi_short_min <= current['rsi'] <= self.rsi_short_max
                and current['rsi_falling']
            )
            
            pullback = (
                (current['price_near_ema9'] or current['price_near_ema21'])
                and current['close'] < current['open']  # Bearish candle
            )
            
            if rsi_valid and pullback:
                return Signal.SHORT
        
        return Signal.NONE
    
    def calculate_trade_setup(
        self, 
        signal: Signal, 
        entry_price: float, 
        atr_value: float,
        df: pd.DataFrame
    ) -> Optional[TradeSetup]:
        """Calculate trade setup with ATR-based SL and 1:1 RR TP."""
        if signal == Signal.NONE:
            return None
        
        # SL distance = ATR × multiplier
        sl_distance = atr_value * self.atr_multiplier
        
        # Also check swing high/low
        recent_df = df.tail(10)
        
        if signal == Signal.LONG:
            swing_low = recent_df['low'].min()
            atr_sl = entry_price - sl_distance
            
            # Use tighter SL (but not too tight)
            stop_loss = max(atr_sl, swing_low - (atr_value * 0.3))
            
            actual_sl_distance = entry_price - stop_loss
            take_profit = entry_price + (actual_sl_distance * self.rr_ratio)
            
            reason = f"LONG: Pullback to EMA, RSI {int(df['rsi'].iloc[-1])}, ATR {atr_value:.2f}"
            
        else:  # SHORT
            swing_high = recent_df['high'].max()
            atr_sl = entry_price + sl_distance
            
            stop_loss = min(atr_sl, swing_high + (atr_value * 0.3))
            
            actual_sl_distance = stop_loss - entry_price
            take_profit = entry_price - (actual_sl_distance * self.rr_ratio)
            
            reason = f"SHORT: Pullback to EMA, RSI {int(df['rsi'].iloc[-1])}, ATR {atr_value:.2f}"
        
        return TradeSetup(
            signal=signal,
            entry_price=entry_price,
            take_profit=take_profit,
            stop_loss=stop_loss,
            atr_value=atr_value,
            reason=reason
        )
    
    def calculate_fees(self, quantity: float, price: float, is_maker: bool = False) -> float:
        """Calculate trading fees."""
        notional = quantity * price
        fee_rate = self.maker_fee if is_maker else self.taker_fee
        return notional * fee_rate
    
    def calculate_pnl(
        self,
        side: str,
        entry_price: float,
        exit_price: float,
        quantity: float,
        include_fees: bool = True
    ) -> Tuple[float, float, float]:
        """Calculate profit/loss with fee deduction."""
        if side == "BUY":
            raw_pnl = (exit_price - entry_price) * quantity
        else:
            raw_pnl = (entry_price - exit_price) * quantity
        
        entry_fee = self.calculate_fees(quantity, entry_price, is_maker=False)
        exit_fee = self.calculate_fees(quantity, exit_price, is_maker=False)
        total_fees = entry_fee + exit_fee
        
        net_pnl = raw_pnl - total_fees if include_fees else raw_pnl
        
        return net_pnl, entry_fee, exit_fee
    
    def should_close_position(
        self,
        side: str,
        entry_price: float,
        current_price: float,
        take_profit_price: float,
        stop_loss_price: float
    ) -> Tuple[bool, str]:
        """Check if position should be closed based on TP/SL."""
        if side == "BUY":
            if current_price >= take_profit_price:
                return True, f"TAKE_PROFIT: Target ${take_profit_price:.2f} reached"
            if current_price <= stop_loss_price:
                return True, f"STOP_LOSS: Limit ${stop_loss_price:.2f} hit"
        else:
            if current_price <= take_profit_price:
                return True, f"TAKE_PROFIT: Target ${take_profit_price:.2f} reached"
            if current_price >= stop_loss_price:
                return True, f"STOP_LOSS: Limit ${stop_loss_price:.2f} hit"
        
        return False, ""
    
    def reset_signal_state(self, symbol: str):
        """Reset signal state with cooldown after trade closes."""
        # CHANGE 7: Set cooldown after trade
        self.signal_states[symbol] = {
            'cooldown': self.cooldown_candles
        }
