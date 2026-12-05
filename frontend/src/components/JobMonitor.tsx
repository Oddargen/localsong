import { AlertCircle, CheckCircle2, Clock, Loader2, X, XCircle } from 'lucide-react'
import { api } from '../lib/api'
import { useToast } from '../lib/toast'
import type { Job } from '../lib/types'

const ACTIVE: string[] = [
  'queued',
  'checking_hardware',
  'loading_model',
  'processing',
  'generating',
  'decoding_audio',
  'saving',
]

export function isJobActive(job: Job): boolean {
  return ACTIVE.includes(job.status)
}

const LABELS: Record<string, string> = {
  queued: 'Queued',
  checking_hardware: 'Checking hardware',
  loading_model: 'Loading model',
  processing: 'Preparing',
  generating: 'Generating',
  decoding_audio: 'Decoding audio',
  saving: 'Saving',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
}

export default function JobMonitor({
  job,
  onDismiss,
  compact = false,
}: {
  job: Job
  onDismiss?: (id: string) => void
  compact?: boolean
}) {
  const { push } = useToast()
  const active = isJobActive(job)
  const indeterminate = active && !job.progress
  const percent = Math.round(job.progress * 100)

  const cancel = async () => {
    try {
      await api.cancelJob(job.id)
      push('Cancelling…', 'info')
    } catch (error) {
      push(error instanceof Error ? error.message : 'Could not cancel', 'error')
    }
  }

  const StatusIcon =
    job.status === 'completed'
      ? CheckCircle2
      : job.status === 'failed'
        ? XCircle
        : job.status === 'cancelled'
          ? XCircle
          : job.status === 'queued'
            ? Clock
            : Loader2

  return (
    <div
      className={`panel-flat flex items-start gap-3 px-3.5 py-3 ${compact ? '' : 'animate-fade-in'}`}
      role="status"
    >
      <StatusIcon
        size={18}
        className={`mt-0.5 shrink-0 ${
          job.status === 'completed'
            ? 'text-emerald-400'
            : job.status === 'failed'
              ? 'text-ember-400'
              : job.status === 'cancelled'
                ? 'text-haze-500'
                : 'animate-spin text-aurora-300'
        }`}
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <p className="truncate text-sm font-medium text-haze-100">
            {LABELS[job.status] ?? job.status}
            <span className="ml-1.5 font-normal text-haze-500">{job.stage}</span>
          </p>
          {active && !indeterminate ? (
            <span className="shrink-0 font-mono text-[11px] text-haze-400">{percent}%</span>
          ) : null}
        </div>

        <p className="mt-0.5 truncate text-[11px] text-haze-500">
          {job.model_id} · {job.mode}
          {job.prompt ? ` · ${job.prompt.slice(0, 60)}` : ''}
        </p>

        {active ? (
          <div
            className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/8"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={indeterminate ? undefined : percent}
          >
            <div
              className={`h-full rounded-full bg-gradient-to-r from-aurora-400 to-glow-400 ${
                indeterminate ? 'w-1/3 animate-pulse-soft' : 'transition-[width] duration-500'
              }`}
              style={indeterminate ? undefined : { width: `${Math.max(2, percent)}%` }}
            />
          </div>
        ) : null}

        {job.error ? (
          <p className="mt-1.5 flex items-start gap-1.5 text-[11px] leading-snug text-ember-400">
            <AlertCircle size={12} className="mt-0.5 shrink-0" />
            {job.error}
          </p>
        ) : null}
      </div>

      <div className="flex shrink-0 items-center gap-1">
        {active ? (
          <button
            type="button"
            onClick={cancel}
            className="rounded-lg px-2 py-1 text-[11px] text-haze-400 hover:bg-white/5 hover:text-ember-400"
          >
            Cancel
          </button>
        ) : onDismiss ? (
          <button
            type="button"
            aria-label="Dismiss"
            onClick={() => onDismiss(job.id)}
            className="rounded-lg p-1 text-haze-500 hover:text-haze-200"
          >
            <X size={14} />
          </button>
        ) : null}
      </div>
    </div>
  )
}
