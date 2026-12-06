import { X } from 'lucide-react'
import {
  useEffect,
  useId,
  useRef,
  type ButtonHTMLAttributes,
  type ReactNode,
} from 'react'

export function Spinner({ size = 14, className = '' }: { size?: number; className?: string }) {
  return (
    <span
      className={`inline-block animate-spin rounded-full border-[1.5px] border-haze-600 border-t-haze-100 ${className}`}
      style={{ width: size, height: size }}
      role="status"
      aria-label="Loading"
    />
  )
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden="true" />
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode
  title: string
  description: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl2 border border-dashed border-ink-600 bg-white/60 px-6 py-16 text-center">
      <div className="mb-5 flex h-11 w-11 items-center justify-center rounded-md border border-ink-700 bg-ink-950 text-haze-300">
        {icon}
      </div>
      <h3 className="font-serif text-[19px] tracking-[-0.01em] text-haze-100">{title}</h3>
      <p className="mt-2 max-w-md text-[13px] leading-relaxed text-haze-400">{description}</p>
      {action ? <div className="mt-6">{action}</div> : null}
    </div>
  )
}

export function SectionHeading({
  title,
  subtitle,
  action,
}: {
  title: string
  subtitle?: string
  action?: ReactNode
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-ink-700 pb-3">
      <div>
        <h2 className="font-serif text-[19px] tracking-[-0.01em] text-haze-100">{title}</h2>
        {subtitle ? <p className="mt-1 text-[12px] text-haze-400">{subtitle}</p> : null}
      </div>
      {action}
    </div>
  )
}

export function Chip({
  active,
  onClick,
  children,
  title,
}: {
  active?: boolean
  onClick?: () => void
  children: ReactNode
  title?: string
}) {
  return (
    <button
      type="button"
      title={title}
      aria-pressed={active}
      onClick={onClick}
      className={`chip ${active ? 'chip-on' : ''}`}
    >
      {children}
    </button>
  )
}

export function Toggle({
  checked,
  onChange,
  label,
  description,
  disabled,
}: {
  checked: boolean
  onChange: (value: boolean) => void
  label: string
  description?: string
  disabled?: boolean
}) {
  const id = useId()
  return (
    <div className="flex items-start justify-between gap-4 border-b border-ink-700 py-3 last:border-b-0">
      <div>
        <label htmlFor={id} className="text-[13px] text-haze-200">
          {label}
        </label>
        {description ? <p className="mt-0.5 text-[11px] text-haze-500">{description}</p> : null}
      </div>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative h-5 w-9 shrink-0 rounded-full border transition-colors disabled:opacity-40 ${
          checked ? 'border-haze-100 bg-haze-100' : 'border-ink-600 bg-ink-750'
        }`}
      >
        <span
          className={`absolute top-[3px] h-3 w-3 rounded-full transition-transform ${
            checked ? 'translate-x-[19px] bg-white' : 'translate-x-[3px] bg-haze-500'
          }`}
        />
      </button>
    </div>
  )
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  size = 'md',
}: {
  options: { value: T; label: string; icon?: ReactNode }[]
  value: T
  onChange: (value: T) => void
  size?: 'sm' | 'md'
}) {
  return (
    <div
      className="inline-flex flex-wrap items-center gap-0.5 rounded-md border border-ink-700 bg-white p-0.5"
      role="tablist"
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="tab"
          aria-selected={value === option.value}
          onClick={() => onChange(option.value)}
          className={`inline-flex items-center gap-1.5 rounded font-medium transition-colors ${
            size === 'sm' ? 'px-2.5 py-1 text-[11px]' : 'px-3 py-1.5 text-[12px]'
          } ${
            value === option.value
              ? 'bg-haze-100 text-white'
              : 'text-haze-400 hover:bg-ink-750 hover:text-haze-200'
          }`}
        >
          {option.icon}
          {option.label}
        </button>
      ))}
    </div>
  )
}

export function IconButton({
  label,
  children,
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`inline-flex h-8 w-8 items-center justify-center rounded text-haze-500 transition-colors hover:bg-ink-750 hover:text-haze-100 disabled:opacity-40 ${className}`}
      {...rest}
    >
      {children}
    </button>
  )
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  width = 'max-w-lg',
}: {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  children: ReactNode
  footer?: ReactNode
  width?: string
}) {
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    const timer = window.setTimeout(() => {
      const focusable = dialogRef.current?.querySelector<HTMLElement>(
        'input, textarea, select, button',
      )
      focusable?.focus()
    }, 40)
    return () => {
      document.removeEventListener('keydown', onKey)
      window.clearTimeout(timer)
    }
  }, [open, onClose])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-haze-100/25 p-4 backdrop-blur-[2px]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`w-full ${width} animate-fade-in rounded-xl2 border border-ink-700 bg-white p-6 shadow-soft`}
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h2 className="font-serif text-[20px] tracking-[-0.01em] text-haze-100">{title}</h2>
            {description ? (
              <p className="mt-1.5 text-[13px] leading-relaxed text-haze-400">{description}</p>
            ) : null}
          </div>
          <IconButton label="Close dialog" onClick={onClose}>
            <X size={16} strokeWidth={1.75} />
          </IconButton>
        </div>
        <div className="max-h-[65vh] overflow-y-auto pr-1">{children}</div>
        {footer ? <div className="mt-6 flex justify-end gap-2">{footer}</div> : null}
      </div>
    </div>
  )
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Delete',
  onConfirm,
  onCancel,
  busy,
}: {
  open: boolean
  title: string
  description: string
  confirmLabel?: string
  onConfirm: () => void
  onCancel: () => void
  busy?: boolean
}) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={title}
      description={description}
      width="max-w-md"
      footer={
        <>
          <button type="button" className="btn-ghost" onClick={onCancel}>
            Cancel
          </button>
          <button type="button" className="btn-danger" onClick={onConfirm} disabled={busy}>
            {busy ? <Spinner size={13} /> : null}
            {confirmLabel}
          </button>
        </>
      }
    >
      <p className="text-[13px] text-haze-400">This action cannot be undone.</p>
    </Modal>
  )
}
