import { fileURLToPath } from "node:url";
import { defineConfig } from "astro/config";

const local = (path) => fileURLToPath(new URL(path, import.meta.url));
export default defineConfig({
  site: "https://glassloom.cloakyard.com",
  output: "static",
  markdown: {
    shikiConfig: { themes: { light: "github-light", dark: "github-dark" }, defaultColor: false },
  },
  devToolbar: { enabled: false },
  vite: {
    server: { fs: { allow: [local("."), local("../docs"), local("../evidence/macos"), local("../evidence/linux/windows"), local("../evidence/interaction")] } },
  },
});
