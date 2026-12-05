import { ListMusic, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ConfirmDialog, EmptyState, Modal, Skeleton, Spinner } from '../components/primitives'
import { api } from '../lib/api'
import { formatDurationLong } from '../lib/format'
import { useToast } from '../lib/toast'
import type { Playlist } from '../lib/types'

export default function Playlists() {
  const { push } = useToast()
  const [playlists, setPlaylists] = useState<Playlist[]>([])
  const [loading, setLoading] = useState(true)
  const [createOpen, setCreateOpen] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<Playlist | null>(null)

  const load = () => {
    api
      .playlists()
      .then(setPlaylists)
      .catch(() => push('Could not load playlists', 'error'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const create = async () => {
    if (!name.trim()) return
    setBusy(true)
    try {
      await api.createPlaylist(name.trim(), description.trim())
      setName('')
      setDescription('')
      setCreateOpen(false)
      load()
      push('Playlist created', 'success')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not create playlist', 'error')
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!pendingDelete) return
    setBusy(true)
    try {
      await api.deletePlaylist(pendingDelete.id)
      setPlaylists((current) => current.filter((item) => item.id !== pendingDelete.id))
      push('Playlist deleted — the songs are still in your library', 'success')
      setPendingDelete(null)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Delete failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-haze-100">Playlists</h1>
          <p className="mt-1 text-sm text-haze-400">Order your own records. Stored in the local database.</p>
        </div>
        <button type="button" className="btn-primary text-sm" onClick={() => setCreateOpen(true)}>
          <Plus size={15} /> New playlist
        </button>
      </header>

      {loading ? (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="panel p-4">
              <Skeleton className="h-24 w-full" />
              <Skeleton className="mt-3 h-3 w-1/2" />
            </div>
          ))}
        </div>
      ) : playlists.length ? (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {playlists.map((playlist) => (
            <div key={playlist.id} className="panel card-hover group relative p-4">
              <Link to={`/playlists/${playlist.id}`} className="block">
                <div className="flex gap-1.5">
                  {playlist.cover_urls.length ? (
                    playlist.cover_urls.slice(0, 3).map((url, index) => (
                      <img
                        key={index}
                        src={url}
                        alt=""
                        className="h-16 flex-1 rounded-lg object-cover"
                        loading="lazy"
                      />
                    ))
                  ) : (
                    <div className="flex h-16 w-full items-center justify-center rounded-lg bg-ink-750 text-haze-600">
                      <ListMusic size={20} />
                    </div>
                  )}
                </div>
                <h2 className="mt-3 truncate text-sm font-medium text-haze-100">{playlist.name}</h2>
                <p className="mt-0.5 text-[11px] text-haze-500">
                  {playlist.track_count} tracks · {formatDurationLong(playlist.duration)}
                </p>
                {playlist.description ? (
                  <p className="mt-1 line-clamp-2 text-[11px] text-haze-500">{playlist.description}</p>
                ) : null}
              </Link>
              <button
                type="button"
                aria-label={`Delete playlist ${playlist.name}`}
                onClick={() => setPendingDelete(playlist)}
                className="absolute right-3 top-3 rounded-full bg-black/50 p-1.5 text-haze-300 opacity-0 transition-opacity hover:text-ember-400 group-hover:opacity-100"
              >
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={<ListMusic size={22} />}
          title="No playlists yet"
          description="Group songs into sets — a workout mix, an album draft, a soundtrack. Songs stay in your library."
          action={
            <button type="button" className="btn-primary" onClick={() => setCreateOpen(true)}>
              <Plus size={15} /> Create a playlist
            </button>
          }
        />
      )}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="New playlist"
        footer={
          <>
            <button type="button" className="btn-ghost" onClick={() => setCreateOpen(false)}>
              Cancel
            </button>
            <button type="button" className="btn-primary" onClick={create} disabled={busy || !name.trim()}>
              {busy ? <Spinner size={14} /> : <Plus size={14} />} Create
            </button>
          </>
        }
      >
        <div className="space-y-3">
          <div>
            <label className="label" htmlFor="playlist-name">
              Name
            </label>
            <input
              id="playlist-name"
              className="input"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Late night synths"
            />
          </div>
          <div>
            <label className="label" htmlFor="playlist-description">
              Description
            </label>
            <textarea
              id="playlist-description"
              className="input min-h-[70px]"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="Optional"
            />
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title={`Delete "${pendingDelete?.name ?? ''}"?`}
        description="Only the playlist is removed. The songs inside stay in your library."
        onConfirm={remove}
        onCancel={() => setPendingDelete(null)}
        busy={busy}
      />
    </div>
  )
}
