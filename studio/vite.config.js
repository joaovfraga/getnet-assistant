import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const studioDir = import.meta.dirname;
const reportsDir = path.resolve(studioDir, "../evals/reports");
const api = "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(studioDir, "src"),
      // Published evaluation reports, imported read-only as JSON (research D5).
      "@reports": reportsDir,
    },
  },
  server: {
    port: 5173,
    // Same-origin dev proxy: the browser only calls relative paths (contracts/studio.md §1).
    proxy: {
      "/v1": api,
      "/healthz": api,
      "/readyz": api,
    },
    // The dev server may read only the Studio and the two published reports.
    fs: {
      allow: [
        studioDir,
        path.join(reportsDir, "baseline.json"),
        path.join(reportsDir, "final.json"),
      ],
    },
  },
  test: {
    environment: "jsdom",
  },
});
