/** Konfigurasi Tailwind untuk Lulusin. Build: lihat frontend/README.md */
module.exports = {
  content: ["../app/templates/**/*.html"],
  theme: {
    extend: {
      fontFamily: { sans: ['"Schibsted Grotesk"', "sans-serif"] },
      // Sudut kecil dan tanpa bayangan: kotak putih seperti lembar kertas, bukan kartu mengambang
      borderRadius: { md: "3px", lg: "4px", xl: "4px", "2xl": "4px" },
      boxShadow: { sm: "none", DEFAULT: "none", md: "none" },
      colors: {
        ibikkg: { 900: "#0b1f3a", 800: "#12315c", 700: "#1a4580", 100: "#e6eef8" },
        meja: "#dbe4f0",
      },
    },
  },
  plugins: [],
};
