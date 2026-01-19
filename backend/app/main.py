"""
Scalping Trading Bot - FastAPI Main Application.

High-performance trading bot for Binance Futures Testnet.
"""
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Dict, List
import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db, SessionLocal
from app.routers import trading
from app.trade_manager import TradeManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global trade manager
trade_manager: TradeManager = None


class ConnectionManager:
    """WebSocket connection manager for price updates."""
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []
    
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket client connected. Total: {len(self.active_connections)}")
    
    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info(f"WebSocket client disconnected. Total: {len(self.active_connections)}")
    
    async def broadcast(self, message: Dict):
        """Broadcast message to all connected clients."""
        if not self.active_connections:
            return
        
        message_str = json.dumps(message)
        disconnected = []
        
        for connection in self.active_connections:
            try:
                await connection.send_text(message_str)
            except Exception:
                disconnected.append(connection)
        
        # Clean up disconnected clients
        for conn in disconnected:
            self.disconnect(conn)


ws_manager = ConnectionManager()


async def price_update_callback(symbol: str, price: float):
    """Callback for price updates from trade manager."""
    await ws_manager.broadcast({
        "type": "price_update",
        "symbol": symbol,
        "price": price
    })


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global trade_manager
    
    # Startup
    logger.info("Starting Scalping Trading Bot...")
    
    # Initialize database
    init_db()
    logger.info("Database initialized")
    
    # Initialize trade manager
    trade_manager = TradeManager(SessionLocal)
    trade_manager.add_price_callback(price_update_callback)
    
    # Start trade manager in background
    asyncio.create_task(trade_manager.start())
    logger.info("Trade manager started")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Scalping Trading Bot...")
    if trade_manager:
        await trade_manager.stop()
    logger.info("Trade manager stopped")


# Create FastAPI application
app = FastAPI(
    title="Scalping Trading Bot",
    description="High-performance scalping bot for Binance Futures Testnet",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(trading.router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Scalping Trading Bot",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "trade_manager_running": trade_manager.running if trade_manager else False
    }


@app.websocket("/ws/prices")
async def websocket_prices(websocket: WebSocket):
    """
    WebSocket endpoint for real-time price updates.
    
    Broadcasts price updates for all trading pairs.
    """
    await ws_manager.connect(websocket)
    
    try:
        # Send current prices on connect
        if trade_manager:
            prices = trade_manager.get_current_prices()
            await websocket.send_text(json.dumps({
                "type": "initial_prices",
                "prices": prices
            }))
        
        # Keep connection alive
        while True:
            try:
                # Wait for any client message (ping/pong)
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=30
                )
                
                # Handle ping
                if data == "ping":
                    await websocket.send_text("pong")
                    
            except asyncio.TimeoutError:
                # Send heartbeat
                await websocket.send_text(json.dumps({"type": "heartbeat"}))
                
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        ws_manager.disconnect(websocket)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
