import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  FolderInput,
  HardDrive,
  Loader2,
  PackagePlus,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import {
  ConfirmDialog,
  EmptyState,
  IconButton,
  Modal,
  SectionHeading,
  Skeleton,
  Spinner,
} from '../components/primitives'
import { api } from '../lib/api'
import { formatBytes } from '../lib/format'
import { useModels } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { DownloadTask, HardwareInfo, ModelRecord, QualityProfile } from '../lib/types'

const COMPAT_STYLES: Record<string, string> = {
  ready: 'bg-pine-soft text-pine border-emerald-500/20',
  gpu_required: 'bg-clay-soft text-clay border-ember-500/20',
  vram_low: 'bg-ochre-soft text-ochre border-ochre-soft',
  ram_low: 'bg-ochre-soft text-ochre border-ochre-soft',
  runtime_missing: 'bg-sky-500/10 text-sky-300 border-sky-500/20',
  adapter_missing: 'bg-ink-750 text-haze-400 border-ink-600',
  unknown: 'bg-ink-900 text-haze-400 border-ink-700',
}

const COMPAT_LABELS: Record<string, string> = {
  ready: 'Ready on this PC',
  gpu_required: 'Needs a GPU',
  vram_low: 'Insufficient VRAM',
  ram_low: 'Not enough RAM',
  runtime_missing: 'Runtime not installed',
  adapter_missing: 'Adapter not implemented',
  unknown: 'Unknown',
}

