import {
  Download,
  Heart,
  ListPlus,
  MoreHorizontal,
  Pause,
  Play,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { formatBytes, formatTime, relativeTime } from '../lib/format'
import { usePlayer } from '../lib/player'
import { useToast } from '../lib/toast'
import type { Track } from '../lib/types'
import Artwork from './Artwork'
import AddToPlaylist from './AddToPlaylist'
import { ConfirmDialog } from './primitives'

export default function TrackCard({
  track,
  queue = [],
  onChanged,
  onDeleted,
}: {
  track: Track
  queue?: Track[]
  onChanged?: (track: Track) => void
  onDeleted?: (id: string) => void
}) {
  const player = usePlayer()
  const { push } = useToast()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)
  const [playlistOpen, setPlaylistOpen] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  const isCurrent = player.current?.id === track.id
  const isPlaying = isCurrent && player.playing

  useEffect(() => {
    if (!menuOpen) return
    const onClick = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setMenuOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [menuOpen])

  const toggleFavorite = async () => {
    try {
      const updated = await api.updateTrack(track.id, { favorite: !track.favorite })
      onChanged?.(updated)
      if (isCurrent) player.replaceTrack(updated)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not update favourite', 'error')
    }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.deleteTrack(track.id)
      push('Track deleted', 'success')
      if (isCurrent) player.removeFromQueue(track.id)
      onDeleted?.(track.id)
      setConfirmOpen(false)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Delete failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className="panel card-hover group relative flex flex-col overflow-hidden p-3">
      <div className="relative">
        <Artwork src={track.artwork_url} alt={track.title} seed={track.id} size="lg" />
        <button
          type="button"
          onClick={() => (isCurrent ? player.toggle() : player.playTrack(track, queue.length ? queue : [track]))}
          aria-label={isPlaying ? `Pause ${track.title}` : `Play ${track.title}`}
          className="absolute bottom-2 right-2 flex h-11 w-11 items-center justify-center rounded-full bg-gradient-to-br from-aurora-500 to-glow-500 text-white opacity-0 shadow-glow transition-all duration-200 group-hover:opacity-100 focus-visible:opacity-100"
        >
          {isPlaying ? <Pause size={17} /> : <Play size={17} className="ml-0.5" />}
        </button>
        {track.instrumental ? (
          <span className="absolute left-2 top-2 rounded-full bg-black/55 px-2 py-0.5 text-[10px] font-medium text-haze-200 backdrop-blur">
            Instrumental
          </span>
        ) : null}
      </div>

      <div className="mt-3 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-medium text-haze-100" title={track.title}>
            {track.title}
          </h3>
          <p className="mt-0.5 truncate text-[11px] text-haze-500">
            {formatTime(track.duration)} · {relativeTime(track.created_at)} · {track.model_id}
          </p>
        </div>
        <div className="flex shrink-0 items-center">
          <button
            type="button"
            aria-label={track.favorite ? 'Remove from favourites' : 'Add to favourites'}
            aria-pressed={track.favorite}
            onClick={toggleFavorite}
            className={`rounded-full p-1.5 transition-colors ${
              track.favorite ? 'text-ember-400' : 'text-haze-600 hover:text-haze-300'
            }`}
          >
            <Heart size={15} fill={track.favorite ? 'currentColor' : 'none'} />
          </button>
          <div className="relative" ref={menuRef}>
            <button
              type="button"
              aria-label="Track actions"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((value) => !value)}
              className="rounded-full p-1.5 text-haze-500 transition-colors hover:text-haze-200"
            >
              <MoreHorizontal size={16} />
            </button>
            {menuOpen ? (
              <div className="absolute right-0 top-8 z-20 w-56 animate-fade-in rounded-xl border border-white/10 bg-ink-800 p-1.5 shadow-2xl">
                <a
                  href={api.downloadUrl(track.id)}
                  download
                  className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-haze-200 hover:bg-white/5"
                  onClick={() => setMenuOpen(false)}
                >
                  <Download size={14} /> Download ({track.audio_format.toUpperCase()},{' '}
                  {formatBytes(track.file_size)})
                </a>
                <a
                  href={api.downloadUrl(track.id, 'mp3')}
                  download
                  className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-haze-200 hover:bg-white/5"
                  onClick={() => setMenuOpen(false)}
                >
                  <Download size={14} /> Download as MP3
                </a>
                <button
                  type="button"
                  onClick={() => {
                    setMenuOpen(false)
                    setPlaylistOpen(true)
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-haze-200 hover:bg-white/5"
                >
                  <ListPlus size={14} /> Add to playlist
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMenuOpen(false)
                    navigate('/create', { state: { fromTrack: track } })
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-haze-200 hover:bg-white/5"
                >
                  <SlidersHorizontal size={14} /> Reuse settings
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMenuOpen(false)
                    setConfirmOpen(true)
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-ember-400 hover:bg-ember-500/10"
                >
                  <Trash2 size={14} /> Delete track
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      {track.genres.length ? (
        <div className="mt-2 flex flex-wrap gap-1">
          {track.genres.slice(0, 3).map((genre) => (
            <span key={genre} className="rounded-full bg-white/5 px-2 py-0.5 text-[10px] text-haze-400">
              {genre}
            </span>
          ))}
        </div>
      ) : null}

      <AddToPlaylist open={playlistOpen} trackId={track.id} onClose={() => setPlaylistOpen(false)} />
      <ConfirmDialog
        open={confirmOpen}
        title={`Delete "${track.title}"?`}
        description="The audio file, artwork and metadata will be removed from this computer."
        onConfirm={remove}
        onCancel={() => setConfirmOpen(false)}
        busy={busy}
      />
    </article>
  )
}
