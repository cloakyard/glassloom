import { mkdirSync, statSync, writeFileSync } from "node:fs";

const output = new URL("../.wrangler/", import.meta.url);
const film = new URL("../dist/media/glassloom-0.1-preview.mp4", import.meta.url);
mkdirSync(output, { recursive: true });
writeFileSync(new URL("film-size.json", output), JSON.stringify(statSync(film).size));
