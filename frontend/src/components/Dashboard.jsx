import { useState } from 'react'
import { useStatus, useWebSocket } from '../hooks/useWebSocket'
import PairCard from './PairCard'
import TradeHistory from './TradeHistory'

/**
 * Main dashboard component.
 * Displays wallet balance, daily P/L, and trading pair cards.
 */
export default function Dashboard() {
    const { status, loading, error, refetch } = useStatus(5000)
    const { prices, connected } = useWebSocket()
    const [selectedSymbol, setSelectedSymbol] = useState(null)
    const [showHistory, setShowHistory] = useState(false)

    const handleStartBot = async (symbol, amount, leverage = 1) => {
        try {
            const response = await fetch('/api/start_bot', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ symbol, investment_amount: amount, leverage })
            })

            if (!response.ok) {
                const data = await response.json()
                throw new Error(data.detail || 'Failed to start bot')
            }

            refetch()
        } catch (err) {
            console.error('Start bot error:', err)
            alert(err.message)
        }
    }

    const handleStopBot = async (symbol) => {
        try {
            const response = await fetch('/api/stop_bot', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ symbol })
            })

            if (!response.ok) {
                const data = await response.json()
                throw new Error(data.detail || 'Failed to stop bot')
            }

            refetch()
        } catch (err) {
            console.error('Stop bot error:', err)
            alert(err.message)
        }
    }

    const handleViewHistory = (symbol) => {
        setSelectedSymbol(symbol)
        setShowHistory(true)
    }

    const formatBalance = (balance) => {
        return balance?.toLocaleString('en-US', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        }) || '0.00'
    }

    const formatPnL = (pnl) => {
        const sign = pnl >= 0 ? '+' : ''
        return `${sign}${pnl?.toFixed(4) || '0.0000'}`
    }

    if (loading && !status) {
        return (
            <div className="min-h-screen flex items-center justify-center">
                <div className="text-center">
                    <div className="inline-block w-12 h-12 border-4 border-purple-500/30 border-t-purple-500 rounded-full animate-spin mb-4"></div>
                    <p className="text-gray-500">Loading dashboard...</p>
                </div>
            </div>
        )
    }

    if (error) {
        return (
            <div className="min-h-screen flex items-center justify-center">
                <div className="glass-card p-8 text-center max-w-md">
                    <div className="text-4xl mb-4">⚠️</div>
                    <h2 className="text-xl font-bold text-white mb-2">Connection Error</h2>
                    <p className="text-gray-400 mb-4">{error}</p>
                    <button onClick={refetch} className="btn-glow-green">
                        Retry Connection
                    </button>
                </div>
            </div>
        )
    }

    const totalBalance = (status?.usdt_balance || 0) + (status?.usdc_balance || 0)
    const dailyPnl = status?.daily_pnl || 0

    return (
        <div className="min-h-screen bg-grid relative">
            {/* Background Orbs */}
            <div className="bg-orb bg-orb-1"></div>
            <div className="bg-orb bg-orb-2"></div>

            <div className="container mx-auto px-4 py-8 relative z-10">
                {/* Header */}
                <header className="mb-8">
                    <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
                        <div>
                            <h1 className="text-3xl font-bold text-white mb-1">
                                Scalping Trading Bot
                            </h1>
                            <p className="text-gray-500 flex items-center gap-2">
                                Binance Futures Testnet
                                <span className={`inline-block w-2 h-2 rounded-full ${connected ? 'bg-green-400' : 'bg-red-400'}`}></span>
                                <span className="text-xs">{connected ? 'Connected' : 'Disconnected'}</span>
                            </p>
                        </div>

                        <button
                            onClick={() => { setSelectedSymbol(null); setShowHistory(true) }}
                            className="px-4 py-2 rounded-xl text-sm font-medium text-gray-400 hover:text-white bg-white/5 hover:bg-white/10 transition-colors"
                        >
                            📊 View All History
                        </button>
                    </div>
                </header>

                {/* Balance Cards */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
                    {/* Total Balance */}
                    <div className="glass-card p-6">
                        <div className="flex items-start justify-between">
                            <div>
                                <p className="text-sm text-gray-500 mb-1">Total Balance</p>
                                <p className="text-3xl font-bold text-white">
                                    ${formatBalance(totalBalance)}
                                </p>
                            </div>
                            <div className="w-12 h-12 rounded-xl flex items-center justify-center text-xl"
                                style={{
                                    background: 'linear-gradient(135deg, rgba(0, 168, 255, 0.2) 0%, rgba(155, 89, 246, 0.2) 100%)',
                                    border: '1px solid rgba(0, 168, 255, 0.3)'
                                }}
                            >
                                💰
                            </div>
                        </div>
                        <div className="mt-4 flex gap-4 text-sm">
                            <div>
                                <span className="text-gray-500">USDT:</span>
                                <span className="text-white ml-1">${formatBalance(status?.usdt_balance)}</span>
                            </div>
                            <div>
                                <span className="text-gray-500">USDC:</span>
                                <span className="text-white ml-1">${formatBalance(status?.usdc_balance)}</span>
                            </div>
                        </div>
                    </div>

                    {/* Today's P/L */}
                    <div className="glass-card p-6">
                        <div className="flex items-start justify-between">
                            <div>
                                <p className="text-sm text-gray-500 mb-1">Today's P/L</p>
                                <p className={`text-3xl font-bold ${dailyPnl >= 0 ? 'pnl-positive' : 'pnl-negative'}`}>
                                    {formatPnL(dailyPnl)}
                                </p>
                            </div>
                            <div className="w-12 h-12 rounded-xl flex items-center justify-center text-xl"
                                style={{
                                    background: dailyPnl >= 0
                                        ? 'linear-gradient(135deg, rgba(0, 255, 136, 0.2) 0%, rgba(0, 168, 255, 0.2) 100%)'
                                        : 'linear-gradient(135deg, rgba(255, 51, 102, 0.2) 0%, rgba(255, 100, 100, 0.2) 100%)',
                                    border: `1px solid ${dailyPnl >= 0 ? 'rgba(0, 255, 136, 0.3)' : 'rgba(255, 51, 102, 0.3)'}`
                                }}
                            >
                                {dailyPnl >= 0 ? '📈' : '📉'}
                            </div>
                        </div>
                        <p className="mt-4 text-sm text-gray-500">
                            Net profit after all fees
                        </p>
                    </div>

                    {/* Strategy Info */}
                    <div className="glass-card p-6">
                        <div className="flex items-start justify-between">
                            <div>
                                <p className="text-sm text-gray-500 mb-1">Active Strategy</p>
                                <p className="text-xl font-bold text-white">EMA-RSI Scalp</p>
                            </div>
                            <div className="w-12 h-12 rounded-xl flex items-center justify-center text-xl"
                                style={{
                                    background: 'linear-gradient(135deg, rgba(255, 193, 7, 0.2) 0%, rgba(255, 152, 0, 0.2) 100%)',
                                    border: '1px solid rgba(255, 193, 7, 0.3)'
                                }}
                            >
                                🤖
                            </div>
                        </div>
                        <div className="mt-4 text-sm text-gray-500 space-y-1">
                            <p>• EMA 9/21 Crossover + RSI 14</p>
                            <p>• TP: +0.6% | SL: -0.3%</p>
                        </div>
                    </div>
                </div>

                {/* Trading Pairs Grid */}
                <div className="mb-6">
                    <h2 className="text-xl font-bold text-white mb-4">Trading Pairs</h2>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6">
                    {status?.prices?.map((pair) => (
                        <PairCard
                            key={pair.symbol}
                            symbol={pair.symbol}
                            price={prices[pair.symbol] || pair.price}
                            isActive={pair.is_active}
                            investmentAmount={pair.investment_amount}
                            consecutiveLosses={pair.consecutive_losses}
                            lastError={pair.last_error}
                            onStart={handleStartBot}
                            onStop={handleStopBot}
                            onViewHistory={handleViewHistory}
                        />
                    ))}
                </div>

                {/* Footer */}
                <footer className="mt-12 text-center text-gray-600 text-sm">
                    <p>Scalping Trading Bot v1.0.0 • Binance Futures Testnet</p>
                    <p className="mt-1">⚠️ Testnet Only - Not Real Trading</p>
                </footer>
            </div>

            {/* Trade History Modal */}
            {showHistory && (
                <TradeHistory
                    symbol={selectedSymbol}
                    onClose={() => setShowHistory(false)}
                />
            )}
        </div>
    )
}
