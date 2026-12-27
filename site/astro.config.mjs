import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "astro/config";

import starlight from "@astrojs/starlight";
import { darkIcons, icons, iconUrls } from "./scripts/brand.mjs";
import { registryVersion } from "./scripts/registry-version.mjs";
import { sidebar } from "./src/docs/sidebar.mjs";

const card = readFileSync(new URL("./public/og.png", import.meta.url));
const cardRevision = createHash("sha256").update(card).digest("hex").slice(0, 12);
const marks = { light: iconUrls(icons), dark: iconUrls(darkIcons) };
const local = (path) => fileURLToPath(new URL(path, import.meta.url));
export default defineConfig({
  site: "https://glassloom.cloakyard.com",
  output: "static",
  integrations: [starlight({
    title: "Glassloom Docs",
    favicon: marks.light[64],
    logo: { light: `./public/brand/${icons[72]}`, dark: `./public/brand/${darkIcons[72]}`, alt: "" },
    components: { Head: "./src/components/DocsHead.astro" },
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
    define: {
      "import.meta.env.GLASSLOOM_CARD_REVISION": JSON.stringify(cardRevision),
      "import.meta.env.GLASSLOOM_MARKS": JSON.stringify(marks),
      "import.meta.env.GLASSLOOM_VERSION": JSON.stringify(registryVersion),
    },
    server: { fs: { allow: [local("."), local("../docs"), local("../evidence/macos"), local("../evidence/performance/metal"), local("../evidence/linux/windows"), local("../evidence/interaction"), local("../evidence/web"), local("../reference/groups"), local("../ports/web"), local("../shaders")] } },
  },
});
