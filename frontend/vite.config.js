import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the UI calls /api/... and Vite proxies it to the FastAPI backend (no CORS setup needed).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": process.env.VITE_PROXY_TARGET || "http://localhost:8000" } },
  build: { chunkSizeWarningLimit: 1200 },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/__tests__/setup.js"], testTimeout: 60000, env: { VITE_API_URL: process.env.E2E_API || "" } },
});
