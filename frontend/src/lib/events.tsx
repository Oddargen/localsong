import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import type { ServerEvent } from './types'

type Handler = (event: ServerEvent) => void

interface EventsContextValue {
  connected: boolean
  subscribe: (event: string, handler: Handler) => () => void
}

const EventsContext = createContext<EventsContextValue | null>(null)

export function EventsProvider({ children }: { children: ReactNode }) {
  const [connected, setConnected] = useState(false)
  const handlers = useRef<Map<string, Set<Handler>>>(new Map())
  const socketRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    let closed = false
    let retry = 0
    let timer: number | undefined

    const connect = () => {
      if (closed) return
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const socket = new WebSocket(`${protocol}://${window.location.host}/ws`)
      socketRef.current = socket

      socket.onopen = () => {
        retry = 0
        setConnected(true)
      }

      socket.onmessage = (message) => {
        try {
          const parsed = JSON.parse(message.data) as ServerEvent
          if (parsed.event === 'heartbeat' || parsed.event === 'connected') return
          const listeners = handlers.current.get(parsed.event)
          listeners?.forEach((handler) => handler(parsed))
          const wildcard = handlers.current.get('*')
          wildcard?.forEach((handler) => handler(parsed))
        } catch {
          /* ignore malformed frames */
        }
      }

      socket.onclose = () => {
        setConnected(false)
        if (closed) return
        retry = Math.min(retry + 1, 6)
        timer = window.setTimeout(connect, Math.min(15000, 500 * 2 ** retry))
      }

      socket.onerror = () => socket.close()
    }

    connect()
    return () => {
      closed = true
      if (timer) window.clearTimeout(timer)
      socketRef.current?.close()
    }
  }, [])

  const value = useMemo<EventsContextValue>(
    () => ({
      connected,
      subscribe: (event, handler) => {
        const map = handlers.current
        if (!map.has(event)) map.set(event, new Set())
        map.get(event)!.add(handler)
        return () => {
          map.get(event)?.delete(handler)
        }
      },
    }),
    [connected],
  )

  return <EventsContext.Provider value={value}>{children}</EventsContext.Provider>
}

export function useEvents(): EventsContextValue {
  const context = useContext(EventsContext)
  if (!context) throw new Error('useEvents must be used inside EventsProvider')
  return context
}
