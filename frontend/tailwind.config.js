/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      colors: {
        brand: {
          50:  '#f0f4ff',
          100: '#e0e9ff',
          200: '#c7d6ff',
          300: '#a5b8ff',
          400: '#8094ff',
          500: '#5b6bff',   // primary
          600: '#3d4aed',
          700: '#2f39c7',
          800: '#2630a0',
          900: '#1e2580',
        },
        neutral: {
          0:   '#ffffff',
          50:  '#f8f9fc',
          100: '#f1f3f8',
          200: '#e5e8f0',
          300: '#d1d6e4',
          400: '#9aa0b8',
          500: '#6b7293',
          600: '#4e546d',
          700: '#353a53',
          800: '#1e2235',
          900: '#0f1120',
        },
        success: '#16a34a',
        warning: '#d97706',
        error:   '#dc2626',
        hit:     '#059669',    // cache hit green
        miss:    '#7c3aed',    // cache miss purple
      },
      borderRadius: {
        '2xl': '16px',
        '3xl': '24px',
      },
      boxShadow: {
        'card': '0 1px 3px rgba(15,17,32,0.08), 0 4px 12px rgba(15,17,32,0.05)',
        'panel': '0 2px 8px rgba(15,17,32,0.07), 0 8px 24px rgba(15,17,32,0.05)',
        'input': '0 0 0 3px rgba(91,107,255,0.15)',
      },
    },
  },
  plugins: [],
}