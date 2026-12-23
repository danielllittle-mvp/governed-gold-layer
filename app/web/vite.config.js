import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // During development, requests for data go to the Python service.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
