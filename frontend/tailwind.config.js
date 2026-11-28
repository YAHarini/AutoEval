/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: '#455f88',
        'primary-dark': '#39537c',
        surface: '#f7f9fb',
        'surface-low': '#f0f4f7',
        'surface-card': '#ffffff',
        ink: '#2a3439',
        'ink-soft': '#566166',
        outline: '#a9b4b9',
      },
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
        display: ['Manrope', 'sans-serif'],
      },
      boxShadow: {
        soft: '0 24px 70px rgba(42, 52, 57, 0.08)',
      },
      backgroundImage: {
        'brand-gradient': 'linear-gradient(145deg, #455f88 0%, #39537c 100%)',
      },
    },
  },
  plugins: [],
};
