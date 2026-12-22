import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rolldownOptions: {
      input: {
        main: path.resolve(import.meta.dirname, "index.html"),
        replay: path.resolve(import.meta.dirname, "replay.html"),
      },
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api/": "http://127.0.0.1:8000",
      "/openapi.json": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
    },
  },
});
