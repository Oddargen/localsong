import {
  AlertTriangle,
  ChevronDown,
  ClipboardPaste,
  Cpu,
  FileAudio,
  Info,
  Mic2,
  Music4,
  Play,
  Plus,
  RefreshCw,
  Sparkles,
  Wand2,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import Artwork from '../components/Artwork'
import JobMonitor, { isJobActive } from '../components/JobMonitor'
import { Chip, Segmented, Skeleton, Spinner, Toggle } from '../components/primitives'
import { api } from '../lib/api'
import { formatBytes, formatTime } from '../lib/format'
import { notifyTracksChanged, useJob, useModels } from '../lib/hooks'
import { usePlayer } from '../lib/player'
import {
  GENRES,
  KEYS,
  LANGUAGES,
  MODE_INFO,
  MOODS,
  PROMPT_EXAMPLES,
  SONG_SECTIONS,
  VOCAL_GENDERS,
  VOCAL_STYLES,
} from '../lib/presets'
import { useToast } from '../lib/toast'
import type { GenerationMode, GenerationPayload, Job, QualityProfile, Track } from '../lib/types'

const DRAFT_KEY = 'localsong.draft'

interface Draft {
  mode: GenerationMode
  modelId: string
  profile: QualityProfile
  prompt: string
  lyrics: string
  title: string
  genres: string[]
  moods: string[]
  instruments: string
  bpm: string
  keyScale: string
  language: string
  vocalStyle: string
  vocalGender: string
  duration: number
  instrumental: boolean
}

const EMPTY_DRAFT: Draft = {
  mode: 'simple',
  modelId: '',
  profile: 'balanced',
  prompt: '',
  lyrics: '',
  title: '',
  genres: [],
  moods: [],
  instruments: '',
  bpm: '',
  keyScale: '',
  language: 'en',
  vocalStyle: '',
  vocalGender: '',
  duration: 30,
  instrumental: false,
}

export default function Create() {
  const { models, installed, ready, loading, reload } = useModels()
  const { push } = useToast()
  const player = usePlayer()
  const navigate = useNavigate()
  const location = useLocation()
  const lyricsRef = useRef<HTMLTextAreaElement>(null)

  const [draft, setDraft] = useState<Draft>(() => {
    try {
      const stored = window.localStorage.getItem(DRAFT_KEY)
      if (stored) return { ...EMPTY_DRAFT, ...(JSON.parse(stored) as Partial<Draft>) }
    } catch {
      /* ignore corrupt drafts */
    }
    return EMPTY_DRAFT
  })
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const [advanced, setAdvanced] = useState({
    steps: '',
    guidance: '',
    temperature: '',
    topK: '',
    topP: '',
    batch: '',
    seed: '',
    precision: 'auto' as 'auto' | 'fp32' | 'fp16' | 'bf16',
    threads: '',
    offload: false,
    quantize: false,
    repaintStart: '',
    repaintEnd: '',
    coverStrength: '0.7',
  })
  const [sources, setSources] = useState<Track[]>([])
  const [sourceTrackId, setSourceTrackId] = useState('')
  const [uploadId, setUploadId] = useState('')
  const [uploadName, setUploadName] = useState('')
  const [uploading, setUploading] = useState(false)
  const [jobId, setJobId] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [finishedTrack, setFinishedTrack] = useState<Track | null>(null)
  const job = useJob(jobId)

  const selected = useMemo(
    () => models.find((model) => model.spec.id === draft.modelId) ?? null,
    [models, draft.modelId],
  )
  const caps = selected?.spec.capabilities ?? []
  const can = (capability: string) => caps.includes(capability)

  // Pick a sensible model once the catalogue arrives.
  useEffect(() => {
    if (draft.modelId || loading || !models.length) return
    const best =
      [...ready].sort((a, b) => b.spec.quality_rank - a.spec.quality_rank)[0] ??
      installed[0] ??
      null
    setDraft((current) => ({ ...current, modelId: best?.spec.id ?? models[0].spec.id }))
  }, [loading, models, ready, installed, draft.modelId])

  useEffect(() => {
    api
      .tracks({ sort: 'recent', limit: 60 })
      .then((page) => setSources(page.items))
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify(draft))
  }, [draft])

  // "Reuse settings" from a library card.
  useEffect(() => {
    const track = (location.state as { fromTrack?: Track } | null)?.fromTrack
    if (!track) return
    setDraft((current) => ({
      ...current,
      mode: 'custom',
      modelId: track.model_id || current.modelId,
      prompt: track.prompt,
      lyrics: track.lyrics,
      title: track.title,
      genres: track.genres,
      moods: track.moods,
      instruments: track.instruments,
      bpm: track.bpm ? String(track.bpm) : '',
      keyScale: track.key_scale,
      language: track.language,
      vocalStyle: track.vocal_style,
      vocalGender: track.vocal_gender,
      instrumental: track.instrumental,
      duration: Math.max(10, Math.round(track.duration)),
    }))
    setAdvanced((current) => ({ ...current, seed: track.seed ? String(track.seed) : '' }))
    navigate('/create', { replace: true, state: null })
  }, [location.state, navigate])

  useEffect(() => {
    if (!job || isJobActive(job)) return
    notifyTracksChanged()
    if (job.status === 'completed' && job.track_id) {
      api
        .track(job.track_id)
        .then((track) => {
          setFinishedTrack(track)
          push('Song generated', 'success')
        })
        .catch(() => undefined)
      api.tracks({ sort: 'recent', limit: 60 }).then((page) => setSources(page.items)).catch(() => undefined)
    }
    if (job.status === 'failed') push(job.error || 'Generation failed', 'error')
  }, [job?.status, job?.track_id])

  const update = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((current) => ({ ...current, [key]: value }))

  const toggleIn = (key: 'genres' | 'moods', value: string) =>
    setDraft((current) => ({
      ...current,
      [key]: current[key].includes(value)
        ? current[key].filter((item) => item !== value)
        : [...current[key], value],
    }))

  const insertSection = (section: string) => {
    setDraft((current) => {
      const body = current.lyrics.trimEnd()
      const next = body ? `${body}\n\n${section}\n` : `${section}\n`
      return { ...current, lyrics: next }
    })
    requestAnimationFrame(() => {
      const element = lyricsRef.current
      if (element) {
        element.focus()
        element.selectionStart = element.value.length
        element.selectionEnd = element.value.length
      }
    })
  }

  const handleUpload = async (file: File) => {
    setUploading(true)
    try {
      const result = await api.upload(file)
      setUploadId(result.id)
      setUploadName(result.filename)
      push(`Uploaded ${result.filename} (${formatTime(result.duration)})`, 'success')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Upload failed', 'error')
    } finally {
      setUploading(false)
    }
  }

  const modes = (Object.keys(MODE_INFO) as GenerationMode[]).filter((mode) => {
    if (mode === 'continue') return can('continuation')
    if (mode === 'variation') return can('variation')
    if (mode === 'cover') return can('cover')
    return true
  })

  const effectiveMode: GenerationMode = modes.includes(draft.mode) ? draft.mode : 'simple'
  const needsSource = ['continue', 'variation', 'cover'].includes(effectiveMode)
  const instrumentalEffective =
    draft.instrumental || effectiveMode === 'instrumental' || !can('lyrics')

  const validation = (() => {
    if (!selected) return 'Choose a model.'
    if (!selected.installed) return 'That model is not installed yet.'
    if (selected.compatibility !== 'ready') return selected.compatibility_reason
    if (effectiveMode === 'simple' && !draft.prompt.trim()) return 'Describe the music you want.'
    if (effectiveMode === 'custom' && !instrumentalEffective && !draft.lyrics.trim())
      return 'Custom mode needs lyrics, or switch on instrumental.'
    if (needsSource && !sourceTrackId && !uploadId)
      return 'Choose an existing track (or upload audio for a cover).'
    if (effectiveMode === 'custom' && !can('lyrics') && !instrumentalEffective)
      return `${selected.spec.display_name} cannot sing. Turn on instrumental mode.`
    if (!can('duration_control') && draft.duration > 30)
      return `${selected.spec.display_name} only generates up to 30 seconds per run.`
    return null
  })()

  const generate = async () => {
    if (!selected || validation) {
      if (validation) push(validation, 'error')
      return
    }
    setSubmitting(true)
    setFinishedTrack(null)
    const payload: GenerationPayload = {
      mode: effectiveMode,
      model_id: selected.spec.id,
      profile: draft.profile,
      title: draft.title,
      prompt: draft.prompt,
      lyrics: instrumentalEffective ? '' : draft.lyrics,
      negative_prompt: '',
      genres: draft.genres,
      moods: draft.moods,
      instruments: draft.instruments,
      bpm: draft.bpm ? Number(draft.bpm) : null,
      key_scale: draft.keyScale,
      language: draft.language,
      vocal_style: draft.vocalStyle,
      vocal_gender: draft.vocalGender,
      duration: draft.duration,
      instrumental: instrumentalEffective,
      source_track_id: sourceTrackId || null,
      source_upload_id: uploadId || null,
      seed: advanced.seed ? Number(advanced.seed) : null,
      advanced: {
        steps: advanced.steps ? Number(advanced.steps) : null,
        guidance_scale: advanced.guidance ? Number(advanced.guidance) : null,
        temperature: advanced.temperature ? Number(advanced.temperature) : null,
        top_k: advanced.topK ? Number(advanced.topK) : null,
        top_p: advanced.topP ? Number(advanced.topP) : null,
        batch_size: advanced.batch ? Number(advanced.batch) : 1,
        seed: advanced.seed ? Number(advanced.seed) : null,
        precision: advanced.precision,
        cpu_threads: advanced.threads ? Number(advanced.threads) : null,
        gpu_offload: advanced.offload,
        quantize: advanced.quantize,
        repaint_start: advanced.repaintStart ? Number(advanced.repaintStart) : null,
        repaint_end: advanced.repaintEnd ? Number(advanced.repaintEnd) : null,
        cover_strength: advanced.coverStrength ? Number(advanced.coverStrength) : null,
      },
    }

    try {
      const created: Job = await api.generate(payload)
      setJobId(created.id)
      push('Queued — watch the progress below', 'info')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not start generation', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const grouped = useMemo(() => {
    const groups = new Map<string, typeof models>()
    models.forEach((model) => {
      const key = model.spec.family_label
      groups.set(key, [...(groups.get(key) ?? []), model])
    })
    return [...groups.entries()]
  }, [models])

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-haze-100">Create</h1>
          <p className="mt-1 text-sm text-haze-400">
            One request, real local inference. Nothing leaves this machine.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Segmented
            options={[
              { value: 'high', label: 'High' },
              { value: 'balanced', label: 'Balanced' },
              { value: 'low_memory', label: 'Low memory' },
            ]}
            value={draft.profile}
            onChange={(value) => update('profile', value as QualityProfile)}
            size="sm"
          />
          <Link to="/lyrics" className="btn-ghost text-xs">
            <Mic2 size={13} /> Lyrics studio
          </Link>
        </div>
      </header>

      <div className="grid gap-5 xl:grid-cols-[1.55fr_1fr]">
        {/* Left: the composer */}
        <div className="space-y-4">
          <div className="panel p-4">
            <div className="flex flex-wrap gap-1.5">
              {modes.map((mode) => (
                <Chip key={mode} active={effectiveMode === mode} onClick={() => update('mode', mode)}>
                  {MODE_INFO[mode].title}
                </Chip>
              ))}
            </div>
            <p className="mt-2 text-xs text-haze-500">{MODE_INFO[effectiveMode].blurb}</p>

            <div className="mt-4">
              <label className="label" htmlFor="prompt">
                <Wand2 size={11} /> Style prompt
              </label>
              <textarea
                id="prompt"
                className="input min-h-[92px] resize-y"
                placeholder="An emotional cinematic pop song with powerful female vocals, orchestral strings and a dramatic chorus."
                value={draft.prompt}
                onChange={(event) => update('prompt', event.target.value)}
              />
              <div className="mt-1.5 flex flex-wrap gap-1">
                {PROMPT_EXAMPLES.map((example, index) => (
                  <button
                    key={index}
                    type="button"
                    className="chip text-[10px]"
                    title={example}
                    onClick={() => update('prompt', example)}
                  >
                    {['Cinematic pop', 'Lo-fi', 'Synthwave', 'Acoustic folk', 'Trailer'][index]}
                  </button>
                ))}
              </div>
            </div>

            {needsSource ? (
              <div className="mt-4 rounded-xl border border-white/5 bg-ink-900/50 p-3">
                <label className="label" htmlFor="source-track">
                  <FileAudio size={11} /> Source audio
                </label>
                <select
                  id="source-track"
                  className="input"
                  value={sourceTrackId}
                  onChange={(event) => {
                    setSourceTrackId(event.target.value)
                    if (event.target.value) setUploadId('')
                  }}
                >
                  <option value="">Select a track from your library…</option>
                  {sources.map((track) => (
                    <option key={track.id} value={track.id}>
                      {track.title} · {formatTime(track.duration)}
                    </option>
                  ))}
                </select>
                <div className="mt-2 flex items-center gap-2">
                  <label className="btn-ghost cursor-pointer text-xs">
                    {uploading ? <Spinner size={13} /> : <Plus size={13} />}
                    Upload audio
                    <input
                      type="file"
                      accept=".wav,.mp3,.flac,.ogg,.m4a,.aac,.aiff"
                      className="hidden"
                      onChange={(event) => {
                        const file = event.target.files?.[0]
                        if (file) void handleUpload(file)
                        event.target.value = ''
                      }}
                    />
                  </label>
                  {uploadName ? (
                    <span className="truncate text-[11px] text-haze-400">{uploadName}</span>
                  ) : null}
                </div>
              </div>
            ) : null}

            <div className="mt-4">
              <div className="flex items-center justify-between">
                <label className="label mb-0" htmlFor="lyrics">
                  <Music4 size={11} /> Lyrics
                </label>
                <span className="text-[10px] text-haze-600">
                  {instrumentalEffective ? 'instrumental — lyrics ignored' : `${draft.lyrics.length} chars`}
                </span>
              </div>
              <textarea
                id="lyrics"
                ref={lyricsRef}
                className="input mt-1.5 min-h-[170px] resize-y font-mono text-[13px] leading-relaxed"
                placeholder={'[Verse 1]\nWrite your lines here…\n\n[Chorus]\nOr leave empty for an instrumental.'}
                value={draft.lyrics}
                onChange={(event) => update('lyrics', event.target.value)}
                disabled={instrumentalEffective}
              />
              <div className="mt-1.5 flex flex-wrap gap-1">
                {SONG_SECTIONS.map((section) => (
                  <button
                    key={section}
                    type="button"
                    className="chip text-[10px]"
                    onClick={() => insertSection(section)}
                    disabled={instrumentalEffective}
                  >
                    {section.replace(/[[\]]/g, '')}
                  </button>
                ))}
              </div>
              {!can('lyrics') ? (
                <p className="mt-2 flex items-start gap-1.5 text-[11px] text-amber-300">
                  <Info size={12} className="mt-0.5 shrink-0" />
                  {selected?.spec.display_name ?? 'This model'} generates instrumentals only, so
                  lyrics are disabled. Use ACE-Step or HeartMuLa for sung lyrics.
                </p>
              ) : null}
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div>
                <label className="label" htmlFor="title">
                  Title
                </label>
                <input
                  id="title"
                  className="input"
                  placeholder="Optional"
                  value={draft.title}
                  onChange={(event) => update('title', event.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="duration">
                  Duration
                </label>
                <div className="flex items-center gap-2">
                  <input
                    id="duration"
                    type="range"
                    min={5}
                    max={can('duration_control') ? 240 : 30}
                    step={5}
                    value={draft.duration}
                    onChange={(event) => update('duration', Number(event.target.value))}
                    className="w-full accent-aurora-400"
                    disabled={!can('duration_control')}
                  />
                  <span className="w-12 shrink-0 text-right font-mono text-xs text-haze-300">
                    {draft.duration}s
                  </span>
                </div>
              </div>
              <div>
                <label className="label" htmlFor="bpm">
                  BPM
                </label>
                <input
                  id="bpm"
                  type="number"
                  min={30}
                  max={300}
                  className="input"
                  placeholder="auto"
                  value={draft.bpm}
                  onChange={(event) => update('bpm', event.target.value)}
                  disabled={!can('bpm')}
                />
              </div>
              <div>
                <label className="label" htmlFor="key">
                  Key
                </label>
                <select
                  id="key"
                  className="input"
                  value={draft.keyScale}
                  onChange={(event) => update('keyScale', event.target.value)}
                  disabled={!can('key')}
                >
                  {KEYS.map((key) => (
                    <option key={key || 'auto'} value={key}>
                      {key || 'Auto'}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="language">
                  Language
                </label>
                <select
                  id="language"
                  className="input"
                  value={draft.language}
                  onChange={(event) => update('language', event.target.value)}
                  disabled={!can('multilingual')}
                >
                  {LANGUAGES.map((language) => (
                    <option key={language.value} value={language.value}>
                      {language.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="vocal">
                  Vocal
                </label>
                <select
                  id="vocal"
                  className="input"
                  value={draft.vocalGender}
                  onChange={(event) => update('vocalGender', event.target.value)}
                  disabled={!can('vocals') || instrumentalEffective}
                >
                  {VOCAL_GENDERS.map((gender) => (
                    <option key={gender.value || 'any'} value={gender.value}>
                      {gender.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="mt-3">
              <label className="label" htmlFor="vocal-style">
                Vocal style
              </label>
              <input
                id="vocal-style"
                className="input"
                placeholder="whispered, powerful belt, rap flow…"
                value={draft.vocalStyle}
                onChange={(event) => update('vocalStyle', event.target.value)}
                disabled={!can('vocals') || instrumentalEffective}
                list="vocal-styles"
              />
              <datalist id="vocal-styles">
                {VOCAL_STYLES.map((style) => (
                  <option key={style} value={style} />
                ))}
              </datalist>
            </div>

            <div className="mt-3">
              <label className="label" htmlFor="instruments">
                Instruments
              </label>
              <input
                id="instruments"
                className="input"
                placeholder="e.g. warm Rhodes, muted trumpet, brushed drums"
                value={draft.instruments}
                onChange={(event) => update('instruments', event.target.value)}
              />
            </div>

            <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-white/5 pt-4">
              <button
                type="button"
                className="btn-primary"
                onClick={generate}
                disabled={submitting || Boolean(validation) || Boolean(job && isJobActive(job))}
              >
                {submitting ? <Spinner size={15} /> : <Sparkles size={15} />}
                {job && isJobActive(job) ? 'Generating…' : 'Generate'}
              </button>
              <Toggle
                checked={draft.instrumental}
                onChange={(value) => update('instrumental', value)}
                label="Instrumental"
              />
              <button
                type="button"
                className="btn-quiet ml-auto text-xs"
                onClick={() => {
                  setDraft({ ...EMPTY_DRAFT, modelId: draft.modelId, profile: draft.profile })
                  setAdvanced((current) => ({ ...current, seed: '' }))
                }}
              >
                Clear
              </button>
            </div>
            {validation ? (
              <p className="mt-2 flex items-start gap-1.5 text-[11px] text-haze-500">
                <Info size={12} className="mt-0.5 shrink-0" /> {validation}
              </p>
            ) : null}
          </div>

          {/* Advanced */}
          <div className="panel p-4">
            <button
              type="button"
              className="flex w-full items-center justify-between text-left"
              onClick={() => setAdvancedOpen((value) => !value)}
              aria-expanded={advancedOpen}
            >
              <span className="flex items-center gap-2 text-sm font-medium text-haze-200">
                <Cpu size={14} /> Advanced inference
              </span>
              <ChevronDown
                size={16}
                className={`text-haze-500 transition-transform ${advancedOpen ? 'rotate-180' : ''}`}
              />
            </button>

            {advancedOpen ? (
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
                <Field
                  label="Steps"
                  value={advanced.steps}
                  onChange={(value) => setAdvanced({ ...advanced, steps: value })}
                  placeholder="model default"
                  disabled={!can('text2music')}
                  hint={selected?.spec.family === 'musicgen' ? 'token window driven' : undefined}
                />
                <Field
                  label="Guidance"
                  value={advanced.guidance}
                  onChange={(value) => setAdvanced({ ...advanced, guidance: value })}
                  placeholder="model default"
                />
                <Field
                  label="Temperature"
                  value={advanced.temperature}
                  onChange={(value) => setAdvanced({ ...advanced, temperature: value })}
                  placeholder="model default"
                />
                <Field
                  label="Top-k"
                  value={advanced.topK}
                  onChange={(value) => setAdvanced({ ...advanced, topK: value })}
                  placeholder="off"
                />
                <Field
                  label="Top-p"
                  value={advanced.topP}
                  onChange={(value) => setAdvanced({ ...advanced, topP: value })}
                  placeholder="0.9"
                />
                <Field
                  label="Seed"
                  value={advanced.seed}
                  onChange={(value) => setAdvanced({ ...advanced, seed: value })}
                  placeholder="random"
                />
                <Field
                  label="Batch"
                  value={advanced.batch}
                  onChange={(value) => setAdvanced({ ...advanced, batch: value })}
                  placeholder="1"
                  disabled={!can('batch')}
                />
                <Field
                  label="CPU threads"
                  value={advanced.threads}
                  onChange={(value) => setAdvanced({ ...advanced, threads: value })}
                  placeholder="auto"
                />
                <div>
                  <label className="label" htmlFor="precision">
                    Precision
                  </label>
                  <select
                    id="precision"
                    className="input"
                    value={advanced.precision}
                    onChange={(event) =>
                      setAdvanced({ ...advanced, precision: event.target.value as typeof advanced.precision })
                    }
                  >
                    <option value="auto">Auto</option>
                    <option value="fp32">FP32</option>
                    <option value="fp16">FP16</option>
                    <option value="bf16">BF16</option>
                  </select>
                </div>

                {effectiveMode === 'cover' ? (
                  <Field
                    label="Cover strength"
                    value={advanced.coverStrength}
                    onChange={(value) => setAdvanced({ ...advanced, coverStrength: value })}
                    placeholder="0.7"
                  />
                ) : null}
                {effectiveMode === 'variation' && can('repaint') ? (
                  <>
                    <Field
                      label="Repaint start"
                      value={advanced.repaintStart}
                      onChange={(value) => setAdvanced({ ...advanced, repaintStart: value })}
                      placeholder="seconds"
                    />
                    <Field
                      label="Repaint end"
                      value={advanced.repaintEnd}
                      onChange={(value) => setAdvanced({ ...advanced, repaintEnd: value })}
                      placeholder="end"
                    />
                  </>
                ) : null}

                <div className="col-span-2 sm:col-span-3">
                  <Toggle
                    checked={advanced.offload}
                    onChange={(value) => setAdvanced({ ...advanced, offload: value })}
                    label="Offload model layers to CPU"
                    description="Frees VRAM at the cost of speed. Useful when the GPU is nearly full."
                  />
                  <Toggle
                    checked={advanced.quantize}
                    onChange={(value) => setAdvanced({ ...advanced, quantize: value })}
                    label="Use quantized weights"
                    description={
                      selected?.spec.supports_quantization
                        ? 'Requires the quantized checkpoint to be installed.'
                        : 'This checkpoint has no quantized inference path.'
                    }
                    disabled={!selected?.spec.supports_quantization}
                  />
                </div>
              </div>
            ) : null}
          </div>

          {/* Job + result */}
          {job ? (
            <div className="space-y-2">
              <JobMonitor job={job} />
              {job.log_tail && job.status === 'failed' ? (
                <details className="panel-flat px-3 py-2 text-xs text-haze-400">
                  <summary className="cursor-pointer text-haze-300">Generation log</summary>
                  <pre className="mt-2 max-h-52 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-haze-500">
                    {job.log_tail}
                  </pre>
                </details>
              ) : null}
            </div>
          ) : null}

          {finishedTrack ? (
            <div className="panel flex items-center gap-3 p-3">
              <Artwork
                src={finishedTrack.artwork_url}
                alt={finishedTrack.title}
                seed={finishedTrack.id}
                size="md"
              />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-haze-100">{finishedTrack.title}</p>
                <p className="text-[11px] text-haze-500">
                  {formatTime(finishedTrack.duration)} · {finishedTrack.model_id} ·{' '}
                  {finishedTrack.audio_format.toUpperCase()}
                </p>
              </div>
              <button
                type="button"
                className="btn-primary text-xs"
                onClick={() => player.playTrack(finishedTrack, [finishedTrack])}
              >
                <Play size={13} /> Play
              </button>
              <button
                type="button"
                className="btn-ghost text-xs"
                onClick={() => {
                  setJobId(null)
                  setFinishedTrack(null)
                  void reload()
                }}
              >
                <RefreshCw size={13} /> New
              </button>
            </div>
          ) : null}
        </div>

        {/* Right: model + metadata */}
        <div className="space-y-4">
          <div className="panel p-4">
            <label className="label" htmlFor="model-select">
              <Cpu size={11} /> Model
            </label>
            {loading ? (
              <Skeleton className="h-10 w-full" />
            ) : (
              <select
                id="model-select"
                className="input"
                value={draft.modelId}
                onChange={(event) => update('modelId', event.target.value)}
              >
                {grouped.map(([family, list]) => (
                  <optgroup key={family} label={family}>
                    {list.map((model) => (
                      <option key={model.spec.id} value={model.spec.id}>
                        {model.spec.display_name}
                        {model.installed
                          ? model.compatibility === 'ready'
                            ? ''
                            : ' — hardware limited'
                          : ' — not installed'}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            )}

            {selected ? (
              <div className="mt-3 space-y-2 text-xs">
                <p className="leading-relaxed text-haze-400">{selected.spec.description}</p>
                <div className="flex flex-wrap gap-1">
                  {selected.spec.capabilities.slice(0, 10).map((capability) => (
                    <span
                      key={capability}
                      className="rounded-full bg-white/5 px-2 py-0.5 text-[10px] text-haze-400"
                    >
                      {capability.replace(/_/g, ' ')}
                    </span>
                  ))}
                </div>
                <dl className="grid grid-cols-2 gap-x-2 gap-y-1 pt-1 text-[11px] text-haze-500">
                  <dt>Size</dt>
                  <dd className="text-right text-haze-300">
                    {selected.installed
                      ? formatBytes(selected.size_bytes)
                      : `${selected.spec.approx_size_gb} GB`}
                  </dd>
                  <dt>Licence</dt>
                  <dd className="text-right text-haze-300">{selected.spec.license}</dd>
                  <dt>Min VRAM</dt>
                  <dd className="text-right text-haze-300">{selected.spec.min_vram_gb} GB</dd>
                  <dt>Min RAM</dt>
                  <dd className="text-right text-haze-300">{selected.spec.min_ram_gb} GB</dd>
                  <dt>CPU</dt>
                  <dd className="text-right text-haze-300">
                    {selected.spec.cpu_supported ? 'supported' : 'GPU only'}
                  </dd>
                </dl>
                {selected.spec.license_note ? (
                  <p className="rounded-lg border border-amber-400/20 bg-amber-400/5 px-2 py-1.5 text-[10px] leading-relaxed text-amber-200/90">
                    {selected.spec.license_note}
                  </p>
                ) : null}
                {selected.compatibility !== 'ready' ? (
                  <p className="flex items-start gap-1.5 rounded-lg border border-ember-500/25 bg-ember-500/5 px-2 py-1.5 text-[11px] leading-relaxed text-ember-400">
                    <AlertTriangle size={12} className="mt-0.5 shrink-0" />
                    {selected.compatibility_reason}
                  </p>
                ) : null}
                {!selected.installed ? (
                  <Link to="/models" className="btn-ghost w-full text-xs">
                    Install this model
                  </Link>
                ) : null}
              </div>
            ) : null}
          </div>

          <div className="panel p-4">
            <div className="flex items-center justify-between">
              <label className="label mb-0">
                <Music4 size={11} /> Genres
              </label>
              <span className="text-[10px] text-haze-600">{draft.genres.length} selected</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {GENRES.map((genre) => (
                <Chip
                  key={genre}
                  active={draft.genres.includes(genre)}
                  onClick={() => toggleIn('genres', genre)}
                >
                  {genre}
                </Chip>
              ))}
            </div>

            <div className="mt-4 flex items-center justify-between">
              <label className="label mb-0">Moods</label>
              <span className="text-[10px] text-haze-600">{draft.moods.length} selected</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {MOODS.map((mood) => (
                <Chip
                  key={mood}
                  active={draft.moods.includes(mood)}
                  onClick={() => toggleIn('moods', mood)}
                >
                  {mood}
                </Chip>
              ))}
            </div>
          </div>

          <div className="panel-flat p-4 text-[11px] leading-relaxed text-haze-500">
            <p className="mb-1 flex items-center gap-1.5 font-medium text-haze-300">
              <ClipboardPaste size={12} /> How the controls map
            </p>
            Every control here is forwarded to the model's official inference API. Controls a
            checkpoint does not implement are disabled rather than silently dropped, and the
            request is rejected if it asks for something unsupported.
          </div>
        </div>
      </div>
    </div>
  )
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  disabled,
  hint,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  disabled?: boolean
  hint?: string
}) {
  const id = `field-${label.toLowerCase().replace(/\s+/g, '-')}`
  return (
    <div>
      <label className="label" htmlFor={id} title={hint}>
        {label}
      </label>
      <input
        id={id}
        className="input"
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
      />
    </div>
  )
}
