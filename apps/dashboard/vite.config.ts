import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({
  plugins: [tailwindcss()],
  server: {
    host: "127.0.0.1",
    proxy: {
      "/health": { target: "http://127.0.0.1:8000" },
      "/api": { target: "http://127.0.0.1:8000" },
    },
  },
});
