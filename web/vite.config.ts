import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, /api calls go to the FastAPI server on :8080. In production, FastAPI serves the built files itself.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:8080" } },
});
