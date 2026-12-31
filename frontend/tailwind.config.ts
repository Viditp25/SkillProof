import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "monospace"],
      },
      colors: {
        ink: "#09090B",
        canvas: "#FAFAFA",
        surface: "#FFFFFF",
        hairline: "#E4E4E7",
        emeraldAccent: "#059669",
        amberAccent: "#D97706",
        slateMuted: "#64748B",
        bugRed: "#DC2626",
        bugRedDark: "#991B1B",
      },
    },
  },
  plugins: [],
};

export default config;
