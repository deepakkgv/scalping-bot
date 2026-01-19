"""
Trading API Router.

Provides REST endpoints for:
- Bot status and control
- Trade history
- Settings management
"""
from datetime import datetime, date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Trade, TradingSettings, TradeStatus
from app.config import get_settings
from app.binance_client import get_binance_client

router = APIRouter(prefix="/api", tags=["trading"])
settings = get_settings()


# Pydantic Models for API
class StartBotRequest(BaseModel):
    """Request model for starting a bot."""
    symbol: str = Field(..., description="Trading pair symbol")
    investment_amount: float = Field(..., gt=0, description="Effective investment (margin * leverage)")
    leverage: int = Field(1, ge=1, le=125, description="Leverage multiplier (1-125)")


class StopBotRequest(BaseModel):
    """Request model for stopping a bot."""
    symbol: str = Field(..., description="Trading pair symbol")


class PriceInfo(BaseModel):
    """Price information for a symbol."""
    symbol: str
    price: float
    is_active: bool
    investment_amount: float
    consecutive_losses: int
    last_error: Optional[str]


class StatusResponse(BaseModel):
    """Response model for status endpoint."""
    usdt_balance: float
    usdc_balance: float
    daily_pnl: float
    prices: List[PriceInfo]


class TradeHistoryItem(BaseModel):
    """Trade history item."""
    id: int
    symbol: str
    side: str
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    leverage: int = 1
    margin: float = 0.0
    profit_loss: float
    status: str
    entry_fee: float
    exit_fee: float
    fees_paid: float
    take_profit_price: Optional[float]
    stop_loss_price: Optional[float]
    reason_entry: Optional[str]
    reason_exit: Optional[str]
    timestamp: datetime
    closed_at: Optional[datetime]


class TradeHistoryResponse(BaseModel):
    """Response model for trade history."""
    total: int
    trades: List[TradeHistoryItem]


class SettingsResponse(BaseModel):
    """Response model for settings."""
    symbol: str
    is_active: bool
    investment_amount: float
    consecutive_losses: int
    last_error: Optional[str]


# API Endpoints
@router.get("/status", response_model=StatusResponse)
async def get_status(db: Session = Depends(get_db)):
    """
    Get current bot status including balances, daily P/L, and prices.
    """
    client = get_binance_client()
    
    try:
        # Get account balances
        balances = await client.get_account_balance()
        usdt_balance = 0.0
        usdc_balance = 0.0
        
        for balance in balances:
            asset = balance.get('asset', '')
            if asset == 'USDT':
                usdt_balance = float(balance.get('balance', 0))
            elif asset == 'USDC':
                usdc_balance = float(balance.get('balance', 0))
        
        # Get all ticker prices
        all_prices = await client.get_all_ticker_prices()
        price_map = {p['symbol']: float(p['price']) for p in all_prices}
        
        # Get daily P/L
        today = date.today()
        trades = db.query(Trade).filter(
            Trade.status == TradeStatus.CLOSED.value,
            Trade.closed_at >= datetime(today.year, today.month, today.day)
        ).all()
        daily_pnl = sum(t.profit_loss for t in trades)
        
        # Get settings and prices for each pair
        prices = []
        for symbol in settings.TRADING_PAIRS:
            pair_settings = db.query(TradingSettings).filter(
                TradingSettings.symbol == symbol
            ).first()
            
            prices.append(PriceInfo(
                symbol=symbol,
                price=price_map.get(symbol, 0.0),
                is_active=pair_settings.is_active if pair_settings else False,
                investment_amount=pair_settings.investment_amount if pair_settings else 100.0,
                consecutive_losses=pair_settings.consecutive_losses if pair_settings else 0,
                last_error=pair_settings.last_error if pair_settings else None
            ))
        
        return StatusResponse(
            usdt_balance=usdt_balance,
            usdc_balance=usdc_balance,
            daily_pnl=daily_pnl,
            prices=prices
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/start_bot")
async def start_bot(request: StartBotRequest, db: Session = Depends(get_db)):
    """
    Start trading for a specific symbol.
    Sets leverage on Binance and activates trading.
    """
    if request.symbol not in settings.TRADING_PAIRS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid symbol. Allowed: {settings.TRADING_PAIRS}"
        )
    
    client = get_binance_client()
    
    # Set leverage on Binance
    try:
        leverage_response = await client.set_leverage(
            symbol=request.symbol,
            leverage=request.leverage
        )
        actual_leverage = leverage_response.get('leverage', request.leverage)
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to set leverage: {str(e)}"
        )
    
    # Get or create settings
    pair_settings = db.query(TradingSettings).filter(
        TradingSettings.symbol == request.symbol
    ).first()
    
    if pair_settings:
        pair_settings.is_active = True
        pair_settings.investment_amount = request.investment_amount
        pair_settings.leverage = actual_leverage
        pair_settings.last_error = None
    else:
        pair_settings = TradingSettings(
            symbol=request.symbol,
            is_active=True,
            investment_amount=request.investment_amount,
            leverage=actual_leverage,
            consecutive_losses=0
        )
        db.add(pair_settings)
    
    db.commit()
    
    return {
        "success": True,
        "message": f"Bot started for {request.symbol} with {actual_leverage}x leverage",
        "investment_amount": request.investment_amount,
        "leverage": actual_leverage
    }


@router.post("/stop_bot")
async def stop_bot(request: StopBotRequest, db: Session = Depends(get_db)):
    """
    Stop trading for a specific symbol.
    """
    if request.symbol not in settings.TRADING_PAIRS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid symbol. Allowed: {settings.TRADING_PAIRS}"
        )
    
    pair_settings = db.query(TradingSettings).filter(
        TradingSettings.symbol == request.symbol
    ).first()
    
    if pair_settings:
        pair_settings.is_active = False
        db.commit()
    
    return {
        "success": True,
        "message": f"Bot stopped for {request.symbol}"
    }


