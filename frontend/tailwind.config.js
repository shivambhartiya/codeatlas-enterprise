export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        display: ['Syne', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      colors: {
        atlas: {
          ink: '#080B14',
          panel: '#101522',
          panel2: '#151C2C',
          line: 'rgba(255,255,255,0.08)',
          text: '#F1F5F9',
          muted: '#94A3B8',
        },
      },
    },
  },
  plugins: [],
};
