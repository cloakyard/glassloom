import assert from "node:assert/strict";
import { chromium, firefox, webkit } from "playwright";
import { sidebar } from "../src/docs/sidebar.mjs";

const origin = process.env.SITE_URL || "http://127.0.0.1:4321";
const pages = [
  ["/", ".chapter > div > p"],
  ["/privacy/", ".site-prose p"],
  ["/components/", ".site-prose p"],
  ["/docs/", ".sl-markdown-content > p"],
  ["/docs/add-a-glass-button/", ".sl-markdown-content > p"],
  ["/docs/try-glassloom-03/", ".sl-markdown-content > p"],
];

// Changing root text size keeps the viewport fixed. This catches layouts
// that only adapt to browser zoom, especially at the sidebar breakpoints.
function measure({ reading, root }) {
  document.documentElement.style.fontSize = root + "px";
  const sample = document.querySelector(reading);
  const body = getComputedStyle(sample);
  const heading = getComputedStyle(document.querySelector("h1"));
  const issues = [];
  // These samples are ordinary prose on the solid page, outside all glass studies.
  const luminance = color => {
    if (!color.startsWith("rgb(")) throw new Error("Expected an opaque text or page color, got " + color);
    const [r, g, b] = color.match(/\d+/g).map(value => {
      const channel = Number(value) / 255;
      return channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4;
    });
    return .2126 * r + .7152 * g + .0722 * b;
  };
  const text = luminance(body.color);
  const background = luminance(getComputedStyle(document.body).backgroundColor);
  if ((Math.max(text, background) + .05) / (Math.min(text, background) + .05) < 4.5) issues.push("contrast");
  if (parseFloat(body.fontSize) !== root * 1.0625) issues.push("reading size");
  if (parseFloat(body.lineHeight) < parseFloat(body.fontSize) * 1.5) issues.push("leading");
  if (!body.fontFamily.includes("system-ui")) issues.push("system font");
  if (parseFloat(heading.fontSize) <= parseFloat(body.fontSize)) issues.push("title hierarchy");
  if (heading.letterSpacing !== "normal") issues.push("title tracking");
  if (document.documentElement.scrollWidth > innerWidth + 1) issues.push("page overflow");
  if (sample.clientWidth < innerWidth * 0.3) issues.push("narrow column");

  const docs = location.pathname.startsWith("/docs/");
  const title = document.querySelector(docs ? ".site-title span" : ".site-header .site-brand");
  const clipped = element => !element.clientWidth || element.scrollWidth > element.clientWidth + 1;
  if (clipped(title)) issues.push("brand clipped");
  if (clipped(sample)) issues.push("prose clipped");
  const header = docs
    ? ".site-title, button[data-open-modal], .sl-menu-button, .right-group select"
    : ".site-header .site-brand, .mobile-nav summary, .site-header .desktop-nav a";
  const controls = [...document.querySelectorAll(header)].filter(el => el.clientWidth);
  if (controls.length < (docs ? 3 : 2)) issues.push("missing navigation");
  for (const el of controls) {
    const { left, right, top, bottom } = el.getBoundingClientRect();
    const hit = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
    if (left < -1 || right > innerWidth + 1 || top < -1 || !el.contains(hit)) {
      issues.push("unreachable " + el.outerHTML.slice(0, 72));
    }
    if (el.matches("button, summary") && Math.min(right - left, bottom - top) < 44) {
      issues.push("small target " + el.getAttribute("aria-label"));
    }
  }
  return issues;
}

async function checkAllGuides(page) {
  const topics = sidebar.flatMap(group => group.items || [group])
    .map(item => item.link).filter(link => link.startsWith("/docs/"));
  for (const url of topics) {
    assert.equal((await page.goto(url)).status(), 200, url);
    for (const width of [320, 800, 1152, 1440]) {
      await page.setViewportSize({ width, height: 844 });
      const overflow = await page.evaluate(() => {
        document.documentElement.style.fontSize = "32px";
        const elements = document.querySelectorAll("html, h1, h2, h3, h4, .sl-markdown-content > p, .site-title span");
        return [...elements].filter(el => el.scrollWidth > el.clientWidth + 1)
          .map(el => el.tagName + " " + el.innerText.slice(0, 48));
      });
      assert.deepEqual(overflow, [], url + " at " + width);
    }
  }
  console.log(topics.length, "documentation pages passed at 200% across four widths");
}

// Pagefind's search field and index are only available in the production build.
async function checkMobileDocs(page) {
  await page.locator(".sl-menu-button").tap();
  const sidebar = page.locator("#starlight__sidebar");
  await sidebar.waitFor({ state: "visible" });
  assert(await sidebar.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  await page.keyboard.press("Escape");
  await sidebar.waitFor({ state: "hidden" });
  await page.locator("site-search button[data-open-modal]").tap();
  const dialog = page.locator("site-search dialog");
  const input = dialog.getByRole("textbox");
  await input.fill("glass");
  await dialog.locator(".pagefind-ui__result-link").first().waitFor();
  assert(await input.evaluate(el => {
    const style = getComputedStyle(el);
    const padding = parseFloat(style.paddingInlineStart) + parseFloat(style.paddingInlineEnd);
    return parseFloat(style.fontSize) >= 32 && el.getBoundingClientRect().width - padding >= 140;
  }), "The cancel action leaves too little room for the query");
  assert(await dialog.locator(".dialog-frame").evaluate(el => el.scrollWidth <= el.clientWidth + 1),
    "Search results overflow the dialog");
  await dialog.locator("button[data-close-modal]").tap();
  await dialog.waitFor({ state: "hidden" });
}

for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({ baseURL: origin, hasTouch: true, reducedMotion: "reduce" });
    const failures = [];
    let checks = 0;
    for (const [url, reading] of pages) {
      await page.goto(url);
      await page.locator(reading).first().waitFor({ state: "attached" });
      for (const colorScheme of ["light", "dark"]) {
        await page.emulateMedia({ colorScheme });
        if (url.startsWith("/docs/")) await page.locator(`html[data-theme="${colorScheme}"]`).waitFor();
        for (const width of [320, 390, 800, 820, 1152, 1440]) {
          await page.setViewportSize({ width, height: 844 });
          for (const root of [16, 32]) {
            const issues = await page.evaluate(measure, { reading, root });
            if (issues.length) failures.push({ url, width, root, colorScheme, issues });
            checks++;
          }
          if (width === 320 && url === "/docs/") await checkMobileDocs(page);
        }
      }
    }
    assert.deepEqual(failures, []);
    console.log(engine.name(), browser.version(), checks, "typography layouts passed");
    if (engine === chromium) await checkAllGuides(page);
  } finally {
    await browser.close();
  }
}
