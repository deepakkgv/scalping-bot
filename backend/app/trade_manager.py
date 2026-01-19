"""
Trade Manager - Handles WebSocket connections and trade execution.

Supports the Improved EMA-RSI Strategy with:
- 5m EMA-50 trend filter
- Pullback entries instead of crossover entries
- ATR-based TP/SL with 1:1 RR
- 2-loss kill switch
"""
import asyncio
import json
import logging
from datetime import datetime, date
from typing import Dict, Optional, List, Any, Callable
import pandas as pd
import websockets
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Trade, TradingSettings, TradeStatus
from app.strategy import ImprovedEmaRsiStrategy, Signal
from app.binance_client import get_binance_client

logger = logging.getLogger(__name__)


class TradeManager:
    """
    Manages trading operations with the improved strategy.
    """
    
    def __init__(self, db_session_factory: Callable):
        self.settings = get_settings()
        self.db_session_factory = db_session_factory
        self.client = get_binance_client()
        
        # Initialize improved strategy
        self.strategy = ImprovedEmaRsiStrategy(
            ema_fast=9,
            ema_slow=21,
            ema_trend=50,  # 5m trend filter
            rsi_period=14,
            atr_period=14,
            rsi_long_min=50,
            rsi_long_max=65,
            rsi_short_min=35,
            rsi_short_max=50,
            atr_multiplier=1.5,  # SL = ATR × 1.5
            rr_ratio=1.0,  # 1:1 Risk:Reward
            min_atr_pct=0.0015,  # Min 0.15% ATR
            maker_fee=self.settings.MAKER_FEE,
            taker_fee=self.settings.TAKER_FEE
        )
        
        # State tracking
        self.running = False
        self.current_prices: Dict[str, float] = {}
        self.candle_data_1m: Dict[str, pd.DataFrame] = {}
        self.candle_data_5m: Dict[str, pd.DataFrame] = {}
        self.open_trades: Dict[str, Trade] = {}
        self.price_callbacks: List[Callable] = []
        self._last_broadcast: Dict[str, float] = {}
        
        # Initialize candle data for each pair
        for symbol in self.settings.TRADING_PAIRS:
            self.candle_data_1m[symbol] = pd.DataFrame()
            self.candle_data_5m[symbol] = pd.DataFrame()
    
    def add_price_callback(self, callback: Callable):
        self.price_callbacks.append(callback)
    
    def remove_price_callback(self, callback: Callable):
        if callback in self.price_callbacks:
            self.price_callbacks.remove(callback)
    
    async def _notify_price_update(self, symbol: str, price: float):
        """Notify all callbacks of price update (throttled)."""
        import time
        current_time = time.time()
        last_time = self._last_broadcast.get(symbol, 0)
        if current_time - last_time < 0.2:
            return
        self._last_broadcast[symbol] = current_time
        
        for callback in self.price_callbacks:
            try:
                await callback(symbol, price)
            except Exception as e:
                logger.error(f"Price callback error: {e}")
    
    async def initialize_candle_data(self, symbol: str):
        """Fetch historical candle data for both 1m and 5m timeframes."""
        try:
            # Fetch 1m candles
            klines_1m = await self.client.get_klines(
                symbol=symbol, interval="1m", limit=100
            )
            self.candle_data_1m[symbol] = self._parse_klines(klines_1m)
            
            # Fetch 5m candles for trend filter
            klines_5m = await self.client.get_klines(
                symbol=symbol, interval="5m", limit=100
            )
            self.candle_data_5m[symbol] = self._parse_klines(klines_5m)
            
            if len(self.candle_data_1m[symbol]) > 0:
                self.current_prices[symbol] = self.candle_data_1m[symbol]['close'].iloc[-1]
            
            logger.info(f"Initialized candles for {symbol}: 1m={len(self.candle_data_1m[symbol])}, 5m={len(self.candle_data_5m[symbol])}")
            
        except Exception as e:
            logger.error(f"Failed to initialize candles for {symbol}: {e}")
    
    def _parse_klines(self, klines: List) -> pd.DataFrame:
        """Parse kline data into DataFrame."""
        df = pd.DataFrame(klines, columns=[
            'open_time', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        
        df['open'] = df['open'].astype(float)
        df['high'] = df['high'].astype(float)
        df['low'] = df['low'].astype(float)
        df['close'] = df['close'].astype(float)
        df['volume'] = df['volume'].astype(float)
        df['open_time'] = pd.to_datetime(df['open_time'], unit='ms')
        
        return df
    
    async def _load_open_trades(self):
        """Load any open trades from database on startup."""
        with self.db_session_factory() as db:
            open_trades = db.query(Trade).filter(
                Trade.status == TradeStatus.OPEN.value
            ).all()
            for trade in open_trades:
                self.open_trades[trade.symbol] = trade
                logger.info(f"Loaded open trade for {trade.symbol}: {trade.side} @ {trade.entry_price}")
    
    async def _handle_mark_price_message(self, data: Dict):
        """Handle incoming markPrice WebSocket message."""
        symbol = data.get('s', '')
        mark_price = float(data.get('p', 0))
        
        if symbol in self.settings.TRADING_PAIRS and mark_price > 0:
            self.current_prices[symbol] = mark_price
            await self._notify_price_update(symbol, mark_price)
            await self._check_open_trade(symbol, mark_price)
    
    async def _handle_kline_message(self, symbol: str, interval: str, data: Dict):
        """Handle incoming kline/candle WebSocket message."""
        kline = data.get('k', {})
        is_closed = kline.get('x', False)
        
        current_price = float(kline.get('c', 0))
        if current_price > 0:
            self.current_prices[symbol] = current_price
        
        if is_closed:
            await self._process_closed_candle(symbol, interval, kline)
    
    async def _process_closed_candle(self, symbol: str, interval: str, kline: Dict):
        """Process a closed candle and evaluate strategy."""
        new_candle = pd.DataFrame([{
            'open_time': pd.to_datetime(kline['t'], unit='ms'),
            'open': float(kline['o']),
            'high': float(kline['h']),
            'low': float(kline['l']),
            'close': float(kline['c']),
            'volume': float(kline['v'])
        }])
        
        # Update appropriate candle data
        if interval == "1m":
            candle_data = self.candle_data_1m
        else:
            candle_data = self.candle_data_5m
        
        if len(candle_data[symbol]) > 0:
            candle_data[symbol] = pd.concat(
                [candle_data[symbol], new_candle], ignore_index=True
            ).tail(100)
        else:
            candle_data[symbol] = new_candle
        
        # Only evaluate strategy on 1m candle close
        if interval == "1m":
            with self.db_session_factory() as db:
                settings = db.query(TradingSettings).filter(
                    TradingSettings.symbol == symbol
                ).first()
                
                if not settings or not settings.is_active:
                    return
                
                # Check if already has open trade
                if symbol in self.open_trades:
                    return
                
                await self._evaluate_strategy(db, symbol, settings)
    
    async def _evaluate_strategy(self, db: Session, symbol: str, settings: TradingSettings):
        """Evaluate improved strategy and potentially open a trade."""
        try:
            # Calculate 5m trend filter
            allow_long, allow_short, ema_50 = self.strategy.calculate_5m_trend(
                self.candle_data_5m[symbol]
            )
            
            # Calculate 1m indicators
            df_1m = self.strategy.calculate_indicators(self.candle_data_1m[symbol])
            
            # Generate signal with trend filter applied
            signal = self.strategy.generate_signal(
                symbol=symbol,
                df_1m=df_1m,
                allow_long=allow_long,
                allow_short=allow_short
            )
            
            if signal == Signal.NONE:
                return
            
            current_price = self.current_prices.get(symbol, 0)
            atr_value = df_1m['atr'].iloc[-1] if 'atr' in df_1m else 0
            
            if current_price <= 0 or atr_value <= 0:
                return
            
            # Calculate trade setup with ATR-based TP/SL
            setup = self.strategy.calculate_trade_setup(
                signal=signal,
                entry_price=current_price,
                atr_value=atr_value,
                df=df_1m
            )
            
            if not setup:
                return
            
            # Get precision info
            precision = await self.client.get_symbol_precision(symbol)
            quantity_precision = precision['quantity_precision']
            
            # Calculate quantity based on effective investment
            quantity = round(
                settings.investment_amount / current_price,
                quantity_precision
            )
            
            if quantity <= 0:
                logger.warning(f"Calculated quantity too small for {symbol}")
                return
            
            # Calculate margin
            leverage = settings.leverage if settings.leverage else 1
            margin = settings.investment_amount / leverage
            
            side = "BUY" if signal == Signal.LONG else "SELL"
            await self._open_trade(
                db, symbol, side, quantity, margin, leverage, 
                setup.take_profit, setup.stop_loss, setup.atr_value, setup.reason, settings
            )
            
        except Exception as e:
            logger.error(f"Strategy evaluation error for {symbol}: {e}")
    
    async def _open_trade(
        self, db: Session, symbol: str, side: str, 
        quantity: float, margin: float, leverage: int,
        tp_price: float, sl_price: float, atr_value: float,
        reason: str, settings: TradingSettings
    ):
        """Open a new trade with ATR-based TP/SL."""
        try:
            # Place market order
            order_response = await self.client.place_market_order(
                symbol=symbol, side=side, quantity=quantity
            )
            
            entry_price = float(order_response.get('avgPrice', 0))
            if entry_price == 0:
                entry_price = self.current_prices.get(symbol, 0)
            
            # Calculate entry fee
            entry_fee = self.strategy.calculate_fees(quantity, entry_price, is_maker=False)
            
            # Create trade record
            trade = Trade(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                quantity=quantity,
                leverage=leverage,
                margin=margin,
                status=TradeStatus.OPEN.value,
                entry_fee=entry_fee,
                take_profit_price=tp_price,
                stop_loss_price=sl_price,
                reason_entry=reason
            )
            
            db.add(trade)
            db.commit()
            db.refresh(trade)
            
            self.open_trades[symbol] = trade
            
            logger.info(
                f"Opened {side} for {symbol} @ {entry_price:.2f} | "
                f"TP: {tp_price:.2f} | SL: {sl_price:.2f} | ATR: {atr_value:.4f}"
            )
            
        except Exception as e:
            logger.error(f"Failed to open trade for {symbol}: {e}")
            settings.last_error = str(e)
            db.commit()
    
    async def _check_open_trade(self, symbol: str, current_price: float):
        """Check if open trade should be closed based on TP/SL."""
        if symbol not in self.open_trades:
            return
        
        trade = self.open_trades[symbol]
        
        should_close, reason = self.strategy.should_close_position(
            side=trade.side,
            entry_price=trade.entry_price,
            current_price=current_price,
            take_profit_price=trade.take_profit_price,
            stop_loss_price=trade.stop_loss_price
        )
        
        if should_close:
            await self._close_trade(symbol, current_price, reason)
    
    async def _close_trade(self, symbol: str, exit_price: float, reason: str):
        """Close an open trade and calculate P/L."""
        if symbol not in self.open_trades:
            return
        
        trade = self.open_trades[symbol]
        
        try:
            # Place closing order
            close_side = "SELL" if trade.side == "BUY" else "BUY"
            order_response = await self.client.place_market_order(
                symbol=symbol, side=close_side, quantity=trade.quantity, reduce_only=True
            )
            
            actual_exit_price = float(order_response.get('avgPrice', exit_price))
            
            # Calculate P/L
            net_pnl, entry_fee, exit_fee = self.strategy.calculate_pnl(
                side=trade.side,
                entry_price=trade.entry_price,
                exit_price=actual_exit_price,
                quantity=trade.quantity
            )
            
            total_fees = entry_fee + exit_fee
            
            # Update trade record
            with self.db_session_factory() as db:
                db_trade = db.query(Trade).filter(Trade.id == trade.id).first()
                if db_trade:
                    db_trade.exit_price = actual_exit_price
                    db_trade.profit_loss = net_pnl
                    db_trade.status = TradeStatus.CLOSED.value
                    db_trade.exit_fee = exit_fee
                    db_trade.fees_paid = total_fees
                    db_trade.reason_exit = reason
                    db_trade.closed_at = datetime.utcnow()
                    db.commit()
                    
                    is_loss = net_pnl < 0
                    await self._update_loss_counter(db, symbol, is_loss)
            
            # Reset strategy signal state
            self.strategy.reset_signal_state(symbol)
            del self.open_trades[symbol]
            
            logger.info(
                f"Closed {trade.side} for {symbol} @ {actual_exit_price:.2f} | "
                f"P/L: ${net_pnl:.4f} | {reason}"
            )
            
        except Exception as e:
            logger.error(f"Failed to close trade for {symbol}: {e}")
    
    async def _update_loss_counter(self, db: Session, symbol: str, is_loss: bool):
        """Update consecutive loss counter - 2 losses = kill switch."""
        settings = db.query(TradingSettings).filter(
            TradingSettings.symbol == symbol
        ).first()
        
        if not settings:
            return
        
        if is_loss:
            settings.consecutive_losses += 1
            # Changed from 3 to 2 losses for kill switch
            if settings.consecutive_losses >= 2:
                settings.is_active = False
                settings.last_error = f"Kill switch: {settings.consecutive_losses} consecutive losses"
                logger.warning(f"Kill switch triggered for {symbol} (2 losses)")
        else:
            settings.consecutive_losses = 0
        
        db.commit()
    
    async def _connect_price_stream(self):
        """Connect to WebSocket for real-time mark prices."""
        url = f"{self.settings.BINANCE_WS_URL}/ws/!markPrice@arr@1s"
        logger.info(f"Connecting to price stream")
        
        while self.running:
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
                    logger.info("Mark price stream connected")
                    while self.running:
                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=5)
                            data_list = json.loads(message)
                            for data in data_list:
                                await self._handle_mark_price_message(data)
                        except asyncio.TimeoutError:
                            pass
                        except json.JSONDecodeError as e:
                            logger.error(f"JSON decode error: {e}")
                        except Exception as e:
                            logger.error(f"Price stream error: {e}")
                            break
            except Exception as e:
                logger.error(f"Price stream connection error: {e}")
                if self.running:
                    await asyncio.sleep(2)
    
    async def _connect_kline_stream(self):
        """Connect to WebSocket for kline data (both 1m and 5m)."""
        # Subscribe to both 1m and 5m klines
        streams = []
        for symbol in self.settings.TRADING_PAIRS:
            streams.append(f"{symbol.lower()}@kline_1m")
            streams.append(f"{symbol.lower()}@kline_5m")
        
        stream_path = "/".join(streams)
        url = f"{self.settings.BINANCE_WS_URL}/stream?streams={stream_path}"
        
        logger.info("Connecting to kline streams (1m + 5m)")
        
        while self.running:
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
                    logger.info("Kline streams connected (1m + 5m)")
                    while self.running:
                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=65)
                            data = json.loads(message)
                            stream_name = data.get('stream', '')
                            stream_data = data.get('data', {})
                            
                            if '@kline' in stream_name:
                                parts = stream_name.split('@')
                                symbol = parts[0].upper()
                                interval = parts[1].replace('kline_', '')
                                await self._handle_kline_message(symbol, interval, stream_data)
                                
                        except asyncio.TimeoutError:
                            pass
                        except json.JSONDecodeError as e:
                            logger.error(f"JSON decode error: {e}")
                        except Exception as e:
                            logger.error(f"Kline stream error: {e}")
                            break
            except Exception as e:
                logger.error(f"Kline stream connection error: {e}")
                if self.running:
                    await asyncio.sleep(3)
    
    async def start(self):
        """Start the trade manager."""
        if self.running:
            return
        
        self.running = True
        logger.info("Starting Trade Manager with Improved Strategy...")
        
        # Initialize candle data for both timeframes
        for symbol in self.settings.TRADING_PAIRS:
            await self.initialize_candle_data(symbol)
        
        # Load any existing open trades
        await self._load_open_trades()
        
        # Start both streams
        await asyncio.gather(
            self._connect_price_stream(),
            self._connect_kline_stream(),
            return_exceptions=True
        )
    
    async def stop(self):
        """Stop the trade manager."""
        self.running = False
        logger.info("Stopping Trade Manager...")
    
    def get_current_prices(self) -> Dict[str, float]:
        return self.current_prices.copy()
    
    async def get_daily_pnl(self) -> float:
        with self.db_session_factory() as db:
            today = date.today()
            trades = db.query(Trade).filter(
                Trade.status == TradeStatus.CLOSED.value,
                Trade.closed_at >= datetime(today.year, today.month, today.day)
            ).all()
            return sum(t.profit_loss for t in trades)
    
    async def get_total_balance(self) -> Dict[str, float]:
        balances = await self.client.get_account_balance()
        result = {'USDT': 0.0, 'USDC': 0.0}
        for balance in balances:
            asset = balance.get('asset', '')
            if asset in result:
                result[asset] = float(balance.get('balance', 0))
        return result


# Global trade manager instance
_trade_manager: Optional[TradeManager] = None


def get_trade_manager(db_session_factory: Callable) -> TradeManager:
    global _trade_manager
    if _trade_manager is None:
        _trade_manager = TradeManager(db_session_factory)
    return _trade_manager
