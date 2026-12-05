import { ArrowLeft, ChevronDown, ChevronUp, Play, Shuffle, Trash2, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import Artwork from '../components/Artwork'
import { EmptyState, IconButton, Skeleton, Spinner } from '../components/primitives'
import { api } from '../lib/api'
import { formatDurationLong, formatTime } from '../lib/format'
import { usePlayer } from '../lib/player'
import { useToast } from '../lib/toast'
import type { PlaylistDetail as PlaylistDetailType } from '../lib/types'

export default function PlaylistDetail() {
  const { playlistId = '' } = useParams()
  const { push } = useToast()
  const player = usePlayer()
  const [playlist, setPlaylist] = useState<PlaylistDetailType | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [renaming, setRenaming] = useState(false)
  const [name, setName] = useState('')

  const load = useCallback(() => {
    api
      .playlist(playlistId)
      .then((value) => {
        setPlaylist(value)
        setName(value.name)
      })
      .catch(() => push('Playlist not found', 'error'))
      .finally(() => setLoading(false))
  }, [playlistId, push])

  useEffect(load, [load])

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-52" />
        <Skeleton className="h-40 w-full" />
      </div>
    )
  }

  if (!playlist) {
    return (
      <EmptyState
        icon={<Trash2 size={22} />}
        title="Playlist not found"
        description="It may have been deleted on this computer."
        action={
          <Link to="/playlists" className="btn-ghost">
            Back to playlists
          </Link>
        }
      />
    )
  }

  const tracks = playlist.tracks

  const rename = async () => {
    if (!name.trim() || name.trim() === playlist.name) {
      setRenaming(false)
      return
    }
    setBusy(true)
    try {
      const updated = await api.updatePlaylist(playlist.id, { name: name.trim() })
      setPlaylist(updated)
      setRenaming(false)
      push('Playlist renamed', 'success')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Rename failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  const removeTrack = async (trackId: string) => {
    try {
      const updated = await api.removeFromPlaylist(playlist.id, trackId)
      setPlaylist(updated)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not remove track', 'error')
    }
  }

  const move = async (index: number, direction: -1 | 1) => {
    const next = [...tracks]
    const target = index + direction
    if (target < 0 || target >= next.length) return
    ;[next[index], next[target]] = [next[target], next[index]]
    setPlaylist({ ...playlist, tracks: next })
    try {
      const updated = await api.reorderPlaylist(
        playlist.id,
        next.map((track) => track.id),
      )
      setPlaylist(updated)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not reorder', 'error')
      load()
    }
  }

  return (
    <div className="space-y-5">
      <Link to="/playlists" className="inline-flex items-center gap-1.5 text-xs text-haze-400 hover:text-haze-200">
        <ArrowLeft size={13} /> All playlists
      </Link>

      <header className="panel flex flex-wrap items-end justify-between gap-4 p-5">
        <div className="min-w-0">
          {renaming ? (
            <div className="flex gap-2">
              <input
                className="input max-w-xs"
                value={name}
                onChange={(event) => setName(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') void rename()
                  if (event.key === 'Escape') setRenaming(false)
                }}
                autoFocus
              />
              <button type="button" className="btn-primary text-xs" onClick={rename} disabled={busy}>
                {busy ? <Spinner size={13} /> : 'Save'}
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="text-left text-2xl font-semibold tracking-tight text-haze-100 hover:text-aurora-200"
              onClick={() => setRenaming(true)}
              title="Rename playlist"
            >
              {playlist.name}
            </button>
          )}
          <p className="mt-1 text-sm text-haze-400">
            {playlist.track_count} tracks · {formatDurationLong(playlist.duration)}
            {playlist.description ? ` · ${playlist.description}` : ''}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            className="btn-primary text-xs"
            disabled={!tracks.length}
            onClick={() => player.playQueue(tracks, 0)}
          >
            <Play size={13} /> Play
          </button>
          <button
            type="button"
            className="btn-ghost text-xs"
            disabled={!tracks.length}
            onClick={() => player.playQueue([...tracks].sort(() => Math.random() - 0.5), 0)}
          >
            <Shuffle size={13} /> Shuffle
          </button>
        </div>
      </header>

      {tracks.length ? (
        <div className="panel divide-y divide-white/5 overflow-hidden">
          {tracks.map((track, index) => (
            <div key={track.id} className="flex items-center gap-3 px-3 py-2 hover:bg-white/[0.03]">
              <span className="w-5 text-center font-mono text-[11px] text-haze-600">{index + 1}</span>
              <button
                type="button"
                onClick={() => player.playTrack(track, tracks)}
                className="relative shrink-0"
                aria-label={`Play ${track.title}`}
              >
                <Artwork src={track.artwork_url} alt={track.title} seed={track.id} size="sm" />
                <span className="absolute inset-0 flex items-center justify-center rounded-lg bg-black/50 opacity-0 transition-opacity hover:opacity-100">
                  <Play size={14} className="text-white" />
                </span>
              </button>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm text-haze-100">{track.title}</p>
                <p className="truncate text-[11px] text-haze-500">
                  {track.model_id} · {formatTime(track.duration)}
                </p>
              </div>
              <IconButton label="Move up" onClick={() => move(index, -1)} disabled={index === 0}>
                <ChevronUp size={14} />
              </IconButton>
              <IconButton
                label="Move down"
                onClick={() => move(index, 1)}
                disabled={index === tracks.length - 1}
              >
                <ChevronDown size={14} />
              </IconButton>
              <IconButton label="Remove from playlist" onClick={() => removeTrack(track.id)}>
                <X size={14} />
              </IconButton>
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={<Play size={22} />}
          title="This playlist is empty"
          description="Add songs from the library: open a track's menu and choose “Add to playlist”."
          action={
            <Link to="/library" className="btn-ghost">
              Browse library
            </Link>
          }
        />
      )}
    </div>
  )
}
