/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: '#1677F9',
        darkBlue: '#124DA6',
        background: '#F5F9FF',
        white: '#FFFFFF',
        text: '#14243A',
        secondary: '#64748B',
        border: '#E2EAF5',
      },
    },
  },
  plugins: [],
}
