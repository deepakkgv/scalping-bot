import { useState, useEffect, useCallback, useRef } from 'react'

/**
 * Custom hook for WebSocket connection to price feed.
 */
export function useWebSocket() {
    const [prices, setPrices] = useState({})
    const [connected, setConnected] = useState(false)
    const wsRef = useRef(null)
    const reconnectTimeoutRef = useRef(null)

    const connect = useCallback(() => {
        if (wsRef.current?.readyState === WebSocket.OPEN) {
            return
        }

        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
        const wsUrl = `${protocol}//${window.location.host}/ws/prices`

        try {
            wsRef.current = new WebSocket(wsUrl)

            wsRef.current.onopen = () => {
                console.log('WebSocket connected')
                setConnected(true)
            }

            wsRef.current.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data)

                    if (data.type === 'initial_prices') {
                        setPrices(data.prices)
                    } else if (data.type === 'price_update') {
                        setPrices(prev => ({
                            ...prev,
                            [data.symbol]: data.price
                        }))
                    }
                } catch (err) {
                    console.error('Failed to parse WebSocket message:', err)
                }
            }

            wsRef.current.onclose = () => {
                console.log('WebSocket disconnected')
                setConnected(false)

                // Attempt to reconnect after 3 seconds
                reconnectTimeoutRef.current = setTimeout(() => {
                    connect()
                }, 3000)
            }

            wsRef.current.onerror = (error) => {
                console.error('WebSocket error:', error)
            }
        } catch (err) {
            console.error('Failed to create WebSocket:', err)
        }
    }, [])

    const disconnect = useCallback(() => {
        if (reconnectTimeoutRef.current) {
            clearTimeout(reconnectTimeoutRef.current)
        }

        if (wsRef.current) {
            wsRef.current.close()
            wsRef.current = null
        }
    }, [])

    useEffect(() => {
        connect()

        return () => {
            disconnect()
        }
    }, [connect, disconnect])

    return { prices, connected }
}

/**
 * Custom hook for fetching bot status.
 */
export function useStatus(refreshInterval = 5000) {
    const [status, setStatus] = useState(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState(null)

    const fetchStatus = useCallback(async () => {
        try {
            const response = await fetch('/api/status')

            if (!response.ok) {
                throw new Error('Failed to fetch status')
            }

            const data = await response.json()
            setStatus(data)
            setError(null)
        } catch (err) {
            console.error('Status fetch error:', err)
            setError(err.message)
        } finally {
            setLoading(false)
        }
    }, [])

    useEffect(() => {
        fetchStatus()

        const interval = setInterval(fetchStatus, refreshInterval)

        return () => clearInterval(interval)
    }, [fetchStatus, refreshInterval])

    return { status, loading, error, refetch: fetchStatus }
}

/**
 * Custom hook for fetching trade history.
 */
export function useTradeHistory(symbol = null) {
    const [trades, setTrades] = useState([])
    const [total, setTotal] = useState(0)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState(null)

    const fetchHistory = useCallback(async () => {
        try {
            let url = '/api/history?limit=50'
            if (symbol) {
                url += `&symbol=${symbol}`
            }

            const response = await fetch(url)

            if (!response.ok) {
                throw new Error('Failed to fetch history')
            }

            const data = await response.json()
            setTrades(data.trades)
            setTotal(data.total)
            setError(null)
        } catch (err) {
            console.error('History fetch error:', err)
            setError(err.message)
        } finally {
            setLoading(false)
        }
    }, [symbol])

    useEffect(() => {
        fetchHistory()
    }, [fetchHistory])

    return { trades, total, loading, error, refetch: fetchHistory }
}
