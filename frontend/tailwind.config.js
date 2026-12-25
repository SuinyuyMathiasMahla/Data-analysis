/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
      colors: { brand: { 50: "#eef4ff", 100: "#dbe7ff", 500: "#3b6ef0", 600: "#2d57d1", 700: "#2446a8" } },
    },
  },
  plugins: [],
};
