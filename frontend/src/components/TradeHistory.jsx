import { useTradeHistory } from '../hooks/useWebSocket'

/**
 * Trade history modal component.
 * Displays detailed trade history with fee breakdown, TP/SL prices, and IST time.
 */
export default function TradeHistory({ symbol, onClose }) {
    const { trades, total, loading, error, refetch } = useTradeHistory(symbol)

    // Convert UTC time to IST (UTC +5:30)
    const formatDateIST = (dateStr) => {
        if (!dateStr) return '-'
        const date = new Date(dateStr)
        return date.toLocaleString('en-IN', {
            timeZone: 'Asia/Kolkata',
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            hour12: true
        })
    }

    const formatPrice = (price) => {
        if (!price && price !== 0) return '-'
        return price.toLocaleString('en-US', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        })
    }

    const formatPnL = (pnl) => {
        if (!pnl && pnl !== 0) return '-'
        const sign = pnl >= 0 ? '+' : ''
        return `${sign}${pnl.toFixed(4)}`
    }

    return (
        <div className="modal-overlay" onClick={onClose}>
            <div
                className="glass-card w-full max-w-6xl max-h-[85vh] m-4 flex flex-col"
                onClick={(e) => e.stopPropagation()}
            >
                {/* Header */}
                <div className="p-6 border-b border-white/5 flex justify-between items-center">
                    <div>
                        <h2 className="text-xl font-bold text-white">Trade History</h2>
                        <p className="text-sm text-gray-500">
                            {symbol ? `${symbol} • ` : ''}
                            {total} total trades • Times in IST
                        </p>
                    </div>
                    <button
                        onClick={onClose}
                        className="w-10 h-10 rounded-xl flex items-center justify-center text-gray-400 hover:text-white hover:bg-white/10 transition-colors"
                    >
                        ✕
                    </button>
                </div>

                {/* Table Container */}
                <div className="flex-1 overflow-auto p-6">
                    {loading ? (
                        <div className="flex items-center justify-center h-40">
                            <div className="text-gray-500">Loading trades...</div>
                        </div>
                    ) : error ? (
                        <div className="flex flex-col items-center justify-center h-40 gap-4">
                            <div className="text-red-400">{error}</div>
                            <button onClick={refetch} className="btn-glow-green text-sm px-4 py-2">
                                Retry
                            </button>
                        </div>
                    ) : trades.length === 0 ? (
                        <div className="flex items-center justify-center h-40">
                            <div className="text-gray-500">No trades found</div>
                        </div>
                    ) : (
                        <table className="table-dark">
                            <thead>
                                <tr>
                                    <th>Time (IST)</th>
                                    <th>Symbol</th>
                                    <th>Side</th>
                                    <th>Entry</th>
                                    <th>Exit</th>
                                    <th>TP / SL</th>
                                    <th>Qty</th>
                                    <th>Fees</th>
                                    <th>Net P/L</th>
                                    <th>Status</th>
                                    <th>Reason</th>
                                </tr>
                            </thead>
                            <tbody>
                                {trades.map((trade) => (
                                    <tr key={trade.id}>
                                        <td className="whitespace-nowrap text-sm">
                                            <div>{formatDateIST(trade.timestamp)}</div>
                                            {trade.closed_at && (
                                                <div className="text-xs text-gray-500">
                                                    → {formatDateIST(trade.closed_at)}
                                                </div>
                                            )}
                                        </td>
                                        <td className="font-medium">{trade.symbol}</td>
                                        <td>
                                            <span className={`px-2 py-1 rounded text-xs font-semibold ${trade.side === 'BUY'
                                                ? 'bg-green-500/20 text-green-400'
                                                : 'bg-red-500/20 text-red-400'
                                                }`}>
                                                {trade.side}
                                            </span>
                                        </td>
                                        <td className="font-mono text-sm">${formatPrice(trade.entry_price)}</td>
                                        <td className="font-mono text-sm">
                                            {trade.exit_price ? (
                                                <span className={trade.status === 'CLOSED' ?
                                                    (trade.profit_loss >= 0 ? 'text-green-400' : 'text-red-400') : ''
                                                }>
                                                    ${formatPrice(trade.exit_price)}
                                                </span>
                                            ) : (
                                                <span className="text-yellow-400">-</span>
                                            )}
                                        </td>
                                        <td className="font-mono text-xs">
                                            <div className="text-green-400">TP: ${formatPrice(trade.take_profit_price)}</div>
                                            <div className="text-red-400">SL: ${formatPrice(trade.stop_loss_price)}</div>
                                        </td>
                                        <td className="font-mono text-sm">{trade.quantity?.toFixed(4)}</td>
                                        <td className="font-mono text-xs text-gray-400">
                                            <div>E: {trade.entry_fee?.toFixed(4)}</div>
                                            <div>X: {trade.exit_fee?.toFixed(4) || '-'}</div>
                                        </td>
                                        <td className={`font-mono text-sm font-bold ${trade.status === 'CLOSED'
                                                ? (trade.profit_loss >= 0 ? 'pnl-positive' : 'pnl-negative')
                                                : 'text-gray-400'
                                            }`}>
                                            {trade.status === 'CLOSED' ? formatPnL(trade.profit_loss) : '-'}
                                        </td>
                                        <td>
                                            <span className={`px-2 py-1 rounded text-xs font-semibold ${trade.status === 'OPEN'
                                                    ? 'bg-yellow-500/20 text-yellow-400'
                                                    : 'bg-blue-500/20 text-blue-400'
                                                }`}>
                                                {trade.status}
                                            </span>
                                        </td>
                                        <td className="text-xs max-w-[180px]" title={trade.reason_exit || trade.reason_entry}>
                                            <div className="text-gray-400 truncate">{trade.reason_entry}</div>
                                            {trade.reason_exit && (
                                                <div className={`truncate ${trade.reason_exit?.includes('STOP_LOSS') ? 'text-red-400' : 'text-green-400'
                                                    }`}>
                                                    → {trade.reason_exit}
                                                </div>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    )}
                </div>

                {/* Footer */}
                <div className="p-4 border-t border-white/5 flex justify-between items-center">
                    <p className="text-xs text-gray-500">
                        Fees: Maker 0.02% • Taker 0.04% | TP: +0.6% | SL: -0.3%
                    </p>
                    <button
                        onClick={refetch}
                        className="px-4 py-2 text-sm font-medium text-gray-400 hover:text-white transition-colors"
                    >
                        ↻ Refresh
                    </button>
                </div>
            </div>
        </div>
    )
}
