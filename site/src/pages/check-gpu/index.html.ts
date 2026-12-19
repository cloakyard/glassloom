import type { APIRoute } from "astro";
import { readFile } from "node:fs/promises";
import { buildGPUCheck } from "../../../../ports/web/gpu-check.mjs";

// Keep the hosted page byte-identical to the standalone phone diagnostic.
export const GET: APIRoute = async () => {
  const [template, shader, license] = await Promise.all([
    readFile("../ports/web/example/check-gpu.html", "utf8"),
    readFile("../shaders/glass.wgsl", "utf8"),
    readFile("../LICENSE", "utf8"),
  ]);
  return new Response(buildGPUCheck(template, shader, license), {
    headers: { "Content-Type": "text/html; charset=utf-8" },
  });
};
