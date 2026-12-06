import {
  Compass,
  Cpu,
  Disc3,
  FolderOpen,
  Home,
  ListMusic,
  PenLine,
  Settings as SettingsIcon,
  Sparkles,
  WifiOff,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { api } from '../lib/api'
import { usePlayer } from '../lib/player'
import type { SystemStatus } from '../lib/types'
import Artwork from './Artwork'

const NAV = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/create', label: 'Create', icon: Sparkles },
  { to: '/explore', label: 'Explore', icon: Compass },
  { to: '/library', label: 'Library', icon: FolderOpen },
  { to: '/playlists', label: 'Playlists', icon: ListMusic },
  { to: '/lyrics', label: 'Lyrics', icon: PenLine },
  { to: '/models', label: 'Models', icon: Cpu },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
]

function useStatus() {
  const [status, setStatus] = useState<SystemStatus | null>(null)
  useEffect(() => {
    let active = true
    const load = () => {
      api
        .status()
        .then((value) => {
          if (active) setStatus(value)
        })
        .catch(() => undefined)
    }
    load()
    const timer = window.setInterval(load, 15000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [])
  return status
}

function Brand() {
  return (
    <NavLink to="/" className="flex items-baseline gap-2 px-1">
      <Disc3 size={18} strokeWidth={1.75} className="translate-y-0.5 text-haze-100" />
      <span className="font-serif text-[19px] tracking-[-0.02em] text-haze-100">LocalSong</span>
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-haze-500">1.0</span>
    </NavLink>
  )
}

function NavItems({ compact = false }: { compact?: boolean }) {
  return (
    <nav className={compact ? 'flex gap-1 overflow-x-auto' : 'flex flex-col'}>
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            `group flex items-center gap-2.5 border-b border-ink-700/70 text-[13px] transition-colors ${
              compact ? 'shrink-0 border-b-0 px-2.5 py-2' : 'px-1 py-[9px]'
            } ${
              isActive
                ? 'text-haze-100'
                : 'text-haze-400 hover:text-haze-100'
            }`
          }
        >
          {({ isActive }) => (
            <>
              <Icon
                size={15}
                strokeWidth={isActive ? 2 : 1.6}
                className={isActive ? 'text-haze-100' : 'text-haze-500 group-hover:text-haze-300'}
              />
              <span className={compact ? 'whitespace-nowrap' : ''}>{label}</span>
              {isActive && !compact ? (
                <span className="ml-auto h-1 w-1 rounded-full bg-haze-100" aria-hidden="true" />
              ) : null}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}

export default function Sidebar() {
  const status = useStatus()
  const { current, playing } = usePlayer()

  return (
    <>
      {/* Desktop rail */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[236px] flex-col justify-between border-r border-ink-700 bg-ink-950/70 px-5 py-7 backdrop-blur-sm lg:flex">
        <div className="flex flex-col gap-9">
          <Brand />
          <NavItems />
        </div>

        <div className="flex flex-col gap-4">
          {current ? (
            <div className="flex items-center gap-2.5 border-t border-ink-700 pt-4">
              <Artwork src={current.artwork_url} alt={current.title} seed={current.id} size="sm" />
              <div className="min-w-0">
                <p className="truncate text-[12px] text-haze-200">{current.title}</p>
                <p className="eyebrow mt-0.5">{playing ? 'Playing' : 'Paused'}</p>
              </div>
            </div>
          ) : null}

          <div className="space-y-1.5 border-t border-ink-700 pt-4">
            <p className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.12em] text-haze-500">
              <WifiOff size={11} strokeWidth={1.75} className="text-pine" />
              {status?.offline ? 'Offline' : 'Network on'}
            </p>
            <p className="truncate font-mono text-[10px] text-haze-500" title={status?.models_dir}>
              {(status?.device ?? 'cpu').toUpperCase()} · v{status?.version ?? '1.0.0'}
            </p>
          </div>
        </div>
      </aside>

      {/* Mobile header */}
      <header className="sticky top-0 z-30 border-b border-ink-700 bg-ink-950/90 px-4 py-3 backdrop-blur-sm lg:hidden">
        <div className="mb-2 flex items-center justify-between">
          <Brand />
          <span className="flex items-center gap-1 font-mono text-[10px] uppercase tracking-[0.1em] text-haze-500">
            <WifiOff size={11} strokeWidth={1.75} className="text-pine" />
            {status?.offline ? 'offline' : 'online'}
          </span>
        </div>
        <NavItems compact />
      </header>
    </>
  )
}
