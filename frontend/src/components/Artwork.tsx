import { Music2 } from 'lucide-react'
import { useState } from 'react'

// Placeholder covers stay inside the warm, washed-out palette: a single
// pastel field per track, chosen deterministically so covers stay stable.
const TINTS = ['#FDEBEC', '#E1F3FE', '#EDF3EC', '#FBF3DB', '#F1EFE9', '#EDEBE4']

function tintFor(seed: string): string {
  let hash = 0
  for (let index = 0; index < seed.length; index += 1) {
    hash = (hash * 31 + seed.charCodeAt(index)) % 997
  }
  return TINTS[hash % TINTS.length]
}

export default function Artwork({
  src,
  alt,
  seed,
  size = 'md',
  className = '',
}: {
  src?: string | null
  alt: string
  seed: string
  size?: 'sm' | 'md' | 'lg' | 'xl'
  className?: string
}) {
  const [failed, setFailed] = useState(false)
  const dimensions = {
    sm: 'h-10 w-10 rounded',
    md: 'h-14 w-14 rounded-md',
    lg: 'h-40 w-full rounded-md',
    xl: 'h-56 w-full rounded-md',
  }[size]

  if (!src || failed) {
    return (
      <div
        className={`flex shrink-0 items-center justify-center overflow-hidden border border-ink-700 ${dimensions} ${className}`}
        style={{ background: tintFor(seed) }}
        aria-label={alt}
        role="img"
      >
        <Music2
          size={size === 'sm' ? 14 : size === 'md' ? 18 : 26}
          strokeWidth={1.25}
          className="text-haze-500"
        />
      </div>
    )
  }

  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className={`shrink-0 border border-ink-700 object-cover ${dimensions} ${className}`}
    />
  )
}
