/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // ── Brand core ──────────────────────────────────────────────
        navy: {
          50:  '#eef0f4',
          100: '#d0d5e1',
          200: '#a1aac3',
          300: '#7280a6',
          400: '#4d5c8a',
          500: '#2e3f6e',
          600: '#253461',
          700: '#1d2a54',
          800: '#162046',
          900: '#0e1630',  // deepest — main app bg in dark
          950: '#090e1f',
        },
        // Brand green (from logo)
        moss: {
          50:  '#f0f5e8',
          100: '#d8eabc',
          200: '#b9d98a',
          300: '#96c458',
          400: '#78b030',
          500: '#5a8a3c',  // primary green
          600: '#467030',
          700: '#355726',
          800: '#243e1c',
          900: '#152611',
        },
        // Semantic / status
        risk: {
          critical: '#e03b3b',
          high:     '#e07c3b',
          medium:   '#d4a017',
          low:      '#5a8a3c',
          none:     '#6b7280',
        },
      },
      fontFamily: {
        display: ['"DM Serif Display"', 'Georgia', 'serif'],
        sans:    ['"DM Sans"', 'system-ui', 'sans-serif'],
        mono:    ['"JetBrains Mono"', '"Fira Code"', 'monospace'],
      },
      fontSize: {
        '2xs': ['0.65rem', { lineHeight: '1rem' }],
      },
      spacing: {
        'sidebar': '240px',
        'topbar':  '56px',
      },
      borderRadius: {
        'sm': '3px',
        DEFAULT: '5px',
        'md': '7px',
        'lg': '10px',
        'xl': '14px',
      },
      boxShadow: {
        'card':   '0 1px 3px rgba(0,0,0,0.12), 0 1px 2px rgba(0,0,0,0.08)',
        'panel':  '0 4px 16px rgba(0,0,0,0.18)',
        'inset':  'inset 0 1px 3px rgba(0,0,0,0.15)',
        'glow-green': '0 0 20px rgba(90,138,60,0.25)',
      },
      animation: {
        'fade-in':    'fadeIn 0.3s ease forwards',
        'slide-up':   'slideUp 0.35s ease forwards',
        'pulse-soft': 'pulseSoft 2s ease-in-out infinite',
      },
      keyframes: {
        fadeIn:    { from: { opacity: 0 }, to: { opacity: 1 } },
        slideUp:   { from: { opacity: 0, transform: 'translateY(8px)' }, to: { opacity: 1, transform: 'translateY(0)' } },
        pulseSoft: { '0%,100%': { opacity: 1 }, '50%': { opacity: 0.65 } },
      },
      transitionTimingFunction: {
        'spring': 'cubic-bezier(0.34, 1.56, 0.64, 1)',
      },
    },
  },
  plugins: [],
}
