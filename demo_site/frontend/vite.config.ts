import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 開發伺服器將 /api 代理到本機的 FastAPI (port 8000)，
// 讓前端 `fetch("/api/...")` 走相對路徑，不需設定後端 CORS。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
