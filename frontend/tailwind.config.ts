import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#f0f7f2", 100: "#dcefe2", 200: "#b9dfc6", 500: "#22804a", 600: "#1b6d3e", 700: "#166534", 800: "#12502a", 900: "#0d3b1f",
        },
        cream: "#fbf8f1",
      },
      fontFamily: {
        sans: ["var(--font-noto)", "var(--font-noto-deva)", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
