import {
  CheckCircle2,
  Cpu,
  FolderOpen,
  HardDrive,
  Info,
  PackagePlus,
  RefreshCw,
  Save,
  ShieldCheck,
  WifiOff,
  XCircle,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Modal, SectionHeading, Spinner, Toggle } from '../components/primitives'
import StorageCleanup from '../components/StorageCleanup'
import { api } from '../lib/api'
import { formatBytes } from '../lib/format'
import { useToast } from '../lib/toast'
import type { AppSettings, HardwareInfo, InstallStatus, RuntimeRecipe } from '../lib/types'

const MODELS_PATHS = ['auto', 'cpu', 'cuda', 'rocm', 'mps', 'xpu']

export default function Settings() {
  const { push } = useToast()
  const [settings, setSettings] = useState<AppSettings | null>(null)
  const [hardware, setHardware] = useState<HardwareInfo | null>(null)
  const [storage, setStorage] = useState<Record<string, unknown> | null>(null)
  const [values, setValues] = useState<Record<string, unknown>>({})
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [browseOpen, setBrowseOpen] = useState(false)
  const [browsePath, setBrowsePath] = useState('')
  const [folders, setFolders] = useState<{ name: string; path: string; free_gb?: number }[]>([])
  const [runtimes, setRuntimes] = useState<RuntimeRecipe[]>([])
  const [install, setInstall] = useState<InstallStatus | null>(null)
  const [installing, setInstalling] = useState<string | null>(null)

  const loadRuntimes = () => {
    api
      .runtimes()
      .then((payload) => {
        setRuntimes(payload.runtimes)
        setInstall(payload.install)
      })
      .catch(() => undefined)
  }

  const installRuntime = async (backend: string) => {
    setInstalling(backend)
    try {
      setInstall(await api.installRuntime(backend))
    } catch (error) {
      setInstalling(null)
      push(error instanceof Error ? error.message : 'Could not start the install', 'error')
    }
  }

  // Poll while pip/ git runs, then report the real outcome and refresh the list.
  useEffect(() => {
    if (install?.status !== 'running') return undefined
    const timer = setInterval(async () => {
      try {
        const status = await api.installStatus()
        setInstall(status)
        if (status.status === 'running') return
        clearInterval(timer)
        setInstalling(null)
        push(status.message, status.status === 'succeeded' ? 'success' : 'error')
        loadRuntimes()
        api.hardware().then(setHardware).catch(() => undefined)
      } catch {
        clearInterval(timer)
        setInstalling(null)
      }
    }, 1500)
    return () => clearInterval(timer)
  }, [install?.status])

  const load = () => {
    api
      .settings()
      .then((value) => {
        setSettings(value)
        setValues(value.values)
        setDirty(false)
      })
      .catch((error) => push(error instanceof Error ? error.message : 'Cannot load settings', 'error'))
    api.hardware().then(setHardware).catch(() => undefined)
    api.storage().then(setStorage).catch(() => undefined)
    loadRuntimes()
  }

  useEffect(load, [])

  const set = (key: string, value: unknown) => {
    setValues((current) => ({ ...current, [key]: value }))
    setDirty(true)
  }

  const save = async () => {
    setSaving(true)
    try {
      const result = await api.updateSettings(values)
      setValues(result.values)
      setDirty(false)
      result.warnings.forEach((warning) => push(warning, 'info'))
      push('Settings saved', 'success')
      load()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not save settings', 'error')
    } finally {
      setSaving(false)
    }
  }

  const browse = async (path: string) => {
    try {
      const entries = await api.folders(path)
      setFolders(entries)
      setBrowsePath(path)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Cannot read folder', 'error')
    }
  }

  if (!settings) {
    return (
      <div className="flex items-center gap-2 text-sm text-haze-400">
        <Spinner /> Loading settings…
      </div>
    )
  }

  const stringValue = (key: string, fallback = '') => String(values[key] ?? fallback)
  const boolValue = (key: string, fallback = false) => Boolean(values[key] ?? fallback)
  const numberValue = (key: string, fallback = 0) => Number(values[key] ?? fallback)

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="display">Settings</h1>
          <p className="mt-1 text-sm text-haze-400">
            Everything is stored on this computer. No account, no telemetry.
          </p>
        </div>
        <div className="flex gap-2">
          {dirty ? (
            <button type="button" className="btn-quiet text-xs" onClick={load}>
              Discard
            </button>
          ) : null}
          <button
            type="button"
            className="btn-primary text-sm"
            onClick={save}
            disabled={saving || !dirty}
          >
            {saving ? <Spinner size={14} /> : <Save size={14} />} Save changes
          </button>
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Storage */}
        <section className="panel p-4">
          <SectionHeading title="Storage" subtitle="Where weights and generated audio live." />
          <div className="space-y-3">
            <div>
              <span className="label">
                <HardDrive size={11} /> Data folder
              </span>
              <p className="truncate rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 font-mono text-[11px] text-haze-400">
                {settings.values.data_dir as string}
              </p>
              <p className="mt-1 text-[10px] text-haze-500">
                Database, audio, artwork, lyrics and logs. Set with LOCALSONG_DATA_DIR in .env.
              </p>
            </div>
            <div>
              <label className="label" htmlFor="models-dir">
                <FolderOpen size={11} /> Model folder
              </label>
              <div className="flex gap-2">
                <input
                  id="models-dir"
                  className="input font-mono text-xs"
                  value={stringValue('models_dir')}
                  onChange={(event) => set('models_dir', event.target.value)}
                />
                <button
                  type="button"
                  className="btn-ghost shrink-0 text-xs"
                  onClick={() => {
                    setBrowseOpen(true)
                    void browse('')
                  }}
                >
                  Browse
                </button>
              </div>
              <p className="mt-1 text-[10px] text-haze-500">
                Existing models are not moved automatically when this changes.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 font-mono text-[10px] uppercase tracking-[0.06em] text-haze-500">
              <span>Free: {String(storage?.free_gb ?? '—')} GB</span>
              <span>Models: {formatBytes(Number(storage?.models_bytes ?? 0))}</span>
              <span>Music: {formatBytes(Number(storage?.music_bytes ?? 0))}</span>
            </div>
            <StorageCleanup onCleared={load} />
          </div>
        </section>

        {/* Audio */}
        <section className="panel p-4">
          <SectionHeading title="Audio" subtitle="Applies to newly generated tracks." />
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="format">
                Output format
              </label>
              <select
                id="format"
                className="input"
                value={stringValue('output_format', 'wav')}
                onChange={(event) => set('output_format', event.target.value)}
              >
                <option value="wav">WAV (lossless)</option>
                <option value="flac">FLAC (lossless, smaller)</option>
                <option value="mp3">MP3 (320 kbps)</option>
              </select>
            </div>
            <div>
              <label className="label" htmlFor="sample-rate">
                Sample rate
              </label>
              <select
                id="sample-rate"
                className="input"
                value={String(numberValue('sample_rate', 48000))}
                onChange={(event) => set('sample_rate', Number(event.target.value))}
              >
                <option value="48000">48 000 Hz</option>
                <option value="44100">44 100 Hz</option>
                <option value="32000">32 000 Hz</option>
              </select>
            </div>
          </div>
          <Toggle
            checked={boolValue('normalize_output')}
            onChange={(value) => set('normalize_output', value)}
            label="Normalise loudness to -14 LUFS"
            description="Off by default: the model's original render is preserved byte-for-byte."
          />
          <Toggle
            checked={boolValue('autoplay')}
            onChange={(value) => set('autoplay', value)}
            label="Autoplay finished songs"
            description="Start playback as soon as a generation completes."
          />
        </section>

        {/* Compute */}
        <section className="panel p-4">
          <SectionHeading title="Compute" subtitle="Device and threading for inference." />
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="device">
                Device
              </label>
              <select
                id="device"
                className="input"
                value={stringValue('device', 'auto')}
                onChange={(event) => set('device', event.target.value)}
              >
                {MODELS_PATHS.map((device) => {
                  const supported =
                    device === 'auto' ||
                    device === 'cpu' ||
                    hardware?.acceleration_backends.includes(device)
                  return (
                    <option key={device} value={device} disabled={!supported}>
                      {device.toUpperCase()}
                      {supported ? '' : ' (unavailable)'}
                    </option>
                  )
                })}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="profile">
                Default quality profile
              </label>
              <select
                id="profile"
                className="input"
                value={stringValue('quality_profile', 'balanced')}
                onChange={(event) => set('quality_profile', event.target.value)}
              >
                <option value="high">High quality</option>
                <option value="balanced">Balanced</option>
                <option value="low_memory">Low memory</option>
              </select>
            </div>
            <div>
              <label className="label" htmlFor="threads">
                CPU threads (0 = auto)
              </label>
              <input
                id="threads"
                type="number"
                min={0}
                max={256}
                className="input"
                value={numberValue('cpu_threads')}
                onChange={(event) => set('cpu_threads', Number(event.target.value))}
              />
            </div>
            <div>
              <label className="label" htmlFor="workers">
                Parallel jobs
              </label>
              <input
                id="workers"
                type="number"
                min={1}
                max={4}
                className="input"
                value={numberValue('max_concurrent_jobs', 1)}
                onChange={(event) => set('max_concurrent_jobs', Number(event.target.value))}
              />
              <p className="mt-1 text-[10px] text-haze-500">Changing this needs a restart.</p>
            </div>
          </div>
        </section>

        {/* Offline */}
        <section className="panel p-4">
          <SectionHeading title="Offline & privacy" subtitle="The network is only used for downloads." />
          <div className="space-y-2 text-xs text-haze-400">
            <p className="flex items-start gap-2">
              <WifiOff size={14} className="mt-0.5 shrink-0 text-pine" />
              {settings.env.offline
                ? 'Offline enforcement is on: Hugging Face and Transformers are locked to local files, and inference cannot reach the internet.'
                : 'Offline enforcement is off (LOCALSONG_OFFLINE=0). Model loading may contact the network.'}
            </p>
            <p className="flex items-start gap-2">
              <ShieldCheck size={14} className="mt-0.5 shrink-0 text-pine" />
              Prompts, lyrics and audio never leave this computer. There is no analytics or
              telemetry.
            </p>
            <p className="flex items-start gap-2">
              <Info size={14} className="mt-0.5 shrink-0 text-sky-300" />
              Downloads: {settings.env.allow_downloads ? 'enabled' : 'disabled'} ·
              source: {stringValue('download_source', 'huggingface')}
            </p>
          </div>
          <div className="mt-3">
            <label className="label" htmlFor="llm-model">
              Lyrics LLM (GGUF, optional)
            </label>
            <input
              id="llm-model"
              className="input font-mono text-xs"
              value={stringValue('llm_model')}
              onChange={(event) => set('llm_model', event.target.value)}
              placeholder="D:\\LocalSong\\models\\llm\\qwen2.5-3b-instruct-q4_k_m.gguf"
            />
            <p className="mt-1 text-[10px] text-haze-500">
              Only used by the Lyrics Studio. Leave empty to write by hand.
            </p>
          </div>
        </section>

        {/* Appearance */}
        <section className="panel p-4">
          <SectionHeading title="Appearance" />
          <div>
            <label className="label" htmlFor="appearance">
              Theme
            </label>
            <select
              id="appearance"
              className="input"
              value={stringValue('appearance', 'dark')}
              onChange={(event) => set('appearance', event.target.value)}
            >
              <option value="dark">Deep space</option>
              <option value="midnight">Midnight blue</option>
            </select>
          </div>
          <Toggle
            checked={boolValue('reduce_motion')}
            onChange={(value) => set('reduce_motion', value)}
            label="Reduce motion"
            description="Disables drifting gradients and pulse animations."
          />
        </section>

        {/* Hardware */}
        <section className="panel p-4">
          <div className="flex items-center justify-between">
            <SectionHeading title="Hardware" />
            <button
              type="button"
              className="btn-quiet text-xs"
              onClick={() =>
                api
                  .refreshHardware()
                  .then((value) => {
                    setHardware(value)
                    push('Hardware re-detected', 'success')
                  })
                  .catch(() => push('Could not refresh hardware', 'error'))
              }
            >
              <RefreshCw size={13} /> Refresh
            </button>
          </div>
          {hardware ? (
            <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px]">
              <dt className="text-haze-500">CPU</dt>
              <dd className="text-right text-haze-200">{hardware.cpu_name}</dd>
              <dt className="text-haze-500">Cores</dt>
              <dd className="text-right text-haze-200">
                {hardware.physical_cores} physical / {hardware.logical_cores} logical
              </dd>
              <dt className="text-haze-500">RAM</dt>
              <dd className="text-right text-haze-200">
                {hardware.ram_available_gb} of {hardware.ram_total_gb} GB free
              </dd>
              <dt className="text-haze-500">GPU</dt>
              <dd className="text-right text-haze-200">
                {hardware.gpus.length
                  ? hardware.gpus.map((gpu) => `${gpu.name} (${gpu.vram_gb} GB)`).join(', ')
                  : 'None detected — CPU inference'}
              </dd>
              <dt className="text-haze-500">Backends</dt>
              <dd className="text-right text-haze-200">{hardware.acceleration_backends.join(', ')}</dd>
              <dt className="text-haze-500">PyTorch</dt>
              <dd className="flex items-center justify-end gap-1 text-haze-200">
                {hardware.torch_installed ? (
                  <>
                    <CheckCircle2 size={11} className="text-pine" /> {hardware.torch_version}
                  </>
                ) : (
                  <>
                    <XCircle size={11} className="text-clay" /> not installed
                  </>
                )}
              </dd>
              <dt className="text-haze-500">FFmpeg</dt>
              <dd className="flex items-center justify-end gap-1 text-haze-200">
                {hardware.ffmpeg_available ? (
                  <>
                    <CheckCircle2 size={11} className="text-pine" /> available
                  </>
                ) : (
                  <>
                    <XCircle size={11} className="text-clay" /> missing
                  </>
                )}
              </dd>
              {hardware.disks.map((disk) => (
                <div key={disk.path} className="col-span-2 flex justify-between text-[11px]">
                  <dt className="text-haze-500">Disk {disk.path}</dt>
                  <dd className="text-haze-200">
                    {disk.free_gb} GB free of {disk.total_gb} GB
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <Spinner />
          )}
        </section>
      </div>

      <section className="panel p-4">
        <SectionHeading title="Backend packages" subtitle="What the model runtimes need." />
        <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {Object.entries(settings.env.packages).map(([name, present]) => (
            <div
              key={name}
              className="flex items-center justify-between rounded-lg border border-ink-700 bg-ink-900 px-2.5 py-1.5 text-[11px]"
            >
              <span className="flex items-center gap-1.5 text-haze-300">
                <Cpu size={11} /> {name}
              </span>
              {present ? (
                <CheckCircle2 size={12} className="text-pine" />
              ) : (
                <XCircle size={12} className="text-haze-600" />
              )}
            </div>
          ))}
        </div>
        <div className="mt-4 space-y-2">
          {runtimes.map((recipe) => (
            <div
              key={recipe.backend}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2"
            >
              <div className="min-w-0">
                <p className="flex items-center gap-1.5 text-[12px] text-haze-200">
                  <Cpu size={11} /> {recipe.label}
                </p>
                <p className="text-[11px] leading-relaxed text-haze-500">{recipe.description}</p>
              </div>
              {recipe.installed ? (
                <span className="flex items-center gap-1 text-[11px] text-pine">
                  <CheckCircle2 size={12} /> installed
                </span>
              ) : (
                <button
                  type="button"
                  className="btn-ghost text-xs"
                  onClick={() => installRuntime(recipe.backend)}
                  disabled={installing !== null || install?.status === 'running'}
                >
                  {installing === recipe.backend ? <Spinner size={13} /> : <PackagePlus size={13} />}{' '}
                  Install
                </button>
              )}
            </div>
          ))}
        </div>

        {install && install.status !== 'idle' ? (
          <div className="mt-3 rounded-lg border border-ink-700 bg-ink-950 p-2.5">
            <p className="text-[11px] text-haze-300">
              {install.status === 'running' ? `Installing ${install.label}…` : install.message}
            </p>
            {install.lines.length ? (
              <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap font-mono text-[10px] leading-relaxed text-haze-500">
                {install.lines.slice(-12).join('\n')}
              </pre>
            ) : null}
          </div>
        ) : null}

        <p className="mt-3 text-[11px] leading-relaxed text-haze-500">
          Install runs inside LocalSong's own Python and needs internet once; model weights are
          never fetched here. LocalSong is version{' '}
          {settings.env.offline ? 'offline-first' : 'network-enabled'}.
        </p>
      </section>

      <Modal
        open={browseOpen}
        onClose={() => setBrowseOpen(false)}
        title="Choose a model folder"
        description="Pick an existing folder or type a path. The folder must be writable with at least 2 GB free."
        footer={
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              if (browsePath) set('models_dir', browsePath)
              setBrowseOpen(false)
            }}
            disabled={!browsePath}
          >
            Use this folder
          </button>
        }
      >
        <div className="space-y-2">
          <p className="truncate font-mono text-[11px] text-haze-400">{browsePath || 'Drives'}</p>
          {browsePath ? (
            <button
              type="button"
              className="text-[11px] text-sky"
              onClick={() => void browse(browsePath.replace(/[\\/][^\\/]+$/, ''))}
            >
              ↑ Up one level
            </button>
          ) : null}
          <div className="max-h-64 overflow-y-auto rounded-lg border border-ink-700">
            {folders.map((folder) => (
              <button
                key={folder.path}
                type="button"
                onClick={() => void browse(folder.path)}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-xs text-haze-300 hover:bg-ink-900"
              >
                <span className="truncate">{folder.name}</span>
                {folder.free_gb ? (
                  <span className="text-[10px] text-haze-600">{folder.free_gb} GB</span>
                ) : null}
              </button>
            ))}
            {!folders.length ? (
              <p className="px-3 py-4 text-center text-[11px] text-haze-600">No sub-folders</p>
            ) : null}
          </div>
        </div>
      </Modal>
    </div>
  )
}
