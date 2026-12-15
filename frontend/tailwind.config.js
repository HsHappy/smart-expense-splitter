/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: '#F6F7F9',
        surface: '#FFFFFF',
        hairline: '#E2E8F0',
        slateInk: {
          primary: '#0F172A',
          secondary: '#475569',
        },
        pine: {
          DEFAULT: '#0F766E',
          hover: '#115E59',
          light: '#F0FDFA',
        },
        amberPending: {
          DEFAULT: '#B45309',
          light: '#FFFBEB',
        },
        crimsonDebt: {
          DEFAULT: '#BE123C',
          light: '#FFF1F2',
        },
      },
    },
  },
  plugins: [],
}
