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
  { to: '/explore', label: 'Explore local', icon: Compass },
  { to: '/library', label: 'Library', icon: FolderOpen },
  { to: '/playlists', label: 'Playlists', icon: ListMusic },
  { to: '/lyrics', label: 'Lyrics studio', icon: PenLine },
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
    <div className="flex items-center gap-2.5 px-2">
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-aurora-500 to-glow-500 shadow-glow">
        <Disc3 size={19} className="text-white" />
      </span>
      <div className="leading-tight">
        <p className="text-[15px] font-semibold tracking-tight text-haze-100">LocalSong</p>
        <p className="text-[11px] text-haze-500">offline music studio</p>
      </div>
    </div>
  )
}

function NavItems({ compact = false }: { compact?: boolean }) {
  return (
    <nav className={compact ? 'flex gap-1 overflow-x-auto' : 'flex flex-col gap-0.5'}>
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            `group flex items-center gap-3 rounded-xl text-sm transition-colors ${
              compact ? 'shrink-0 px-3 py-2' : 'px-3 py-2.5'
            } ${
              isActive
                ? 'bg-white/10 text-haze-100'
                : 'text-haze-400 hover:bg-white/5 hover:text-haze-200'
            }`
          }
        >
          <Icon size={17} className="shrink-0" />
          <span className={compact ? 'whitespace-nowrap text-xs' : ''}>{label}</span>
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
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] flex-col justify-between border-r border-white/5 bg-ink-900/70 px-3 py-5 backdrop-blur-xl lg:flex">
        <div className="flex flex-col gap-6">
          <Brand />
          <NavItems />
        </div>

        <div className="flex flex-col gap-3">
          {current ? (
            <div className="rounded-xl border border-white/5 bg-ink-850/80 p-2.5">
              <div className="flex items-center gap-2.5">
                <Artwork src={current.artwork_url} alt={current.title} seed={current.id} size="sm" />
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-haze-200">{current.title}</p>
                  <p className="truncate text-[11px] text-haze-500">
                    {playing ? 'Now playing' : 'Paused'}
                  </p>
                </div>
              </div>
            </div>
          ) : null}

          <div className="rounded-xl border border-white/5 bg-ink-850/60 p-2.5 text-[11px] leading-relaxed text-haze-500">
            <div className="flex items-center gap-1.5 text-haze-400">
              <WifiOff size={12} className="text-emerald-400" />
              {status?.offline ? 'Offline mode' : 'Network allowed'}
            </div>
            <p className="mt-1 truncate" title={status?.models_dir}>
              {status?.device?.toUpperCase() ?? 'CPU'} · v{status?.version ?? '1.0.0'}
            </p>
          </div>
        </div>
      </aside>

      {/* Mobile header */}
      <header className="fixed inset-x-0 top-0 z-30 border-b border-white/5 bg-ink-900/90 px-3 py-2 backdrop-blur-xl lg:hidden">
        <div className="mb-1 flex items-center justify-between">
          <Brand />
          <span className="flex items-center gap-1 pr-1 text-[10px] text-haze-500">
            <WifiOff size={11} className="text-emerald-400" />
            {status?.offline ? 'offline' : 'online'}
          </span>
        </div>
        <NavItems compact />
      </header>
      <div className="h-[104px] lg:hidden" />
    </>
  )
}
