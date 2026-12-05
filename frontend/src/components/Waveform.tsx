import { useMemo } from 'react'

const BAR_COUNT = 96

export default function Waveform({
  peaks,
  progress,
  duration,
  onSeek,
  height = 44,
  interactive = true,
  compact = false,
}: {
  peaks: number[]
  progress: number
  duration: number
  onSeek?: (seconds: number) => void
  height?: number
  interactive?: boolean
  compact?: boolean
}) {
  // Downsample the server peaks so the DOM stays light at 60 fps playback.
  const bars = useMemo(() => {
    if (!peaks.length) return new Array(BAR_COUNT).fill(0.16) as number[]
    const step = peaks.length / BAR_COUNT
    return Array.from({ length: BAR_COUNT }, (_, index) => {
      const start = Math.floor(index * step)
      const end = Math.max(start + 1, Math.floor((index + 1) * step))
      let peak = 0
      for (let cursor = start; cursor < end && cursor < peaks.length; cursor += 1) {
        peak = Math.max(peak, peaks[cursor])
      }
      return Math.max(0.08, peak)
    })
  }, [peaks])

  const fraction = duration > 0 ? Math.min(1, Math.max(0, progress / duration)) : 0

  const handleSeek = (event: React.MouseEvent<HTMLDivElement>) => {
    if (!interactive || !onSeek || duration <= 0) return
    const rect = event.currentTarget.getBoundingClientRect()
    const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width))
    onSeek(ratio * duration)
  }

  return (
    <div
      className={`group relative flex w-full items-center gap-[2px] ${interactive ? 'cursor-pointer' : ''}`}
      style={{ height }}
      onClick={handleSeek}
      role={interactive ? 'slider' : undefined}
      tabIndex={interactive ? 0 : undefined}
      aria-label={interactive ? 'Seek within track' : undefined}
      aria-valuemin={0}
      aria-valuemax={Math.round(duration)}
      aria-valuenow={Math.round(progress)}
      onKeyDown={(event) => {
        if (!interactive || !onSeek) return
        if (event.key === 'ArrowRight') onSeek(Math.min(duration, progress + 5))
        if (event.key === 'ArrowLeft') onSeek(Math.max(0, progress - 5))
      }}
    >
      {bars.map((value, index) => {
        const played = index / bars.length <= fraction
        return (
          <span
            key={index}
            className={`flex-1 rounded-full transition-colors ${
              played ? 'bg-aurora-300' : 'bg-white/15 group-hover:bg-white/25'
            }`}
            style={{ height: `${Math.max(8, value * 100)}%`, minWidth: compact ? 1 : 2 }}
          />
        )
      })}
    </div>
  )
}
