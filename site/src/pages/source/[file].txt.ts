import type { APIRoute } from "astro";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { sources } from "../../source";

export function getStaticPaths() {
  const routes = new Map<string, string>();
  return sources.map(({ path, file }) => {
    const previous = routes.get(file);
    if (previous) {
      throw new Error(`/source/${file}.txt maps to both ${previous} and ${path}`);
    }
    routes.set(file, path);
    return { params: { file }, props: { path } };
  });
}

export const GET: APIRoute = async ({ props }) => {
  const body = await readFile(resolve("..", props.path), "utf8");
  return new Response(body, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
};
