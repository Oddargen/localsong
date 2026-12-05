import {
  Download,
  Heart,
  LayoutGrid,
  List,
  Music2,
  Play,
  Search,
  Trash2,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Artwork from '../components/Artwork'
import TrackCard from '../components/TrackCard'
import { ConfirmDialog, EmptyState, IconButton, Segmented, Skeleton } from '../components/primitives'
import { api } from '../lib/api'
import { formatBytes, formatDate, formatTime } from '../lib/format'
import { useDebounced, useTracksQuery } from '../lib/hooks'
import { usePlayer } from '../lib/player'
import { useToast } from '../lib/toast'

type Filter = 'all' | 'favorites' | 'instrumental' | 'vocal'

export default function Library() {
  const [params] = useSearchParams()
  const player = usePlayer()
  const { push } = useToast()
  const [search, setSearch] = useState('')
  const [sort, setSort] = useState<'recent' | 'oldest' | 'title' | 'duration' | 'plays'>('recent')
  const [view, setView] = useState<'grid' | 'list'>('grid')
  const [filter, setFilter] = useState<Filter>(
    params.get('filter') === 'favorites' ? 'favorites' : 'all',
  )
  const [pendingDelete, setPendingDelete] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const debounced = useDebounced(search, 250)

  const { items, total, loading, setItems } = useTracksQuery({
    search: debounced,
    sort,
    limit: 200,
    favorite: filter === 'favorites' ? true : undefined,
    instrumental: filter === 'instrumental' ? true : filter === 'vocal' ? false : undefined,
  })

  const toggleFavorite = async (id: string, current: boolean) => {
    try {
      const updated = await api.updateTrack(id, { favorite: !current })
      setItems((list) => list.map((item) => (item.id === updated.id ? updated : item)))
      if (player.current?.id === id) player.replaceTrack(updated)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not update', 'error')
    }
  }

  const remove = async () => {
    if (!pendingDelete) return
    setBusy(true)
    try {
      await api.deleteTrack(pendingDelete)
      setItems((list) => list.filter((item) => item.id !== pendingDelete))
      if (player.current?.id === pendingDelete) player.removeFromQueue(pendingDelete)
      push('Track deleted', 'success')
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
          <h1 className="text-2xl font-semibold tracking-tight text-haze-100">Library</h1>
          <p className="mt-1 text-sm text-haze-400">
            {total} {total === 1 ? 'song' : 'songs'} stored on this computer
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Segmented
            options={[
              { value: 'all', label: 'All' },
              { value: 'favorites', label: 'Favourites' },
              { value: 'instrumental', label: 'Instrumental' },
              { value: 'vocal', label: 'Vocals' },
            ]}
            value={filter}
            onChange={(value) => setFilter(value as Filter)}
            size="sm"
          />
        </div>
      </header>

      <div className="panel flex flex-wrap items-center gap-2 p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-haze-500" />
          <input
            className="input pl-8"
            placeholder="Search songs…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search songs"
          />
        </div>
        <select
          className="input w-auto"
          value={sort}
          onChange={(event) => setSort(event.target.value as typeof sort)}
          aria-label="Sort songs"
        >
          <option value="recent">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="title">Title A–Z</option>
          <option value="duration">Longest</option>
          <option value="plays">Most played</option>
        </select>
        <div className="flex rounded-full border border-white/10 p-0.5">
          <IconButton
            label="Grid view"
            onClick={() => setView('grid')}
            className={view === 'grid' ? 'bg-white/10 text-haze-100' : ''}
          >
            <LayoutGrid size={15} />
          </IconButton>
          <IconButton
            label="List view"
            onClick={() => setView('list')}
            className={view === 'list' ? 'bg-white/10 text-haze-100' : ''}
          >
            <List size={15} />
          </IconButton>
        </div>
        <button
          type="button"
          className="btn-ghost text-xs"
          onClick={() => {
            if (!items.length) return
            player.playQueue(items, 0)
            push(`Playing ${items.length} tracks`, 'info')
          }}
          disabled={!items.length}
        >
          <Play size={13} /> Play all
        </button>
      </div>

      {loading ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {Array.from({ length: 8 }).map((_, index) => (
            <div key={index} className="panel p-3">
              <Skeleton className="h-40 w-full" />
              <Skeleton className="mt-3 h-3 w-2/3" />
              <Skeleton className="mt-2 h-3 w-1/2" />
            </div>
          ))}
        </div>
      ) : !items.length ? (
        <EmptyState
          icon={<Music2 size={22} />}
          title={search ? 'No songs match that search' : 'Your library is empty'}
          description={
            search
              ? 'Try a shorter query, or clear the filters.'
              : 'Generated songs are saved here with their prompt, lyrics and settings so you can revisit them.'
          }
          action={
            <Link to="/create" className="btn-primary">
              <Music2 size={15} /> Generate a song
            </Link>
          }
        />
      ) : view === 'grid' ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
          {items.map((track) => (
            <TrackCard
              key={track.id}
              track={track}
              queue={items}
              onChanged={(updated) =>
                setItems((list) => list.map((item) => (item.id === updated.id ? updated : item)))
              }
              onDeleted={(id) => setItems((list) => list.filter((item) => item.id !== id))}
            />
          ))}
        </div>
      ) : (
        <div className="panel divide-y divide-white/5 overflow-hidden">
          <div className="grid grid-cols-[auto_1fr_auto] gap-3 px-4 py-2 text-[10px] uppercase tracking-wider text-haze-600 md:grid-cols-[auto_1fr_120px_90px_110px_auto]">
            <span>#</span>
            <span>Title</span>
            <span className="hidden md:block">Model</span>
            <span className="hidden md:block">Length</span>
            <span className="hidden md:block">Created</span>
            <span className="text-right">Actions</span>
          </div>
          {items.map((track, index) => (
            <div
              key={track.id}
              className="grid grid-cols-[auto_1fr_auto] items-center gap-3 px-4 py-2 hover:bg-white/[0.03] md:grid-cols-[auto_1fr_120px_90px_110px_auto]"
            >
              <span className="w-5 text-center font-mono text-[11px] text-haze-600">{index + 1}</span>
              <div className="flex min-w-0 items-center gap-3">
                <button
                  type="button"
                  onClick={() =>
                    player.current?.id === track.id ? player.toggle() : player.playTrack(track, items)
                  }
                  aria-label={`Play ${track.title}`}
                  className="relative shrink-0"
                >
                  <Artwork src={track.artwork_url} alt={track.title} seed={track.id} size="sm" />
                  <span className="absolute inset-0 flex items-center justify-center rounded-lg bg-black/50 opacity-0 transition-opacity hover:opacity-100">
                    <Play size={14} className="text-white" />
                  </span>
                </button>
                <div className="min-w-0">
                  <p className="truncate text-sm text-haze-100">{track.title}</p>
                  <p className="truncate text-[11px] text-haze-500">
                    {track.prompt || track.genres.join(', ') || 'No prompt'}
                  </p>
                </div>
              </div>
              <span className="hidden truncate text-[11px] text-haze-500 md:block">
                {track.model_id}
              </span>
              <span className="hidden font-mono text-[11px] text-haze-400 md:block">
                {formatTime(track.duration)}
              </span>
              <span className="hidden text-[11px] text-haze-500 md:block">
                {formatDate(track.created_at)}
              </span>
              <div className="flex items-center justify-end gap-0.5">
                <IconButton
                  label={track.favorite ? 'Unfavourite' : 'Favourite'}
                  onClick={() => toggleFavorite(track.id, track.favorite)}
                  className={track.favorite ? 'text-ember-400' : ''}
                >
                  <Heart size={14} fill={track.favorite ? 'currentColor' : 'none'} />
                </IconButton>
                <a
                  href={api.downloadUrl(track.id)}
                  download
                  aria-label={`Download ${track.title}`}
                  title={`Download · ${formatBytes(track.file_size)}`}
                  className="inline-flex h-9 w-9 items-center justify-center rounded-full text-haze-500 hover:bg-white/10 hover:text-haze-100"
                >
                  <Download size={14} />
                </a>
                <IconButton label="Delete track" onClick={() => setPendingDelete(track.id)}>
                  <Trash2 size={14} />
                </IconButton>
              </div>
            </div>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Delete this track?"
        description="The audio file, artwork and metadata will be removed from this computer."
        onConfirm={remove}
        onCancel={() => setPendingDelete(null)}
        busy={busy}
      />
    </div>
  )
}
