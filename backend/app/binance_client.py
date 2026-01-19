"""
Binance Futures API Client.

Handles authenticated requests to Binance Futures Testnet API.
Implements HMAC SHA256 signing for secure endpoints.
"""
import hashlib
import hmac
import time
import httpx
from typing import Optional, Dict, Any, List
from urllib.parse import urlencode
import logging

from app.config import get_settings

logger = logging.getLogger(__name__)


class BinanceClient:
    """
    Binance Futures API client with HMAC authentication.
    """
    
    def __init__(self):
        """Initialize client with settings."""
        self.settings = get_settings()
        self.base_url = self.settings.BINANCE_BASE_URL
        self.api_key = self.settings.BINANCE_TESTNET_API_KEY
        self.secret_key = self.settings.BINANCE_TESTNET_SECRET_KEY
        self._client = httpx.AsyncClient(timeout=30.0)
    
    def _generate_signature(self, params: Dict[str, Any]) -> str:
        """
        Generate HMAC SHA256 signature for request.
        
        Args:
            params: Request parameters
            
        Returns:
            Hex-encoded signature
        """
        query_string = urlencode(params)
        signature = hmac.new(
            self.secret_key.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return signature
    
    def _get_headers(self) -> Dict[str, str]:
        """Get headers with API key."""
        return {
            "X-MBX-APIKEY": self.api_key,
            "Content-Type": "application/x-www-form-urlencoded"
        }
    
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = False
    ) -> Dict[str, Any]:
        """
        Make HTTP request to Binance API.
        
        Args:
            method: HTTP method (GET, POST, DELETE)
            endpoint: API endpoint
            params: Request parameters
            signed: Whether to sign the request
            
        Returns:
            JSON response
        """
        url = f"{self.base_url}{endpoint}"
        params = params or {}
        
        # Convert all values to strings for proper encoding
        str_params = {k: str(v) for k, v in params.items()}
        
        if signed:
            str_params['timestamp'] = str(int(time.time() * 1000))
            str_params['recvWindow'] = '5000'
            str_params['signature'] = self._generate_signature(str_params)
        
        headers = self._get_headers()
        
        try:
            if method == "GET":
                response = await self._client.get(url, params=str_params, headers=headers)
            elif method == "POST":
                response = await self._client.post(url, data=str_params, headers=headers)
            elif method == "DELETE":
                response = await self._client.delete(url, params=str_params, headers=headers)
            else:
                raise ValueError(f"Unsupported method: {method}")
            
            response.raise_for_status()
            return response.json()
        
        except httpx.HTTPStatusError as e:
            error_body = e.response.text
            logger.error(f"HTTP error: {e.response.status_code} - {error_body}")
            logger.error(f"Request params were: {str_params}")
            raise Exception(f"Binance API error: {error_body}")
        except Exception as e:
            logger.error(f"Request error: {e}")
            raise
    
    async def get_server_time(self) -> int:
        """Get Binance server time."""
        response = await self._make_request("GET", "/fapi/v1/time")
        return response.get("serverTime", 0)
    
    async def get_exchange_info(self) -> Dict[str, Any]:
        """Get exchange information including trading rules."""
        return await self._make_request("GET", "/fapi/v1/exchangeInfo")
    
    async def get_account_balance(self) -> List[Dict[str, Any]]:
        """
        Get account balance including USDT and USDC.
        
        Returns:
            List of asset balances
        """
        response = await self._make_request("GET", "/fapi/v2/balance", signed=True)
        return response
    
    async def get_account_info(self) -> Dict[str, Any]:
        """Get account information including positions."""
        return await self._make_request("GET", "/fapi/v2/account", signed=True)
    
    async def get_positions(self) -> List[Dict[str, Any]]:
        """Get current open positions."""
        response = await self._make_request("GET", "/fapi/v2/positionRisk", signed=True)
        return [p for p in response if float(p.get('positionAmt', 0)) != 0]
    
    async def get_klines(
        self,
        symbol: str,
        interval: str = "1m",
        limit: int = 100
    ) -> List[List[Any]]:
        """
        Get candlestick/kline data.
        
        Args:
            symbol: Trading pair symbol
            interval: Kline interval (1m, 5m, 15m, etc.)
            limit: Number of klines to fetch
            
        Returns:
            List of kline data
        """
        params = {
            "symbol": symbol,
            "interval": interval,
            "limit": limit
        }
        return await self._make_request("GET", "/fapi/v1/klines", params=params)
    
    async def get_ticker_price(self, symbol: str) -> Dict[str, Any]:
        """
        Get current price for a symbol.
        
        Args:
            symbol: Trading pair symbol
            
        Returns:
            Price ticker data
        """
        params = {"symbol": symbol}
        return await self._make_request("GET", "/fapi/v1/ticker/price", params=params)
    
    async def get_all_ticker_prices(self) -> List[Dict[str, Any]]:
        """Get current prices for all symbols."""
        return await self._make_request("GET", "/fapi/v1/ticker/price")
    
    async def place_market_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        reduce_only: bool = False
    ) -> Dict[str, Any]:
        """
        Place a market order.
        
        Args:
            symbol: Trading pair symbol
            side: Order side (BUY or SELL)
            quantity: Order quantity
            reduce_only: Whether this order reduces position only
            
        Returns:
            Order response
        """
        params = {
            "symbol": symbol,
            "side": side,
            "type": "MARKET",
            "quantity": quantity
        }
        if reduce_only:
            params["reduceOnly"] = "true"
        
        return await self._make_request("POST", "/fapi/v1/order", params=params, signed=True)
    
    async def place_limit_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        time_in_force: str = "GTC"
    ) -> Dict[str, Any]:
        """
        Place a limit order.
        
        Args:
            symbol: Trading pair symbol
            side: Order side (BUY or SELL)
            quantity: Order quantity
            price: Limit price
            time_in_force: Time in force (GTC, IOC, FOK)
            
        Returns:
            Order response
        """
        params = {
            "symbol": symbol,
            "side": side,
            "type": "LIMIT",
            "quantity": quantity,
            "price": price,
            "timeInForce": time_in_force
        }
        return await self._make_request("POST", "/fapi/v1/order", params=params, signed=True)
    
    async def place_stop_market_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        stop_price: float,
        reduce_only: bool = True
    ) -> Dict[str, Any]:
        """
        Place a stop market order (for stop loss).
        
        Args:
            symbol: Trading pair symbol
            side: Order side (BUY or SELL)
            quantity: Order quantity
            stop_price: Stop trigger price
            reduce_only: Whether this order reduces position only
            
        Returns:
            Order response
        """
        params = {
            "symbol": symbol,
            "side": side,
            "type": "STOP_MARKET",
            "quantity": quantity,
            "stopPrice": stop_price,
            "reduceOnly": "true" if reduce_only else "false"
        }
        return await self._make_request("POST", "/fapi/v1/order", params=params, signed=True)
    
    async def place_take_profit_market_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        stop_price: float,
        reduce_only: bool = True
    ) -> Dict[str, Any]:
        """
        Place a take profit market order.
        
        Args:
            symbol: Trading pair symbol
            side: Order side (BUY or SELL)
            quantity: Order quantity
            stop_price: Take profit trigger price
            reduce_only: Whether this order reduces position only
            
        Returns:
            Order response
        """
        params = {
            "symbol": symbol,
            "side": side,
            "type": "TAKE_PROFIT_MARKET",
            "quantity": quantity,
            "stopPrice": stop_price,
            "reduceOnly": "true" if reduce_only else "false"
        }
        return await self._make_request("POST", "/fapi/v1/order", params=params, signed=True)
    
    async def cancel_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """
        Cancel an open order.
        
        Args:
            symbol: Trading pair symbol
            order_id: Order ID to cancel
            
        Returns:
            Cancel response
        """
        params = {
            "symbol": symbol,
            "orderId": order_id
        }
        return await self._make_request("DELETE", "/fapi/v1/order", params=params, signed=True)
    
    async def cancel_all_orders(self, symbol: str) -> Dict[str, Any]:
        """
        Cancel all open orders for a symbol.
        
        Args:
            symbol: Trading pair symbol
            
        Returns:
            Cancel response
        """
        params = {"symbol": symbol}
        return await self._make_request("DELETE", "/fapi/v1/allOpenOrders", params=params, signed=True)
    
    async def get_open_orders(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get open orders.
        
        Args:
            symbol: Optional symbol filter
            
        Returns:
            List of open orders
        """
        params = {}
        if symbol:
            params["symbol"] = symbol
        return await self._make_request("GET", "/fapi/v1/openOrders", params=params, signed=True)
    
    async def set_leverage(self, symbol: str, leverage: int) -> Dict[str, Any]:
        """
        Set leverage for a symbol.
        
        Args:
            symbol: Trading pair symbol
            leverage: Leverage value (1-125)
            
        Returns:
            Leverage response
        """
        params = {
            "symbol": symbol,
            "leverage": leverage
        }
        return await self._make_request("POST", "/fapi/v1/leverage", params=params, signed=True)
    
    async def get_symbol_precision(self, symbol: str) -> Dict[str, int]:
        """
        Get quantity and price precision for a symbol.
        
        Args:
            symbol: Trading pair symbol
            
        Returns:
            Dict with quantity and price precision
        """
        exchange_info = await self.get_exchange_info()
        for s in exchange_info.get('symbols', []):
            if s['symbol'] == symbol:
                quantity_precision = s.get('quantityPrecision', 3)
                price_precision = s.get('pricePrecision', 2)
                return {
                    'quantity_precision': quantity_precision,
                    'price_precision': price_precision
                }
        return {'quantity_precision': 3, 'price_precision': 2}
    
    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()


# Global client instance
_client: Optional[BinanceClient] = None


def get_binance_client() -> BinanceClient:
    """Get or create Binance client instance."""
    global _client
    if _client is None:
        _client = BinanceClient()
    return _client
