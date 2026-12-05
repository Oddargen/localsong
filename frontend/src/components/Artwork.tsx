import { Music2 } from 'lucide-react'
import { useState } from 'react'

function hueFor(seed: string): number {
  let hash = 0
  for (let index = 0; index < seed.length; index += 1) {
    hash = (hash * 31 + seed.charCodeAt(index)) % 360
  }
  return hash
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
  const hue = hueFor(seed)
  const dimensions = {
    sm: 'h-10 w-10 rounded-lg',
    md: 'h-14 w-14 rounded-xl',
    lg: 'h-40 w-full rounded-xl',
    xl: 'h-56 w-full rounded-xl',
  }[size]

  if (!src || failed) {
    return (
      <div
        className={`flex shrink-0 items-center justify-center overflow-hidden ${dimensions} ${className}`}
        style={{
          background: `linear-gradient(135deg, hsl(${hue} 72% 26%), hsl(${(hue + 46) % 360} 68% 16%))`,
        }}
        aria-label={alt}
        role="img"
      >
        <Music2 size={size === 'sm' ? 16 : size === 'md' ? 20 : 28} className="text-white/45" />
      </div>
    )
  }

  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className={`shrink-0 object-cover ${dimensions} ${className}`}
    />
  )
}
