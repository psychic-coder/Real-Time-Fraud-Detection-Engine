import type { Config } from 'tailwindcss';

const config: Config = {
  content: [
    './app/**/*.{ts,tsx}',
    './components/**/*.{ts,tsx}',
    './lib/**/*.{ts,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        panel: '#111827',
        panelalt: '#0b1220',
        edge: '#1f2937',
      },
    },
  },
  plugins: [],
};

export default config;
