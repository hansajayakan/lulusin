/** Konfigurasi Tailwind untuk Lulusin. Build: lihat frontend/README.md */
module.exports = {
  content: ["../app/templates/**/*.html"],
  theme: {
    extend: {
      colors: {
        ibikkg: { 900: "#0b1f3a", 800: "#12315c", 700: "#1a4580", 100: "#e6eef8" },
      },
    },
  },
  plugins: [],
};
