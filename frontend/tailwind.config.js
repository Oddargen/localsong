/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#07080c',
          900: '#0b0d13',
          850: '#0f111a',
          800: '#131622',
          750: '#181c2b',
          700: '#1e2334',
          600: '#2a3049',
          500: '#3a4262',
        },
        haze: {
          100: '#f2f4fb',
          200: '#d9deee',
          300: '#b6bdd4',
          400: '#8b93ad',
          500: '#6b7391',
        },
        aurora: {
          300: '#a78bfa',
          400: '#8b5cf6',
          500: '#7c4dff',
          600: '#6d28d9',
        },
        glow: {
          300: '#67e8f9',
          400: '#22d3ee',
          500: '#06b6d4',
        },
        ember: {
          400: '#fb7185',
          500: '#f43f5e',
        },
      },
      fontFamily: {
        sans: [
          'Segoe UI Variable',
          'Segoe UI',
          'Inter',
          'system-ui',
          '-apple-system',
          'Helvetica Neue',
          'Arial',
          'sans-serif',
        ],
        mono: ['Cascadia Mono', 'Consolas', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        xl2: '1.15rem',
      },
      boxShadow: {
        panel: '0 1px 0 rgba(255,255,255,0.04) inset, 0 18px 48px -24px rgba(0,0,0,0.85)',
        glow: '0 0 0 1px rgba(124,77,255,0.35), 0 12px 40px -12px rgba(124,77,255,0.55)',
      },
      keyframes: {
        'fade-in': {
          from: { opacity: '0', transform: 'translateY(6px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'pulse-soft': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.45' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-500px 0' },
          '100%': { backgroundPosition: '500px 0' },
        },
        drift: {
          '0%, 100%': { transform: 'translate3d(0,0,0) scale(1)' },
          '50%': { transform: 'translate3d(2%, -3%, 0) scale(1.08)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 240ms ease-out both',
        'pulse-soft': 'pulse-soft 2.2s ease-in-out infinite',
        shimmer: 'shimmer 1.6s linear infinite',
        drift: 'drift 18s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