@router.get("/history", response_model=TradeHistoryResponse)
async def get_history(
    symbol: Optional[str] = Query(None, description="Filter by symbol"),
    status: Optional[str] = Query(None, description="Filter by status (OPEN/CLOSED)"),
    limit: int = Query(50, ge=1, le=500, description="Number of trades to return"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    db: Session = Depends(get_db)
):
    """
    Get trade history with optional filters.
    """
    query = db.query(Trade)
    
    if symbol:
        if symbol not in settings.TRADING_PAIRS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid symbol. Allowed: {settings.TRADING_PAIRS}"
            )
        query = query.filter(Trade.symbol == symbol)
    
    if status:
        query = query.filter(Trade.status == status.upper())
    
    # Get total count
    total = query.count()
    
    # Get paginated trades
    trades = query.order_by(Trade.timestamp.desc()).offset(offset).limit(limit).all()
    
    return TradeHistoryResponse(
        total=total,
        trades=[
            TradeHistoryItem(
                id=t.id,
                symbol=t.symbol,
                side=t.side,
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                quantity=t.quantity,
                leverage=t.leverage or 1,
                margin=t.margin or 0.0,
                profit_loss=t.profit_loss,
                status=t.status,
                entry_fee=t.entry_fee,
                exit_fee=t.exit_fee,
                fees_paid=t.fees_paid,
                take_profit_price=t.take_profit_price,
                stop_loss_price=t.stop_loss_price,
                reason_entry=t.reason_entry,
                reason_exit=t.reason_exit,
                timestamp=t.timestamp,
                closed_at=t.closed_at
            )
            for t in trades
        ]
    )


@router.get("/settings/{symbol}", response_model=SettingsResponse)
async def get_pair_settings(symbol: str, db: Session = Depends(get_db)):
    """
    Get settings for a specific trading pair.
    """
    if symbol not in settings.TRADING_PAIRS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid symbol. Allowed: {settings.TRADING_PAIRS}"
        )
    
    pair_settings = db.query(TradingSettings).filter(
        TradingSettings.symbol == symbol
    ).first()
    
    if not pair_settings:
        return SettingsResponse(
            symbol=symbol,
            is_active=False,
            investment_amount=100.0,
            consecutive_losses=0,
            last_error=None
        )
    
    return SettingsResponse(
        symbol=pair_settings.symbol,
        is_active=pair_settings.is_active,
        investment_amount=pair_settings.investment_amount,
        consecutive_losses=pair_settings.consecutive_losses,
        last_error=pair_settings.last_error
    )


@router.post("/reset_losses/{symbol}")
async def reset_loss_counter(symbol: str, db: Session = Depends(get_db)):
    """
    Reset consecutive loss counter for a symbol.
    """
    if symbol not in settings.TRADING_PAIRS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid symbol. Allowed: {settings.TRADING_PAIRS}"
        )
    
    pair_settings = db.query(TradingSettings).filter(
        TradingSettings.symbol == symbol
    ).first()
    
    if pair_settings:
        pair_settings.consecutive_losses = 0
        pair_settings.last_error = None
        db.commit()
    
    return {
        "success": True,
        "message": f"Loss counter reset for {symbol}"
    }


@router.get("/last_trade/{symbol}")
async def get_last_trade(symbol: str, db: Session = Depends(get_db)):
    """
    Get the last closed trade for a symbol.
    """
    if symbol not in settings.TRADING_PAIRS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid symbol. Allowed: {settings.TRADING_PAIRS}"
        )
    
    trade = db.query(Trade).filter(
        Trade.symbol == symbol,
        Trade.status == TradeStatus.CLOSED.value
    ).order_by(Trade.closed_at.desc()).first()
    
    if not trade:
        return {"last_trade": None}
    
    return {
        "last_trade": {
            "id": trade.id,
            "side": trade.side,
            "entry_price": trade.entry_price,
            "exit_price": trade.exit_price,
            "profit_loss": trade.profit_loss,
            "fees_paid": trade.fees_paid,
            "reason_exit": trade.reason_exit,
            "closed_at": trade.closed_at.isoformat() if trade.closed_at else None
        }
    }


@router.post("/test_order/{symbol}")
async def test_order(symbol: str, db: Session = Depends(get_db)):
    """
    Test order placement by placing a small market order and immediately closing it.
    This is for debugging purposes only.
    """
    if symbol not in settings.TRADING_PAIRS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid symbol. Allowed: {settings.TRADING_PAIRS}"
        )
    
    client = get_binance_client()
    
    try:
        # Get symbol precision
        precision = await client.get_symbol_precision(symbol)
        
        # Get current price
        ticker = await client.get_ticker_price(symbol)
        current_price = float(ticker['price'])
        
        # Calculate minimum quantity (about $22 worth - Binance requires $20 minimum)
        min_notional = 22.0
        quantity = round(min_notional / current_price, precision['quantity_precision'])
        
        # Place a small BUY order
        order_result = await client.place_market_order(
            symbol=symbol,
            side="BUY",
            quantity=quantity
        )
        
        return {
            "success": True,
            "message": f"Test order placed successfully!",
            "order_id": order_result.get('orderId'),
            "symbol": symbol,
            "side": "BUY",
            "quantity": quantity,
            "avg_price": order_result.get('avgPrice'),
            "status": order_result.get('status')
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Order failed: {str(e)}"
        )