export default function Models() {
  const { models, installed, loading, reload } = useModels()
  const { push } = useToast()
  const [hardware, setHardware] = useState<HardwareInfo | null>(null)
  const [storage, setStorage] = useState<Record<string, unknown> | null>(null)
  const [downloads, setDownloads] = useState<DownloadTask[]>([])
  const [pendingDownload, setPendingDownload] = useState<ModelRecord | null>(null)
  const [pendingDelete, setPendingDelete] = useState<ModelRecord | null>(null)
  const [importOpen, setImportOpen] = useState(false)
  const [importModel, setImportModel] = useState<ModelRecord | null>(null)
  const [importPath, setImportPath] = useState('')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [installing, setInstalling] = useState<string | null>(null)
  const [profile, setProfile] = useState<QualityProfile>('balanced')
  const [browsePath, setBrowsePath] = useState('')
  const [folders, setFolders] = useState<{ name: string; path: string; free_gb?: number }[]>([])

  const refresh = () => {
    void reload()
    api.hardware().then(setHardware).catch(() => undefined)
    api.storage().then(setStorage).catch(() => undefined)
    api.downloads().then(setDownloads).catch(() => undefined)
  }

  useEffect(() => {
    refresh()
    const timer = window.setInterval(() => {
      api.downloads().then(setDownloads).catch(() => undefined)
    }, 2000)
    return () => window.clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const activeDownloads = downloads.filter((task) => ['running', 'queued', 'verifying'].includes(task.status))
  const freeGb = Number(storage?.free_gb ?? hardware?.disks?.[0]?.free_gb ?? 0)

  const loadModel = async (record: ModelRecord) => {
    setBusyId(record.spec.id)
    try {
      await api.loadModel(record.spec.id, profile)
      push(`${record.spec.display_name} loaded`, 'success')
      refresh()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not load model', 'error')
    } finally {
      setBusyId(null)
    }
  }

  const unload = async () => {
    try {
      await api.unloadModel()
      push('Model unloaded', 'success')
      refresh()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not unload', 'error')
    }
  }

  const startDownload = async () => {
    if (!pendingDownload) return
    try {
      const task = await api.downloadModel(pendingDownload.spec.id)
      setDownloads((current) => [task, ...current])
      setPendingDownload(null)
      push('Download started. You can pause or cancel it here.', 'info')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Download failed', 'error')
    }
  }

  const remove = async () => {
    if (!pendingDelete) return
    setBusyId(pendingDelete.spec.id)
    try {
      const result = await api.deleteModel(pendingDelete.spec.id)
      push(`Deleted ${pendingDelete.spec.display_name} (${formatBytes(result.freed_bytes)} freed)`, 'success')
      setPendingDelete(null)
      refresh()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Delete failed', 'error')
    } finally {
      setBusyId(null)
    }
  }

  // Installs the missing Python backend behind a model, without a terminal.
  const installRuntime = async (backend: string) => {
    setInstalling(backend)
    try {
      let status = await api.installRuntime(backend)
      const deadline = Date.now() + 20 * 60 * 1000
      while (status.status === 'running' && Date.now() < deadline) {
        await new Promise((resolve) => setTimeout(resolve, 2000))
        status = await api.installStatus()
      }
      push(status.message, status.status === 'succeeded' ? 'success' : 'error')
      refresh()
    } catch (error) {
      push(error instanceof Error ? error.message : 'Install failed', 'error')
    } finally {
      setInstalling(null)
    }
  }

  const verify = async (record: ModelRecord) => {
    setBusyId(record.spec.id)
    try {
      const result = await api.verifyModel(record.spec.id)
      push(result.message, result.ok ? 'success' : 'error')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Verification failed', 'error')
    } finally {
      setBusyId(null)
    }
  }

  const startImport = async () => {
    if (!importModel || !importPath.trim()) return
    try {
      await api.importModel(importModel.spec.id, importPath.trim())
      push('Import started — files are copied into the model folder', 'info')
      setImportOpen(false)
      window.setTimeout(refresh, 2500)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Import failed', 'error')
    }
  }

  const browse = async (path: string) => {
    try {
      const entries = await api.folders(path)
      setFolders(entries)
      setBrowsePath(path)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Cannot open folder', 'error')
    }
  }

  const available = useMemo(
    () => models.filter((model) => !model.installed),
    [models],
  )

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="display">Models</h1>
          <p className="mt-1 text-sm text-haze-400">
            Real open-weight checkpoints. Nothing is downloaded until you confirm the size.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="input w-auto text-xs"
            value={profile}
            onChange={(event) => setProfile(event.target.value as QualityProfile)}
            aria-label="Quality profile used when loading"
          >
            <option value="high">High quality</option>
            <option value="balanced">Balanced</option>
            <option value="low_memory">Low memory</option>
          </select>
          <button type="button" className="btn-ghost text-xs" onClick={refresh}>
            <RefreshCw size={13} /> Refresh
          </button>
          <button
            type="button"
            className="btn-ghost text-xs"
            onClick={() => {
              setImportModel(models[0] ?? null)
              setImportOpen(true)
              void browse('')
            }}
          >
            <FolderInput size={13} /> Import folder
          </button>
        </div>
      </header>

      {/* Storage + hardware strip */}
      <div className="grid gap-3 md:grid-cols-3">
        <div className="panel-flat flex items-center gap-3 px-4 py-3">
          <HardDrive size={18} className="text-sky" />
          <div className="min-w-0">
            <p className="text-[10px] uppercase tracking-wider text-haze-600">Model folder</p>
            <p className="truncate text-xs text-haze-300" title={String(storage?.models_dir ?? '')}>
              {String(storage?.models_dir ?? '—')}
            </p>
          </div>
        </div>
        <div className="panel-flat flex items-center gap-3 px-4 py-3">
          <Cpu size={18} className="text-glow-400" />
          <div className="min-w-0">
            <p className="text-[10px] uppercase tracking-wider text-haze-600">Free disk</p>
            <p className="truncate text-xs text-haze-300">{freeGb} GB available</p>
          </div>
        </div>
        <div className="panel-flat flex items-center gap-3 px-4 py-3">
          <ShieldCheck size={18} className="text-pine" />
          <div className="min-w-0">
            <p className="text-[10px] uppercase tracking-wider text-haze-600">Acceleration</p>
            <p className="truncate text-xs text-haze-300">
              {hardware
                ? `${hardware.recommended_device.toUpperCase()} · ${
                    hardware.gpus[0]?.name ?? 'CPU inference'
                  }`
                : 'Detecting…'}
            </p>
          </div>
        </div>
      </div>

      {/* Active downloads */}
      {activeDownloads.length ? (
        <section>
          <SectionHeading title="Downloads" subtitle="Resumable, with checksum verification after transfer." />
          <div className="space-y-2">
            {activeDownloads.map((task) => {
              const record = models.find((model) => model.spec.id === task.model_id)
              return (
                <div key={task.id} className="panel-flat px-4 py-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm text-haze-200">
                        {record?.spec.display_name ?? task.model_id}
                        <span className="ml-2 text-[11px] text-haze-500">{task.status}</span>
                      </p>
                      <p className="truncate text-[11px] text-haze-500">
                        {task.current_file || 'Preparing…'} · {formatBytes(task.bytes_done)} /{' '}
                        {formatBytes(task.bytes_total)}
                      </p>
                    </div>
                    <div className="flex items-center gap-1">
                      <IconButton
                        label="Pause download"
                        onClick={() => api.pauseDownload(task.id).then(refresh).catch(() => undefined)}
                      >
                        <Pause size={14} />
                      </IconButton>
                      <IconButton
                        label="Cancel download"
                        onClick={() => api.cancelDownload(task.id).then(refresh).catch(() => undefined)}
                      >
                        <X size={14} />
                      </IconButton>
                    </div>
                  </div>
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-750">
                    <div
                      className="h-full rounded-full bg-haze-100 transition-[width] duration-700"
                      style={{ width: `${Math.max(1, task.percent)}%` }}
                    />
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      ) : null}

      {/* Installed */}
      <section>
        <SectionHeading
          title="Installed"
          subtitle={`${installed.length} checkpoint${installed.length === 1 ? '' : 's'} on disk`}
        />
        {loading ? (
          <div className="grid gap-3 lg:grid-cols-2">
            {Array.from({ length: 2 }).map((_, index) => (
              <div key={index} className="panel p-4">
                <Skeleton className="h-4 w-1/2" />
                <Skeleton className="mt-3 h-3 w-full" />
                <Skeleton className="mt-2 h-3 w-2/3" />
              </div>
            ))}
          </div>
        ) : installed.length ? (
          <div className="grid gap-3 lg:grid-cols-2">
            {installed.map((record) => (
              <ModelCard
                key={record.spec.id}
                record={record}
                busy={busyId === record.spec.id}
                onLoad={() => loadModel(record)}
                onUnload={unload}
                onVerify={() => verify(record)}
                onDelete={() => setPendingDelete(record)}
                onInstallRuntime={installRuntime}
                installing={installing}
              />
            ))}
          </div>
        ) : (
          <EmptyState
            icon={<Download size={22} />}
            title="No models installed"
            description="LocalSong ships no weights. Pick a checkpoint below; you will see its size, licence and hardware needs before anything is transferred."
          />
        )}
      </section>

      {/* Available */}
      <section>
        <SectionHeading
          title="Available checkpoints"
          subtitle="Licences are shown verbatim. Non-commercial weights are marked."
        />
        <div className="grid gap-3 lg:grid-cols-2">
          {available.map((record) => (
            <ModelCard
              key={record.spec.id}
              record={record}
              busy={busyId === record.spec.id}
              onDownload={() => setPendingDownload(record)}
              onInstallRuntime={installRuntime}
              installing={installing}
              onImport={() => {
                setImportModel(record)
                setImportOpen(true)
                void browse('')
              }}
            />
          ))}
        </div>
      </section>

      {/* Download confirmation */}
      <Modal
        open={Boolean(pendingDownload)}
        onClose={() => setPendingDownload(null)}
        title={`Download ${pendingDownload?.spec.display_name ?? ''}?`}
        description="Review the requirements before starting. The transfer can be paused and resumed."
        footer={
          <>
            <button type="button" className="btn-ghost" onClick={() => setPendingDownload(null)}>
              Cancel
            </button>
            <button type="button" className="btn-primary" onClick={startDownload}>
              <Download size={14} /> Download{' '}
              {pendingDownload ? `${pendingDownload.spec.approx_size_gb} GB` : ''}
            </button>
          </>
        }
      >
        {pendingDownload ? (
          <div className="space-y-3 text-sm">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
              <dt className="text-haze-500">Download size</dt>
              <dd className="text-right text-haze-200">~{pendingDownload.spec.approx_size_gb} GB</dd>
              <dt className="text-haze-500">Disk free</dt>
              <dd
                className={`text-right ${
                  freeGb >= pendingDownload.spec.approx_size_gb
                    ? 'text-haze-200'
                    : 'text-clay'
                }`}
              >
                {freeGb} GB
              </dd>
              <dt className="text-haze-500">System RAM</dt>
              <dd className="text-right text-haze-200">≥ {pendingDownload.spec.min_ram_gb} GB</dd>
              <dt className="text-haze-500">VRAM</dt>
              <dd className="text-right text-haze-200">
                ≥ {pendingDownload.spec.min_vram_gb} GB
                {pendingDownload.spec.cpu_supported ? ' (CPU fallback)' : ''}
              </dd>
              <dt className="text-haze-500">Licence</dt>
              <dd className="text-right text-haze-200">{pendingDownload.spec.license}</dd>
              <dt className="text-haze-500">Repository</dt>
              <dd className="truncate text-right text-haze-200">{pendingDownload.spec.repo_id}</dd>
            </dl>

            <div>
              <p className="mb-1 text-[11px] uppercase tracking-wider text-haze-600">Components</p>
              <ul className="space-y-1 text-xs text-haze-300">
                {pendingDownload.spec.components.map((component) => (
                  <li key={component} className="flex items-center gap-1.5">
                    <CheckCircle2 size={12} className="text-haze-600" /> {component}
                  </li>
                ))}
              </ul>
            </div>

            {pendingDownload.spec.license_note ? (
              <p className="rounded-lg border border-ochre-soft bg-ochre-soft px-3 py-2 text-[11px] leading-relaxed text-ochre/90">
                {pendingDownload.spec.license_note}
              </p>
            ) : null}

            {pendingDownload.compatibility !== 'ready' ? (
              <p className="flex items-start gap-1.5 rounded-lg border border-ember-500/25 bg-ember-500/5 px-3 py-2 text-[11px] leading-relaxed text-clay">
                <AlertTriangle size={12} className="mt-0.5 shrink-0" />
                {pendingDownload.compatibility_reason} You can still download it for later or for
                another machine.
              </p>
            ) : null}
          </div>
        ) : null}
      </Modal>

      {/* Import */}
      <Modal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        title="Import a model from a folder"
        description="Files are copied into the managed model folder so deletion and verification stay coherent."
        footer={
          <>
            <button type="button" className="btn-ghost" onClick={() => setImportOpen(false)}>
              Cancel
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={startImport}
              disabled={!importModel || !importPath.trim()}
            >
              <FolderInput size={14} /> Import
            </button>
          </>
        }
      >
        <div className="space-y-3">
          <div>
            <label className="label" htmlFor="import-model">
              Model
            </label>
            <select
              id="import-model"
              className="input"
              value={importModel?.spec.id ?? ''}
              onChange={(event) =>
                setImportModel(models.find((model) => model.spec.id === event.target.value) ?? null)
              }
            >
              {models.map((model) => (
                <option key={model.spec.id} value={model.spec.id}>
                  {model.spec.display_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="import-path">
              Source folder
            </label>
            <input
              id="import-path"
              className="input font-mono text-xs"
              value={importPath}
              onChange={(event) => setImportPath(event.target.value)}
              placeholder="D:\\LocalSong\\downloads\\ace-step"
            />
          </div>
          <div className="rounded-xl border border-ink-700 bg-ink-900 p-2">
            <div className="mb-1 flex items-center justify-between px-1">
              <span className="truncate text-[11px] text-haze-500">{browsePath || 'Drives'}</span>
              {browsePath ? (
                <button
                  type="button"
                  className="text-[11px] text-sky"
                  onClick={() => void browse(browsePath.replace(/[\\/][^\\/]+$/, ''))}
                >
                  Up
                </button>
              ) : null}
            </div>
            <div className="max-h-48 overflow-y-auto">
              {folders.map((folder) => (
                <button
                  key={folder.path}
                  type="button"
                  onClick={() => {
                    setImportPath(folder.path)
                    void browse(folder.path)
                  }}
                  className="flex w-full items-center justify-between rounded px-2 py-1 text-left text-xs text-haze-300 hover:bg-ink-900"
                >
                  <span className="truncate">{folder.name}</span>
                  {folder.free_gb ? (
                    <span className="text-[10px] text-haze-600">{folder.free_gb} GB</span>
                  ) : null}
                </button>
              ))}
            </div>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title={`Delete ${pendingDelete?.spec.display_name ?? ''}?`}
        description="The checkpoint files are removed from disk. Shared components used by other installed models are kept."
        onConfirm={remove}
        onCancel={() => setPendingDelete(null)}
        busy={Boolean(busyId)}
      />
    </div>
  )
}

function ModelCard({
  record,
  busy,
  onLoad,
  onUnload,
  onDownload,
  onImport,
  onVerify,
  onDelete,
  onInstallRuntime,
  installing,
}: {
  record: ModelRecord
  busy?: boolean
  onLoad?: () => void
  onUnload?: () => void
  onDownload?: () => void
  onImport?: () => void
  onVerify?: () => void
  onDelete?: () => void
  onInstallRuntime?: (backend: string) => void
  installing?: string | null
}) {
  const compatClass = COMPAT_STYLES[record.compatibility] ?? COMPAT_STYLES.unknown
  const nonCommercial = /nc|non-commercial/i.test(record.spec.license)

  return (
    <article className="panel flex flex-col p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate text-sm text-haze-100">
            {record.spec.display_name}
          </h3>
          <p className="mt-0.5 text-[11px] text-haze-500">
            {record.spec.family_label} · {record.spec.repo_id}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1">
          <span className={`rounded-full border px-2 py-0.5 text-[10px] ${compatClass}`}>
            {COMPAT_LABELS[record.compatibility] ?? record.compatibility}
          </span>
          {record.loaded ? (
            <span className="flex items-center gap-1 rounded-full bg-sky-soft px-2 py-0.5 text-[10px] text-sky">
              <Loader2 size={9} className="animate-spin" /> in memory
            </span>
          ) : null}
        </div>
      </div>

      <p className="mt-2 line-clamp-3 text-xs leading-relaxed text-haze-400">
        {record.spec.description}
      </p>

      <div className="mt-2 flex flex-wrap gap-1">
        <span className="rounded-full bg-ink-900 px-2 py-0.5 text-[10px] text-haze-400">
          {record.installed ? formatBytes(record.size_bytes) : `~${record.spec.approx_size_gb} GB`}
        </span>
        <span className="rounded-full bg-ink-900 px-2 py-0.5 text-[10px] text-haze-400">
          {record.spec.min_vram_gb} GB VRAM
        </span>
        <span className="rounded-full bg-ink-900 px-2 py-0.5 text-[10px] text-haze-400">
          {record.spec.cpu_supported ? 'CPU ok' : 'GPU only'}
        </span>
        <span
          className={`rounded-full px-2 py-0.5 text-[10px] ${
            nonCommercial ? 'bg-ochre-soft text-ochre' : 'bg-ink-900 text-haze-400'
          }`}
          title={record.spec.license_note || record.spec.license}
        >
          {record.spec.license}
        </span>
      </div>

      {record.compatibility_reason && record.compatibility !== 'ready' ? (
        <p className="mt-2 text-[11px] leading-relaxed text-haze-500">{record.compatibility_reason}</p>
      ) : null}
      {record.runtime_hint ? (
        <p className="mt-2 rounded-lg border border-sky-500/20 bg-sky-500/5 px-2 py-1.5 font-mono text-[10px] leading-relaxed text-sky-300">
          {record.runtime_hint}
        </p>
      ) : null}
      {record.compatibility === 'runtime_missing' && record.install_backend ? (
        <button
          type="button"
          className="btn-ghost mt-2 self-start text-xs"
          onClick={() => onInstallRuntime?.(record.install_backend)}
          disabled={Boolean(installing)}
        >
          {installing === record.install_backend ? <Spinner size={13} /> : <PackagePlus size={13} />}{' '}
          Install runtime
        </button>
      ) : null}
      {record.spec.license_note ? (
        <p className="mt-2 text-[10px] leading-relaxed text-ochre/70">{record.spec.license_note}</p>
      ) : null}

      <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-3">
        {record.installed ? (
          <>
            {record.loaded ? (
              <button type="button" className="btn-ghost text-xs" onClick={onUnload} disabled={busy}>
                <X size={13} /> Unload
              </button>
            ) : (
              <button
                type="button"
                className="btn-primary text-xs"
                onClick={onLoad}
                disabled={busy || !record.loadable}
                title={record.loadable ? 'Load into memory' : record.compatibility_reason}
              >
                {busy ? <Spinner size={13} /> : <Play size={13} />} Load
              </button>
            )}
            <button type="button" className="btn-quiet text-xs" onClick={onVerify} disabled={busy}>
              <ShieldCheck size={13} /> Verify
            </button>
            <button
              type="button"
              className="btn-quiet ml-auto text-xs text-clay/80 hover:text-clay"
              onClick={onDelete}
              disabled={busy || record.loaded}
              title={record.loaded ? 'Unload before deleting' : 'Delete checkpoint files'}
            >
              <Trash2 size={13} /> Delete
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              className="btn-primary text-xs"
              onClick={onDownload}
              disabled={busy}
            >
              <Download size={13} /> Download
            </button>
            <button type="button" className="btn-ghost text-xs" onClick={onImport} disabled={busy}>
              <FolderInput size={13} /> Import
            </button>
            <span className="ml-auto text-[10px] text-haze-600">{record.spec.required_package}</span>
          </>
        )}
      </div>
    </article>
  )
}
