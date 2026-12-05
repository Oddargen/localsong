import { ListPlus, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useToast } from '../lib/toast'
import type { Playlist } from '../lib/types'
import { Modal, Spinner } from './primitives'

export default function AddToPlaylist({
  open,
  trackId,
  onClose,
}: {
  open: boolean
  trackId: string
  onClose: () => void
}) {
  const { push } = useToast()
  const [playlists, setPlaylists] = useState<Playlist[]>([])
  const [loading, setLoading] = useState(false)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    setLoading(true)
    api
      .playlists()
      .then(setPlaylists)
      .catch(() => push('Could not load playlists', 'error'))
      .finally(() => setLoading(false))
  }, [open, push])

  const add = async (playlistId: string) => {
    try {
      await api.addToPlaylist(playlistId, trackId)
      push('Added to playlist', 'success')
      onClose()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not add to playlist', 'error')
    }
  }

  const create = async () => {
    if (!name.trim()) return
    setBusy(true)
    try {
      const playlist = await api.createPlaylist(name.trim())
      await api.addToPlaylist(playlist.id, trackId)
      push(`Added to "${playlist.name}"`, 'success')
      setName('')
      onClose()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not create playlist', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Add to playlist" width="max-w-md">
      <div className="space-y-2">
        {loading ? (
          <div className="flex justify-center py-6">
            <Spinner />
          </div>
        ) : playlists.length ? (
          playlists.map((playlist) => (
            <button
              key={playlist.id}
              type="button"
              onClick={() => add(playlist.id)}
              className="flex w-full items-center justify-between rounded-xl border border-white/5 bg-ink-900/60 px-3 py-2.5 text-left text-sm text-haze-200 hover:border-white/15 hover:bg-white/5"
            >
              <span className="flex items-center gap-2">
                <ListPlus size={15} className="text-haze-500" />
                {playlist.name}
              </span>
              <span className="text-xs text-haze-500">{playlist.track_count}</span>
            </button>
          ))
        ) : (
          <p className="py-2 text-sm text-haze-500">No playlists yet. Create one below.</p>
        )}

        <div className="mt-3 flex gap-2 border-t border-white/5 pt-3">
          <input
            className="input"
            placeholder="New playlist name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') void create()
            }}
          />
          <button type="button" className="btn-primary shrink-0" onClick={create} disabled={busy || !name.trim()}>
            {busy ? <Spinner size={14} /> : <Plus size={15} />}
            Create
          </button>
        </div>
      </div>
    </Modal>
  )
}
