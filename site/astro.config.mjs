import { fileURLToPath } from "node:url";
import { defineConfig } from "astro/config";

const local = (path) => fileURLToPath(new URL(path, import.meta.url));
export default defineConfig({
  output: "static",
  devToolbar: { enabled: false },
  vite: {
    server: { fs: { allow: [local("."), local("../docs"), local("../evidence/macos"), local("../evidence/linux/windows")] } },
  },
});
