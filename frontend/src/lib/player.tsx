import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { api } from './api'
import type { Track } from './types'

export type RepeatMode = 'off' | 'all' | 'one'

interface PlayerContextValue {
  current: Track | null
  queue: Track[]
  index: number
  playing: boolean
  currentTime: number
  duration: number
  volume: number
  muted: boolean
  rate: number
  repeat: RepeatMode
  shuffle: boolean
  peaks: number[]
  error: string | null
  playTrack: (track: Track, queue?: Track[]) => void
  playQueue: (tracks: Track[], startIndex?: number) => void
  toggle: () => void
  next: () => void
  previous: () => void
  seek: (seconds: number) => void
  setVolume: (value: number) => void
  toggleMute: () => void
  setRate: (value: number) => void
  cycleRepeat: () => void
  toggleShuffle: () => void
  removeFromQueue: (trackId: string) => void
  replaceTrack: (track: Track) => void
  close: () => void
}

const PlayerContext = createContext<PlayerContextValue | null>(null)

export function PlayerProvider({ children }: { children: ReactNode }) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [queue, setQueue] = useState<Track[]>([])
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [volume, setVolumeState] = useState(() => {
    const stored = Number(window.localStorage.getItem('localsong.volume'))
    return Number.isFinite(stored) && stored > 0 ? stored : 0.85
  })
  const [muted, setMuted] = useState(false)
  const [rate, setRateState] = useState(1)
  const [repeat, setRepeat] = useState<RepeatMode>('off')
  const [shuffle, setShuffle] = useState(false)
  const [peaks, setPeaks] = useState<number[]>([])
  const [error, setError] = useState<string | null>(null)
  const reported = useRef<string | null>(null)
  const queueRef = useRef<Track[]>([])
  const indexRef = useRef(0)

  queueRef.current = queue
  indexRef.current = index

  const current = queue[index] ?? null

  // One audio element for the whole app, so playback survives navigation.
  useEffect(() => {
    const audio = new Audio()
    audio.preload = 'metadata'
    audioRef.current = audio

    const onTime = () => setCurrentTime(audio.currentTime)
    const onMeta = () => setDuration(Number.isFinite(audio.duration) ? audio.duration : 0)
    const onPlay = () => setPlaying(true)
    const onPause = () => setPlaying(false)
    const onError = () => {
      setPlaying(false)
      setError('This track could not be played. The audio file may be missing.')
    }
    const onEnded = () => {
      const mode = repeat
      if (mode === 'one') {
        audio.currentTime = 0
        void audio.play()
        return
      }
      const nextIndex = indexRef.current + 1
      if (nextIndex < queueRef.current.length) {
        setIndex(nextIndex)
      } else if (mode === 'all') {
        setIndex(0)
      } else {
        setPlaying(false)
      }
    }

    audio.addEventListener('timeupdate', onTime)
    audio.addEventListener('loadedmetadata', onMeta)
    audio.addEventListener('durationchange', onMeta)
    audio.addEventListener('play', onPlay)
    audio.addEventListener('pause', onPause)
    audio.addEventListener('error', onError)
    audio.addEventListener('ended', onEnded)
    return () => {
      audio.pause()
      audio.removeEventListener('timeupdate', onTime)
      audio.removeEventListener('loadedmetadata', onMeta)
      audio.removeEventListener('durationchange', onMeta)
      audio.removeEventListener('play', onPlay)
      audio.removeEventListener('pause', onPause)
      audio.removeEventListener('error', onError)
      audio.removeEventListener('ended', onEnded)
      audioRef.current = null
    }
    // `repeat` is read through a ref-free closure only for `ended`; re-binding
    // would restart playback, so it is intentionally not a dependency.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const audio = audioRef.current
    if (audio) audio.volume = muted ? 0 : volume
  }, [volume, muted])

  useEffect(() => {
    const audio = audioRef.current
    if (audio) audio.playbackRate = rate
  }, [rate])

  useEffect(() => {
    if (!current) {
      setPeaks([])
      return
    }
    let cancelled = false
    api
      .waveform(current.id)
      .then((data) => {
        if (!cancelled) setPeaks(data.peaks)
      })
      .catch(() => {
        if (!cancelled) setPeaks([])
      })
    return () => {
      cancelled = true
    }
  }, [current?.id])

  // Load and play whenever the selected track changes.
  useEffect(() => {
    const audio = audioRef.current
    if (!audio || !current) return
    setError(null)
    audio.src = current.audio_url
    audio.load()
    setCurrentTime(0)
    setDuration(current.duration || 0)
    audio.play().catch(() => setPlaying(false))
    if (reported.current !== current.id) {
      reported.current = current.id
      api.play(current.id).catch(() => undefined)
    }
    if (document.title !== `${current.title} · LocalSong`) {
      document.title = `${current.title} · LocalSong`
    }
  }, [current?.id])

  const playTrack = useCallback((track: Track, nextQueue?: Track[]) => {
    if (nextQueue && nextQueue.length) {
      const position = Math.max(0, nextQueue.findIndex((item) => item.id === track.id))
      setQueue(nextQueue)
      setIndex(position)
      return
    }
    setQueue((existing) => {
      const position = existing.findIndex((item) => item.id === track.id)
      if (position >= 0) {
        setIndex(position)
        return existing
      }
      setIndex(existing.length)
      return [...existing, track]
    })
  }, [])

  const playQueue = useCallback((tracks: Track[], startIndex = 0) => {
    if (!tracks.length) return
    setQueue(tracks)
    setIndex(Math.min(startIndex, tracks.length - 1))
  }, [])

  const toggle = useCallback(() => {
    const audio = audioRef.current
    if (!audio || !current) return
    if (audio.paused) void audio.play().catch(() => setPlaying(false))
    else audio.pause()
  }, [current])

  const next = useCallback(() => {
    const list = queueRef.current
    if (!list.length) return
    if (shuffle && list.length > 1) {
      let candidate = indexRef.current
      while (candidate === indexRef.current) {
        candidate = Math.floor(Math.random() * list.length)
      }
      setIndex(candidate)
      return
    }
    if (indexRef.current + 1 < list.length) setIndex(indexRef.current + 1)
    else if (repeat === 'all') setIndex(0)
  }, [repeat, shuffle])

  const previous = useCallback(() => {
    const audio = audioRef.current
    if (audio && audio.currentTime > 4) {
      audio.currentTime = 0
      return
    }
    if (indexRef.current > 0) setIndex(indexRef.current - 1)
    else if (repeat === 'all' && queueRef.current.length) setIndex(queueRef.current.length - 1)
  }, [repeat])

  const seek = useCallback((seconds: number) => {
    const audio = audioRef.current
    if (!audio) return
    audio.currentTime = Math.max(0, Math.min(seconds, audio.duration || seconds))
    setCurrentTime(audio.currentTime)
  }, [])

  const setVolume = useCallback((value: number) => {
    const clamped = Math.max(0, Math.min(1, value))
    setVolumeState(clamped)
    window.localStorage.setItem('localsong.volume', String(clamped))
    if (clamped > 0) setMuted(false)
  }, [])

  const setRate = useCallback((value: number) => setRateState(value), [])

  const toggleShuffle = useCallback(() => setShuffle((value) => !value), [])

  const removeFromQueue = useCallback((trackId: string) => {
    setQueue((existing) => {
      const position = existing.findIndex((item) => item.id === trackId)
      if (position < 0) return existing
      const updated = existing.filter((item) => item.id !== trackId)
      setIndex((currentIndex) => (position < currentIndex ? Math.max(0, currentIndex - 1) : currentIndex))
      return updated
    })
  }, [])

  const replaceTrack = useCallback((track: Track) => {
    setQueue((existing) =>
      existing.map((item) => (item.id === track.id ? { ...item, ...track } : item)),
    )
  }, [])

  /** Stops playback and empties the bar. The audio file itself is untouched. */
  const close = useCallback(() => {
    const audio = audioRef.current
    if (audio) {
      audio.pause()
      audio.removeAttribute('src')
      audio.load()
    }
    setQueue([])
    setIndex(0)
    setPlaying(false)
    setCurrentTime(0)
    setDuration(0)
    setPeaks([])
    setError(null)
    reported.current = null
    document.title = 'LocalSong'
  }, [])

  const value = useMemo<PlayerContextValue>(
    () => ({
      current,
      queue,
      index,
      playing,
      currentTime,
      duration: duration || current?.duration || 0,
      volume,
      muted,
      rate,
      repeat,
      shuffle,
      peaks,
      error,
      playTrack,
      playQueue,
      toggle,
      next,
      previous,
      seek,
      setVolume,
      toggleMute: () => setMuted((value) => !value),
      setRate,
      cycleRepeat: () =>
        setRepeat((mode) => (mode === 'off' ? 'all' : mode === 'all' ? 'one' : 'off')),
      toggleShuffle,
      removeFromQueue,
      replaceTrack,
      close,
    }),
    [
      current,
      queue,
      index,
      playing,
      currentTime,
      duration,
      volume,
      muted,
      rate,
      repeat,
      shuffle,
      peaks,
      error,
      playTrack,
      playQueue,
      toggle,
      next,
      previous,
      seek,
      setVolume,
      setRate,
      toggleShuffle,
      removeFromQueue,
      replaceTrack,
      close,
    ],
  )

  return <PlayerContext.Provider value={value}>{children}</PlayerContext.Provider>
}

export function usePlayer(): PlayerContextValue {
  const context = useContext(PlayerContext)
  if (!context) throw new Error('usePlayer must be used inside PlayerProvider')
  return context
}
