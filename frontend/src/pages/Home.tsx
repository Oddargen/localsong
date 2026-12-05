import {
  ArrowRight,
  Cpu,
  Disc3,
  Heart,
  Mic2,
  Music2,
  Play,
  Sparkles,
  Wand2,
} from 'lucide-react'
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
    <div className="space-y-8">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-[1.6rem] border border-white/5 bg-ink-850/70 p-6 md:p-9">
        <div
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 animate-drift rounded-full opacity-40 blur-3xl"
          style={{ background: 'radial-gradient(circle, #7c4dff 0%, transparent 70%)' }}
        />
        <div className="relative">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] text-haze-300">
            <Wand2 size={12} className="text-aurora-300" />
            Everything runs on this computer
          </span>
          <h1 className="mt-4 max-w-2xl text-3xl font-semibold leading-tight tracking-tight text-haze-100 md:text-4xl">
            Make a song that has never existed.
          </h1>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-haze-400">
            Describe it, or bring your own lyrics. LocalSong runs open-weight music models on your
            machine — no account, no upload, no cloud bill.
          </p>

          <div className="mt-6 flex flex-col gap-2 md:flex-row">
            <div className="relative flex-1">
              <input
                className="input h-12 pr-3 text-sm"
                placeholder="An emotional cinematic pop song with powerful female vocals…"
                value={prompt}
                onChange={(event) => setPrompt(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') void quickGenerate()
                }}
                aria-label="Describe the music you want"
              />
            </div>
            <button
              type="button"
              className="btn-primary h-12 shrink-0 px-6"
              onClick={quickGenerate}
              disabled={submitting || !defaultModel}
            >
              {submitting ? <Spinner size={16} /> : <Sparkles size={16} />}
              Generate
            </button>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            {PROMPT_EXAMPLES.slice(0, 3).map((example) => (
              <button
                key={example}
                type="button"
                onClick={() => setPrompt(example)}
                className="chip max-w-full truncate text-[11px]"
                title={example}
              >
                {example.split(' ').slice(0, 5).join(' ')}…
              </button>
            ))}
            <Link to="/create" className="chip text-[11px] text-aurora-300">
              Open studio <ArrowRight size={11} />
            </Link>
          </div>

          {defaultModel ? (
            <p className="mt-4 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-haze-500">
              <Cpu size={12} />
              {defaultModel.spec.display_name}
              <span className="text-haze-600">·</span>
              {defaultModel.compatibility === 'ready'
                ? 'ready'
                : defaultModel.compatibility_reason}
            </p>
          ) : modelsLoading ? null : (
            <div className="mt-5 flex flex-wrap items-center gap-3 rounded-xl border border-amber-400/25 bg-amber-400/5 px-4 py-3 text-sm text-amber-200">
              <Cpu size={16} />
              <span>No music model installed yet.</span>
              <Link to="/models" className="btn-ghost px-3 py-1 text-xs">
                Install a model
              </Link>
            </div>
          )}
        </div>
      </section>

      {/* Stats */}
      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          { label: 'Songs', value: stats.tracks, icon: Music2 },
          { label: 'Total audio', value: formatDurationLong(stats.duration), icon: Disc3 },
          { label: 'Favourites', value: stats.favorites, icon: Heart },
          { label: 'Models installed', value: installed.length, icon: Cpu },
        ].map(({ label, value, icon: Icon }) => (
          <div key={label} className="panel-flat px-4 py-3">
            <div className="flex items-center gap-2 text-[11px] uppercase tracking-wider text-haze-500">
              <Icon size={12} /> {label}
            </div>
            <p className="mt-1.5 text-xl font-semibold text-haze-100">{value}</p>
          </div>
        ))}
      </section>

      {/* Jobs */}
      {runningJobs.length || activeJob ? (
        <section>
          <SectionHeading title="Generation status" />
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
      <section>
        <SectionHeading
          title="Recently generated"
          subtitle="Your newest renders, straight from the local models."
          action={
            <Link to="/library" className="btn-quiet text-xs">
              All songs <ArrowRight size={13} />
            </Link>
          }
        />
        {loadingLibrary ? (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <div key={index} className="panel p-3">
                <Skeleton className="h-40 w-full" />
                <Skeleton className="mt-3 h-3 w-3/4" />
                <Skeleton className="mt-2 h-3 w-1/2" />
              </div>
            ))}
          </div>
        ) : recent.length ? (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {recent.slice(0, 4).map((track) => (
              <TrackCard
                key={track.id}
                track={track}
                queue={recent}
                onChanged={(updated) =>
                  setRecent((current) =>
                    current.map((item) => (item.id === updated.id ? updated : item)),
                  )
                }
                onDeleted={(id) => setRecent((current) => current.filter((item) => item.id !== id))}
              />
            ))}
          </div>
        ) : (
          <EmptyState
            icon={<Mic2 size={22} />}
            title="Nothing generated yet"
            description="Your first song is one prompt away. Pick an installed model and describe what you want to hear."
            action={
              <Link to="/create" className="btn-primary">
                <Sparkles size={15} /> Open the studio
              </Link>
            }
          />
        )}
      </section>

      {/* Favorites + models */}
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <section>
          <SectionHeading
            title="Favourites"
            action={
              <Link to="/library?filter=favorites" className="btn-quiet text-xs">
                View all
              </Link>
            }
          />
          {favorites.length ? (
            <div className="space-y-1.5">
              {favorites.map((track) => (
                <button
                  key={track.id}
                  type="button"
                  onClick={() => player.playTrack(track, favorites)}
                  className="group flex w-full items-center gap-3 rounded-xl border border-white/5 bg-ink-850/50 px-3 py-2 text-left transition-colors hover:border-white/15 hover:bg-white/5"
                >
                  <Artwork src={track.artwork_url} alt={track.title} seed={track.id} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-haze-100">{track.title}</p>
                    <p className="truncate text-[11px] text-haze-500">
                      {track.model_id} · {track.audio_format.toUpperCase()}
                    </p>
                  </div>
                  <Play size={15} className="text-haze-500 group-hover:text-aurora-300" />
                </button>
              ))}
            </div>
          ) : (
            <p className="rounded-xl border border-dashed border-white/10 px-4 py-8 text-center text-sm text-haze-500">
              Tap the heart on a track to keep it here.
            </p>
          )}
        </section>

        <section>
          <SectionHeading
            title="Installed models"
            action={
              <Link to="/models" className="btn-quiet text-xs">
                Manage
              </Link>
            }
          />
          {installed.length ? (
            <div className="space-y-1.5">
              {installed.slice(0, 4).map((model) => (
                <div
                  key={model.spec.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-white/5 bg-ink-850/50 px-3 py-2"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-haze-200">
                      {model.spec.display_name}
                    </p>
                    <p className="truncate text-[11px] text-haze-500">
                      {model.spec.family_label}
                      {model.loaded ? ' · loaded' : ''}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] ${
                      model.compatibility === 'ready'
                        ? 'bg-emerald-500/10 text-emerald-300'
                        : 'bg-amber-400/10 text-amber-300'
                    }`}
                    title={model.compatibility_reason}
                  >
                    {model.compatibility === 'ready' ? 'ready' : model.compatibility}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="rounded-xl border border-dashed border-white/10 px-4 py-8 text-center text-sm text-haze-500">
              {models.length
                ? 'Nothing installed yet.'
                : 'Model catalogue unavailable — is the backend running?'}
            </p>
          )}
          <button
            type="button"
            className="btn-ghost mt-3 w-full text-xs"
            onClick={() => navigate('/models')}
          >
            <Cpu size={13} /> Model manager
          </button>
        </section>
      </div>
    </div>
  )
}
