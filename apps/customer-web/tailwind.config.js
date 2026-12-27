/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        night: {
          950: "#0B1220",
          900: "#111C33",
          700: "#1E2E4F",
        },
        brand: {
          DEFAULT: "#16A34A",
          dark: "#15803D",
        },
        accent: {
          DEFAULT: "#F59E0B",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
