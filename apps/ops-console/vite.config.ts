import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src"), "@goan/map-style": path.resolve(__dirname, "../../packages/mobile/src/mapBase.ts") },
  },
  server: {
    port: 5174,
    proxy: {
      "/api": { target: "http://localhost:8000" },
      "/static": { target: "http://localhost:8000", changeOrigin: true },
      "/ws": { target: "ws://localhost:8000", ws: true },
    },
  },
});
