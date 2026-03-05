import type { Config } from 'tailwindcss';

const config: Config = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        umbra: {
          50: '#f0f4ff',
          100: '#dde8ff',
          200: '#c2d4ff',
          300: '#9ab5fc',
          400: '#7090f7',
          500: '#4d6bf0',
          600: '#3a4de4',
          700: '#2f3dcb',
          800: '#2a34a2',
          900: '#283280',
          950: '#1c214d',
        },
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Fira Code', 'ui-monospace', 'monospace'],
      },
    },
  },
  plugins: [],
};

export default config;
