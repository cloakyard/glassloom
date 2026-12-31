import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium, firefox, webkit } from "playwright";
import { registryVersion } from "./registry-version.mjs";

const origin = process.env.SITE_URL || "http://127.0.0.1:4321";
const pages = ["/", "/showcase/", "/showcase/calibration/", "/showcase/web/", "/showcase/library/", "/showcase/navigation/", "/showcase/layout/", "/showcase/folders/", "/showcase/drawing/", "/showcase/materials/", "/showcase/palette/", "/showcase/search/", "/showcase/splits/", "/showcase/waypoints/", "/showcase/atlas/", "/showcase/table/", "/showcase/almanac/", "/showcase/studio/", "/showcase/shapes/", "/showcase/notebook/", "/showcase/dispatch/", "/showcase/lightbox/", "/showcase/postcard/", "/showcase/folio/", "/showcase/quill/", "/showcase/daybreak/", "/showcase/paths/", "/showcase/collections/", "/showcase/scroll-bars/", "/showcase/adaptive/", "/showcase/toolbar/", "/showcase/layers/", "/showcase/studies/", "/guide/", "/components/", "/roadmap/", "/source/", "/privacy/"];

async function checkPreviewFilm(page) {
  await page.goto(origin);
  assert.deepEqual(await page.evaluate(() => performance.getEntriesByType("resource")
    .filter(item => /glassloom-(0\.2-preview|0\.3-studio)\.mp4$/.test(item.name))
    .map(item => item.name)), [], "Loading the page fetched a film");
  // The comparison is several screens down. Native lazy loading alone can
  // fetch the entire 21-frame atlas and reference on the first paint.
  if (await page.evaluate(() => matchMedia("(scripting: enabled)").matches)) {
    assert.deepEqual(await page.evaluate(() => performance.getEntriesByType("resource")
      .filter(item => /\/(gpui-strength|swiftui-clear)\./.test(item.name)).map(item => item.name)), []);
  }
  const studio = page.locator("#glass-studio");
  const recording = studio.locator("video");
  const disclosure = studio.locator("summary");
  await disclosure.focus();
  await disclosure.press("Enter");
  await recording.waitFor({state: "visible"});
  assert.equal(await recording.evaluate(v => v.paused && v.controls && v.preload === "none"), true);
  await recording.evaluate(v => {
    v.textTracks[0].mode = "hidden";
    v.muted = true;
    return v.play();
  });
  await page.waitForFunction(() => {
    const v = document.querySelector("#glass-studio video");
    return v.currentTime > .1 && v.textTracks[0].cues?.length === 5;
  });
  assert.deepEqual(await recording.evaluate(v => [v.videoWidth, v.videoHeight, Math.round(v.duration * 10)]),
    [1920, 816, 148]);
  await disclosure.click();
  await page.waitForFunction(() => document.querySelector("#glass-studio video").paused);
  await page.goto(new URL("/showcase/preview/", origin).href);
  await page.waitForURL("**/#film");
  assert(await recording.isVisible(), "The preview link opens the current recording");
}

const {metal, clear, regular} = JSON.parse(await readFile(new URL("../src/assets/metrics.json", import.meta.url)));
const {revision, reports} = JSON.parse(await readFile(new URL("../../docs/studies.json", import.meta.url)));
const archive = "https://github.com/cloakyard/glassloom/blob/" + revision + "/";
const reportUrl = path => Object.hasOwn(reports, path)
  ? archive + path : "https://github.com/cloakyard/glassloom/blob/dev/" + path;
const metalOS = metal.conditions.os.replace(/^Version /,"macOS ").split(" (")[0];

async function checkTimings(page) {
  const timings = page.locator("#performance");
  const panel = timings.locator("[data-run]:visible");
  const { runs } = metal;
  assert.equal(await panel.getAttribute("data-run"), "24-3840-120");
  for (const run of runs.filter(r => r.mode === "shared")) {
    for (const name of ["controls", "width", "target_hz"]) {
      const input = timings.locator(`input[name="${name}"][value="${run[name]}"]`);
      await input.locator("..").click();
      assert(await input.isChecked());
    }
    const independent = runs.find(r => r.mode === "independent" && r.width === run.width
      && r.target_hz === run.target_hz && r.controls === run.controls);
    const savings = Math.round(100 * (1 - run.gpu_p95_ms / independent.gpu_p95_ms));
    assert.equal(await panel.locator("strong").innerText(), savings + "% less GPU time at p95");
    const results = await panel.locator(".result").allTextContents();
    assert.equal(results.length, 2);
    const bars = await panel.locator(".result i").evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().width));
    assert(bars[0] > 0 && Math.abs(bars[1] / bars[0] - run.gpu_p95_ms / independent.gpu_p95_ms) < .001,
      "The bars should compare GPU times on a common scale");
    assert((await panel.innerText()).includes(metalOS));
    const latency = await panel.locator(".latency").innerText();
    assert(latency.includes((1000/run.target_hz).toFixed(2)+" ms"));
    for (const [index, r] of [independent, run].entries()) {
      assert(results[index].includes(r.gpu_p95_ms.toFixed(2) + " ms"));
      assert(latency.includes(r.latency_p95_ms.toFixed(2)));
    }
  }
}

async function checkSmallMarks(page) {
  await page.waitForFunction(() =>
    document.querySelector(".site-mark").currentSrc.includes("glassloom-dark-") ===
      matchMedia("(prefers-color-scheme: dark)").matches);
  await page.locator(".site-mark").evaluate(async mark => {
    await mark.decode();
    if (mark.width !== 36 || mark.height !== 36) throw Error("Header mark resized");
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    for (const size of [16, 32, 64, 36 * devicePixelRatio]) {
      const image = new Image();
      image.src = size === 36 * devicePixelRatio ? mark.currentSrc
        : document.querySelector(`link[rel="icon"][sizes="${size}x${size}"]${dark ? "[media]" : ":not([media])"}`).href;
      await image.decode();
      if (image.width !== size || image.height !== size) throw Error("Wrong resolution " + image.src);
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = size;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(image, 0, 0);
      const pixels = ctx.getImageData(0, 0, size, size).data;
      if (pixels[3] !== 0) throw Error("Circular mask lost on " + image.src);
      const sample = (x, y) => {
        const i = (Math.floor(y * size) * size + Math.floor(x * size)) * 4;
        return pixels.slice(i, i + 3);
      };
      const field = sample(.5, .1);
      if (dark ? Math.max(...field) > 100 : Math.min(...field) < 190)
        throw Error("Wrong field color in " + image.src);
      // Follow the rising strands through the lens. The top strand is
      // deliberately pale where the glass catches the light.
      for (const [x, rows] of [[.4, [.43, .54, .66]], [.5, [.35, .49, .60]]]) {
        rows.forEach((y, channel) => {
          const rgb = sample(x, y);
          const other = Math.max(rgb[(channel + 1) % 3], rgb[(channel + 2) % 3]);
          if (rgb[channel] < other + 20) throw Error(`Lost RGB strand ${channel} in ${image.src}`);
        });
      }
    }
  });
}

