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
            className={`pointer-events-auto flex animate-fade-in items-start gap-2.5 rounded-md border px-3 py-2.5 text-[13px] shadow-soft ${
              toast.kind === 'error'
                ? 'border-clay-soft bg-clay-soft text-clay'
                : toast.kind === 'success'
                  ? 'border-pine-soft bg-pine-soft text-pine'
                  : 'border-ink-700 bg-white text-haze-200'
            }`}
          >
            <Icon size={15} strokeWidth={1.75} className="mt-0.5 shrink-0" />
            <p className="flex-1 leading-snug">{toast.message}</p>
            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => dismiss(toast.id)}
              className="rounded p-0.5 opacity-60 transition-opacity hover:opacity-100"
            >
              <X size={13} strokeWidth={1.75} />
            </button>
          </div>
        )
      })}
    </div>
  )
}
