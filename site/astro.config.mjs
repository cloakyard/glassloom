import { fileURLToPath } from "node:url";
import { defineConfig } from "astro/config";

import starlight from "@astrojs/starlight";
import { sidebar } from "./src/docs/sidebar.mjs";

const local = (path) => fileURLToPath(new URL(path, import.meta.url));
export default defineConfig({
  site: "https://glassloom.cloakyard.com",
  output: "static",
  integrations: [starlight({
    title: "Glassloom Docs",
    favicon: "/cloakyard-mark.svg",
    logo: { src: "./public/cloakyard-mark.svg" },
    social: [{ icon: "github", label: "GitHub", href: "https://github.com/cloakyard/glassloom" }],
    disable404Route: true,
    sidebar,
    customCss: ["./src/styles/docs.css"],
  })],
  markdown: {
    shikiConfig: { themes: { light: "github-light", dark: "github-dark" }, defaultColor: false },
  },
  devToolbar: { enabled: false },
  vite: {
    server: { fs: { allow: [local("."), local("../docs"), local("../evidence/macos"), local("../evidence/linux/windows"), local("../evidence/interaction")] } },
  },
});
