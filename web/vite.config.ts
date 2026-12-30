import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // In development the browser talks to one address, as it does in production, so cookies work and CORS isn't needed.
  server: { port: 3701, proxy: { "/api": "http://localhost:8700" } },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
