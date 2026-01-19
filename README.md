# Scalping Trading Bot

A high-performance scalping trading bot for Binance Futures Testnet with EMA-RSI trend strategy.

## Features

- **EMA-RSI Trend Scalp Strategy**: EMA-9/21 crossover with RSI-14 confirmation
- **Automated Trading**: 4 pairs (BTC/USDT, ETH/USDT, BTC/USDC, ETH/USDC)
- **Risk Management**: TP +0.6%, SL -0.3%, Kill Switch after 3 consecutive losses
- **Real-time Dashboard**: Live prices via WebSocket, dark mode UI
- **Trade History**: Detailed fee breakdown and P/L tracking

## Quick Start

```bash
# Make the script executable
chmod +x run.sh

# Run both servers
./run.sh
```

Then open http://localhost:3000 in your browser.

## Manual Setup

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/status` | GET | Current prices, balance, daily P/L |
| `/api/start_bot` | POST | Start trading for a pair |
| `/api/stop_bot` | POST | Stop trading for a pair |
| `/api/history` | GET | Trade history with fee breakdown |
| `/ws/prices` | WS | Real-time price updates |

## Configuration

Environment variables in `backend/.env`:

- `BINANCE_TESTNET_API_KEY` - Your testnet API key
- `BINANCE_TESTNET_SECRET_KEY` - Your testnet secret key

## Strategy Parameters

- **EMA Fast**: 9 periods
- **EMA Slow**: 21 periods
- **RSI Period**: 14
- **Long Signal**: EMA-9 crosses above EMA-21 AND RSI > 55
- **Short Signal**: EMA-9 crosses below EMA-21 AND RSI < 45
- **Take Profit**: +0.6%
- **Stop Loss**: -0.3%
- **Fees**: Maker 0.02%, Taker 0.04%

## ⚠️ Disclaimer

This bot is for **TESTNET USE ONLY**. Do not use with real funds without thorough testing and understanding of the risks involved.
