import { mkdirSync, statSync, writeFileSync } from "node:fs";

const output = new URL("../.wrangler/", import.meta.url);
const path = "/media/glassloom-0.3-studio.mp4";
const sizes = { [path]: statSync(new URL("../dist" + path, import.meta.url)).size };
mkdirSync(output, { recursive: true });
writeFileSync(new URL("film-size.json", output), JSON.stringify(sizes));
