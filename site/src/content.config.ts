import { defineCollection } from "astro:content";
import { glassloomDocs } from "./docs/guide-loader.mjs";
import { docsSchema } from "@astrojs/starlight/schema";

export const collections = {
  docs: defineCollection({ loader: glassloomDocs(), schema: docsSchema() }),
};
