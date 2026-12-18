import { mkdirSync, statSync, writeFileSync } from "node:fs";

const output = new URL("../.wrangler/", import.meta.url);
const sizes = {};
for (const version of ["0.1", "0.2"]) {
  const path = `/media/glassloom-${version}-preview.mp4`;
  sizes[path] = statSync(new URL("../dist" + path, import.meta.url)).size;
}
mkdirSync(output, { recursive: true });
writeFileSync(new URL("film-size.json", output), JSON.stringify(sizes));
