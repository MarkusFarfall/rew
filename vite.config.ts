import { readFileSync } from "node:fs";
import path from "path";
import { fileURLToPath } from "url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// https://vite.dev/config/
export default defineConfig({
  define: {
    __AGENT_DATA__: JSON.stringify("data:application/zip;base64," + readFileSync(path.join(__dirname, "mcp-agent-v11.4.zip")).toString("base64")),
    __KIT_DATA__: JSON.stringify("data:application/zip;base64," + readFileSync(path.join(__dirname, "mcp-bridge-kit-v11.4.zip")).toString("base64")) },
  plugins: [react(), tailwindcss(), viteSingleFile()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  server: {
    // Allow the sandbox preview host (and any local host) in `vite dev`.
    allowedHosts: true,
  },
});
