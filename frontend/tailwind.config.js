/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Warm monochrome. `ink` is the paper, `haze` is the text.
        ink: {
          950: '#F7F6F3',
          900: '#FBFBFA',
          850: '#FFFFFF',
          800: '#FFFFFF',
          750: '#F2F1EC',
          700: '#EAEAEA',
          600: '#E3E1D9',
          500: '#D6D3CA',
        },
        haze: {
          100: '#111111',
          200: '#2F3437',
          300: '#4A4A45',
          400: '#787774',
          500: '#787774',
          600: '#8F8C84',
        },
        // Semantic accents, all washed out.
        aurora: {
          300: '#1F6C9F',
          400: '#1F6C9F',
          500: '#111111',
          600: '#111111',
        },
        glow: {
          300: '#346538',
          400: '#346538',
          500: '#346538',
        },
        ember: {
          400: '#9F2F2D',
          500: '#9F2F2D',
        },
        pine: { DEFAULT: '#346538', soft: '#EDF3EC' },
        clay: { DEFAULT: '#9F2F2D', soft: '#FDEBEC' },
        ochre: { DEFAULT: '#956400', soft: '#FBF3DB' },
        sky: { DEFAULT: '#1F6C9F', soft: '#E1F3FE' },
      },
      fontFamily: {
        sans: [
          'Segoe UI Variable Text',
          'Segoe UI',
          'Helvetica Neue',
          'Arial Nova',
          'system-ui',
          'sans-serif',
        ],
        serif: ['Iowan Old Style', 'Palatino Linotype', 'Georgia', 'Times New Roman', 'serif'],
        mono: ['Cascadia Mono', 'Consolas', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        xl2: '12px',
      },
      boxShadow: {
        panel: '0 1px 2px rgba(17, 17, 17, 0.02)',
        soft: '0 2px 8px rgba(17, 17, 17, 0.04)',
        glow: 'none',
      },
      keyframes: {
        'fade-in': {
          from: { opacity: '0', transform: 'translateY(12px)' },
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
        'fade-in': 'fade-in 600ms cubic-bezier(0.16, 1, 0.3, 1) both',
        'pulse-soft': 'pulse-soft 2.2s ease-in-out infinite',
        shimmer: 'shimmer 1.6s linear infinite',
        drift: 'drift 24s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
