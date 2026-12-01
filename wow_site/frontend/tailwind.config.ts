import type { Config } from "tailwindcss";

export default {
  // `lib/` 也要掃：`lib/admin-dashboard.ts` 的狀態徽章 class 只出現在那裡，
  // 漏掉這個 glob 會讓深色模式的樣式被 purge（畫面上看起來像「沒上色」）。
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        surface: "#FAFAFA",
        night: "#0B1210",
        "night-card": "#111A17",
        "night-soft": "#0E1613",
        "night-border": "#25332D",
        cream: "#FBF3E2",
        "cream-card": "#FDF9F0",
        forest: "#123D2C",
        "forest-soft": "#1E6B4C",
        gold: "#F0B93B",
        "home-night": "#0A1511",
        "home-night-card": "#15231D",
        "home-night-soft": "#22352B",
        "home-night-border": "#24382E",
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          '"Noto Sans TC"',
          '"PingFang TC"',
          '"Microsoft JhengHei"',
          "sans-serif",
        ],
        display: ["var(--font-display)", "sans-serif"],
      },
      keyframes: {
        "fade-in": {
          from: { opacity: "0" },
          to: { opacity: "1" },
        },
      },
      animation: {
        "fade-in": "fade-in 0.3s ease-out both",
      },
    },
  },
  plugins: [],
} satisfies Config;
