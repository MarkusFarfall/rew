import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import { resolve } from "node:path";
export default defineConfig({
  root: resolve("desktop/ui"),
  base: "./",
  define: {
    __STUDIO_AGENT_SHA__: JSON.stringify(createHash("sha256").update(readFileSync("mcp-agent-v11.3.zip")).digest("hex")),
  },
  plugins: [react()],
  build: { outDir: resolve("desktop/web"), emptyOutDir: true },
});
