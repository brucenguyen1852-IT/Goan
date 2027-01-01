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
      "/api": { target: "http://127.0.0.1:8131" },
      "/static": { target: "http://127.0.0.1:8131", changeOrigin: true },
      "/ws": { target: "ws://127.0.0.1:8131", ws: true },
    },
  },
});
