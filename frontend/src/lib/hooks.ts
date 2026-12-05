import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { useEvents } from './events'
import type { Job, ModelRecord, Track } from './types'

export function useDebounced<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return debounced
}

export function useModels() {
  const [models, setModels] = useState<ModelRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(async () => {
    try {
      const value = await api.models()
      setModels(value)
      setError(null)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not load models')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void reload()
    const timer = window.setInterval(reload, 20000)
    return () => window.clearInterval(timer)
  }, [reload])

  const ready = models.filter((model) => model.installed && model.compatibility === 'ready')
  const installed = models.filter((model) => model.installed)
  const loaded = models.find((model) => model.loaded) ?? null

  return { models, installed, ready, loaded, loading, error, reload }
}

/** Track a single job: websocket events plus a slow poll as a safety net. */
export function useJob(jobId: string | null) {
  const [job, setJob] = useState<Job | null>(null)
  const { subscribe } = useEvents()
  const idRef = useRef(jobId)
  idRef.current = jobId

  useEffect(() => {
    if (!jobId) {
      setJob(null)
      return
    }
    let active = true

    const load = async () => {
      try {
        const value = await api.job(jobId)
        if (active) setJob(value)
      } catch {
        /* job may have been removed */
      }
    }

    void load()
    const timer = window.setInterval(load, 4000)
    const unsubscribe = subscribe('job.updated', (event) => {
      if (event.payload.job_id !== jobId) return
      setJob((existing) => {
        if (!existing) return existing
        return {
          ...existing,
          status: (event.payload.status as Job['status']) ?? existing.status,
          stage: (event.payload.stage as string) ?? existing.stage,
          progress:
            typeof event.payload.progress === 'number'
              ? (event.payload.progress as number)
              : existing.progress,
          track_id: (event.payload.track_id as string) ?? existing.track_id,
          error: (event.payload.error as string) ?? existing.error,
        }
      })
    })

    return () => {
      active = false
      window.clearInterval(timer)
      unsubscribe()
    }
  }, [jobId, subscribe])

  return job
}

export function useTracksQuery(
  params: Record<string, string | number | boolean | undefined>,
  deps: unknown[] = [],
) {
  const [items, setItems] = useState<Track[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const key = JSON.stringify(params)

  const reload = useCallback(async () => {
    try {
      const page = await api.tracks(JSON.parse(key))
      setItems(page.items)
      setTotal(page.total)
      setError(null)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not load tracks')
    } finally {
      setLoading(false)
    }
  }, [key])

  useEffect(() => {
    void reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, ...deps])

  useEffect(() => {
    const unsubscribeHandler = () => void reload()
    window.addEventListener('localsong:tracks-changed', unsubscribeHandler)
    return () => window.removeEventListener('localsong:tracks-changed', unsubscribeHandler)
  }, [reload])

  return { items, total, loading, error, reload, setItems }
}

export function notifyTracksChanged() {
  window.dispatchEvent(new Event('localsong:tracks-changed'))
}