async function checkNavigation(page) {
  await page.setViewportSize({ width: 390, height: 780 });
  await page.goto(new URL("/showcase/", origin).href);
  const menu = page.locator(".mobile-nav");
  const summary = menu.locator("summary");
  const main = page.locator("main");
  const top = await main.evaluate(el => el.offsetTop);
  await summary.focus();
  await page.keyboard.press("Enter");
  assert.equal(await main.evaluate(el => el.offsetTop), top, "Opening the menu must not shift the page");

  // Keep the same destination when the header swaps at a container breakpoint.
  await menu.locator('a[href="/docs/"]').focus();
  await page.setViewportSize({ width: 1024, height: 740 });
  await page.waitForFunction(() => document.activeElement.matches('.desktop-nav a[href="/docs/"]'));
  assert(!await menu.evaluate(el => el.open));
  await page.setViewportSize({ width: 667, height: 240 });
  await page.waitForFunction(() => document.activeElement.matches(".mobile-nav summary"));
  await page.keyboard.press("Enter");
  assert(await menu.locator("nav").evaluate(el => el.getBoundingClientRect().bottom <= innerHeight));
  await menu.locator("a").last().focus();
  await page.keyboard.press("Escape");
  assert(await summary.evaluate(el => !el.parentElement.open && document.activeElement === el));
  await page.keyboard.press("Enter");
  await main.locator("a").first().focus();
  assert(!await menu.evaluate(el => el.open), "Moving focus into the page must dismiss the menu");
}

