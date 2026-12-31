import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { docsLoader } from "@astrojs/starlight/loaders";
import GithubSlugger from "github-slugger";
import { fromMarkdown } from "mdast-util-from-markdown";
import { toString } from "mdast-util-to-string";
import { groups, includeChapter } from "./sidebar.mjs";
import { readingLinks } from "./reading-links.mjs";

const guide = new URL("../../../docs/integration.md", import.meta.url);
const sentences = new Intl.Segmenter("en", { granularity: "sentence" });
const listed = groups.flatMap(([, topics]) => topics.map(([slug]) => slug));

function chaptersOf(source) {
  const chapters = [];
  const anchors = new Map();
  const slugger = new GithubSlugger();
  let chapter;
  let chapterSlugs;
  for (const node of fromMarkdown(source).children) {
    if (node.type === "paragraph" && chapter && !chapter.description) {
      const paragraph = toString(node).replace(/\s+/g, " ").trim();
      chapter.description = sentences.segment(paragraph).containing(0)?.segment.trim();
    }
    if (node.type !== "heading") continue;
    const heading = node;
    const title = toString(heading);
    const slug = slugger.slug(title);
    if (heading.depth === 2) {
      chapter = { slug, title, start: heading.position.start.offset, body: heading.position.end.offset, subheadings: [] };
      chapterSlugs = new GithubSlugger();
      chapters.push(chapter);
      anchors.set(slug, `/docs/${slug}/`);
    } else if (chapter) {
      anchors.set(slug, `/docs/${chapter.slug}/#${chapterSlugs.slug(title)}`);
      chapter.subheadings.push(heading.position.start.offset - chapter.body);
    }
  }
  if (listed.length !== chapters.length || new Set(listed).size !== chapters.length ||
      chapters.some(c => !listed.includes(c.slug))) {
    throw new Error("Each integration guide chapter needs one documentation sidebar entry.");
  }
  return { chapters, anchors };
}

function resolveLink(href, anchors) {
  if (href.startsWith("#") || href.startsWith("/guide/#") || href.startsWith("integration.md#")) {
    const target = anchors.get(href.split("#")[1]);
    if (!target) throw new Error("Unknown integration guide heading: " + href);
    return target;
  }
  if (/^(?:roadmap|components)\.md(?:#|$)/.test(href)) return "/" + href.replace(".md", "/");
  if (/^(?:\.\.\/|[\w-]+\.md(?:#|$))/.test(href)) {
    const branch = /^agent-inspection\.md(?:#|$)/.test(href) ? "dev" : "main";
    return new URL(href, `https://github.com/cloakyard/glassloom/blob/${branch}/docs/integration.md`).href;
  }
  return href;
}

export function glassloomDocs() {
  return {
    name: "glassloom-docs",
    async load(context) {
      // Ordinary authored Starlight pages and chapters from the existing guide
      // live in the same collection and use Astro's configured Markdown renderer.
      await docsLoader().load(context);
      let previous = [];
      async function loadGuide() {
        const source = await readFile(guide, "utf8");
        const { chapters, anchors } = chaptersOf(source);
        const ids = [];
        for (const [i, chapter] of chapters.entries()) {
          const id = "docs/" + chapter.slug;
          if (!includeChapter(chapter.slug)) {
            context.store.delete(id);
            continue;
          }
          let body = source.slice(chapter.body, chapters[i + 1]?.start);
          // The chapter title becomes h1. Shift ATX subheadings before rendering
          // so Starlight generates its own permalinks and table of contents.
          for (const offset of chapter.subheadings.toReversed()) {
            body = body.slice(0, offset) + body.slice(offset + 1);
          }
          const fileURL = new URL(`../content/docs/${id}.md`, import.meta.url);
          const rendered = await context.renderMarkdown(body, { fileURL });
          rendered.html = readingLinks(rendered.html).replace(/href="([^"]+)"/g, (_, href) =>
            `href="${resolveLink(href, anchors)}"`);
          const data = await context.parseData({ id, data: {
            title: chapter.title,
            description: chapter.description,
            editUrl: "https://github.com/cloakyard/glassloom/edit/dev/docs/integration.md",
          } });
          context.store.set({ id, data, body, rendered });
          ids.push(id);
        }
        for (const old of previous) if (!ids.includes(old)) context.store.delete(old);
        previous = ids;
      }
      await loadGuide();
      const path = fileURLToPath(guide);
      context.watcher?.add(path);
      context.watcher?.on("change", async changed => {
        if (changed === path) await loadGuide();
      });
    },
  };
}
