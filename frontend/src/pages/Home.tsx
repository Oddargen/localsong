import { ArrowRight, Cpu, Disc3, Heart, Mic2, Music2, Play, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import Artwork from '../components/Artwork'
import JobMonitor, { isJobActive } from '../components/JobMonitor'
import { EmptyState, SectionHeading, Skeleton, Spinner } from '../components/primitives'
import TrackCard from '../components/TrackCard'
import { api } from '../lib/api'
import { formatDurationLong } from '../lib/format'
import { notifyTracksChanged, useJob, useModels } from '../lib/hooks'
import { usePlayer } from '../lib/player'
import { PROMPT_EXAMPLES } from '../lib/presets'
import { useToast } from '../lib/toast'
import type { Job, Track } from '../lib/types'

export default function Home() {
  const { installed, ready, loaded, models, loading: modelsLoading } = useModels()
  const player = usePlayer()
  const { push } = useToast()
  const navigate = useNavigate()

  const [recent, setRecent] = useState<Track[]>([])
  const [favorites, setFavorites] = useState<Track[]>([])
  const [stats, setStats] = useState({ tracks: 0, duration: 0, favorites: 0, bytes: 0 })
  const [jobs, setJobs] = useState<Job[]>([])
  const [prompt, setPrompt] = useState('')
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [loadingLibrary, setLoadingLibrary] = useState(true)

  const activeJob = useJob(activeJobId)
  const defaultModel = useMemo(() => {
    if (loaded) return loaded
    const bestReady = [...ready].sort((a, b) => b.spec.quality_rank - a.spec.quality_rank)[0]
    return bestReady ?? installed[0] ?? null
  }, [loaded, ready, installed])

  const loadLibrary = async () => {
    try {
      const [recentPage, favoritePage, stat] = await Promise.all([
        api.tracks({ sort: 'recent', limit: 8 }),
        api.tracks({ favorite: true, limit: 4, sort: 'recent' }),
        api.trackStats(),
      ])
      setRecent(recentPage.items)
      setFavorites(favoritePage.items)
      setStats(stat)
    } catch {
      /* the banner already explains a dead backend */
    } finally {
      setLoadingLibrary(false)
    }
  }

  useEffect(() => {
    void loadLibrary()
    api
      .jobs(6)
      .then(setJobs)
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    if (!activeJob || isJobActive(activeJob)) return
    notifyTracksChanged()
    void loadLibrary()
    api.jobs(6).then(setJobs).catch(() => undefined)
    if (activeJob.status === 'completed' && activeJob.track_id) {
      push('Song ready', 'success')
      api
        .track(activeJob.track_id)
        .then((track) => player.playTrack(track, [track]))
        .catch(() => undefined)
    }
    if (activeJob.status === 'failed') {
      push(activeJob.error || 'Generation failed', 'error')
    }
  }, [activeJob?.status, activeJob?.track_id])

  const quickGenerate = async () => {
    if (!defaultModel) {
      push('Install a model first — open the Models page.', 'error')
      return
    }
    if (!prompt.trim()) {
      push('Describe the song you want first.', 'error')
      return
    }
    setSubmitting(true)
    try {
      const job = await api.generate({
        mode: 'simple',
        model_id: defaultModel.spec.id,
        profile: defaultModel.spec.quality_rank > 90 && defaultModel.compatibility === 'ready' ? 'high' : 'balanced',
        title: '',
        prompt: prompt.trim(),
        lyrics: '',
        negative_prompt: '',
        genres: [],
        moods: [],
        instruments: '',
        bpm: null,
        key_scale: '',
        language: 'en',
        vocal_style: '',
        vocal_gender: '',
        duration: 30,
        instrumental: false,
        advanced: {
          steps: null,
          guidance_scale: null,
          temperature: null,
          top_k: null,
          top_p: null,
          batch_size: 1,
          seed: null,
          precision: 'auto',
          cpu_threads: null,
          gpu_offload: null,
          quantize: false,
          repaint_start: null,
          repaint_end: null,
          cover_strength: null,
        },
      })
      setActiveJobId(job.id)
      setJobs((current) => [job, ...current].slice(0, 6))
      push('Generation queued', 'info')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not start generation', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const runningJobs = jobs.filter(isJobActive)

  return (
    <div className="space-y-16">
      {/* Hero */}
      <section className="rise">
        <p className="eyebrow">Local · offline · on this machine</p>
        <h1 className="display mt-5 max-w-2xl">
          Make a song that has
          <br className="hidden sm:block" /> never existed.
        </h1>
        <p className="mt-4 max-w-lg text-[14px] leading-relaxed text-haze-400">
          Describe it, or bring your own lyrics. LocalSong runs open-weight music models on this
          computer. No account, no upload, no cloud bill.
        </p>

        <div className="mt-8 flex flex-col gap-2 sm:flex-row">
          <input
            className="input h-11 flex-1"
            placeholder="An emotional cinematic pop song with powerful female vocals…"
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') void quickGenerate()
            }}
            aria-label="Describe the music you want"
          />
          <button
            type="button"
            className="btn-primary h-11 shrink-0 px-5"
            onClick={quickGenerate}
            disabled={submitting || !defaultModel}
          >
            {submitting ? <Spinner size={14} /> : <Sparkles size={14} strokeWidth={1.75} />}
            Generate
          </button>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          {PROMPT_EXAMPLES.slice(0, 3).map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => setPrompt(example)}
              className="chip max-w-full truncate"
              title={example}
            >
              {example.split(' ').slice(0, 5).join(' ')}…
            </button>
          ))}
          <Link to="/create" className="chip text-haze-200">
            Open studio <ArrowRight size={11} strokeWidth={1.75} />
          </Link>
        </div>

        {defaultModel ? (
          <p className="mt-6 flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[10px] uppercase tracking-[0.08em] text-haze-500">
            <Cpu size={11} strokeWidth={1.75} />
            {defaultModel.spec.display_name}
            <span className="text-ink-500">/</span>
            {defaultModel.compatibility === 'ready' ? 'ready' : defaultModel.compatibility_reason}
          </p>
        ) : modelsLoading ? null : (
          <div className="mt-6 flex flex-wrap items-center gap-3 rounded-md border border-ochre-soft bg-ochre-soft px-4 py-3 text-[13px] text-ochre">
            <Cpu size={15} strokeWidth={1.75} />
            <span>No music model installed yet.</span>
            <Link to="/models" className="btn-ghost ml-auto px-3 py-1 text-[12px]">
              Install a model
            </Link>
          </div>
        )}
      </section>

      {/* Stats */}
      <section className="grid grid-cols-2 gap-px overflow-hidden rounded-xl2 border border-ink-700 bg-ink-700 md:grid-cols-4">
        {[
          { label: 'Songs', value: stats.tracks, icon: Music2 },
          { label: 'Total audio', value: formatDurationLong(stats.duration), icon: Disc3 },
          { label: 'Favourites', value: stats.favorites, icon: Heart },
          { label: 'Models', value: installed.length, icon: Cpu },
        ].map(({ label, value, icon: Icon }) => (
          <div key={label} className="bg-white px-5 py-5">
            <p className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.12em] text-haze-500">
              <Icon size={11} strokeWidth={1.75} /> {label}
            </p>
            <p className="mt-2 font-serif text-[26px] leading-none tracking-[-0.02em] text-haze-100">
              {value}
            </p>
          </div>
        ))}
      </section>

      {/* Jobs */}
      {runningJobs.length || activeJob ? (
        <section className="rise">
          <SectionHeading title="Generation status" subtitle="Live from the local engine." />
          <div className="space-y-2">
            {activeJob ? <JobMonitor job={activeJob} /> : null}
            {runningJobs
              .filter((job) => job.id !== activeJob?.id)
              .map((job) => (
                <JobMonitor key={job.id} job={job} compact />
              ))}
          </div>
        </section>
      ) : null}

      {/* Recently generated */}
      <section className="rise">
        <SectionHeading
          title="Recently generated"
          subtitle="Your newest renders, straight from the local models."
          action={
            <Link to="/library" className="btn-quiet px-2 py-1 text-[12px]">
              All songs <ArrowRight size={12} strokeWidth={1.75} />
            </Link>
          }
        />
        {loadingLibrary ? (
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <div key={index}>
                <Skeleton className="h-40 w-full" />
                <Skeleton className="mt-3 h-3 w-3/4" />
              </div>
            ))}
          </div>
        ) : recent.length ? (
          <div className="stagger grid grid-cols-2 gap-4 md:grid-cols-4">
            {recent.slice(0, 4).map((track, index) => (
              <div key={track.id} style={{ ['--index' as string]: index }}>
                <TrackCard
                  track={track}
                  queue={recent}
                  onChanged={(updated) =>
                    setRecent((current) =>
                      current.map((item) => (item.id === updated.id ? updated : item)),
                    )
                  }
                  onDeleted={(id) => setRecent((current) => current.filter((item) => item.id !== id))}
                />
              </div>
            ))}
          </div>
        ) : (
          <EmptyState
            icon={<Mic2 size={18} strokeWidth={1.5} />}
            title="Nothing generated yet"
            description="Your first song is one prompt away. Pick an installed model and describe what you want to hear."
            action={
              <Link to="/create" className="btn-primary">
                <Sparkles size={14} strokeWidth={1.75} /> Open the studio
              </Link>
            }
          />
        )}
      </section>

      {/* Favourites + models */}
      <div className="grid gap-12 lg:grid-cols-2">
        <section className="rise">
          <SectionHeading
            title="Favourites"
            action={
              <Link to="/library?filter=favorites" className="btn-quiet px-2 py-1 text-[12px]">
                View all
              </Link>
            }
          />
          {favorites.length ? (
            <div>
              {favorites.map((track) => (
                <button
                  key={track.id}
                  type="button"
                  onClick={() => player.playTrack(track, favorites)}
                  className="group flex w-full items-center gap-3 border-b border-ink-700 py-2.5 text-left transition-colors hover:bg-ink-900"
                >
                  <Artwork src={track.artwork_url} alt={track.title} seed={track.id} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[13px] text-haze-100">{track.title}</p>
                    <p className="truncate font-mono text-[10px] uppercase tracking-[0.06em] text-haze-500">
                      {track.model_id} · {track.audio_format.toUpperCase()}
                    </p>
                  </div>
                  <Play
                    size={14}
                    strokeWidth={1.75}
                    className="text-haze-500 transition-colors group-hover:text-haze-100"
                  />
                </button>
              ))}
            </div>
          ) : (
            <p className="border-t border-ink-700 py-8 text-[13px] text-haze-500">
              Tap the heart on a track to keep it here.
            </p>
          )}
        </section>

        <section className="rise">
          <SectionHeading
            title="Installed models"
            action={
              <Link to="/models" className="btn-quiet px-2 py-1 text-[12px]">
                Manage
              </Link>
            }
          />
          {installed.length ? (
            <div>
              {installed.slice(0, 4).map((model) => (
                <div
                  key={model.spec.id}
                  className="flex items-center justify-between gap-2 border-b border-ink-700 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[13px] text-haze-200">{model.spec.display_name}</p>
                    <p className="truncate font-mono text-[10px] uppercase tracking-[0.06em] text-haze-500">
                      {model.spec.family_label}
                      {model.loaded ? ' · loaded' : ''}
                    </p>
                  </div>
                  <span
                    className={`tag shrink-0 ${
                      model.compatibility === 'ready'
                        ? 'bg-pine-soft text-pine'
                        : 'bg-ochre-soft text-ochre'
                    }`}
                    title={model.compatibility_reason}
                  >
                    {model.compatibility === 'ready' ? 'ready' : model.compatibility}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="border-t border-ink-700 py-8 text-[13px] text-haze-500">
              {models.length
                ? 'Nothing installed yet.'
                : 'Model catalogue unavailable — is the backend running?'}
            </p>
          )}
          <button
            type="button"
            className="btn-ghost mt-4 w-full text-[12px]"
            onClick={() => navigate('/models')}
          >
            <Cpu size={13} strokeWidth={1.75} /> Model manager
          </button>
        </section>
      </div>
    </div>
  )
}
