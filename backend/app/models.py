"""
Database models for the Scalping Trading Bot.
"""
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Enum
from sqlalchemy.sql import func
from app.database import Base
import enum


class TradeStatus(str, enum.Enum):
    """Trade status enumeration."""
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class TradeSide(str, enum.Enum):
    """Trade side enumeration."""
    BUY = "BUY"
    SELL = "SELL"


class Trade(Base):
    """Trade model for storing trade history."""
    __tablename__ = "trades"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    symbol = Column(String(20), nullable=False, index=True)
    side = Column(String(10), nullable=False)  # BUY or SELL
    entry_price = Column(Float, nullable=False)
    exit_price = Column(Float, nullable=True)
    quantity = Column(Float, nullable=False)
    leverage = Column(Integer, default=1)  # Leverage used for this trade
    margin = Column(Float, default=0.0)  # Actual margin/capital at risk
    profit_loss = Column(Float, default=0.0)  # Net P/L based on margin
    status = Column(String(10), default=TradeStatus.OPEN.value)
    fees_paid = Column(Float, default=0.0)
    entry_fee = Column(Float, default=0.0)
    exit_fee = Column(Float, default=0.0)
    take_profit_price = Column(Float, nullable=True)  # TP price
    stop_loss_price = Column(Float, nullable=True)  # SL price
    reason_entry = Column(String(200), nullable=True)
    reason_exit = Column(String(200), nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    closed_at = Column(DateTime(timezone=True), nullable=True)
    
    def __repr__(self):
        return f"<Trade {self.id}: {self.symbol} {self.side} @ {self.entry_price}>"


class TradingSettings(Base):
    """Trading settings for each symbol."""
    __tablename__ = "settings"
    
    symbol = Column(String(20), primary_key=True, index=True)
    is_active = Column(Boolean, default=False)
    investment_amount = Column(Float, default=100.0)  # Effective investment (margin * leverage)
    leverage = Column(Integer, default=1)  # Currently set leverage
    consecutive_losses = Column(Integer, default=0)
    last_error = Column(String(500), nullable=True)
    
    def __repr__(self):
        return f"<Settings {self.symbol}: active={self.is_active}>"
