import {
  Download,
  Heart,
  Pause,
  Play,
  Repeat,
  Repeat1,
  Shuffle,
  SkipBack,
  SkipForward,
  Volume1,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { formatTime } from '../lib/format'
import { usePlayer } from '../lib/player'
import { useToast } from '../lib/toast'
import Artwork from './Artwork'
import Waveform from './Waveform'

const SPEEDS = [0.75, 1, 1.25, 1.5, 2]

export default function Player() {
  const player = usePlayer()
  const { current, playing, currentTime, duration, peaks, queue } = player
  const { push } = useToast()
  const [favorite, setFavorite] = useState(false)

  useEffect(() => {
    setFavorite(Boolean(current?.favorite))
  }, [current?.id, current?.favorite])

  if (!current) return null

  const toggleFavorite = async () => {
    try {
      const updated = await api.updateTrack(current.id, { favorite: !favorite })
      setFavorite(updated.favorite)
      player.replaceTrack(updated)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not update favourite', 'error')
    }
  }

  const VolumeIcon = player.muted || player.volume === 0 ? VolumeX : player.volume < 0.5 ? Volume1 : Volume2

  return (
    <div className="fixed inset-x-0 bottom-0 z-40 animate-fade-in border-t border-ink-700 bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1500px] flex-col gap-2 px-4 py-3 md:flex-row md:items-center md:gap-6 md:px-6">
        {/* Track */}
        <div className="flex min-w-0 items-center gap-3 md:w-[280px]">
          <Artwork src={current.artwork_url} alt={current.title} seed={current.id} size="sm" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[13px] text-haze-100">{current.title}</p>
            <p className="truncate font-mono text-[10px] uppercase tracking-[0.08em] text-haze-500">
              {current.engine} · {player.index + 1}/{queue.length}
            </p>
          </div>
          <button
            type="button"
            aria-label={favorite ? 'Remove from favourites' : 'Add to favourites'}
            aria-pressed={favorite}
            onClick={toggleFavorite}
            className={`hidden rounded p-1.5 transition-colors sm:block ${
              favorite ? 'text-clay' : 'text-haze-500 hover:text-haze-200'
            }`}
          >
            <Heart size={15} strokeWidth={1.75} fill={favorite ? 'currentColor' : 'none'} />
          </button>
        </div>

        {/* Transport */}
        <div className="flex flex-1 flex-col items-center gap-1.5">
          <div className="flex items-center gap-0.5">
            <button
              type="button"
              aria-label="Shuffle queue"
              aria-pressed={player.shuffle}
              onClick={player.toggleShuffle}
              className={`rounded p-2 transition-colors ${
                player.shuffle ? 'text-haze-100' : 'text-haze-500 hover:text-haze-200'
              }`}
            >
              <Shuffle size={14} strokeWidth={1.75} />
            </button>
            <button
              type="button"
              aria-label="Previous track"
              onClick={player.previous}
              className="rounded p-2 text-haze-300 transition-colors hover:bg-ink-750 hover:text-haze-100"
            >
              <SkipBack size={17} strokeWidth={1.75} />
            </button>
            <button
              type="button"
              aria-label={playing ? 'Pause' : 'Play'}
              onClick={player.toggle}
              className="mx-1 flex h-9 w-9 items-center justify-center rounded-md bg-haze-100 text-white transition-transform hover:bg-[#333333] active:scale-95"
            >
              {playing ? <Pause size={16} /> : <Play size={16} className="ml-0.5" />}
            </button>
            <button
              type="button"
              aria-label="Next track"
              onClick={player.next}
              className="rounded p-2 text-haze-300 transition-colors hover:bg-ink-750 hover:text-haze-100"
            >
              <SkipForward size={17} strokeWidth={1.75} />
            </button>
            <button
              type="button"
              aria-label={`Repeat: ${player.repeat}`}
              onClick={player.cycleRepeat}
              className={`rounded p-2 transition-colors ${
                player.repeat === 'off' ? 'text-haze-500 hover:text-haze-200' : 'text-haze-100'
              }`}
            >
              {player.repeat === 'one' ? <Repeat1 size={14} strokeWidth={1.75} /> : <Repeat size={14} strokeWidth={1.75} />}
            </button>
          </div>

          <div className="flex w-full items-center gap-2">
            <span className="w-9 text-right font-mono text-[10px] text-haze-500">
              {formatTime(currentTime)}
            </span>
            <Waveform
              peaks={peaks}
              progress={currentTime}
              duration={duration}
              onSeek={player.seek}
              height={24}
              compact
            />
            <span className="w-9 font-mono text-[10px] text-haze-500">{formatTime(duration)}</span>
          </div>
        </div>

        {/* Right controls */}
        <div className="flex items-center justify-end gap-1.5 md:w-[250px]">
          <div className="hidden items-center gap-1.5 sm:flex">
            <button
              type="button"
              aria-label={player.muted ? 'Unmute' : 'Mute'}
              onClick={player.toggleMute}
              className="rounded p-1.5 text-haze-400 hover:text-haze-100"
            >
              <VolumeIcon size={15} strokeWidth={1.75} />
            </button>
            <input
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={player.muted ? 0 : player.volume}
              aria-label="Volume"
              onChange={(event) => player.setVolume(Number(event.target.value))}
              className="h-1 w-16 cursor-pointer appearance-none rounded-full bg-ink-600 accent-haze-100"
            />
          </div>

          <label className="sr-only" htmlFor="playback-speed">
            Playback speed
          </label>
          <select
            id="playback-speed"
            value={player.rate}
            onChange={(event) => player.setRate(Number(event.target.value))}
            className="rounded border border-ink-700 bg-white px-1 py-0.5 font-mono text-[10px] text-haze-400"
          >
            {SPEEDS.map((speed) => (
              <option key={speed} value={speed}>
                {speed}×
              </option>
            ))}
          </select>

          <a
            href={api.downloadUrl(current.id)}
            download
            aria-label="Download track"
            title="Download track"
            className="rounded p-1.5 text-haze-400 transition-colors hover:text-haze-100"
          >
            <Download size={15} strokeWidth={1.75} />
          </a>

          <button
            type="button"
            onClick={player.close}
            aria-label="Close player"
            title="Close player"
            className="ml-0.5 rounded p-1.5 text-haze-400 transition-colors hover:bg-ink-750 hover:text-haze-100"
          >
            <X size={16} strokeWidth={1.75} />
          </button>
        </div>
      </div>
      {player.error ? (
        <p className="bg-clay-soft px-4 py-1 text-center text-[11px] text-clay">{player.error}</p>
      ) : null}
    </div>
  )
}