async function checkShell(page, route, width, textSize) {
  await page.setViewportSize({ width, height: 900 });
  await page.goto(new URL(route, origin).href);
  await page.evaluate(size => { document.documentElement.style.fontSize = size + "px"; }, textSize);
  assert.equal(await page.locator("h1").count(), 1);
  assert.match(await page.title(), /Glassloom/);
  assert.equal(await page.locator('link[rel="canonical"]').getAttribute("href"), new URL(route, "https://glassloom.cloakyard.com").href);
  assert.equal(await page.locator(".site-brand span").textContent(), "Glassloom");
  assert.equal(await page.locator(".site-brand").getAttribute("aria-label"), "Glassloom home");
  const repo = process.env.PUBLIC_REPOSITORY_URL?.replace(/\/$/, "") || "https://github.com/cloakyard/glassloom";
  assert.equal(await page.locator("footer nav a").nth(1).getAttribute("href"), repo);
  assert.equal(await page.locator("footer nav a").nth(2).getAttribute("href"), repo + "/blob/main/LICENSE");
  assert.deepEqual((await page.locator("footer nav a").allTextContents()).map(s => s.trim()),
    ["Privacy", "Source", "MIT license", "Cloakyard", "Buy me a coffee"]);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route);
  const menu = page.locator(".mobile-nav");
  if (width <= 640) {
    const summary = menu.locator("summary");
    await summary.focus();
    await page.keyboard.press("Enter");
    assert(await menu.evaluate(el => el.open));
    assert.equal(await menu.locator("nav a").count(), 5);
    const links = page.locator(".mobile-nav nav a, .site-actions > a:visible, .study-links > a:visible");
    assert(await links.evaluateAll(items => items.every(item => {
      const { width, height } = item.getBoundingClientRect();
      return width >= 44 && height >= 44;
    })), route + " needs 44px menu and action links");
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route);
    await page.keyboard.press("Escape");
    assert(await summary.evaluate(el => !el.parentElement.open && el === document.activeElement));
  }
  if (route === "/guide/") {
    const registry = page.locator('section[aria-labelledby="install-from-cratesio"]');
    assert.equal(await registry.locator('a[href="#try-glassloom-02"]').count(), 1);
    assert.equal((await registry.locator("pre").innerText()).trim(), "cargo add glassloom");
    assert.equal(await registry.locator('a[href="/roadmap/#cratesio-release"]').count(), 1);
    const firstApp = page.locator('section[aria-labelledby="start-a-standalone-app"]');
    assert.match(await firstApp.innerText(), /cargo new my-glassloom-app/);
    assert.match(await firstApp.innerText(), /^cargo add glassloom$/m);
    const sampleURL = await firstApp.locator('a[href="/source/registry-slider.rs.txt"]').getAttribute("href");
    const sample = await page.request.get(new URL(sampleURL, origin).href);
    assert.equal(sample.status(), 200);
    assert.match(await sample.text(), /glassloom::gpui_linux::current_platform/);
    // The source starter and Web preview share this page with the registry guide.
    for (const id of ["install-from-cratesio", "start-a-standalone-app", "install-into-an-existing-app", "add-the-crate-to-an-app"]) {
      const instructions = await page.locator(`section[aria-labelledby="${id}"]`).innerText();
      assert.doesNotMatch(instructions,
        /cargo add --path|scripts\/(install|prepare)|vendor\/glassloom|glassloom\s*=\s*\{[^}]*path\s*=|git clone/, id);
    }
    const starter = page.locator('section[aria-labelledby="try-glassloom-02"]');
    assert.match(await starter.innerText(), /python3? scripts\/install \.\.\/glassloom-02/);
    assert.match(await page.locator('section[aria-labelledby="run-the-web-preview"]').innerText(),
      /node ports\/web\/build\.mjs \.\.\/glassloom-web/);
    assert.equal(await page.locator('a[href="/source/api-consumer.rs.txt"]').count(), 1);
    assert.equal(await page.locator('section[aria-labelledby="platform-support"] tbody tr').count(), 4);
    assert.equal(await page.locator("#measure-frame-times").count(), 1);
    assert.equal(await page.getByRole("link", { name: "Listen to the comparisons" }).getAttribute("href"),
      archive + "evidence/interaction/library-speech/keymap/README.md");
  }
  if (route === "/roadmap/") {
    assert.equal(await page.locator("#cratesio-release").count(), 1);
    const release = page.locator('section[aria-labelledby="cratesio-release"]');
    assert.equal(await release.locator('a[href$="/release/stable-version"]').count(), 1);
    assert.equal(await release.locator('a[href="/docs/try-glassloom-03/"]').count(), 1);
    assert.equal(await release.locator('a[href="/docs/run-the-web-preview/"]').count(), 1);
    assert.equal(await page.locator('a[href="/guide/#api-compatibility"]').count(), 1);
    assert(await page.locator('a[href="/guide/#platform-support"]').count() > 0);
    assert(await page.locator('a[href="/showcase/studies/#frame-times"]').count() > 0);
    const web = page.locator('section[aria-labelledby="web"]');
    assert.equal(await web.locator('a[href="/showcase/web/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/library/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/navigation/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/layout/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/folders/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/drawing/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/materials/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/palette/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/search/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/splits/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/atlas/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/explore/"]').count(), 1);
    assert.equal(await page.locator("#interaction-convergence-for-03").count(), 1);
    assert.equal(await web.locator('a[href="/showcase/table/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/almanac/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/daybreak/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/folio/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/quill/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/studio/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/shapes/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/notebook/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/dispatch/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/lightbox/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/postcard/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/paths/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/collections/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/scroll-bars/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/adaptive/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/toolbar/"]').count(), 1);
    assert.equal(await web.locator('a[href="/showcase/layers/"]').count(), 1);
    assert.equal(await web.locator('a[href="/source/web-guide.txt"]').count(), 1);
    const milestones = page.locator('section[aria-labelledby="release-milestones"] li strong');
    const labels = await milestones.allTextContents();
    assert(labels.length > 0 && labels.every(label => ["Done", "Pending"].includes(label)));
    const done = labels.filter(label => label === "Done").length;
    const phases = await page.locator(".phase-progress a").evaluateAll(links => links.map(link => {
      const heading = document.getElementById(link.hash.slice(1));
      const checks = [...heading.nextElementSibling.querySelectorAll("li > strong")];
      const done = checks.filter(node => node.textContent === "Done").length;
      return {
        count: checks.length, name: heading.textContent.endsWith(link.firstElementChild.textContent),
        total: link.querySelectorAll(".phase-track span").length, done,
        verified: link.querySelectorAll(".verified").length,
        label: link.children[1].textContent === `${done} of ${checks.length} verified`,
      };
    }));
    assert.equal(phases.length, await page.locator('section[aria-labelledby="release-milestones"] h3').count());
    assert(phases.every(p => p.name && p.label && p.total === p.count && p.verified === p.done));
    assert.equal(phases.reduce((n, p) => n + p.count, 0), labels.length);
    const summary = page.locator('article p:has(> a[href="#release-milestones"])').filter({hasText: "release checks remain open"});
    const text = await summary.innerText();
    assert(text.includes(`${labels.length-done} of ${labels.length} release checks remain open`));
    assert(!(await page.locator("article").innerText()).includes("% complete"));
    assert(labels.includes("Pending"));
    const latency = milestones.locator("..").filter({hasText: "end-to-end p95 budgets"});
    assert.equal(await latency.locator("strong").innerText(), "Pending");
  }
  if (route === "/") {
    const hero = page.locator(".hero-art img");
    await hero.evaluate(img => img.decode());
    assert.deepEqual(await hero.evaluate(img => [img.naturalWidth, img.naturalHeight]), [1200, 800]);
    const film = page.locator("#film video[controls][playsinline]");
    assert.equal(await film.count(), 1);
    assert.equal(await film.evaluate(v => v.autoplay), false);
    assert.equal(await film.isVisible(), false);
    if (width === 1440) await checkSmallMarks(page);
    assert(!/\b0\.[12]\b/.test(await page.locator("header").innerText() + await page.locator(".hero").innerText()));
    assert.equal(await page.locator(".release span").innerText(), registryVersion.split(".").slice(0, 2).join("."));
    assert.equal(await page.locator(".release a").getAttribute("href"),
      "https://crates.io/crates/glassloom");
    assert.doesNotMatch(await page.locator("main").innerText(), /release candidate|awaiting publication/i);
    assert(!/\b0\.1\b/.test(await page.locator("main").innerText()));
    assert.equal(await page.locator("#performance .site-option").count(), 6);
    // A laptop can alternate between touch and a fine pointer without a resize.
    const controls = page.locator(".site-option input, #strength, #strength-value");
    await page.locator("#strength").waitFor();
    assert(await controls.evaluateAll(items => items.every(el => {
      const box = el.getBoundingClientRect();
      return box.width >= 44 && box.height >= 44;
    })), "Material, appearance and timing controls need full touch targets");
    const type = await page.locator("h1").evaluate(el => {
      const style = getComputedStyle(el);
      return { size: parseFloat(style.fontSize), weight: style.fontWeight };
    });
    const expected = Math.min(4.5 * textSize, Math.max(2.5 * textSize, width * 0.055));
    assert(Math.abs(type.size - expected) < 0.05);
    assert.equal(type.weight, "400");
    const wordsFit = await page.locator(".site-option span").evaluateAll(labels =>
      labels.every(label => label.offsetHeight < parseFloat(getComputedStyle(label).lineHeight) * 1.5));
    assert(wordsFit, "Material or appearance label broke inside a word");
    assert.equal(await page.locator("#measurements, main .measurement-study").count(), 0);
    assert.equal(await page.locator('main a[href="/showcase/"]').count(), 1);
  } else if (route.startsWith("/showcase/")) {
    assert.equal(await page.locator('.desktop-nav a[href="/showcase/"][aria-current]').count(), 1);
    if (route === "/showcase/layers/") {
      const scene = page.getByRole("region", {name: "Glass layers"});
      await scene.waitFor();
      assert(await scene.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert(await scene.locator(".lens-pair").evaluateAll(pairs =>
        pairs.length === 2 && pairs.every(p => p.clientWidth >= 2 * p.clientHeight && p.clientHeight > 0)));
      assert.equal(await page.getByRole("img", {name: /toolbar over a page of text/}).count(), 2);
      return;
    }
    if (route === "/showcase/folders/") {
      const folders = page.getByRole("tree", {name: "Folders"});
      await folders.waitFor();
      await folders.press("End");
      await folders.press("ArrowRight");
      assert(await folders.getByRole("treeitem", {name: "Notes"}).isVisible());
      assert(await folders.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      return;
    }
    if (route === "/showcase/materials/") {
      await page.getByRole("checkbox", {name: "Swap backdrop colors"}).check();
      await page.getByRole("img", {name: /swapped color bands/}).waitFor();
      assert.equal(await page.locator(".gl-material:visible").count(), 5);
      assert(await page.locator(".studio").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      return;
    }
    if (route === "/showcase/waypoints/") {
      const fields = page.locator(".gl-pane-size input");
      await page.locator("#waypoints").waitFor();
      if (width >= 1000) {
        assert.equal(await fields.count(), 2);
        await page.getByRole("separator", {name:"Resize pages"}).press("Enter");
        assert(await page.locator("#pages-width").evaluate(el => el === document.activeElement));
        await page.keyboard.press("Escape");
        await page.locator("#narrow").check();
      }
      await page.locator('#mode').filter({hasText:"1 column"}).waitFor();
      assert.equal(await page.locator(".gl-pane-size input:disabled").count(),2);
      await page.locator('[data-book="1"]').click();
      await page.locator('[data-index="1"] [data-page="1"]').click();
      assert.equal(await page.locator("#title").innerText(),"Juniper pass");
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      return;
    }
    if (route === "/showcase/splits/") {
      const note = page.locator("#note");
      await note.fill("Sunrise at the lake");
      const height = page.getByRole("separator", {name: "Preview height"});
      // The preceding viewport saved the minimum. Force a real edit,
      // since pressing Home at the minimum must not announce a change.
      await height.press("End");
      await height.press("Home");
      assert.equal(await page.locator("#status").textContent(), "Preview height 142 pixels.");
      await page.locator("#save").click();
      await page.locator("#reset").click();
      await page.locator("#restore").click();
      assert.equal(await page.locator("#preview").evaluate(el => el.offsetHeight), 142);
      assert.equal(await note.inputValue(), "Sunrise at the lake");
      for (const selector of ["#workspace", "#library", "#editor"]) {
        assert(await page.locator(selector).evaluate(el => el.scrollWidth <= el.clientWidth + 1), selector);
      }
      return;
    }
    if (["/showcase/studio/","/showcase/shapes/","/showcase/notebook/","/showcase/lightbox/","/showcase/postcard/","/showcase/dispatch/"].includes(route)) {
      const first = page.locator(".gl-doc-board").first();
      await first.waitFor();
      assert(await first.evaluate(el => el.scrollWidth <= el.clientWidth + 1), route);
      if (route === "/showcase/studio/") {
        await page.locator("#detached").uncheck();
        await page.locator("#new").press("Enter");
        assert.equal(await page.getByRole("textbox",{name:"Title"}).inputValue(),"North");
        assert(await page.locator(".gl-window").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
        await page.getByRole("button",{name:"Close",exact:true}).press("Enter");
      } else if (route === "/showcase/shapes/") {
        const wide = page.getByRole("radio",{name:"Wide"});
        const tall = page.getByRole("radio",{name:"Tall"});
        await wide.press("ArrowRight");
        assert(await wide.isChecked());
        assert(await tall.evaluate(el => el === document.activeElement));
        await page.keyboard.press("Enter");
        assert(await tall.isChecked());
        await page.waitForFunction(() => document.querySelector("#size").innerText.includes("64 × 88"));
      } else if (route === "/showcase/dispatch/") {
        await page.locator(".message").first().press("Enter");
        await page.locator("#grip").press("ArrowUp");
        assert.equal(await page.locator("#grip").getAttribute("aria-valuenow"), "350");
        await page.keyboard.press("Escape");
      } else if (route === "/showcase/postcard/") {
        await page.locator("#share").press("Enter");
        await page.getByRole("button",{name:"Cancel"}).press("Enter");
        assert.equal(await page.locator("#outcome").innerText(),"Cancelled");
      } else {
        await page.locator("#commands button, #extra button").first().press("Enter");
        const menu = page.getByRole("menu");
        await menu.waitFor();
        assert(await menu.evaluate(el => el.getBoundingClientRect().right <= innerWidth));
        await page.keyboard.press("Escape");
      }
      return;
    }
    if (route === "/showcase/folio/") {
      await page.getByRole("button", {name: "Plan", exact: true}).press("Enter");
      await page.getByRole("button", {name: "Export", exact: true}).press("Enter");
      assert.equal(await page.locator("dialog input").inputValue(), "Plan.txt");
      await page.keyboard.press("Escape");
      assert.equal(await page.locator(".gl-paper strong").innerText(), "Plan.txt");
      assert(await page.locator(".gl-doc-board").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      return;
    }
    if (route === "/showcase/quill/") {
      await page.locator("#next").press("Enter");
      assert.deepEqual(await page.locator("#editor").evaluate(e => [e.selectionStart,e.selectionEnd]), [11,15]);
      assert(await page.locator(".gl-doc-board").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      return;
    }
    if (route === "/showcase/daybreak/") {
      await page.getByRole("button", {name: "Noon", exact: true}).press("Enter");
      assert.equal(await page.locator("#phase").innerText(), "High noon");
      await page.getByRole("button", {name: "Coast", exact: true}).press("Enter");
      await page.locator('#daybreak[data-state="ready"]').waitFor();
      assert(await page.locator("#deck").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      return;
    }
    if (route === "/showcase/paths/") {
      await page.locator("#winding").press("Enter");
      assert.equal(await page.locator("#hit").innerText(), "Inside blue");
      await page.locator("#even").press("Enter");
      assert.equal(await page.locator("#hit").innerText(), "Outside the filled paths");
      return;
    }
    if (route === "/showcase/almanac/") {
      const title = page.locator("#term");
      await title.click();
      await page.keyboard.press("s");
      await page.keyboard.press("Enter");
      assert.equal(await title.innerText(), "Spring studio");
      const help = page.getByRole("button", {name: "Calendar help"});
      await page.waitForFunction(() => /^(?:WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#renderer").textContent));
      const live = /^Web/.test(await page.locator("#renderer").innerText());
      assert.equal(await help.locator("span[data-gl-live]").count(), Number(live));
      if (live) {
        await page.locator("#opaque").check();
        await help.locator("span[data-gl-live]").waitFor({state:"detached"});
        await page.locator("#opaque").uncheck();
        await help.locator("span[data-gl-live]").waitFor();
      }
      await help.click();
      await page.locator("#done").click();
      assert(await help.evaluate(el => el === document.activeElement));
      await page.locator("#reset").click();
      const arrival = page.locator("#arrival");
      await arrival.getByRole("button", {name: "Next month"}).click();
      assert.equal(await arrival.locator(":focus").getAttribute("data-date"), "2024-02-29");
      await page.locator("#reset").click();
      assert.equal(await arrival.locator(".gl-calendar-day[tabindex='0']").getAttribute("data-date"), "2024-01-31");
      await page.locator("#density").click();
      await page.locator("#sessions").getByRole("button", {name: "Go to today"}).click();
      await page.keyboard.press("Space");
      assert.equal(await page.locator("#count").innerText(), "3 selected");
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      return;
    }
    if (route === "/showcase/table/") {
      const grid = page.getByRole("treegrid", {name: "Releases"});
      await grid.press("Home");
      await grid.press("ArrowRight");
      await grid.press("ArrowDown");
      assert.equal(await grid.locator('[aria-selected="true"]').getAttribute("aria-label"), "Blue Hour");
      await page.locator("#genre").click();
      assert.equal(await grid.getByRole("columnheader").count(), 2);
      await page.locator("#manual").click();
      await grid.press("Alt+ArrowDown");
      assert.equal(await grid.locator('[aria-selected="true"]').getAttribute("aria-rowindex"), "4");
      await page.locator("#reset").click();
      assert.equal(await grid.getByRole("columnheader").count(), 3);
      assert.equal(await grid.getAttribute("aria-rowcount"), "14");
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      return;
    }
    if (route === "/showcase/atlas/") {
      await page.locator("#route").press("ArrowRight");
      await page.locator("#hide").click();
      assert(await page.locator("#journal").isVisible());
      await page.locator("#hide").click();
      assert(await page.locator("#weather-page").isVisible());
      await page.locator("#mini").click();
      await page.locator("#flip").click();
      await page.locator("#next").click();
      assert.equal(await page.locator("#weather-page .coast strong").textContent(), "Blue cove");
      const temperature = page.locator("#weather-page .info strong");
      assert.equal(await temperature.textContent(), "21 °C");
      assert.equal(await temperature.evaluate(el => getComputedStyle(el).direction), "ltr");
      for (const selector of ["#atlas", "#dock", "#next"]) {
        assert(await page.locator(selector).evaluate(el => el.scrollWidth <= el.clientWidth + 1), selector);
      }
      return;
    }
    if (route === "/showcase/collections/") {
      await page.locator("#jump").fill("1250");
      await page.locator("#jump").press("Enter");
      assert.equal(await page.locator("#number").textContent(), "Color 1250");
      assert.equal(await page.locator('#colors [aria-selected="true"]').count(), 1);
      await page.locator("#next").click();
      assert.equal(await page.locator("#number").textContent(), "Color 1");
      for (const selector of [".browser", "#bar"]) {
        assert(await page.locator(selector).evaluate(el => el.scrollWidth <= el.clientWidth + 1), selector);
      }
      return;
    }
    if (route === "/showcase/scroll-bars/") {
      await page.locator("#details").click();
      assert(await page.locator("#panel").isVisible());
      assert(await page.locator("#done").evaluate(el => el === document.activeElement));
      if (width <= 320) {
        await page.locator("#layout[data-gl-inspector-only]").waitFor();
        assert(await page.locator("#frame").isHidden());
        assert.equal(await page.getByRole("separator", {name:"Resize inspector"}).count(), 0);
      }
      for (const selector of ["#layout", "#panel .content"]) {
        assert(await page.locator(selector).evaluate(el => el.scrollWidth <= el.clientWidth + 1), selector);
      }
      await page.locator("#strength").press("End");
      assert.equal(await page.locator("#percent").textContent(), "100%");
      await page.keyboard.press("Escape");
      assert(await page.locator("#details").evaluate(el => el === document.activeElement));
      await page.locator("#horizontal").check();
      await page.locator("#last").click();
      await page.waitForFunction(() => document.querySelector("#samples").scrollLeft > 0);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route);
      return;
    }
    if (route === "/showcase/adaptive/") {
      await page.getByRole("slider", {name: "Available width"}).press("Home");
      await page.locator('[data-view="Icons"]').waitFor();
      await page.getByRole("button", {name: "Next photo"}).click();
      assert.equal(await page.locator("#selected").textContent(), "Lagoon · 2 of 4");
      await page.locator("#step").selectOption("fallback");
      assert.equal(await page.locator("#board").getByRole("button", {name: /small/}).count(), 3);
      assert(await page.locator(".viewer").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      return;
    }
    if (route === "/showcase/toolbar/") {
      await page.getByRole("slider", {name: "Toolbar width"}).press("Home");
      await page.getByRole("checkbox", {name: "Right to left"}).check();
      await page.getByRole("button", {name: "More"}).click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("menuitem", {name: "Navigation"}).click();
      assert(await dialog.evaluate(el => {
        const box = el.getBoundingClientRect();
        return box.left >= 0 && box.right <= innerWidth + 1 && el.scrollWidth <= el.clientWidth + 1;
      }), "The submenu must fit at the current font size");
      await dialog.getByRole("menuitem", {name: "Next"}).click();
      assert.equal(await page.locator("#last").textContent(), "Next · Lagoon");
      return;
    }
    if (route === "/showcase/search/") {
      const query = page.getByRole("combobox", {name: "Find places"});
      await query.fill("la");
      await query.press("ArrowUp");
      const list = page.getByRole("listbox");
      assert(await list.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert.equal(await list.getByRole("option", {selected: true}).textContent(), "Larch");
      await query.fill("laz");
      await page.getByRole("button", {name: "Show places"}).click();
      assert.equal(await query.inputValue(), "");
      return;
    }
    if (route === "/showcase/palette/") {
      await page.getByRole("button", {name: "Tint"}).click();
      const panel = page.getByRole("dialog", {name: "Tint"});
      await panel.waitFor();
      assert(await panel.evaluate(el => {
        const box = el.getBoundingClientRect();
        return box.left >= 0 && box.right <= innerWidth && box.top >= 0 && box.bottom <= innerHeight &&
          el.scrollWidth <= el.clientWidth + 1;
      }), "Tint panel must fit the viewport");
      await panel.getByRole("slider", {name: "Opacity"}).press("Home");
      await panel.getByRole("button", {name: "Done"}).click();
      assert.equal(await page.locator("#color").textContent(), "#227e9200");
      return;
    }
    if (route === "/showcase/drawing/") {
      await page.getByRole("radio", {name: "Image"}).check();
      await page.getByRole("img", {name: /Coastal image/}).waitFor();
      assert(await page.locator(".studio").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      return;
    }
    if (route === "/showcase/layout/") {
      const guide = page.getByRole("region", {name: "Field guide"});
      await guide.waitFor();
      assert(await guide.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      const circle = page.getByRole("button", {name: "Circle"});
      await circle.press("Enter");
      assert.equal(await page.locator("#shape-hit").innerText(), "Circle pressed");
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      return;
    }
    if (route === "/showcase/navigation/") {
      const browser = page.getByRole("region", {name: "Photo browser"});
      await browser.waitFor();
      assert(await browser.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert.equal(await browser.getByRole("tab", {selected: true}).count(), 1);
      const tabs = await browser.getByRole("tab").evaluateAll(nodes => nodes.map(el => el.offsetTop));
      if (textSize === 16) assert.equal(tabs[0], tabs[1], "Default tabs must share a row");
      return;
    }
    if (route === "/showcase/library/") {
      const library = page.getByRole("region", {name: "Place Library"});
      await library.waitFor();
      assert(await library.locator(".split").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert.equal(await library.getByRole("option").count(), 4);
      assert.equal(await library.getByRole("option", {selected: true, name: "Lake"}).count(), 1);
      return;
    }
    if (route === "/showcase/calibration/") {
      const lab = page.getByRole("region", {name:"Calibration workbench"});
      await lab.waitFor();
      assert(await lab.evaluate(el => el.scrollWidth <= el.clientWidth + 1), "Calibration must reflow");
      assert.equal(await lab.getByRole("combobox").count(), 4);
      assert.equal(await lab.getByRole("checkbox", {name:/Increase contrast/}).count(), 1);
      return;
    }
    if (route === "/showcase/web/") {
      const form = page.getByRole("form", {name: "Preferences"});
      await form.waitFor();
      assert(await form.evaluate(el => el.scrollWidth <= el.clientWidth + 1), "Settings must reflow");
      assert.equal(await form.getByRole("radio").count(), 3);
      return;
    }
    if (route === "/showcase/") {
      assert.equal(await page.locator('main a[href="/showcase/explore/"]').count(), 1);
      assert.equal(await page.locator("main details, main summary").count(), 0);
      assert.equal(await page.locator(".highlight video:visible").count(), 4);
    } else {
      assert.equal(route, "/showcase/studies/");
      const links = page.locator(".source-list li a");
      assert(await links.count() >= 100);
      assert(await links.evaluateAll((items, prefix) => items.every(a =>
        a.href.startsWith(prefix) && a.innerText.trim() && a.closest("li").id),
        archive.replace("/blob/", "/tree/") + "evidence/"));
      assert.equal(await page.locator("main video, main audio").count(), 0);
    }
  } else {
    const targets = await page.locator(".site-contents a").evaluateAll(links => links.map(a =>
      document.getElementById(a.hash.slice(1))?.getAttribute("tabindex")));
    assert(targets.length && targets.every(value => value === "-1"), route);
  }
}

async function checkCoastline(page) {
  const {width,height}=page.viewportSize();
  try {
    for (const span of [320,402,700,820]) {
      await page.setViewportSize({width:span,height:span>=700 ? 1180 : 874});
      await page.goto(new URL("/showcase/explore/",origin).href);
      const bar=page.locator("[data-gl-tab-search]");
      await bar.waitFor();
      const button=name=>page.getByRole("button",{name,exact:true});
      await page.getByRole("tab",{name:"Route"}).click();
      await button("Places").click();
      await page.getByRole("menuitem",{name:"Sunset Bay"}).click();
      assert.equal(await page.locator("h1").innerText(),"Sunset Bay");
      await button("Search").click();
      const field=page.getByRole("searchbox",{name:"Find places"});
      assert.equal(await bar.getAttribute("data-gl-tab-search"),"selected");
      await field.click();
      await field.fill("lake");
      assert.equal((await field.boundingBox()).width,span>=700 ? 280 : span-72);
      await field.press("Enter");
      assert.equal(await bar.getAttribute("data-gl-tab-search"),"tabs");
      assert.equal(await page.locator("#route").getAttribute("aria-selected"),"true");
      assert.equal(await page.locator("h1").innerText(),"Lake Cove");
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
  } finally { await page.setViewportSize({width,height}); }
}

async function checkComponents(page) {
  await page.goto(new URL("/roadmap/", origin).href);
  await page.getByRole("link", {name: "SwiftUI component parity"}).click();
  await page.waitForURL("**/components/verification/");
  const query = page.locator("#component-query");
  const rows = page.locator(".component-row:visible");
  const count = page.locator("#matches");
  const status = page.locator("#component-status");
  await query.waitFor();
  const total = await rows.count();
  const catalog = JSON.parse(await readFile(new URL("../../docs/swiftui-components.json", import.meta.url)));
  const items = catalog.flatMap(group => group.items);
  const rendered = await rows.evaluateAll(nodes => nodes.map(row => ({
    name: row.querySelector("dt a").textContent,
    links: [...row.querySelectorAll(".component-evidence a")].map(a => [a.textContent.trim(), a.href]),
  })));
  assert.deepEqual(rendered.map(row => row.name), items.map(item => item.name));
  // A working link can still serve a report for the wrong platform.
  for (const [index, item] of items.entries()) {
    const platforms = ["macOS", "Linux", "Windows", "Web"].filter(name => item[name]);
    const { links } = rendered[index];
    assert.deepEqual(links.map(([label]) => label), platforms.map(p => p + " · " + item[p].status), item.name);
    for (const [i, [label, url]] of links.entries()) {
      const path = item[platforms[i]].evidence;
      assert.equal(url, reportUrl(path), item.name + " " + label);
    }
  }
  assert.equal(await count.innerText(), `${total} entries`);
  assert.equal(await page.locator("#component-clear").isVisible(), false);
  for (const name of ["Gauge", "ProgressView", "ViewThatFits", "GeometryReader", "Canvas", "Path",
    "MenuBarExtra", "DefaultToolbarItem"]) {
    await query.fill("Glass" + name);
    assert.equal(await rows.locator("dt a").innerText(), name);
  }
  await query.fill("GlassCommandGroup, GlassCommand");
  assert.equal(await rows.locator("dt a").innerText(), "ImportFromDevicesCommands");
  // Searching by prefix should keep both the picker and the drawing primitive.
  await query.fill("GlassColor");
  assert.deepEqual(await rows.locator("dt a").allTextContents(), ["ColorPicker", "Color"]);
  for (const style of ["GlassCheckbox", "GlassSwitch", "GlassButton::toggle"]) {
    await query.fill(style);
    assert.equal(await rows.locator("dt a").innerText(), "Toggle");
  }
  await query.fill("glassstepper");
  assert.equal(await rows.locator("dt a").innerText(), "Stepper");
  await query.fill("glassslider");
  const linux = await rows.locator(".component-evidence a").nth(1).getAttribute("href");
  assert.equal(linux, reportUrl(items.find(item => item.name === "Slider").Linux.evidence));
  assert.equal(await count.innerText(), "1 entry");
  assert.equal(await rows.locator("dt a").innerText(), "Slider");
  await page.locator("#component-clear").click();
  assert.equal(await rows.count(), total);
  assert(await query.evaluate(el => el === document.activeElement));
  await status.selectOption("Partial");
  const partial = await rows.count();
  assert(partial > 0 && (await page.locator("#coverage + p").innerText()).includes(`${partial} partial`));
  await query.fill("no-such-component");
  assert.equal(await rows.count(), 0);
  assert((await count.innerText()).includes("No matches"));
  await page.locator("#component-reset").click();
  assert.equal(await rows.count(), total);
  assert.equal(await query.inputValue(), "");
  const platform = page.locator("#component-platform");
  const results = await page.locator("#platform-coverage tbody tr").evaluateAll(trs =>
    trs.map(tr => [...tr.querySelectorAll("td")].map(cell => Number(cell.textContent))));
  assert.deepEqual(await page.locator("#platform-coverage tbody th").allTextContents(),
    ["macOS", "Linux", "Windows", "Web"]);
  let open = 0, missing = 0, pairs = 0;
  for (const [i, [passed, started, planned, pending]] of results.entries()) {
    await platform.selectOption(String(i));
    assert(await status.locator('option[value="Reference"]').isDisabled());
    assert.equal(pending, started + planned);
    for (const [key, n] of [["open", pending], ["Verified", passed], ["Partial", started], ["Planned", planned]]) {
      await status.selectOption(key);
      assert.equal(await rows.count(), n);
    }
    open += pending;
    missing += planned;
    pairs += pending + passed;
  }
  const summary = await page.locator("#pair-summary").innerText();
  assert(summary.includes(`${open} of ${pairs} component–platform pairs`));
  assert(summary.includes(`${open - missing} partial and ${pairs - open} verified`));
  assert.equal(summary.includes("no recorded comparison"), missing > 0);
  assert(summary.includes(`${pairs - missing} have evidence (${((pairs - missing) * 100 / pairs).toFixed(1)}%)`));
  await page.locator("#component-reset").click();
  assert.equal(await platform.inputValue(), "");
  assert(await status.locator('option[value="Reference"]').isEnabled());
  assert.equal(await rows.count(), total);
  const priority = page.getByLabel("Release priority", {exact: true});
  const tierCounts = await page.locator("#priority-coverage tbody tr").evaluateAll(trs =>
    trs.map(tr => [...tr.cells].map(cell => cell.textContent.trim())));
  assert.deepEqual(tierCounts.map(row => row[0]), ["Must have", "Good to have", "Post-1.0"]);
  for (const [name, components, fraction, pending] of tierCounts) {
    const [verified, n] = components.split("/").map(Number);
    await priority.selectOption({label: name});
    assert.equal(await rows.count(), n);
    assert(await rows.evaluateAll((rs, label) => rs.every(r => r.dataset.priority === label), name));
    assert(await status.locator('option[value="Reference"]').isDisabled());
    const states = await rows.evaluateAll(rs => rs.map(r => r.dataset.platforms.split(",")));
    assert.equal(verified, states.filter(ss => ss.every(s => s === "Verified")).length);
    assert.equal(fraction, states.flat().filter(s => s !== "Planned").length + "/" + states.flat().length);
    assert.equal(Number(pending), states.flat().filter(s => s !== "Verified").length);
    await platform.selectOption({label: "Web"});
    await status.selectOption("open");
    assert.equal(await rows.count(), states.filter(ss => ss[3] !== "Verified").length);
    await page.locator("#component-reset").click();
  }
  await priority.selectOption({label: "Must have"});
  await query.fill("GlassCheckbox");
  assert.equal(await rows.locator("dt a").innerText(), "Toggle");
  await page.locator("#component-reset").click();
  await status.selectOption("Reference");
  assert(await rows.locator("dt a").evaluateAll(items => items.some(a => a.textContent === "PhotosPicker")));
  const noJS = await page.context().browser().newPage({javaScriptEnabled: false});
  await noJS.goto(new URL("/components/", origin).href);
  const {controls} = JSON.parse(await readFile(new URL("../../docs/control-catalog.json", import.meta.url)));
  assert.equal(await noJS.locator(".catalog-row:visible").count(), Object.keys(controls).length);
  assert.equal(await noJS.locator("#catalog-tools").isVisible(), false);
  await noJS.goto(new URL("/components/verification/", origin).href);
  assert.equal(await noJS.locator(".component-row:visible").count(), total);
  assert.equal(await noJS.locator("#component-tools").isVisible(), false);
  assert.equal(await noJS.locator("#priority-coverage tbody tr").count(), 3);
  assert.equal(await noJS.locator(".component-priority").count(), tierCounts.reduce((sum, row) => sum + Number(row[1].split("/")[1]), 0));
  await noJS.close();
}

async function decodeCapture(page, image) {
  // WebKit can abort decode() as a newly visible lazy image starts
  // loading. Wait for the actual image, then require decoding to succeed.
  await image.scrollIntoViewIfNeeded();
  const element = await image.elementHandle();
  await page.waitForFunction(img => img.complete && img.naturalWidth > 0, element);
  await element.evaluate(img => img.decode());
}

async function checkMaterials(page) {
  await page.goto(origin);
  await page.locator('a[href="#motion"]').click();
  const gap = page.locator("#gap");
  await gap.waitFor({timeout: 30000});
  const view = page.locator(".spacing-view");
  await gap.press("Home");
  const first = await view.screenshot();
  await gap.press("End");
  assert.equal(await gap.getAttribute("aria-valuetext"), "36 points");
  assert(!first.equals(await view.screenshot()), "The rendered lenses must separate as the gap widens");
  const select = name => page.locator(`input[name=example][value="${name}"]`).check();
  await select("Stretch");
  const clip = page.locator("#motion .highlight video:visible");
  assert.match(await clip.getAttribute("aria-label"), /switch under pressure/);
  await page.locator("#motion .highlight:visible button").click();
  await page.waitForFunction(() => [...document.querySelectorAll(".highlight video")].some(v => v.currentTime > 0));
  await select("Refract");
  assert.match(await clip.getAttribute("aria-label"), /Light bending/);
  assert(await page.locator(".highlight video").evaluateAll(videos => videos.every(v => v.paused)));
  await page.locator('a[href="#performance"]').click();
  await checkTimings(page);
  await page.locator('a[href="#platforms"]').click();
  const samples = page.locator("#platforms .samples");
  const toggle = page.getByRole("button", {name: "Dark captures"});
  await toggle.click();
  await samples.locator("img.capture-dark").first().waitFor();
  assert.equal(await samples.locator("img.capture-dark:visible").count(), 4);
  assert(await page.locator("input[name=appearance][value=dark]").isChecked());
  await toggle.click();
  assert.equal(await samples.locator("img.capture-light:visible").count(), 4);
  assert.deepEqual(await samples.locator("h3").allTextContents(),
    ["macOS Metal", "Windows D3D11", "Linux wgpu · Vulkan", "Web WebGPU · WebGL 2"]);
  const setup = await samples.locator("a").evaluateAll(links => links.map(link => link.getAttribute("href")));
  assert.deepEqual(setup, ["/docs/try-glassloom-03/#macos-03", "/docs/try-glassloom-03/#windows-03",
    "/docs/try-glassloom-03/#linux-03", "/docs/run-the-web-preview/#install-glassloom-web-with-npm"]);
  assert(await page.locator('#platforms a[href="/showcase/web/"]').isVisible());
  assert(await page.locator('#platforms a[href="/check-gpu/"]').isVisible());
  const strength = page.locator("#strength");
  const amount = page.locator("#strength-value");
  const split = page.locator("#split");
  const atlases = new Set();

  assert.equal(await page.locator("[data-score]:visible").count(), 0, "Scores should start collapsed");
  await page.locator("#accuracy summary").click();
  await page.locator(".filmstrip").waitFor();
  for (const appearance of ["light", "dark"]) {
    const frames = new Set();
    await page.locator(`input[name=appearance][value=${appearance}]`).check();
    await strength.focus();
    await page.keyboard.press("Home");
    for (let level = 0; level <= 100; level += 5) {
      if (level) await page.keyboard.press("ArrowRight");
      assert.equal(await amount.inputValue(), String(level));
      frames.add(await page.locator(".filmstrip").evaluate(el => getComputedStyle(el).backgroundPosition));
      const score = page.locator("[data-score]:visible");
      if (level === 0 || level === 50) {
        const expected = (level ? regular : clear)[appearance].chart.after;
        const label = await score.innerText();
        assert.ok(label.includes("Interior " + expected.interior.toFixed(2)));
        assert.ok(label.includes("Rim " + expected.rim.toFixed(2)));
        const before = (level ? regular : clear)[appearance].chart.before;
        assert.ok(label.includes("from " + before.rim.toFixed(2) + " to " + expected.rim.toFixed(2)));
      } else {
        assert.equal(await score.count(), 0, "Only measured presets may show a score");
      }
      const preset = level % 50 === 0;
      assert.equal(await split.isVisible(), preset);
      const image = page.locator(`.pair:visible img.capture-${appearance}`);
      assert.equal(await image.count(), preset ? 1 : 0);
      if (preset) await decodeCapture(page, image);
    }
    assert.equal(frames.size, 21);
    const atlas = await page.locator(".filmstrip").evaluate(el => getComputedStyle(el).backgroundImage);
    assert(atlas.startsWith("url("));
    atlases.add(atlas);
    // Every platform sample follows the same light/dark choice as the divider.
    const shown = samples.locator(`img.capture-${appearance}:visible`);
    assert.equal(await shown.count(), 4);
    assert.equal(await samples.locator("img:visible").count(), 4);
    for (const image of await shown.all()) await decodeCapture(page, image);
  }
  assert.equal(atlases.size, 2);
  await split.focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  assert.equal(await split.getAttribute("aria-valuetext"), "1% Glassloom");
  await amount.fill("35");
  assert.equal(await strength.inputValue(), "35");
  for (const draft of ["37", "101", ""]) {
    await amount.fill(draft);
    await amount.press("Tab");
    assert(await page.locator("#strength-error").isVisible());
    assert.equal(await strength.inputValue(), "35");
    assert.equal(await amount.inputValue(), draft);
  }
  await page.reload();
  assert.equal(await strength.inputValue(), "35");
  await page.locator('input[name=material][value="50"]').check();
  assert.equal(await amount.inputValue(), "50");
  assert(await split.isVisible());
}

async function checkShowcase(page) {
  await page.goto(origin);
  await page.locator('main a[href="/showcase/"]').click();
  await page.waitForURL("**/showcase/");
  for (const theme of ["light", "dark"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const feature of await page.locator(".highlight").all()) {
      const video = feature.locator("video:visible");
      assert.equal(await video.count(), 1);
      assert(await video.evaluate(el => !el.autoplay && el.paused && el.getAttribute("aria-label").includes("GPUI")));
      assert.equal(await feature.locator("a").getAttribute("href"), "/showcase/studies/#" + await feature.locator("h2").getAttribute("id"));
      for (const url of await video.evaluate(v => [v.poster, v.querySelector("source").src])) {
        assert((await page.request.head(url)).ok());
      }
    }
  }
  const player = page.locator(".highlight").first();
  const clip = player.locator("video:visible");
  const play = player.locator("button");
  if (await clip.evaluate(v => v.canPlayType('video/mp4; codecs="avc1.42E01E"'))) {
    await play.focus();
    await page.keyboard.press("Enter");
    await page.waitForFunction(v => v.currentTime > 0 && v.controls && !v.paused, await clip.elementHandle());
    assert.equal(await play.innerText(), "Pause");
    await page.keyboard.press("Space");
    await page.waitForFunction(v => v.paused, await clip.elementHandle());
    await play.click();
    await page.waitForFunction(v => !v.paused, await clip.elementHandle());
    await page.locator('input[name=appearance][value=light]').check();
    await page.waitForFunction(() => [...document.querySelectorAll("video")].every(v => v.paused));
    assert.equal(await play.innerText(), "Play");
  }
  await page.locator(".highlight a").first().click();
  await page.waitForURL("**/showcase/studies/#toolbar-groups");
  assert(await page.locator("#toolbar-groups a").isVisible());
  await page.goto(new URL("/#button-pacing", origin).href);
  await page.waitForURL("**/showcase/studies/#button-pacing");
}

async function checkStaticLanding(browser) {
  const page = await browser.newPage({viewport:{width:390,height:844}, deviceScaleFactor:2, javaScriptEnabled:false, hasTouch:true});
  try {
    await page.goto(origin);
    // Check the actual request on a 2× phone with scripting disabled.
    // Firefox can defer detached Image.decode() indefinitely in this mode.
    const src = await page.locator(".site-mark").evaluate(img => img.currentSrc);
    const png = await (await page.request.get(src)).body();
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [72, 72]);
    // The benchmark has a static reading when its selectors cannot run.
    assert.equal(await page.locator("#performance [data-run]:visible").count(), 1);
    assert.equal(await page.locator("#performance form").isVisible(), false);
    assert(await page.locator(".site-option:visible").evaluateAll(labels =>
      labels.length === 8 && labels.every(label => label.getBoundingClientRect().height >= 44)));
    await page.locator(".mobile-nav summary").click();
    assert(await page.locator(".mobile-nav a").first().isVisible());
    await page.locator('input[name=material][value="50"]').check();
    await page.locator('input[name=appearance][value="dark"]').check();
    assert(await page.locator(".regular img.capture-dark").isVisible());
    assert(await page.locator(".filmstrip").isVisible());
    assert.equal(await page.locator("#platforms img:visible").count(), 4);
    assert(!(await page.locator("#split").isVisible()));
    await page.locator("#accuracy summary").click();
    assert.deepEqual(await page.locator("[data-score]:visible").evaluateAll(items => items.map(i => i.dataset.score)), ["50"]);
  } finally {
    await page.close();
  }
}

const previewOnly = process.argv.includes("--preview-only");
const routes = previewOnly ? ["/", "/showcase/"] : pages;
for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch({ timeout: 25000 });
  try {
    if (process.argv.includes("--brand-only")) {
      for (const deviceScaleFactor of [1, 2, 3]) {
        const page = await browser.newPage({ baseURL: origin, deviceScaleFactor });
        assert.equal(await page.evaluate(() => devicePixelRatio), deviceScaleFactor);
        for (const colorScheme of ["light", "dark"]) {
          await page.emulateMedia({ colorScheme });
          await page.goto("/");
          await checkSmallMarks(page);
          if (deviceScaleFactor !== 2) continue;
          const mark = await page.locator(".site-mark").evaluate(img => img.currentSrc);
          await page.goto("/docs/");
          const docs = await page.locator(".site-title img:visible").evaluate(img => img.currentSrc);
          const png = async url => (await page.request.get(url)).body();
          const [homeMark, docsMark] = await Promise.all([png(mark), png(docs)]);
          assert(homeMark.equals(docsMark), "The docs header must display the same 72 px mark as the landing page");
        }
        await page.close();
      }
      console.log(engine.name() + " passed the tab and header mark checks at 1×, 2× and 3×.");
      continue;
    }
    const page = await browser.newPage({ baseURL: origin, reducedMotion: "reduce" });
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    if (process.argv.includes("--metal-only")) {
      await page.goto(new URL("/#performance", origin).href);
      await checkTimings(page);
      assert(await page.locator('#performance a[href="/showcase/studies/#frame-times"]').isVisible());
      assert.deepEqual(errors, []);
      console.log(engine.name()+" passed the Metal comparisons.");
      continue;
    }
    await checkNavigation(page);
    for (const theme of ["light", "dark"]) {
      await page.emulateMedia({ colorScheme: theme });
      for (const [width, textSize] of [[1440, 16], [390, 16], [320, 32]]) {
        for (const route of routes) await checkShell(page, route, width, textSize);
      }
    }
    await checkPreviewFilm(page);
    await checkStaticLanding(browser);
    if (previewOnly) {
      await page.setViewportSize({ width: 375, height: 812 });
      await checkMaterials(page);
      assert.deepEqual(errors, []);
      console.log(engine.name() + " passed the film, caption and material comparisons.");
      continue;
    }
    await page.setViewportSize({ width: 375, height: 812 });
    const missing = await page.goto(new URL("/missing-glass-example/", origin).href);
    assert.equal(missing.status(), 404);
    assert.equal(await page.locator('meta[name="robots"]').getAttribute("content"), "noindex");
    assert.equal(await page.locator('link[rel="canonical"]').count(), 0);
    assert.equal(await page.locator("main h1").innerText(), "Page not found");
    assert.equal(await page.locator("main .site-button--primary").getAttribute("href"), "/");
    await checkComponents(page);
    await checkCoastline(page);
    await checkMaterials(page);
    await checkShowcase(page);
    const fallback = await browser.newPage({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false, hasTouch: true });
    await fallback.goto(origin);
    await fallback.locator('main a[href="/showcase/"]').click();
    await fallback.waitForURL("**/showcase/");
    assert.equal(await fallback.locator(".highlight video[controls]:visible").count(), 4);
    await fallback.locator('main a[href="/showcase/studies/"]').click();
    await fallback.waitForURL("**/showcase/studies/");
    assert(await fallback.locator("#toolbar-groups a").isVisible());
    assert(await fallback.locator("#frame-times a").isVisible());
    assert.deepEqual(errors, []);
    console.log(engine.name() + " passed the layout, keyboard, capture and no-script checks.");
  } finally {
    await browser.close();
  }
}
