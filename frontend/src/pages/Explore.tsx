import { Compass, Filter, Heart, Music2, Play, Shuffle, Sparkles } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import TrackCard from '../components/TrackCard'
import { Chip, EmptyState, SectionHeading, Skeleton } from '../components/primitives'
import { formatDurationLong } from '../lib/format'
import { useDebounced, useTracksQuery } from '../lib/hooks'
import { usePlayer } from '../lib/player'
import { GENRES } from '../lib/presets'

export default function Explore() {
  const player = usePlayer()
  const [search, setSearch] = useState('')
  const [genre, setGenre] = useState('')
  const [instrumental, setInstrumental] = useState<boolean | undefined>(undefined)
  const [favoritesOnly, setFavoritesOnly] = useState(false)
  const debounced = useDebounced(search, 300)

  const { items, total, loading, setItems } = useTracksQuery({
    search: debounced,
    sort: 'plays',
    limit: 120,
    instrumental: instrumental === undefined ? undefined : instrumental,
    favorite: favoritesOnly ? true : undefined,
  })

  const filtered = useMemo(() => {
    if (!genre) return items
    return items.filter((track) => track.genres.some((item) => item === genre))
  }, [items, genre])

  const totalDuration = filtered.reduce((sum, track) => sum + track.duration, 0)

  const shufflePlay = () => {
    if (!filtered.length) return
    const shuffled = [...filtered].sort(() => Math.random() - 0.5)
    player.playQueue(shuffled, 0)
  }

  const playAll = () => {
    if (filtered.length) player.playQueue(filtered, 0)
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-haze-100">
            <Compass size={22} className="text-aurora-300" /> Explore local
          </h1>
          <p className="mt-1 text-sm text-haze-400">
            Everything here was generated on this machine. Filter it like a record collection.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" className="btn-ghost text-xs" onClick={playAll} disabled={!filtered.length}>
            <Play size={13} /> Play all
          </button>
          <button
            type="button"
            className="btn-ghost text-xs"
            onClick={shufflePlay}
            disabled={!filtered.length}
          >
            <Shuffle size={13} /> Shuffle
          </button>
        </div>
      </header>

      <div className="panel p-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <input
            className="input max-w-xs"
            placeholder="Search titles, prompts, lyrics…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search library"
          />
          <div className="flex items-center gap-1.5 text-[11px] text-haze-500">
            <Filter size={12} /> {total} tracks · {formatDurationLong(totalDuration)}
          </div>
          <div className="ml-auto flex flex-wrap gap-1.5">
            <Chip
              active={favoritesOnly}
              onClick={() => setFavoritesOnly((value) => !value)}
            >
              <Heart size={11} /> Favourites
            </Chip>
            <Chip
              active={instrumental === true}
              onClick={() => setInstrumental(instrumental === true ? undefined : true)}
            >
              <Music2 size={11} /> Instrumental
            </Chip>
            <Chip
              active={instrumental === false}
              onClick={() => setInstrumental(instrumental === false ? undefined : false)}
            >
              With vocals
            </Chip>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap gap-1">
          <Chip active={!genre} onClick={() => setGenre('')}>
            All genres
          </Chip>
          {GENRES.map((item) => (
            <Chip key={item} active={genre === item} onClick={() => setGenre(genre === item ? '' : item)}>
              {item}
            </Chip>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {Array.from({ length: 8 }).map((_, index) => (
            <div key={index} className="panel p-3">
              <Skeleton className="h-40 w-full" />
              <Skeleton className="mt-3 h-3 w-2/3" />
            </div>
          ))}
        </div>
      ) : filtered.length ? (
        <>
          <SectionHeading
            title={genre ? `${genre} in your library` : 'Most played'}
            subtitle={`${filtered.length} tracks with audio already on disk`}
          />
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
            {filtered.map((track) => (
              <TrackCard
                key={track.id}
                track={track}
                queue={filtered}
                onChanged={(updated) =>
                  setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)))
                }
                onDeleted={(id) => setItems((current) => current.filter((item) => item.id !== id))}
              />
            ))}
          </div>
        </>
      ) : (
        <EmptyState
          icon={<Sparkles size={22} />}
          title={search || genre ? 'Nothing matches those filters' : 'Your local collection is empty'}
          description={
            search || genre
              ? 'Try a different genre or clear the search. Model outputs appear here as soon as they finish.'
              : 'Generate a few songs and this page becomes a browsable record shelf — filtered by genre, mood and vocal style.'
          }
          action={
            <Link to="/create" className="btn-primary">
              <Sparkles size={15} /> Create something
            </Link>
          }
        />
      )}
    </div>
  )
}
