import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    // El navegador ve una sola dirección, igual que en producción
    proxy: { "/api": process.env.HEMOSTOCK_API ?? "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: "src/pruebas/preparar.ts",
    css: false,
  },
});
