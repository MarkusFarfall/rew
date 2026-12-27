import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
export default defineConfig({
  root: resolve("desktop/ui"),
  base: "./",
  plugins: [react()],
  build: { outDir: resolve("desktop/web"), emptyOutDir: true },
});
