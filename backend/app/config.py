"""
Configuration module for the Scalping Trading Bot.
Loads environment variables and provides typed settings.
"""
from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import List


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Binance API Credentials
    BINANCE_TESTNET_API_KEY: str
    BINANCE_TESTNET_SECRET_KEY: str
    
    # API URLs
    BINANCE_BASE_URL: str = "https://testnet.binancefuture.com"
    BINANCE_WS_URL: str = "wss://stream.binancefuture.com"
    
    # Fee Structure (as decimal)
    MAKER_FEE: float = 0.0002  # 0.02%
    TAKER_FEE: float = 0.0004  # 0.04%
    
    # Database
    DATABASE_URL: str = "sqlite:///./trading_bot.db"
    
    # Trading Configuration
    TRADING_PAIRS: List[str] = ["BTCUSDT", "ETHUSDT", "BTCUSDC", "ETHUSDC"]
    TIMEFRAME: str = "1m"
    
    # Strategy Parameters
    EMA_FAST: int = 9
    EMA_SLOW: int = 21
    RSI_PERIOD: int = 14
    RSI_LONG_THRESHOLD: int = 55
    RSI_SHORT_THRESHOLD: int = 45
    
    # Risk Management
    TAKE_PROFIT_PCT: float = 0.006  # 0.6%
    STOP_LOSS_PCT: float = 0.003    # 0.3%
    MAX_CONSECUTIVE_LOSSES: int = 3  # Kill switch trigger
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
