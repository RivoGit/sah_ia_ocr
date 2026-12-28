/** Thème SAH-IA OCR — jetons repris de sahaza-group.com */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { DEFAULT: v("brand"), 700: v("brand-700"), 300: v("brand-300"), 50: v("brand-50") },
        flare: v("flare"),
        star: v("star"),
        ink: { DEFAULT: v("ink"), soft: v("ink-soft") },
        muted: v("muted"),
        line: v("line"),
        paper: v("paper"),
        surface: v("surface"),
        canvas: v("canvas"),
        ok: v("ok"),
        warn: v("warn"),
      },
      fontFamily: {
        title: ['"Fraunces Variable"', '"Fraunces"', "Georgia", "serif"],
        sans: ['"Barlow"', "system-ui", "-apple-system", '"Segoe UI"', "Roboto", "sans-serif"],
      },
      fontSize: { xs: ["12.5px", "17px"], sm: ["14.5px", "21px"] },
      borderRadius: { sm: "9px", DEFAULT: "14px", lg: "22px" },
      boxShadow: {
        soft: "0 1px 2px rgba(20,16,25,.06), 0 4px 14px rgba(20,16,25,.05)",
        card: "0 10px 34px -12px rgba(20,16,25,.22)",
        lift: "0 30px 70px -28px rgba(20,16,25,.4)",
      },
      transitionTimingFunction: { sahaza: "cubic-bezier(.22,.61,.36,1)" },
    },
  },
  plugins: [],
};
