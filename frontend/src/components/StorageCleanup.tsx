import { HardDriveDownload, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { formatBytes } from '../lib/format'
import { notifyTracksChanged } from '../lib/hooks'
import { usePlayer } from '../lib/player'
import { useToast } from '../lib/toast'
import { ConfirmDialog, Spinner } from './primitives'

/**
 * Empties the generated-music folder through the ordinary track API: every
 * track row is deleted (which removes its audio and artwork). Model weights
 * and playlists are left alone, and nothing is deleted until the user confirms.
 */
export default function StorageCleanup({ onCleared }: { onCleared?: () => void }) {
  const { push } = useToast()
  const player = usePlayer()
  const [stats, setStats] = useState({ tracks: 0, bytes: 0 })
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(0)
  const [total, setTotal] = useState(0)

  const load = () => {
    api
      .trackStats()
      .then(setStats)
      .catch(() => undefined)
  }

  useEffect(load, [])

  const clear = async () => {
    setBusy(true)
    setDone(0)
    player.close()
    try {
      let removed = 0
      let expected = 0
      // Page through the library until it reports nothing left.
      for (let guard = 0; guard < 40; guard += 1) {
        const page = await api.tracks({ limit: 100, sort: 'oldest' })
        if (!page.items.length) break
        expected = Math.max(expected, removed + page.total)
        setTotal(expected)
        for (const track of page.items) {
          await api.deleteTrack(track.id)
          removed += 1
          setDone(removed)
        }
      }
      notifyTracksChanged()
      load()
      setConfirmOpen(false)
      push(
        removed
          ? `Removed ${removed} song${removed === 1 ? '' : 's'} from local storage`
          : 'There was nothing to remove',
        'success',
      )
      onCleared?.()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not clear local storage', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rounded-md border border-ink-700 bg-ink-900 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 text-[13px] text-haze-200">
            <HardDriveDownload size={13} strokeWidth={1.75} className="text-haze-500" />
            Generated music
          </p>
          <p className="mt-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-haze-500">
            {stats.tracks} {stats.tracks === 1 ? 'song' : 'songs'} · {formatBytes(stats.bytes)} on disk
          </p>
        </div>
        <button
          type="button"
          className="btn-danger px-3 py-1.5 text-[12px]"
          onClick={() => setConfirmOpen(true)}
          disabled={busy || stats.tracks === 0}
        >
          <Trash2 size={13} strokeWidth={1.75} />
          Clear local storage
        </button>
      </div>
      {busy ? (
        <p className="mt-2 flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.06em] text-haze-500">
          <Spinner size={11} />
          Deleting {done}
          {total ? ` of ${total}` : ''}…
        </p>
      ) : null}

      <ConfirmDialog
        open={confirmOpen}
        title="Delete every generated song?"
        description={`This removes ${stats.tracks} ${
          stats.tracks === 1 ? 'song' : 'songs'
        } (${formatBytes(
          stats.bytes,
        )}) from this computer, including its audio files and artwork. Downloaded model weights and playlists stay where they are.`}
        confirmLabel="Delete all songs"
        busy={busy}
        onConfirm={clear}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  )
}
