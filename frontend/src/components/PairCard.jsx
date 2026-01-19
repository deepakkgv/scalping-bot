import { useState, useEffect, useRef } from 'react'

/**
 * Single trading pair card component.
 * Displays live price, status, investment controls with leverage, and last trade P/L.
 */
export default function PairCard({
    symbol,
    price,
    isActive,
    investmentAmount,
    consecutiveLosses,
    lastError,
    onStart,
    onStop,
    onViewHistory
}) {
    const [margin, setMargin] = useState(5) // User's capital
    const [leverage, setLeverage] = useState(5) // Leverage multiplier
    const [loading, setLoading] = useState(false)
    const [lastPrice, setLastPrice] = useState(price)
    const [blinking, setBlinking] = useState(false)
    const [lastTrade, setLastTrade] = useState(null)
    const priceRef = useRef(price)

    // Calculate effective investment (notional)
    const effectiveInvestment = margin * leverage

    // Detect price changes for blink animation
    useEffect(() => {
        if (price !== priceRef.current) {
            setBlinking(true)
            priceRef.current = price
            setLastPrice(price)

            const timer = setTimeout(() => setBlinking(false), 300)
            return () => clearTimeout(timer)
        }
    }, [price])

    // Fetch last trade for this symbol
    useEffect(() => {
        const fetchLastTrade = async () => {
            try {
                const response = await fetch(`/api/last_trade/${symbol}`)
                if (response.ok) {
                    const data = await response.json()
                    setLastTrade(data.last_trade)
                }
            } catch (err) {
                console.error('Failed to fetch last trade:', err)
            }
        }

        fetchLastTrade()
        const interval = setInterval(fetchLastTrade, 10000)
        return () => clearInterval(interval)
    }, [symbol])

    // Get symbol display info
    const getSymbolInfo = () => {
        const base = symbol.replace('USDT', '').replace('USDC', '')
        const quote = symbol.includes('USDC') ? 'USDC' : 'USDT'

        const icons = {
            'BTC': '₿',
            'ETH': 'Ξ'
        }

        return {
            base,
            quote,
            icon: icons[base] || '◆',
            displayName: `${base}/${quote}`
        }
    }

    const symbolInfo = getSymbolInfo()

    const handleStart = async () => {
        if (effectiveInvestment < 20) {
            alert('Effective investment must be at least $20. Please increase margin or leverage.')
            return
        }
        setLoading(true)
        try {
            await onStart(symbol, effectiveInvestment, leverage)
        } finally {
            setLoading(false)
        }
    }

    const handleStop = async () => {
        setLoading(true)
        try {
            await onStop(symbol)
        } finally {
            setLoading(false)
        }
    }

    const formatPrice = (p) => {
        if (!p) return '---'
        return p.toLocaleString('en-US', {
            minimumFractionDigits: 2,
            maximumFractionDigits: symbolInfo.base === 'BTC' ? 2 : 2
        })
    }

    const formatPnL = (pnl) => {
        const sign = pnl >= 0 ? '+' : ''
        return `${sign}${pnl.toFixed(4)}`
    }

    // Leverage options
    const leverageOptions = [1, 2, 3, 5, 10, 15, 20, 25, 50]

    return (
        <div className="glass-card p-6 flex flex-col h-full">
            {/* Header */}
            <div className="flex justify-between items-start mb-4">
                <div className="flex items-center gap-3">
                    <div className="w-12 h-12 rounded-xl flex items-center justify-center text-2xl"
                        style={{
                            background: 'linear-gradient(135deg, rgba(155, 89, 246, 0.2) 0%, rgba(0, 168, 255, 0.2) 100%)',
                            border: '1px solid rgba(155, 89, 246, 0.3)'
                        }}
                    >
                        {symbolInfo.icon}
                    </div>
                    <div>
                        <h3 className="text-lg font-bold text-white">{symbolInfo.displayName}</h3>
                        <p className="text-xs text-gray-500">Binance Futures</p>
                    </div>
                </div>

                <span className={isActive ? 'badge-running' : 'badge-stopped'}>
                    {isActive ? '● Running' : '○ Stopped'}
                </span>
            </div>

            {/* Price Display */}
            <div className="mb-4">
                <p className="text-xs text-gray-500 mb-1">Live Price</p>
                <p className={`price-display ${blinking ? 'price-blink' : ''}`}>
                    ${formatPrice(price)}
                </p>
            </div>

            {/* Kill Switch Warning */}
            {consecutiveLosses > 0 && (
                <div className="mb-4 px-3 py-2 rounded-lg bg-amber-500/10 border border-amber-500/30">
                    <p className="text-xs text-amber-400">
                        ⚠️ Consecutive Losses: {consecutiveLosses}/3
                    </p>
                </div>
            )}

            {/* Error Display */}
            {lastError && (
                <div className="mb-4 px-3 py-2 rounded-lg bg-red-500/10 border border-red-500/30">
                    <p className="text-xs text-red-400">{lastError}</p>
                </div>
            )}

            {/* Margin Input */}
            <div className="mb-3">
                <label className="block text-xs text-gray-500 mb-2">
                    Margin ({symbolInfo.quote})
                </label>
                <input
                    type="number"
                    value={margin}
                    onChange={(e) => setMargin(parseFloat(e.target.value) || 0)}
                    className="input-dark"
                    placeholder="Your capital..."
                    min="1"
                    step="1"
                    disabled={isActive}
                />
            </div>

            {/* Leverage Selector */}
            <div className="mb-3">
                <label className="block text-xs text-gray-500 mb-2">
                    Leverage
                </label>
                <div className="flex gap-1 flex-wrap">
                    {leverageOptions.map((lev) => (
                        <button
                            key={lev}
                            onClick={() => setLeverage(lev)}
                            disabled={isActive}
                            className={`px-2.5 py-1.5 text-xs font-medium rounded-lg transition-all ${leverage === lev
                                    ? 'bg-gradient-to-r from-purple-600 to-blue-500 text-white shadow-lg'
                                    : 'bg-white/5 text-gray-400 hover:bg-white/10 hover:text-white'
                                } ${isActive ? 'opacity-50 cursor-not-allowed' : ''}`}
                        >
                            {lev}x
                        </button>
                    ))}
                </div>
            </div>

            {/* Effective Investment Display */}
            <div className="mb-4 p-3 rounded-xl bg-gradient-to-r from-purple-900/30 to-blue-900/30 border border-purple-500/20">
                <div className="flex justify-between items-center">
                    <span className="text-xs text-gray-400">Effective Investment</span>
                    <span className={`text-lg font-bold ${effectiveInvestment >= 20 ? 'text-green-400' : 'text-red-400'}`}>
                        ${effectiveInvestment.toFixed(2)}
                    </span>
                </div>
                <div className="flex justify-between items-center mt-1">
                    <span className="text-xs text-gray-500">{margin} × {leverage}x</span>
                    <span className="text-xs text-gray-500">
                        {effectiveInvestment >= 20 ? '✓ Min $20 met' : '⚠ Min $20 required'}
                    </span>
                </div>
            </div>

            {/* Action Buttons */}
            <div className="flex gap-3 mb-4">
                <button
                    onClick={handleStart}
                    disabled={loading || isActive || effectiveInvestment < 20}
                    className={`flex-1 btn-glow-green text-sm ${effectiveInvestment < 20 ? 'opacity-50' : ''}`}
                >
                    {loading ? 'Loading...' : 'Start Bot'}
                </button>
                <button
                    onClick={handleStop}
                    disabled={loading || !isActive}
                    className="flex-1 btn-glow-red text-sm"
                >
                    {loading ? 'Loading...' : 'Stop Bot'}
                </button>
            </div>

            {/* Last Trade P/L */}
            <div
                className="mt-auto pt-4 border-t border-white/5 cursor-pointer hover:bg-white/5 -mx-6 px-6 -mb-6 pb-6 rounded-b-2xl transition-colors"
                onClick={() => onViewHistory(symbol)}
            >
                <div className="flex justify-between items-center">
                    <span className="text-xs text-gray-500">Last Trade P/L</span>
                    {lastTrade ? (
                        <div className="text-right">
                            <p className={`text-sm font-bold ${lastTrade.profit_loss >= 0 ? 'pnl-positive' : 'pnl-negative'}`}>
                                {formatPnL(lastTrade.profit_loss)} {symbolInfo.quote}
                            </p>
                            <p className="text-xs text-gray-500">
                                Fees: {lastTrade.fees_paid?.toFixed(4)} {symbolInfo.quote}
                            </p>
                        </div>
                    ) : (
                        <p className="text-sm text-gray-500">No trades yet</p>
                    )}
                </div>
                <p className="text-xs text-center text-gray-600 mt-2">Click to view history →</p>
            </div>
        </div>
    )
}
