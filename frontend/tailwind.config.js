/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          '"Plus Jakarta Sans"',
          'Inter',
          'Roboto',
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          'sans-serif',
        ],
        display: [
          '"Plus Jakarta Sans"',
          'Inter',
          'Roboto',
          'sans-serif',
        ],
      },
      colors: {
        // Google Material 3 tonal surface tokens
        canvas: '#F8F9FA',
        surface: '#FFFFFF',
        'surface-tonal': '#F0F4F9',
        'surface-high': '#E9EEF6',
        rail: '#1F1F1F',
        outline: '#E0E2EC',
        // Restrained Google Blue primary accent
        accent: {
          DEFAULT: '#1A73E8',
          hover: '#1557B0',
          light: '#D3E3FD',
          subtle: '#EDF4FE',
          ink: '#041E49',
        },
        gblue: '#1A73E8',
        ggreen: '#1E8E3E',
        gyellow: '#F9AB00',
        gred: '#D93025',
      },
      borderRadius: {
        'm3-sm': '12px',
        'm3-md': '16px',
        'm3-lg': '24px',
        'm3-xl': '28px',
      },
      boxShadow: {
        card: '0 1px 2px 0 rgba(60, 64, 67, 0.08), 0 1px 3px 1px rgba(60, 64, 67, 0.04)',
        'm3-elevated': '0 2px 6px 2px rgba(60, 64, 67, 0.08), 0 1px 2px 0 rgba(60, 64, 67, 0.12)',
        'm3-fab': '0 4px 12px 0 rgba(26, 115, 232, 0.25), 0 1px 3px 0 rgba(60, 64, 67, 0.16)',
      },
    },
  },
  plugins: [],
};
