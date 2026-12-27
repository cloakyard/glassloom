// The right side of the Glassloom card uses the same still image as the landing hero.
import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { chromium } from "playwright";
import { icons } from "./brand.mjs";

const site = new URL("../", import.meta.url);
const read = (file, encoding) => readFile(new URL(file, site), encoding);
const config = JSON.parse(await read("design/social.json", "utf8"));
const escape = (text) => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const image = async (path, type) => `data:image/${type};base64,` + await read(path, "base64");
const values = {
  NAME: escape(config.name),
  HOST: new URL(config.url).hostname,
  TITLE: escape(config.headline[0]),
  SUBTITLE: escape(config.headline[1]),
  DESCRIPTION: config.description.map(escape).join("<br />"),
  ART_ALT: escape(config.artAlt),
  LOGO: await image(`public/brand/${icons[36]}`, "png"),
  ARTWORK: await image("src/assets/glass-study.webp", "webp"),
  SHOWCASE_CSS: await read("src/styles/showcase.css", "utf8"),
};
const template = await read("design/social.html", "utf8");
const html = template.replace(/__([A-Z_]+)__/g, (_, key) => {
  assert(Object.hasOwn(values, key), key);
  return values[key];
});
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, colorScheme: "light" });
  await page.setContent(html);
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].map((image) => image.decode()));
    for (const node of document.querySelectorAll("header,h1,p,.artwork,footer")) {
      const box = node.getBoundingClientRect();
      if (box.left < 0 || box.top < 0 || box.right > 1200 || box.bottom > 630 || node.scrollWidth > node.clientWidth + 1)
        throw new Error("Social card content overflows at " + node.tagName);
    }
  });
  const card = await page.screenshot();
  assert(card.length < 512 * 1024, "Social cards must fit in 512 KiB");
  await writeFile(new URL("public/og.png", site), card);
} finally {
  await browser.close();
}
