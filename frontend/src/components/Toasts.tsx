import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import { useToast } from '../lib/toast'

export default function Toasts() {
  const { toasts, dismiss } = useToast()

  return (
    <div
      className="pointer-events-none fixed bottom-28 right-4 z-[60] flex w-[min(92vw,380px)] flex-col gap-2"
      aria-live="polite"
      aria-atomic="false"
    >
      {toasts.map((toast) => {
        const Icon =
          toast.kind === 'error' ? AlertTriangle : toast.kind === 'success' ? CheckCircle2 : Info
        return (
          <div
            key={toast.id}
            className={`pointer-events-auto flex items-start gap-3 rounded-xl border px-3.5 py-3 text-sm shadow-xl backdrop-blur animate-fade-in ${
              toast.kind === 'error'
                ? 'border-ember-500/40 bg-ember-500/15 text-ember-400'
                : toast.kind === 'success'
                  ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-200'
                  : 'border-white/10 bg-ink-800/95 text-haze-200'
            }`}
          >
            <Icon size={17} className="mt-0.5 shrink-0" />
            <p className="flex-1 leading-snug">{toast.message}</p>
            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => dismiss(toast.id)}
              className="rounded p-0.5 opacity-60 transition-opacity hover:opacity-100"
            >
              <X size={14} />
            </button>
          </div>
        )
      })}
    </div>
  )
}
