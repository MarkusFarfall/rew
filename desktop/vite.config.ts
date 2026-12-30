import { defineConfig } from "vite";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
export default defineConfig({
  root: resolve("desktop/ui"),
  base: "./",
  resolve:{dedupe:["react","react-dom"]},
  plugins: [react(), {
    name: "studio-agent",
    enforce: "pre",
    transform(code, id) {
      const path=id.replace(/\\/g,"/").split("?")[0];
      if (!/\/src\/(?:prompts\/(?:build|shared)\.ts|tasks\.ts|NewTask\.tsx)$/.test(path)) return;
      const agent = "mcp-agent-v12.21.zip";
      const digest = createHash("sha256").update(readFileSync(resolve(agent))).digest("hex");
      const webDigest = createHash("sha256").update(readFileSync(resolve(agent))).digest("hex");
      return code.replace("__STUDIO_WEB_SHA__",webDigest).replace(/studio-v[\d.]+\/mcp-agent-v[\d.]+\.zip/g, "studio-v7.0.0/"+agent)
        .replace(/mcp-agent-v[\d.]+\.zip/g,agent)
        .replace(/(KIT_SHA256 = ")[a-f0-9]{64}/, "$1"+digest);
    },
  }],
  build: { outDir: resolve("desktop/web"), emptyOutDir: true },
});
