import {
  Download,
  Heart,
  Music2,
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
    <div className="fixed inset-x-0 bottom-0 z-40 border-t border-white/10 bg-ink-900/95 backdrop-blur-xl">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-2 px-3 py-2.5 md:flex-row md:items-center md:gap-5 md:px-5">
        {/* Track */}
        <div className="flex min-w-0 items-center gap-3 md:w-[290px]">
          <Artwork src={current.artwork_url} alt={current.title} seed={current.id} size="sm" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-haze-100">{current.title}</p>
            <p className="truncate text-[11px] text-haze-500">
              {current.engine} · {player.index + 1}/{queue.length}
            </p>
          </div>
          <button
            type="button"
            aria-label={favorite ? 'Remove from favourites' : 'Add to favourites'}
            aria-pressed={favorite}
            onClick={toggleFavorite}
            className={`hidden rounded-full p-1.5 transition-colors sm:block ${
              favorite ? 'text-ember-400' : 'text-haze-500 hover:text-haze-200'
            }`}
          >
            <Heart size={16} fill={favorite ? 'currentColor' : 'none'} />
          </button>
        </div>

        {/* Transport */}
        <div className="flex flex-1 flex-col items-center gap-1">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              aria-label="Shuffle queue"
              aria-pressed={player.shuffle}
              onClick={player.toggleShuffle}
              className={`rounded-full p-2 transition-colors ${
                player.shuffle ? 'text-aurora-300' : 'text-haze-500 hover:text-haze-200'
              }`}
            >
              <Shuffle size={15} />
            </button>
            <button
              type="button"
              aria-label="Previous track"
              onClick={player.previous}
              className="rounded-full p-2 text-haze-300 transition-colors hover:text-haze-100"
            >
              <SkipBack size={18} />
            </button>
            <button
              type="button"
              aria-label={playing ? 'Pause' : 'Play'}
              onClick={player.toggle}
              className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-aurora-500 to-glow-500 text-white shadow-glow transition-transform hover:scale-105 active:scale-95"
            >
              {playing ? <Pause size={18} /> : <Play size={18} className="ml-0.5" />}
            </button>
            <button
              type="button"
              aria-label="Next track"
              onClick={player.next}
              className="rounded-full p-2 text-haze-300 transition-colors hover:text-haze-100"
            >
              <SkipForward size={18} />
            </button>
            <button
              type="button"
              aria-label={`Repeat: ${player.repeat}`}
              onClick={player.cycleRepeat}
              className={`rounded-full p-2 transition-colors ${
                player.repeat === 'off' ? 'text-haze-500 hover:text-haze-200' : 'text-aurora-300'
              }`}
            >
              {player.repeat === 'one' ? <Repeat1 size={15} /> : <Repeat size={15} />}
            </button>
          </div>

          <div className="flex w-full items-center gap-2">
            <span className="w-10 text-right font-mono text-[11px] text-haze-500">
              {formatTime(currentTime)}
            </span>
            <Waveform
              peaks={peaks}
              progress={currentTime}
              duration={duration}
              onSeek={player.seek}
              height={26}
              compact
            />
            <span className="w-10 font-mono text-[11px] text-haze-500">
              {formatTime(duration)}
            </span>
          </div>
        </div>

        {/* Right controls */}
        <div className="flex items-center justify-end gap-2 md:w-[250px]">
          <div className="hidden items-center gap-1.5 sm:flex">
            <button
              type="button"
              aria-label={player.muted ? 'Unmute' : 'Mute'}
              onClick={player.toggleMute}
              className="rounded-full p-1.5 text-haze-400 hover:text-haze-100"
            >
              <VolumeIcon size={16} />
            </button>
            <input
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={player.muted ? 0 : player.volume}
              aria-label="Volume"
              onChange={(event) => player.setVolume(Number(event.target.value))}
              className="h-1 w-20 cursor-pointer appearance-none rounded-full bg-white/15 accent-aurora-400"
            />
          </div>

          <label className="sr-only" htmlFor="playback-speed">
            Playback speed
          </label>
          <select
            id="playback-speed"
            value={player.rate}
            onChange={(event) => player.setRate(Number(event.target.value))}
            className="rounded-lg border border-white/10 bg-ink-850 px-1.5 py-1 text-[11px] text-haze-300"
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
            className="rounded-full p-1.5 text-haze-400 transition-colors hover:text-haze-100"
          >
            <Download size={16} />
          </a>
          {current.instrumental ? (
            <span className="hidden items-center gap-1 rounded-full border border-white/10 px-2 py-0.5 text-[10px] text-haze-400 md:flex">
              <Music2 size={10} /> instrumental
            </span>
          ) : null}
        </div>
      </div>
      {player.error ? (
        <p className="px-4 pb-1 text-center text-[11px] text-ember-400">{player.error}</p>
      ) : null}
    </div>
  )
}
