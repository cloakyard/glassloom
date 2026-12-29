import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium, firefox, webkit } from "playwright";
import { registryVersion } from "./registry-version.mjs";

const origin = process.env.SITE_URL || "http://127.0.0.1:4321";
const pages = ["/", "/showcase/", "/showcase/calibration/", "/showcase/web/", "/showcase/library/", "/showcase/navigation/", "/showcase/layout/", "/showcase/folders/", "/showcase/drawing/", "/showcase/materials/", "/showcase/palette/", "/showcase/search/", "/showcase/splits/", "/showcase/waypoints/", "/showcase/atlas/", "/showcase/table/", "/showcase/almanac/", "/showcase/studio/", "/showcase/shapes/", "/showcase/notebook/", "/showcase/dispatch/", "/showcase/lightbox/", "/showcase/postcard/", "/showcase/folio/", "/showcase/quill/", "/showcase/daybreak/", "/showcase/paths/", "/showcase/collections/", "/showcase/scroll-bars/", "/showcase/adaptive/", "/showcase/toolbar/", "/showcase/layers/", "/showcase/studies/", "/guide/", "/components/", "/roadmap/", "/source/", "/privacy/"];

async function checkPreviewFilm(page) {
  const film = page.locator("#orbit");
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
  // A visitor can jump to a scene before the browser has the movie metadata.
  const clearButton = page.locator(".stills").getByRole("button", {name: "Clear", exact: true});
  await clearButton.click();
  await page.waitForFunction(time => {
    const v = document.querySelector("#orbit");
    return v.paused && !v.seeking && v.readyState >= 2 && Math.abs(v.currentTime - time) < .05;
  }, Number(await clearButton.getAttribute("data-time")), {timeout: 30000});
  await page.goto(new URL("/showcase/preview/", origin).href, {waitUntil: "commit"});
  await page.waitForURL(new URL("/#film", origin).href);
  await page.waitForFunction(() => document.querySelector("#orbit")?.readyState >= 1);
  assert.deepEqual(await film.evaluate(v => [v.videoWidth, v.videoHeight, v.paused]), [1920, 1080, true]);
  await film.evaluate(v => {
    v.textTracks[0].mode = "hidden";
    v.muted = true;
    return v.play();
  });
  await page.waitForFunction(() => document.querySelector("#orbit").currentTime > 0.2);
  assert.equal(await film.evaluate(v => Math.round(v.duration * 10)), 440);
  // A new cue can be active before the decoder has finished the seek.
  // Wait for both before sending the next command, especially on WebKit.
  const checkFrame = (time, text) => page.waitForFunction(({time, text}) => {
    const video = document.querySelector("#orbit");
    return video.readyState >= 2 && !video.seeking && video.paused && Math.abs(video.currentTime - time) < 0.05
      && video.textTracks[0].activeCues?.[0]?.text.includes(text);
  }, {time, text}, {timeout: 30000});
  for (const [time, text] of [[1, "dawn"], [8.5, "heart"], [17, "Blue Hour"], [38, "WebGPU"], [42, "Final chord"]]) {
    await film.evaluate((v, time) => { v.pause(); v.currentTime = time; }, time);
    await checkFrame(time, text);
  }
  for (const [name, cue] of [["First Light", "Light Mode"], ["Clear", "Dark Mode"], ["Frosted", "Frosted"]]) {
    const button = page.locator(".scenes").getByRole("button", {name, exact: true});
    await button.click();
    await checkFrame(Number(await button.getAttribute("data-time")), cue);
    assert.deepEqual(await page.locator('.stills [aria-current="true"]').allInnerTexts(), [name]);
  }
  const transition = page.getByRole("button", {name: "Play transition"});
  const beginComparison = async () => {
    await transition.click();
    await page.waitForFunction(() => {
      const v = document.querySelector("#orbit");
      return !v.seeking && !v.paused && v.currentTime > 19.4 && v.currentTime < 22;
    });
  };
  await beginComparison();
  const frostedButton = page.locator(".stills").getByRole("button", {name: "Frosted"});
  await checkFrame(Number(await frostedButton.getAttribute("data-time")), "Frosted");
  await beginComparison();
  // Scrubbing past the end must release the stop and keep normal playback.
  await film.evaluate(v => { v.currentTime = 27; });
  await page.waitForFunction(() => document.querySelector("#orbit").currentTime > 27.2);
  await clearButton.click();
  await checkFrame(Number(await clearButton.getAttribute("data-time")), "Dark Mode");
  await page.locator("#chapters summary").click();
  const targets = [
    ["Glassloom", "dawn"], ["First Light", "Light Mode"], ["Seek", "waveform"], ["Up Next", "sunset"],
    ["Clear player", "Dark Mode"], ["Frosted player", "Frosted"], ["Equalizer", "sliders"], ["Mini player", "mini player"],
    ["Metal timings", "GPU time"], ["Platforms", "D3D11"], ["Get started", "Final chord"],
  ];
  assert.equal(await page.locator("#chapters button").count(), targets.length);
  for (const [chapter, cue] of targets) {
    const button = page.locator("#chapters").getByRole("button", { name: chapter });
    await button.click();
    await checkFrame(Number(await button.getAttribute("data-time")), cue);
  }
  // A stale movie can pass every caption and chapter check. Sample the
  // displayed frame because WebKit can draw the previous seek to a canvas.
  // Give native playback controls room to sit below the sample strips.
  const viewport = page.viewportSize();
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.mouse.move(0, 0);
  async function sampleForest() {
    const frame = await film.screenshot();
    return page.evaluate(async url => {
      const image = new Image();
      image.src = url;
      await image.decode();
      // Read the sky and trees in the gap between the title and the heart.
      // Check for the two white labels independently of the pane contrast.
      const canvas = document.createElement("canvas");
      canvas.width = 80;
      canvas.height = 35;
      const ctx = canvas.getContext("2d", {willReadFrequently: true});
      const sx = image.naturalWidth / 1920;
      const sy = image.naturalHeight / 1080;
      function brightness(y) {
        ctx.drawImage(image, 1490 * sx, y * sy, 80 * sx, 35 * sy, 0, 0, 80, 35);
        const data = ctx.getImageData(0, 0, 80, 35).data;
        let sum = 0;
        for (let i = 0; i < data.length; i += 4) sum += data[i] + data[i + 1] + data[i + 2];
        return sum / (3 * 80 * 35);
      }
      const trees = brightness(479);
      const contrast = brightness(342) - trees;
      function label(x) {
        ctx.drawImage(image, x * sx, 83 * sy, 80 * sx, 35 * sy, 0, 0, 80, 35);
        const pixels = ctx.getImageData(0, 0, 80, 35).data;
        let white = 0;
        for (let i = 0; i < pixels.length; i += 4) {
          if (Math.min(pixels[i], pixels[i + 1], pixels[i + 2]) > 170) white++;
        }
        return white > 90;
      }
      return {trees, contrast, labels: label(738) && label(1089)};
    }, "data:image/png;base64," + frame.toString("base64"));
  }
  // WebKit can still present the previous chapter after seeked, the new
  // caption and two animation frames. Compare the same two strips across
  // the seek so changes to native playback controls cannot count as a paint.
  let previous = await sampleForest();
  async function forest(time, cue) {
    await film.evaluate((v, time) => { v.currentTime = time; }, time);
    await checkFrame(time, cue);
    const deadline = performance.now() + 5000;
    do {
      const current = await sampleForest();
      if (current.trees !== previous.trees || current.contrast !== previous.contrast) {
        previous = current;
        return current;
      }
    } while (performance.now() < deadline);
    assert.fail(`The film still shows the previous frame after seeking to ${time}s`);
  }
  const day = await forest(5.03, "Light Mode");
  const clear = await forest(19.25, "Clear");
  const moving = await forest(21.3, "softens");
  const frosted = await forest(23.25, "Frosted");
  const equalizer = await forest(25.5, "sliders");
  assert(day.trees - clear.trees > 70, `The track change should switch to Dark Mode: ${[day.trees, clear.trees]}`);
  assert(clear.contrast > moving.contrast && moving.contrast > frosted.contrast
    && clear.contrast > 2 * frosted.contrast && frosted.contrast > 0,
    `Blue Hour contrast should fall: ${[clear.contrast, moving.contrast, frosted.contrast]}`);
  assert.deepEqual([day, clear, moving, frosted, equalizer].map(frame => frame.labels),
    [false, true, true, true, false], "Only the Blue Hour comparison should show material controls");

  await page.setViewportSize(viewport);
  const href = await page.getByRole("link", { name: "Download the film" }).getAttribute("href");
  assert.equal(href, await film.locator("source").getAttribute("src"));

  await checkTimings(page);
}

const metal = JSON.parse(await readFile(new URL("../../evidence/performance/metal/27.3.1/results.json", import.meta.url)));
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
      "/showcase/studies/#library-speech");
  }
  if (route === "/roadmap/") {
    assert.equal(await page.locator("#cratesio-release").count(), 1);
    assert.equal(await page.locator('a[href="/guide/#install-from-cratesio"]').count(), 1);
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
    const summary = page.locator('article p > a[href="#release-milestones"]').locator("..");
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
    assert((await film.boundingBox()).y >= (await hero.boundingBox()).y + (await hero.boundingBox()).height);
    if (width === 1440) await checkSmallMarks(page);
    assert(!/\b0\.[12]\b/.test(await page.locator("header").innerText() + await page.locator(".hero").innerText()));
    assert.equal(await page.locator(".release span").innerText(), registryVersion.split(".").slice(0, 2).join("."));
    assert.equal(await page.locator(".release a").getAttribute("href"),
      "https://crates.io/crates/glassloom");
    assert.doesNotMatch(await page.locator("main").innerText(), /release candidate|awaiting publication/i);
    assert(!/\b0\.1\b/.test(await page.locator("main").innerText()));
    assert.equal(await page.locator("#chapters summary").innerText(), "Chapters and transcript");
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
      // Each outline disclosure needs both the AppKit state and its accessible row table.
      assert(await page.locator("main details[data-outline]").evaluateAll(sections =>
        sections.length > 0 && sections.every(section =>
          section.querySelector(":scope > summary")?.textContent.startsWith("AppKit focus") &&
          section.querySelector('[role="region"][aria-label="Accessible rows"] table tbody tr'))));
      assert(await page.locator(".measurement-study").count() >= 38);
      const stepped = page.locator("#stepped-slider");
      assert(await stepped.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert.equal(await stepped.locator('a[href="/source/slider-presentation.txt"]').count(), 1);
      assert(await page.locator(".study-index a").evaluateAll(items =>
        items.every(a => document.getElementById(a.hash.slice(1))?.getAttribute("tabindex") === "-1")));
    }
  } else {
    const targets = await page.locator(".site-contents a").evaluateAll(links => links.map(a =>
      document.getElementById(a.hash.slice(1))?.getAttribute("tabindex")));
    assert(targets.length && targets.every(value => value === "-1"), route);
  }
}

async function checkLibrarySpeech(page) {
  await page.goto(new URL("/showcase/studies/#library-speech", origin).href);
  const study = page.locator("#library-speech");
  const reports = async file => {
    const link = study.locator(`a[href="/source/library-${file}.txt"]`);
    return (await (await page.request.get(await link.evaluate(a => a.href))).json()).runs;
  };
  const keymap = await reports("keymap");
  const delivery = await reports("delivery");
  const cache = await reports("cache");
  assert.equal(cache["before-both-x11-2"].listener_warnings, 72);
  for (const route of ["native", "x11", "both-x11"]) {
    for (const scale of [1, 2]) {
      const run = cache[`after-${route}-${scale}`];
      assert.equal(run.listener_warnings, 0);
      assert.deepEqual(Object.keys(run.failures), route === "native" ? ["filter"] : []);
    }
  }
  const native = delivery["native/wayland-1"];
  for (const [step, expected] of [
    ["shortcut", [keymap["wtype-shortcut/wayland-1"].settings, keymap["fixed-shortcut/wayland-1"].settings]],
    ["button", [keymap["wtype-button/wayland-1"].settings, keymap["fixed-button/wayland-1"].settings]],
    ["filter", [native.filter, delivery["gtk/wayland-1"].filter, delivery["both-x11/wayland-1"].filter]],
    ["return", [native.closed, native.refind]],
  ]) {
    await study.locator('input[value="' + step + '"]').check();
    assert(await study.locator("audio").evaluateAll(items => items.every(a => a.paused)));
    const figure = study.locator("figure:visible");
    assert.equal(await figure.getAttribute("data-speech"), step);
    const clips = await figure.locator(".recording").all();
    assert.equal(clips.length, expected.length);
    for (const [i, clip] of clips.entries()) {
      const report = expected[i];
      assert.equal(await clip.locator("span").innerText(), "Focus on " + report.focus.name);
      assert.equal(await clip.locator("p").innerText(), report.phrases.length
        ? "“" + report.phrases.join(" ") + "”" : "No speech requested.");
      const audio = clip.locator("audio");
      const src = await audio.evaluate(a => a.src);
      assert((await page.request.head(src)).ok(), src);
      assert(await audio.evaluate(a => a.paused && a.controls && !a.autoplay && a.preload === "none"));
      await audio.evaluate(a => { a.muted = true; return a.play(); });
      assert.equal(await study.locator("audio").evaluateAll(items => items.filter(a => !a.paused).length), 1);
    }
    assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  }
  await study.locator('input[value="shortcut"]').check();
  assert(await study.locator("audio").evaluateAll(items => items.every(a => a.paused)));
}

// Coastline fills its own viewport. Exercise the linked app outside
// checkShell, which expects the site's persistent navigation and footer.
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
  const reports = new Map();
  for (const [index, item] of items.entries()) {
    const platforms = ["macOS", "Linux", "Windows", "Web"].filter(name => item[name]);
    const { links } = rendered[index];
    assert.deepEqual(links.map(([label]) => label), platforms.map(p => p + " · " + item[p].status), item.name);
    for (const [i, [label, url]] of links.entries()) {
      const path = item[platforms[i]].evidence;
      if (reports.has(url)) {
        assert.equal(reports.get(url), path, item.name + " " + label);
        continue;
      }
      const response = await page.request.get(url);
      assert(response.ok(), url);
      const expected = await readFile(new URL("../../" + path, import.meta.url));
      assert((await response.body()).equals(expected), item.name + " " + label + " " + path);
      reports.set(url, path);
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
  assert.equal(linux, "/source/desktop-slider-control.txt");
  assert.match(await (await page.request.get(new URL(linux, origin).href)).text(), /Linux light/);
  // Preserve coverage for the original Ubuntu comparison and Wayland motion trace.
  assert.match(await (await page.request.get(new URL("/source/ubuntu-arm.txt", origin).href)).text(), /Resting slider/);
  const { totals } = await (await page.request.get(new URL("/source/slider-presentation.txt", origin).href)).json();
  assert.equal(totals.painted.first_capture.after.miss, 1);
  assert.equal(totals.presented.first_capture.before.hit, totals.presented.drags);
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

async function checkDisplayStep(page) {
  await page.goto(new URL("/showcase/studies/#display-step", origin).href);
  const study = page.locator("#display-step");
  const figure = study.locator("figure:visible");
  const response = await page.request.get(await figure.getByText("All trials").evaluate(a => a.href));
  const report = await response.json();
  assert.equal(report.processes, 12);
  assert.equal(Object.keys(report.runs).length, 48);
  for (const theme of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const rate of [60, 120]) {
      await study.locator(`input[name=display-rate][value="${rate}"]`).check();
      for (const app of ["swiftui", "gpui", "updates-direct"]) {
        await study.locator(`input[name=display-app][value=${app}]`).check();
        assert.equal(await figure.count(), 1);
        const key = `${theme}/${app}/${rate}`;
        const run = report.runs[`${key}/${rate === 60 ? 1 : 0}`];
        const rows = [run.window, run.display];
        assert.deepEqual(await figure.locator(".capture-pair span").allTextContents(),
          rows.map(frame => frame.first_ms.toFixed(1) + " ms"));
        const shift = report.comparisons[key].window_shift_ms;
        assert((await figure.locator("figcaption").innerText()).includes(
          Math.abs(shift).toFixed(1) + " ms " + (shift < 0 ? "earlier" : "later")));
        for (const state of ["Before", "After"]) {
          await study.locator(`input[name=display-frame][value=${state}]`).check();
          const actual = await figure.locator(".tile").evaluateAll(tiles => Promise.all(tiles.map(async tile => {
            const style = getComputedStyle(tile);
            const img = new Image();
            img.src = style.backgroundImage.match(/url\(["']?([^"')]+)/)[1];
            await img.decode();
            const [x, y] = style.backgroundPosition.split(" ").map(parseFloat);
            return Math.round(y / 100 * (img.naturalHeight / 80 - 1)) * 10 + Math.round(x / 100 * 9);
          })));
          assert.deepEqual(actual, rows.map(f => state === "Before" ? f.before_tile : f.changed_tile));
        }
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
}

async function checkInputPairs(page) {
  await page.goto(new URL("/showcase/studies/#input-pairs", origin).href);
  const study = page.locator("#input-pairs");
  const figure = study.locator("figure:visible");
  for (const [key, label] of [["dual", "Paired recordings"], ["single", "Original trials"]]) {
    const dual = key === "dual";
    await study.locator(`input[name=pair-stream][value=${key}]`).check();
    const report = await (await page.request.get(await figure.getByText(label).evaluate(a => a.href))).json();
    assert.equal(report.processes, 16);
    assert.equal(report.reversed, dual);
    for (const theme of ["dark", "light"]) {
      await page.locator(`input[name=appearance][value=${theme}]`).check();
      for (const rate of [60, 120]) {
        await study.locator(`input[name=pair-rate][value="${rate}"]`).check();
        for (const mode of ["short", "even"]) {
          await study.locator(`input[name=pair-mode][value=${mode}]`).check();
          assert.equal(await figure.count(), 1);
          const rows = await figure.locator(".pair-run").evaluateAll(nodes => nodes.map(n => ({
            gap: n.querySelector("div span").textContent,
            second: n.querySelector("small").textContent,
            match: n.querySelector(".gap-match")?.textContent,
            counts: [...n.querySelectorAll(".pair-count")].map(c => ({
              count: c.lastElementChild.textContent, pct: parseFloat(c.querySelector(".pair-track span").style.width),
            })),
          })));
          assert.equal(rows.length, 4);
          for (const [i, app] of ["swiftui", "gpui", "adaptive", "timeout"].entries()) {
            const { outward: sample, matched } = report.runs[`${theme}/${app}/${rate}`].spacing[mode];
            assert.equal(sample.pairs, 72);
            assert.equal(rows[i].gap, `Median gap ${sample.median_ms.toFixed(2)} ms`);
            const stages = dual ? ["view", "window", "display"] : ["view", "window"];
            assert.equal(rows[i].counts.length, stages.length);
            assert(rows[i].second.includes(`caught ${(sample.display ?? sample.window).second} of 72 `));
            if (dual) assert(rows[i].second.includes(`${sample.agreement.first.both} of 72 first positions appeared in both`));
            assert.equal(Boolean(rows[i].match), dual && app !== "swiftui");
            if (matched) {
              assert.equal(matched.pairs, matched.first_steps.length);
              if (matched.pairs) {
                assert(rows[i].match.includes(`${matched.gpui.first_display} of ${matched.pairs} first positions`));
                assert(rows[i].match.includes(`${matched.swiftui.first_display} of ${matched.pairs} for SwiftUI`));
              } else assert(rows[i].match.includes("No SwiftUI pairs"));
            }
            for (const [j, stage] of stages.entries()) {
              assert.equal(rows[i].counts[j].count, `${sample[stage].first} of 72`);
              assert(Math.abs(rows[i].counts[j].pct * 0.72 - sample[stage].first) < 0.001);
            }
          }
          assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
        }
      }
    }
  }
}

async function checkAdaptiveRedraws(page) {
  await page.goto(new URL("/showcase/studies/#adaptive-redraws", origin).href);
  const study = page.locator("#adaptive-redraws");
  const figure = study.locator("figure:visible");
  const load = async label => (await page.request.get(await figure.getByText(label).evaluate(a => a.href))).json();
  const reports = [await load("Original trials"), await load("Reverse trials")];
  const analysis = await load("Input timing");
  const limit = Math.max(...reports.flatMap(report => Object.values(report.runs).flatMap(t =>
    t.rest ? [t.rest.return.submitted, t.rest.isolated.submitted] : [])));
  for (const [index, order] of ["original", "reverse"].entries()) {
    const report = reports[index];
    assert.equal(report.processes, 16);
    assert.equal(report.reversed, index === 1);
    await study.locator(`input[name=adaptive-order][value=${order}]`).check();
    for (const theme of ["dark", "light"]) {
      await page.locator(`input[name=appearance][value=${theme}]`).check();
      for (const rate of [60, 120]) {
        await study.locator(`input[name=adaptive-rate][value="${rate}"]`).check();
        for (const phase of ["return", "isolated"]) {
          await study.locator(`input[name=adaptive-phase][value=${phase}]`).check();
          assert.equal(await figure.count(), 1);
          const bars = await figure.locator(".submission").evaluateAll(rows => rows.map(row => ({
            count: row.querySelector("div span").textContent,
            fraction: parseFloat(row.querySelector(".track span").style.width) / 100,
            time: row.querySelector(".track + span").textContent,
            missed: row.querySelector(".missed")?.textContent,
          })));
          assert.equal(bars.length, 3);
          for (const [i, app] of ["gpui", "adaptive", "timeout"].entries()) {
            const r = report.runs[`${theme}/${app}/${rate}`].rest[phase];
            const timing = analysis[order].trials[`${theme}/${app}/${rate}`];
            const missed = timing.missing.filter(m => m.absent.includes("view"));
            assert.equal(Boolean(bars[i].missed), missed.length > 0);
            for (const m of missed) {
              assert(bars[i].missed.includes(`step ${m.step} (${m.next_ms.toFixed(3)} ms`));
            }
            assert.equal(bars[i].count, r.submitted + " submissions");
            assert(Math.abs(bars[i].fraction * limit - r.submitted) < 0.001);
            assert.equal(bars[i].time, r.first_ms === null ? "No positive Metal timestamp" :
              "First presentation at " + r.first_ms.toFixed(1) + " ms");
          }
          assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
        }
      }
    }
  }
}

async function checkPulses(page) {
  await page.goto(new URL("/showcase/studies/#wheel-pulses", origin).href);
  const study = page.locator("#wheel-pulses");
  const figure = study.locator("figure:visible");
  const response = await page.request.get(await figure.getByText("All timings").evaluate(a => a.href));
  const report = await response.json();
  assert.equal(report.independent_processes, 12);
  for (const theme of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const rate of [60, 120]) {
      await study.locator(`input[name=pulse-rate][value="${rate}"]`).check();
      for (const gap of [null, 0, 25, 50, 100]) {
        await study.locator(`input[name=pulse-gap][value="${gap ?? "none"}"]`).check();
        assert.equal(await figure.count(), 1);
        const samples = await figure.locator(".pulse-sample").evaluateAll(items => items.map(el => ({
          labels: [...el.querySelectorAll(".pulse-values span")].map(node => node.textContent),
          bar: el.querySelector(".pulse-axis span")?.style.width ?? null,
          tick: el.querySelector(".pulse-axis i")?.style.left ?? null,
        })));
        const limit = Number((await figure.locator(".pulse-key").innerText()).match(/0–(\d+) ms/)[1]);
        const traces = [["swiftui", "stream"], ["gpui", "stream"], ["gpui", "metal"],
          ["updates-direct", "stream"], ["updates-direct", "metal"]];
        const runs = traces.flatMap(([app, stage]) => report.runs[`${theme}/${app}/${rate}`].pulses
          .filter(p => p.minimum_gap_ms === gap).map(p => [p[stage].first_ms, p.gap_ms]));
        assert.equal(samples.length, gap === null ? 5 : 10);
        assert.equal(samples.length, runs.length);
        for (const [i, [delay, input]] of runs.entries()) {
          const labels = [delay === null ? "Missing" : delay.toFixed(1) + " ms"];
          if (input !== null) labels.push("Input " + input.toFixed(1) + " ms");
          assert.deepEqual(samples[i].labels, labels);
          for (const [position, ms] of [[samples[i].bar, delay], [samples[i].tick, input]]) {
            if (ms === null) assert.equal(position, null);
            else assert(ms <= limit && Math.abs(parseFloat(position) * limit / 100 - ms) < 0.001);
          }
        }
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
}


async function checkRestart(page) {
  await page.goto(new URL("/showcase/studies/#scroll-restart", origin).href);
  const study = page.locator("#scroll-restart");
  const figure = study.locator("figure:visible");
  const report = await (await page.request.get(await figure.getByText("All schedules").evaluate(a => a.href))).json();
  assert.equal(report.independent_processes, 28);
  assert.equal(report.reversed, true);
  for (const theme of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const rate of [60, 120]) {
      await study.locator(`input[name=restart-rate][value="${rate}"]`).check();
      for (const app of ["gpui", "updates-direct", "updates"]) {
        await study.locator(`input[name=restart-policy][value="${app}"]`).check();
        assert.equal(await figure.count(), 1);
        const rows = await figure.locator(".restart-row").evaluateAll(items => items.map(item => ({
          steps: [...item.querySelectorAll(".observed")].map(n => Number(n.textContent)),
          delay: item.querySelector(".restart-label span:last-child").textContent,
        })));
        const swift = report.runs[`${theme}/swiftui/${rate}`];
        const rust = report.runs[`${theme}/${app}/${rate}`];
        const expected = [[swift, "stream"], [rust, "stream"], [rust, "metal"]].map(([run, stage]) => {
          const ms = run.restart[stage].first_change_ms;
          return {
            steps: [1,2,3,4,5,6,7,8].filter(n => !run[stage + "_missing"].includes(384 + n)),
            delay: ms === null ? "No change" : ms.toFixed(1) + " ms",
          };
        });
        assert.deepEqual(rows, expected);
        const caption = await figure.locator("figcaption").innerText();
        assert(caption.includes(`${rust.final.still} pt`));
        assert.equal(caption.includes("froze"), rust.before_restart.stream !== 384);
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
}

async function checkPacing(page) {
  await page.goto(new URL("/showcase/studies/#button-pacing", origin).href);
  const study = page.locator("#button-pacing");
  const figure = study.locator("figure:visible");
  await figure.waitFor();
  const isolated = await (await page.request.get(await figure.getByText("Fresh windows").evaluate(a => a.href))).json();
  assert.equal(isolated.independent_processes, 28);
  for (const order of ["first", "reverse"]) {
    await study.locator(`input[name=pacing-order][value="${order}"]`).check();
    const link = figure.locator("a").nth(order === "first" ? 0 : 1);
    const report = await (await page.request.get(new URL(await link.getAttribute("href"), origin).href)).json();
    assert.equal(report.reversed, order === "reverse");
    for (const rate of [60, 120]) {
      await study.locator(`input[name=pacing-rate][value="${rate}"]`).check();
      for (const theme of ["light", "dark"]) {
        await page.locator(`input[name=appearance][value=${theme}]`).check();
        const stops = ["swiftui", "gpui", "layer", "deferred", "updates"].map(app =>
          report.runs[`${theme}/${app}/${rate}`].final.still + " pt");
        assert.deepEqual(await figure.locator("tbody td:last-child").allTextContents(), stops);
        assert((await figure.locator("figcaption").innerText()).includes(report.runs[`${theme}/gpui/${rate}`].delivered_hz.toFixed(1)));
        const direct = isolated.runs[`${theme}/deferred-direct/${rate}`].final.still;
        const layer = isolated.runs[`${theme}/deferred/${rate}`].final.still;
        assert((await figure.innerText()).includes(`${direct} pt without a layer request and ${layer} pt with one`));
        assert.equal(await figure.locator("img").count(), 5);
        await figure.scrollIntoViewIfNeeded();
        await page.waitForFunction(() => {
          const photos = [...document.querySelectorAll("#button-pacing img")].filter(img => img.offsetWidth);
          return photos.length === 5 && photos.every(img => img.naturalWidth === 224 && img.naturalHeight === 80);
        });
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
  await study.locator("input[name=pacing-rate]:checked").focus();
  await page.keyboard.press("ArrowLeft");
  assert(await study.locator('input[name=pacing-rate][value="60"]').isChecked());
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
  assert.deepEqual(setup, ["macos", "windows", "linux"].map(os => "/docs/try-glassloom-02/#" + os + "-setup")
    .concat("/showcase/web/"));
  assert(await page.locator('#platforms a[href="/check-gpu/"]').isVisible());
  const strength = page.locator("#strength");
  const amount = page.locator("#strength-value");
  const split = page.locator("#split");
  const atlases = new Set();
  const clear = JSON.parse(await readFile(new URL("../../evidence/macos/clear-rim/results.json", import.meta.url)));
  const regular = JSON.parse(await readFile(new URL("../../evidence/interaction/scroll-glass/regular-rim/results.json", import.meta.url)));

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
        const expected = (level ? regular.charts : clear)[appearance].chart.after;
        const label = await score.innerText();
        assert.ok(label.includes("Interior " + expected.interior.toFixed(2)));
        assert.ok(label.includes("Rim " + expected.rim.toFixed(2)));
        const before = (level ? regular.charts : clear)[appearance].chart.before;
        assert.ok(label.includes("from " + before.rim.toFixed(2) + " to " + expected.rim.toFixed(2)));
      } else {
        assert.equal(await score.count(), 0, "Only measured presets may show a score");
      }
      const preset = level % 50 === 0;
      assert.equal(await split.isVisible(), preset);
      const image = page.locator(`.pair:visible img.capture-${appearance}`);
      assert.equal(await image.count(), preset ? 1 : 0);
      if (preset) await image.evaluate(img => img.decode());
    }
    assert.equal(frames.size, 21);
    const atlas = await page.locator(".filmstrip").evaluate(el => getComputedStyle(el).backgroundImage);
    assert(atlas.startsWith("url("));
    atlases.add(atlas);
    // Every platform sample follows the same light/dark choice as the divider.
    const shown = samples.locator(`img.capture-${appearance}:visible`);
    assert.equal(await shown.count(), 4);
    assert.equal(await samples.locator("img:visible").count(), 4);
    for (const image of await shown.all()) {
      await image.scrollIntoViewIfNeeded();
      await image.evaluate(img => img.decode());
    }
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

async function decodeCapture(image, frame = image) {
  // Firefox can scroll to a lazy image before it has an active image request.
  await frame.scrollIntoViewIfNeeded();
  await image.page().waitForFunction(el => el.complete && el.naturalWidth > 0, await image.elementHandle());
  await image.evaluate(el => el.decode());
}

function sourceCrops(images, selector) {
  return images.evaluateAll((nodes, selector) => nodes.map(image => {
    const box = image.closest(selector).getBoundingClientRect();
    const frame = image.getBoundingClientRect();
    return [(box.x - frame.x) / frame.width * image.naturalWidth,
            (box.y - frame.y) / frame.height * image.naturalHeight,
            box.width / frame.width * image.naturalWidth].map(Math.round);
  }), selector);
}

async function checkMotionStrip(view, path) {
  const images = view.locator("img");
  // Scroll the crop into view, since the entire strip never fits.
  for (const img of await images.all()) await decodeCapture(img, img.locator(".."));
  const sources = new Set(await images.evaluateAll(nodes => nodes.map(img => img.currentSrc)));
  assert.equal(sources.size, 1);
  const strip = await view.page().request.get([...sources][0]);
  assert((await strip.body()).equals(await readFile(new URL("../../evidence/" + path, import.meta.url))), path);
  return images;
}

async function checkToolbarReflection(page) {
  const section = page.locator("#toolbar-reflection");
  const slider = section.locator("input[type=range]");
  const adjacent = page.locator("#rim-offset");
  const saved = await adjacent.inputValue();
  const scores = async file => (await page.request.get(new URL("/source/" + file + ".txt", origin).href)).json();
  const [earlier, revised, diffusion] = await Promise.all(
    ["metal-toolbar-motion", "group-reflection", "group-diffusion"].map(scores));
  const profile = section.locator("a[download]:visible");
  assert.equal(await profile.getAttribute("download"), "diffusion.calibration");
  const source = await page.request.get(await profile.evaluate(link => link.href));
  assert((await source.body()).equals(await readFile(
    new URL("../../evidence/linux/calibration/diffusion/diffusion.calibration", import.meta.url))));
  for (const theme of ["dark", "light"]) {
    await page.locator("input[name=appearance][value=" + theme + "]").check();
    for (const scene of ["text", "photo"]) {
      await section.locator("[name=group-scene][value=" + scene + "]").check();
      for (const study of ["diffusion", "reflection"]) {
        const position = await slider.inputValue();
        await section.locator("[name=group-study][value=" + study + "]").check();
        assert.equal(await slider.inputValue(), position);
        const view = section.locator("[data-group-scene]:visible");
        assert.equal(await view.getAttribute("data-group-study"), study);
        const pair = diffusion[theme].motion[scene];
        const runs = study === "diffusion" ? [pair.default, pair.diffusion] : [earlier[theme][scene], revised[theme][scene]];
        assert.deepEqual(await view.locator(".group-score strong").allTextContents(),
          runs.flatMap(row => [row.highlight.toFixed(2), row.highlight_change.toFixed(2)]));
        const images = await checkMotionStrip(view,
          "macos/metal-motion/" + study + "/" + theme + "-" + scene + ".webp");
        for (const [key, row, zoom] of [["Home", 0, false], ["End", 64, true], ["ArrowLeft", 63, false]]) {
          await slider.press(key);
          await section.locator("[name=group-zoom]").setChecked(zoom);
          assert.equal(await section.locator("output").innerText(), row + " pt");
          assert.deepEqual(await sourceCrops(images, ".group-view"), [0, 1, 2].map(i =>
            [i * 240 + (zoom ? 144 : 0), row * 112 + (zoom ? 4 : 0), zoom ? 60 : 240]));
        }
      }
    }
  }
  await section.locator("button").click();
  await page.waitForFunction(() => document.querySelector("#group-offset").value === "64"
    && document.querySelector("#toolbar-reflection button").textContent === "Play");
  assert.equal(await adjacent.inputValue(), saved);
}

async function checkLayerTravel(page) {
  const study = page.locator("#layer-travel");
  const slider = study.locator("#layer-offset");
  const choose = (name, value) => study.locator('[name="layer-' + name + '"][value="' + value + '"]').check();
  const links = await study.locator("figure:visible a").evaluateAll(nodes => nodes.map(a => a.href));
  const [before, after, sweeps] = await Promise.all(links.slice(0, 3).map(async url => (await page.request.get(url)).json()));
  for (const theme of ["dark", "light"]) {
    await page.locator("input[name=appearance][value=" + theme + "]").check();
    const path = "macos/metal-motion/color/" + theme + "/";
    const frames = await checkMotionStrip(study.locator(".comparisons:visible"), path + "compare.webp");
    for (const [shift, front] of [[0, "Left"], [64, "Right"], [32, "Left"]]) {
      await choose("shift", shift);
      await choose("front", front);
      const row = shift / 16 + Number(front === "Left");
      assert.deepEqual(await sourceCrops(frames, ".lens"), [0, 1, 2].map(i => [i * 160, row * 144, 160]));
      const key = front.toLowerCase() + "_front";
      assert.deepEqual(await study.locator(".score strong:visible").allTextContents(),
        [before, after].map(scores => scores[theme].rocket[shift].default[key].toFixed(2)));
    }
    for (const scene of ["camera", "text", "rocket"]) {
      await choose("scene", scene);
      const motion = await checkMotionStrip(study.locator("[data-layer]:visible"), path + scene + "-travel.webp");
      const last = sweeps[theme][scene].positions - 1;
      for (const [key, row] of [["Home", 0], ["End", last], ["ArrowLeft", last - 1]]) {
        await slider.press(key);
        assert.equal(await study.locator("output").innerText(), (row * 2) + " pt");
        assert.deepEqual(await sourceCrops(motion, ".lens"), [0, 160].map(x => [x, row * 144, 160]));
      }
    }
  }
  await study.locator("button").click();
  await page.waitForFunction(() => document.querySelector("#layer-offset").value === "64"
    && document.querySelector("#layer-travel button").textContent === "Play");
}

// Live demos and evidence share a caption. Follow the same named links as
// a reader so adding a demo cannot silently change which report is checked.
function studyLinks(figure) {
  return name => figure.getByRole("link", { name, exact: true }).getAttribute("href");
}

async function checkStudyFrames(page, appearance, id, steps) {
  const study = page.locator(id);
  const active = study.locator("figure:visible");
  await active.locator('input[value="all"]').check();
  const platforms = await active.locator("[data-platform]:visible").evaluateAll(nodes => nodes.map(n => n.dataset.platform));
  assert.deepEqual(platforms, ["swiftui", "windows", "gpui", "wayland-2", ...(appearance === "light" ? ["x11-1"] : [])]);
  for (const step of steps) {
    await study.locator(`input[type=radio][value="${step}"]`).check();
    const images = active.locator("img:visible");
    assert.equal(await images.count(), platforms.length);
    assert.equal(await active.locator(`figcaption [data-frame="${step}"]:visible`).count(), 1);
    for (const image of await images.all()) {
      assert.equal(await image.getAttribute("data-frame"), step);
      await decodeCapture(image);
    }
  }
  return studyLinks(active);
}

async function checkWindowPair(figure) {
  // The homepage overlays its captures. These studies need in-flow grids,
  // otherwise the images can obscure the appearance picker and earlier sections.
  assert(await figure.locator(".window-pair").evaluate(grid => {
    const box = grid.getBoundingClientRect();
    const parent = grid.closest("figure").getBoundingClientRect();
    return box.height > 0 && box.left >= parent.left - 1 && box.right <= parent.right + 1
      && box.top >= parent.top - 1 && box.bottom <= parent.bottom + 1;
  }));
}

async function checkWindowActions(page, id, pairs) {
  const study = page.locator(id);
  for (const host of ["mac", "windows", "wayland", "x11"]) {
    await study.locator(`input[value="${host}"]`).check();
    for (const [before, after] of pairs) {
      await study.locator(`input[value="${before}"]`).check();
      assert.equal(await study.locator("figure:visible").getAttribute("data-pair"), before);
      await checkWindowPair(study.locator("figure:visible"));
      const images = study.locator("img:visible");
      assert.deepEqual(await images.evaluateAll(nodes => nodes.map(n => [n.dataset.host, n.dataset.step])),
        [[host, before], [host, after]]);
      for (const image of await images.all()) {
        await decodeCapture(image);
        assert(await image.evaluate(img => img.naturalWidth === Number(img.getAttribute("width"))
          && img.naturalHeight === Number(img.getAttribute("height"))));
      }
    }
  }
}

async function checkEditorReference(page, id, frame) {
  const reference = page.locator(id + " .native-study");
  await reference.locator("summary").click();
  const crops = await reference.locator("svg:visible image").evaluateAll(nodes =>
    Promise.all(nodes.map(async node => {
      const img = new Image();
      img.src = node.getAttribute("href");
      await img.decode();
      return [img.naturalWidth, img.naturalHeight, node.ownerSVGElement.getAttribute("viewBox")];
    })));
  assert.deepEqual(crops, Array.from({ length: 16 }, (_, i) =>
    i % 2 ? frame : [592, 216, "0 0 592 216"]));
  await reference.locator("summary").click();
}

async function checkMaterial(page) {
  await checkWindowActions(page, "#material", [
    ["light-normal", "dark-normal"], ["light-bare", "light-visible"], ["light-shift", "light-restored"],
    ["light-sharp", "light-blur-reset"], ["light-gray", "light-reset"], ["light-tint", "light-tint-reset"],
    ["light-tone", "light-tone-reset"], ["light-opaque", "light-opaque-shift"], ["dark-sharp", "dark-blur-reset"],
    ["dark-tint", "dark-tint-reset"], ["dark-tone", "dark-tone-reset"], ["dark-other", "dark-gray-back"],
    ["dark-opaque", "dark-opaque-shift"], ["dark-opaque-restored", "dark-live"],
  ]);
  const comparison = page.locator("#material .solid-comparison");
  await comparison.locator("summary").click();
  const images = comparison.locator("img:visible");
  assert.equal(await images.count(), 4);
  for (const image of await images.all()) {
    await decodeCapture(image);
    assert(await image.evaluate(el => el.naturalWidth === Number(el.getAttribute("width"))
      && el.naturalHeight === Number(el.getAttribute("height"))));
  }
  const report = await (await page.request.get("/source/material-mac.txt")).json();
  for (const [index, theme] of ["light", "dark"].entries()) {
    assert.equal(report[theme].swiftuiMaxChannelError, 0);
    assert.deepEqual(await comparison.locator("dl").nth(index).locator("dd").allTextContents(),
      report[theme].solidRGB.map(rgb => rgb.join(" / ")));
  }
  await comparison.locator("summary").click();
}

async function checkGroupedForm(page) {
  await checkWindowActions(page, "#preferences", [
    ["hidden", "compact"], ["shown", "large"], ["large", "mirrored"], ["mirrored", "mirrored-off"],
    ["stepper", "twice"], ["next", "drop"], ["volume", "louder"], ["louder", "material"],
    ["restored", "pointer"], ["markers", "reverse-wide"], ["narrow", "reverse"],
    ["marker-pane", "marker-end"], ["pane", "page-down"], ["page-up", "bottom"],
    ["bottom", "page-edit"], ["page-edit", "reflow"], ["enlarged", "short"], ["glass-top", "glass-click"],
  ]);
  const study = page.locator("#preferences .native-form");
  await study.locator("summary").click();
  const images = study.locator("img:visible");
  assert.equal(await images.count(), 10);
  for (const image of await images.all()) {
    await decodeCapture(image);
    assert(await image.evaluate(el => el.naturalWidth === 640 && el.naturalHeight === Number(el.getAttribute("height"))));
  }
  const mac = await (await page.request.get("/source/preferences-mac.txt")).json();
  assert.deepEqual(mac.layout.markers, mac.swiftui.markers);
  const linux = await (await page.request.get("/source/preferences-linux.txt")).json();
  for (const run of Object.values(linux)) {
    assert.deepEqual(run.layout, mac.layout);
    assert.equal(run.focus["forward-tab"], "Repeat alerts");
    assert.equal(run.focus["back-tab"], run.focus.switch);
    assert.equal(run.focus["page-down"], run.focus.switch);
    assert.equal(run.focus.short, "Alert volume");
    assert.equal(run.focus["glass-top"], run.focus.switch);
    assert.equal(run.scrollOffsetsPt["marker-end"], 87);
    assert.equal(run.scrollOffsetsPt["marker-reset"], 0);
  }
  await study.locator("summary").click();

  const access = page.locator("#preferences .form-access");
  await access.locator("summary").click();
  const readings = step => access.locator('[data-action="' + step + '"] dd').allTextContents();
  assert.deepEqual(await readings("next"), ["No announcement", "Drop not selected radio button.", "Drop not selected radio button."]);
  assert.deepEqual(await readings("drop"), ["No announcement", "selected", "No announcement"]);
  assert.deepEqual(await readings("louder"), ["0.6000000000000001", "0.6", "0.6"]);
  const records = {};
  for (const link of await access.locator("a").all()) {
    const href = await link.getAttribute("href");
    const platform = href.match(/focus-(mac|windows|linux)\.txt$/)[1];
    records[platform] = await (await page.request.get(href)).json();
  }
  assert.equal(records.mac.moves, 16);
  assert.equal(records.mac.focus.next, "Drop");
  assert.deepEqual(records.windows.focus, records.mac.focus);
  for (const result of Object.values(records.linux)) assert.deepEqual(result.focus, records.mac.focus);
  assert(records.linux["x11/1"].announcedSelection);
  assert(!records.linux["wayland/1"].announcedSelection);
  await access.locator("summary").click();
  await checkPickerInterruptions(page);
}

async function checkPickerInterruptions(page) {
  const choices = page.locator("#preferences .form-choices");
  await choices.locator("summary").click();
  const [mac, linux, windows] = await Promise.all((await choices.locator("a").all()).map(async link =>
    (await page.request.get(await link.getAttribute("href"))).json()));
  assert.equal(mac.moves, 30);
  assert.deepEqual(mac.commits, { "choose-ping": "Ping", "choose-drop": "Drop" });
  for (const recording of [windows, ...Object.values(linux)]) {
    assert.deepEqual(recording.focus, mac.focus);
    assert.deepEqual(recording.commits, mac.commits);
  }
  for (const [first, last] of [["preview", "cancel"], ["hold", "cancel-hold"], ["choose-drop", "unavailable-selection"]]) {
    await choices.locator(`input[value="${first}"]`).check();
    const rows = choices.locator("img:visible");
    assert.deepEqual(await rows.evaluateAll(nodes => nodes.map(n => n.dataset.step)), [first, last]);
    for (const img of await rows.all()) await decodeCapture(img, img.locator(".."));
    assert.deepEqual(await sourceCrops(rows, ".sound-row"), [[90, 279, 460], [90, 279, 460]]);
  }
  await choices.locator("summary").click();
}

async function checkLightbox(page) {
  await checkWindowActions(page, "#lightbox", [
    ["start", "scanner"], ["scan-focus", "scanned"], ["sources", "details"],
    ["details", "moved"], ["moved", "moved-click"], ["hidden", "replaced"],
    ["replaced", "cleared"], ["cleared", "restored"], ["panel-mode", "panel"],
    ["done-focus", "wrapped"], ["wrapped", "tablet"], ["reverse", "done"],
    ["camera-focus", "sketch-focus"], ["sketch-focus", "sketch"], ["unavailable", "skip"],
    ["offline-mode", "offline-panel"], ["offline-panel", "outside"], ["reopen", "panel-escape"],
    ["photo-focus", "photo"],
  ]);
  const report = await (await page.request.get("/source/lightbox-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.status, "registered");
      assert.equal(run.focus["scan-focus"], "menu item · Scan Document");
      assert.equal(run.focus.skip, "menu · Capture");
      assert.equal(run.focus["panel-escape"], "button · Capture");
      assert.equal(run.imports.photo, "Delta survey");
      assert(run.changedAreaPt2.sketch > 49000);
    }
  }
}

async function checkPostcard(page) {
  await checkWindowActions(page, "#postcard", [
    ["start", "panel-image"], ["panel-image", "panel-icon"], ["panel-icon", "panel-text"],
    ["panel-text", "panel-url"], ["panel-cancel", "panel-copy"], ["panel-choose", "panel-wrap"],
    ["panel-reverse", "declined"], ["panel-again", "escaped"], ["failed", "panel-retry"],
    ["panel-retry", "outside"], ["panel-text-copy", "copied"], ["panel-url", "cancelled"],
    ["panel-link-copy", "urlcopy"], ["panel-final", "accepted"],
  ]);
  const report = await (await page.request.get("/source/postcard-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.focus["panel-reverse"], "button · Choose…");
      assert.equal(run.focus.declined, "button · Share");
      assert.equal(run.outcomes.failed, "Failed");
      assert.equal(run.outcomes.urlcopy, "Copied");
      assert.equal(run.clipboardReads, 2);
      assert(run.artworkAreaPt2.image > run.artworkAreaPt2.icon && run.artworkAreaPt2.icon > 1100);
    }
  }
}

async function checkDispatch(page) {
  await checkWindowActions(page, "#dispatch", [
    ["pinopen", "pinned"], ["trailing", "cancel"], ["armed", "reverse"], ["pullout", "outside"],
    ["more", "later"], ["full", "archived"], ["show", "middle"], ["middle", "scroll"],
    ["top", "small"], ["lift", "snap"], ["lower", "interrupt"], ["previous", "readfocus"],
    ["reader", "back"], ["pointer", "backdrop"], ["rtlopen", "rtllater"], ["clear", "frost"],
    ["small", "frosted"], ["closed", "reset"],
  ]);
  const report = await (await page.request.get("/source/dispatch-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.focus.archived, "A field guide to tide pools");
      assert.equal(run.focus.back, "Read full");
      assert.equal(run.focus.dismiss, run.focus.archived);
      assert.equal(run.sheetHeightPt.snap, 350);
      assert.equal(run.sheetHeightPt.release, 456);
      assert(run.changedAreaPt2.sheetGlass > 70000 && run.changedAreaPt2.rowGlass > 80000);
    }
  }
}

async function checkAtlas(page) {
  await checkWindowActions(page, "#atlas", [
    ["route", "weather"], ["tides", "wrap"], ["hide", "restore"], ["return", "order"],
    ["order", "narrow"], ["narrow", "cover"], ["cover", "mirror"], ["mirror", "mini"],
    ["mini", "inline"], ["wide", "beside"], ["clear", "frost"], ["frost", "next"],
    ["compactweather", "compactwrap"], ["padded", "desktop"], ["room", "fit"], ["undo", "undoagain"],
  ]);
  await checkEditorReference(page, "#atlas", [704, 544, "56 152 592 216"]);
  const report = await (await page.request.get("/source/atlas-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.focus.inline, "Next stop");
      assert.equal(run.focus.restore, "Tides");
      assert.deepEqual(run.selectionUTF16.compactwrap, [0, 13]);
      assert.deepEqual(run.selectionUTF16.fit, run.selectionUTF16.tail);
      assert.equal(run.charts.narrow.placement, "below");
      assert.equal(run.charts.cover.placement, "trailing overlay");
      assert.equal(run.charts.mini.placement, "bottom overlay");
      assert(run.changedAreaPt2.barGlass > 700 && run.changedAreaPt2.detailGlass > 700);
    }
  }
}

async function checkQuill(page) {
  await checkWindowActions(page, "#quill", [
    ["title", "bold"], ["mixed", "uniform"], ["undoformat", "redoformat"], ["uniform", "italic"],
    ["italic", "underline"], ["center", "right"], ["lineend", "newline"], ["typexy", "undotype"],
    ["cut", "paste"], ["third", "wrapped"], ["replace", "unreplace"], ["begin", "wheel"],
    ["press", "drag"], ["grapheme", "removeemoji"], ["wrapend", "wrapnext"], ["replacebox", "backfield"],
    ["square", "capsule"], ["clear", "frost"],
  ]);
  await checkEditorReference(page, "#quill", [640, 520, "24 140 592 216"]);
  const fonts = page.locator("#quill .font-study");
  await fonts.locator("summary").click();
  const sources = await fonts.locator("svg:visible image").evaluateAll(nodes =>
    Promise.all(nodes.map(async node => {
      const img = new Image();
      img.src = node.getAttribute("href");
      await img.decode();
      return img.src;
    })));
  assert.equal(new Set(sources).size, 4);
  await fonts.locator("summary").click();
  const report = await (await page.request.get("/source/quill-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.focus.replacebox, "Replace with");
      assert.equal(run.focus.backfield, "Find");
      assert.deepEqual(run.selectionUTF16.grapheme, [58, 60]);
      assert.deepEqual(run.selectionUTF16.wrapped, run.selectionUTF16.first);
      assert.deepEqual(run.selectionUTF16.wrapend, run.selectionUTF16.wrapnext);
      assert(run.changedAreaPt2.bold > 100 && run.changedAreaPt2.italic > 100);
    }
  }
}

async function checkAlmanac(page) {
  await checkWindowActions(page, "#almanac", [
    ["reset", "desktop"], ["winter", "browse"], ["return", "leap"], ["leave", "reenter"],
    ["back", "earlier"], ["first", "commit"], ["remove", "add"], ["session", "retained"],
    ["week", "mirror"], ["mirrored", "toggle"], ["toggle", "narrow"], ["clear", "frost"],
    ["help", "dismiss"], ["keyboard", "outside"], ["find", "spring"], ["today", "pickToday"],
  ]);
  const reference = page.locator("#almanac .native-study");
  await reference.locator("summary").click();
  const crops = await reference.locator("svg:visible image").evaluateAll(nodes =>
    Promise.all(nodes.map(async node => {
      const img = new Image();
      img.src = node.getAttribute("href");
      await img.decode();
      return [img.naturalWidth, img.naturalHeight, node.ownerSVGElement.getAttribute("viewBox")];
    })));
  assert.deepEqual(crops, Array.from({ length: 18 }, (_, i) =>
    i % 3 ? [688, 516, "24 120 308 328"] : [308, 328, "0 0 308 328"]));
  await reference.locator("summary").click();
  const report = await (await page.request.get("/source/almanac-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.focus.reenter, "February 29, 2024");
      assert.equal(run.focus.dismiss, "Calendar help");
      assert.deepEqual(run.visibleDates.smallLeap.arrival, ["2024-02-29"]);
      assert.deepEqual(run.visibleDates.expand, run.visibleDates.smallRemove);
      assert.deepEqual(run.visibleDates.expand.sessions, ["2024-02-21"]);
    }
  }
}

async function checkDaybreak(page) {
  await checkWindowActions(page, "#daybreak", [
    ["dawn", "dusk"], ["rising", "noon"], ["reverse", "midway"],
    ["paused", "held"], ["reduce", "jump"], ["manual", "coast"],
    ["loading", "cancelled"], ["broken", "retry"], ["pending", "late"],
    ["armed", "retreat"], ["ready", "pulled"], ["clear", "frost"],
  ]);
  const reference = page.locator("#daybreak .native-study");
  await reference.locator("summary").click();
  const sizes = await reference.locator("svg:visible image").evaluateAll(nodes =>
    Promise.all(nodes.map(async node => {
      const img = new Image();
      img.src = node.getAttribute("href");
      await img.decode();
      return [img.naturalWidth, img.naturalHeight];
    })));
  assert.deepEqual(sizes, Array.from({ length: 10 }, (_, i) => [704, i % 2 ? 516 : 304]));
  await reference.locator("summary").click();
  const detail = page.locator("#daybreak .edge-study");
  await detail.locator("summary").click();
  const strips = await detail.locator("svg:visible image").evaluateAll(async nodes => {
    const canvas = document.createElement("canvas");
    canvas.width = 16;
    canvas.height = 12;
    const ctx = canvas.getContext("2d");
    return Promise.all(nodes.map(async node => {
      const img = new Image();
      img.src = node.getAttribute("href");
      await img.decode();
      ctx.drawImage(img, ...node.ownerSVGElement.getAttribute("viewBox").split(" ").map(Number), 0, 0, 16, 12);
      return Array.from(ctx.getImageData(0, 0, 16, 12).data);
    }));
  });
  assert.equal(strips.length, 4);
  assert.notDeepEqual(strips[0], strips[1]);
  assert.deepEqual(strips[2], strips[3]);
  await detail.locator("summary").click();
  const report = await (await page.request.get("/source/daybreak-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.accessibilityTrees, 36);
      assert.deepEqual(run.sunCentersPt.paused, run.sunCentersPt.held);
      assert.deepEqual(run.pullWidthsPt, { partial: 352, armed: 704, retreat: 242, aborted: 0, ready: 704, pulled: 0 });
    }
  }
}

async function checkFolio(page) {
  await checkWindowActions(page, "#folio", [
    ["start", "plan"], ["export", "saved"], ["repeat", "conflict"],
    ["rename", "escape"], ["typed", "renamed"], ["relocate", "archived"],
    ["archived", "reader"], ["invalid", "rejected"], ["ridge", "imported"],
    ["mark", "forget"], ["recent", "paste"], ["notes", "restore"],
  ]);
  const report = await (await page.request.get("/source/folio-linux.txt")).json();
  for (const display of ["wayland", "x11"]) {
    for (const scale of [1, 2]) {
      const run = report[display + "/" + scale];
      assert.equal(run.frames, 40);
      assert.equal(run.accessibilityTrees, 40);
      assert.deepEqual(run.fileChanges.clipped, ["Archive/2.txt", "Shelf/Clipping.txt"]);
    }
  }
}

async function checkStudio(page) {
  await checkWindowActions(page, "#studio", [
    ["draft", "cut"], ["second", "paste"], ["paste", "undo"], ["save", "first"],
    ["first", "restore"], ["back", "reopen"], ["minimum", "maximum"], ["maximum", "shown"],
    ["review", "confirm"], ["destructive", "blocked"],
  ]);
  const report = await (await page.request.get("/source/studio-linux.txt")).json();
  for (const scale of [1, 2]) {
    assert.equal(report["wayland/" + scale].accessibilityTrees, 37);
    assert.deepEqual(Object.keys(report["wayland/" + scale].focusGrants), []);
    assert.deepEqual(Object.keys(report["urgent/" + scale].focusGrants), ["first", "back", "close", "remaining"]);
  }
}

async function checkNotebook(page, appearance) {
  const study = page.locator("#notebook");
  const active = study.locator(":scope > figure:visible");
  assert(await active.evaluate((figure, theme) => figure.classList.contains("capture-" + theme), appearance));
  for (const host of ["mac", "windows", "wayland"]) {
    await study.locator(`input[value="${host}"]`).check();
    for (const [before, after] of [
      ["notebook", "enabled"], ["last", "archived"], ["file", "snapshot"],
      ["sidebar", "hidden"], ["restored", "inspect"], ["view", "unavailable"],
      ["custom", "removed"], ["cut-choice", "cut"], ["undo-choice", "revert"], ["second", "paste"],
    ]) {
      await study.locator(`input[value="${before}"]`).check();
      await checkWindowPair(active);
      const images = active.locator("img:visible");
      assert.deepEqual(await images.evaluateAll(nodes => nodes.map(n => [n.dataset.host, n.dataset.step])),
        [[host, before], [host, after]]);
      assert.deepEqual(await active.locator("figcaption [data-frame]:visible").evaluateAll(nodes => nodes.map(n => n.dataset.frame)), [before]);
      for (const image of await images.all()) await decodeCapture(image);
    }
  }
  const tuning = study.locator("#note-material");
  for (const preset of ["clear", "regular", "frosted", "return"]) {
    await tuning.locator(`input[value="${preset}"]`).check();
    const image = tuning.locator("img:visible");
    assert.equal(await image.getAttribute("data-strength"), preset);
    assert((await image.getAttribute("alt")).includes(appearance));
    await decodeCapture(image);
  }
  const report = await (await page.request.get(await tuning.locator("a").getAttribute("href"))).json();
  const run = report["wayland/" + appearance + "/1"];
  assert(run.clearRestoredExactly && run.changedAreaPt2["clear-frosted"].menu > 500);
  const href = studyLinks(active);
  assert.equal(await href("Try Field Notes"), "/showcase/notebook/");
  const tree = await (await page.request.get(await href("Linux focus and selections"))).json();
  const focused = step => tree.find(row => row.step === step).controls.find(c => c.focused);
  assert.equal(focused("inspect").name, "Glass strength");
  assert.deepEqual(focused("revert").selection, [0, 5]);
  assert.equal(focused("paste").value, "North");
  const mac = await (await page.request.get(await href("AppKit command availability"))).json();
  assert(!mac[appearance].nativeAvailable["native-disabled"].includes("Archive Copy"));
  assert(mac[appearance].nativeAvailable["native-archive"].includes("Archive Copy"));
  const windows = await (await page.request.get(await href("Windows results"))).json();
  assert(windows[appearance].changedAreaPt2.paste >= 12);
  assert((await (await page.request.get(await href("Field Notes source"))).text()).includes("GlassCommandPlacement"));
  assert((await (await page.request.get(await href("Use commands"))).text()).includes('id="route-application-commands"'));
}

async function checkPalette(page, appearance) {
  const href = await checkStudyFrames(page, appearance, "#palette",
    ["below", "moved", "above", "right", "left", "start", "red", "half", "clear"]);
  const frames = await (await page.request.get(await href("SwiftUI positions and colors"))).json();
  assert.deepEqual(frames.find(r => r.step === "moved").content, [338, 121, 264, 216]);
  const tree = await (await page.request.get(await href("Linux focus and values"))).json();
  assert.equal(tree.find(r => r.step === "half").controls.find(c => c.name === "Opacity").value, 128);
  assert((await (await page.request.get(await href("Tint studio source"))).text()).includes("GlassColorPicker"));
  assert((await (await page.request.get(await href("Use the controls"))).text()).includes('id="anchor-a-popover-and-edit-a-color"'));
}

async function checkScrollBars(page, appearance) {
  const href = await checkStudyFrames(page, appearance, "#scroll-bars",
    ["start", "middle", "hard", "hidden", "end", "inspect"]);
  assert.equal(await href("Try Web scroll edges"), "/showcase/scroll-bars/");
  const frames = await (await page.request.get(await href("SwiftUI geometry"))).json();
  assert.equal(frames.find(r => r.step === "inspect").frames.panel[2], 200);
  const tree = await (await page.request.get(await href("Linux focus and widths"))).json();
  assert.equal(tree.find(r => r.step === "done").controls.find(c => c.focused).name, "Details");
  assert((await (await page.request.get(await href("Palette source"))).text()).includes("GlassSafeAreaBar"));
  assert((await (await page.request.get(await href("Pin controls"))).text()).includes('id="pin-controls-and-show-an-inspector"'));
}

async function checkDesktopFrames(page, figure, appearance) {
  const href = studyLinks(figure);
  const report = async platform => (await page.request.get(await href(platform + " measurements"))).json();
  const [mac, linux, measured] = await Promise.all(["Mac", "Linux", "Windows"].map(report));
  assert.equal(measured.appearance, appearance);
  assert.equal(measured.windows_dpi, 96);
  const panels = figure.locator("[data-platform]:visible");
  for (const platform of ["windows", "gpui", "wayland-2", "x11-1", "all"]) {
    await figure.locator(`.desktop-frames input[value="${platform}"]`).check();
    const expected = platform === "all"
      ? ["swiftui", "windows", "gpui", "wayland-2", "x11-1"] : ["swiftui", platform];
    assert.deepEqual(await panels.evaluateAll(rows => rows.map(row => row.dataset.platform)), expected);
    for (const image of await panels.locator("img:visible").all()) {
      await decodeCapture(image);
      assert.equal(await image.evaluate(el => el.naturalWidth === Number(el.getAttribute("width"))), true);
    }
  }
  return { scores: mac[appearance], linux, measured, href };
}

async function checkLinuxSnapshots(page) {
  const regions = page.locator("#linux-regions");
  const [raw, repeat, prior] = await Promise.all(["region-inward", "region-inward-repeat", "region-prior"].map(async file => {
    const url = await regions.locator(`a[href="/source/${file}.txt"]`).evaluate(a => a.href);
    return (await page.request.get(url)).json();
  }));
  assert.equal(await regions.locator("[data-region]:visible").getAttribute("data-region"), "1280");
  for (const scene of raw.timings) {
    const [width] = scene.size;
    await regions.locator(`input[value="${width}"]`).check();
    const visible = regions.locator("[data-region]:visible");
    assert.equal(await visible.count(), 1);
    assert.equal(await visible.getAttribute("data-region"), String(width));
    const rectangles = selector => visible.locator(selector).evaluateAll(nodes =>
      nodes.map(node => ["x", "y", "width", "height"].map(name => Number(node.getAttribute(name)))));
    assert.deepEqual(await rectangles("svg .copy"), scene.trials[0].boxes);
    const previous = prior.timings.find(t => t.size[0] === width).trials[0].boxes;
    assert.deepEqual(await rectangles("svg .prior"), [previous[1]]);
    assert.deepEqual(previous[0], scene.trials[0].boxes[0]);
    const times = ["full_us", "bounded_us", "direct_us"].flatMap(key => [raw, repeat].map(report => {
      const draws = report.timings.find(t => t.size[0] === width).trials.map(t => t[key]).sort((a, b) => a-b);
      assert.equal(draws.length, 32);
      return ((draws[15]+draws[16])/2000).toFixed(2)+" ms";
    }));
    assert.deepEqual(await visible.locator("tbody td").allTextContents(), times);
  }
}

async function checkMetalSnapshots(page) {
  const study = page.locator("#metal-snapshots");
  const measurements = async name => {
    const link = study.locator(`a[href="/source/${name}.txt"]`);
    return (await page.request.get(await link.evaluate(a => a.href))).json();
  };
  const { renderer: live } = await measurements("metal-window");
  const trace = await study.locator("#metal-window").innerText();
  assert(trace.includes(live.copies + " copies in each of " + live.submissions));
  const guide = new URL(await study.locator('a[href^="/guide/"]').evaluate(a => a.href));
  assert((await (await page.request.get(guide.href)).text()).includes('id="' + guide.hash.slice(1) + '"'));
  const crops = await measurements("metal-snapshots");
  for (const [method, source] of [["plan", "metal-batches"], ["warp", "windows-snapshots"], ["crop", "metal-snapshots"]]) {
    const rows = method === "crop" ? crops : await measurements(source);
    const windows = method === "warp";
    const repeat = await measurements(source + "-repeat");
    await study.locator(`[name=snapshot-path][value="${method}"]`).check();
    assert.equal(await study.locator("#metal-window").isVisible(), !windows);
    assert.equal(await study.locator('p[data-snapshot-path="warp"]').isVisible(), windows);
    const median = values => {
      const sorted = [...values].sort((a, b) => a-b);
      const mid = sorted.length / 2;
      return (sorted[mid-1] + sorted[mid])/2;
    };
    for (const size of ["1920x1080", "3840x2160"]) {
      await study.locator(`[name=snapshot-size][value="${size}"]`).check();
      for (const count of [1, 8, 24]) {
        await study.locator(`[name=snapshot-count][value="${count}"]`).check();
        const sample = rows[size + "-" + count];
        const panel = study.locator("figure:visible");
        const times = windows
          ? [sample.full_us, sample.planned_us].map(values => median(values) / 1000)
          : Object.values(sample.gpu_ms).map(median);
        assert.deepEqual(await panel.locator(".sample strong").allTextContents(),
          times.map(t => t.toFixed(2) + " ms"));
        if (method !== "crop") {
          assert.equal(await panel.locator(".columns span").count(), windows ? sample.copies : sample.passes);
          assert.equal(await panel.locator(".columns i").count(), count);
        }
        const bars = await panel.locator(".track span").evaluateAll(spans =>
          spans.map(s => s.getBoundingClientRect().width / s.parentElement.getBoundingClientRect().width));
        for (const [i, bar] of bars.entries()) assert(Math.abs(bar - times[i]/Math.max(...times)) < .01);
        const caption = await panel.locator("figcaption").innerText();
        assert(caption.includes(sample.copied_pixels.toLocaleString("en-US")));
        const before = method === "plan" ? crops[size + "-" + count].copied_pixels : sample.full_pixels;
        assert(caption.includes(((1 - sample.copied_pixels / before) * 100).toFixed(1) + "% fewer"));
        assert(caption.includes(windows ? "elapsed time" : "GPU time"));
        const second = repeat[size + "-" + count];
        const samples = windows ? [second.full_us, second.planned_us] : Object.values(second.gpu_ms);
        for (const values of samples) {
          assert(caption.includes((median(values) / (windows ? 1000 : 1)).toFixed(2) + " ms"));
        }
      }
    }
  }
}

async function checkButtonReflection(page) {
  const section = page.locator("#button-reflection");
  const track = section.locator("#rim-offset");
  const toggle = section.locator("button");
  const links = await section.locator("figure:visible a").evaluateAll(items => items.slice(0, 2).map(a => a.href));
  const measurements = await Promise.all(links.map(async href => (await page.request.get(href)).json()));
  for (const theme of ["dark", "light"]) {
    await page.locator("input[name=appearance][value=" + theme + "]").check();
    for (const [scene, run] of [["stripes", "60"], ["camera", "wheel"], ["brick", "brick"]]) {
      await section.locator("[name=rim-scene][value=" + scene + "]").check();
      const view = section.locator("[data-rim-scene]:visible");
      const scores = measurements.map(data => data[theme][scene][run]);
      assert.deepEqual(await view.locator(".values strong").allTextContents(),
        scores.flatMap(s => [s.side.toFixed(2), s.side_change.toFixed(2)]));
      const images = await checkMotionStrip(view,
        "interaction/button/scroll/reflection/" + theme + "-" + scene + ".webp");
      for (const [key, row, zoom] of [["Home", 0, 1], ["End", 31, 4], ["ArrowLeft", 30, 1]]) {
        await track.press(key);
        await section.locator("[name=rim-zoom]").setChecked(zoom === 4);
        assert.equal(await section.locator("output").innerText(), (row + 1) + " pt");
        assert.deepEqual(await sourceCrops(images, ".view"),
          [0, 1, 2, 3].map(i => [i * 224, row * 80 + (zoom === 4 ? 30 : 0), 224 / zoom]));
      }
    }
  }
  await toggle.click();
  await page.waitForFunction(() => document.querySelector("#rim-offset").value === "32"
    && document.querySelector("#button-reflection button").textContent === "Play");
}

async function checkWindowsContrast(page) {
  const windows = page.locator("#windows-shader");
  const href = await windows.locator("figure:visible a").first().getAttribute("href");
  assert.equal(href, "/source/windows-warp.txt");
  const scores = await (await page.request.get(new URL(href, origin).href)).json();
  for (const mode of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${mode}]`).check();
    for (const state of ["standard", "increased", "inactive"]) {
      await windows.locator(`input[value=${state}]`).check();
      const panel = windows.locator("figure:visible [data-condition]:visible");
      assert.equal(await panel.getAttribute("data-condition"), state);
      for (const style of ["regular", "frosted", "clear"]) {
        await windows.locator(`input[value=${style}]`).check();
        const visible = panel.locator("[data-style]:visible");
        assert.equal(await visible.getAttribute("data-style"), style);
        const images = visible.locator("img");
        assert.equal(await images.count(), 2);
        for (const image of await images.all()) await decodeCapture(image);
        // Light and dark frames can have the same dimensions and even the
        // same score. Check that the displayed pair really is the graded pair.
        const native = state === "standard" ? `windows/offscreen/${mode}/${style}-swiftui.png`
          : state === "increased" ? `macos/contrast/increased/${mode}/steps-swiftui-${style}.png`
          : `macos/contrast/increased/inactive/${mode}/chart-swiftui-${style}-inactive.png`;
        const warp = `windows/warp/${state === "standard" ? "" : state + "/"}${mode}/${style}-hlsl.png`;
        const sources = await images.evaluateAll(nodes => nodes.map(img => img.currentSrc));
        for (const [index, path] of [native, warp].entries()) {
          const response = await page.request.get(sources[index]);
          const expected = await readFile(new URL("../../evidence/" + path, import.meta.url));
          assert((await response.body()).equals(expected), path);
        }
        const [crop] = await sourceCrops(images.first(), ".native");
        assert.deepEqual(crop, state === "standard" ? [0, 0, 544] : [428, 269, 544]);
        const measured = (state === "standard" ? scores : scores[state])[mode][style];
        assert.deepEqual(await visible.locator(".scores strong").allTextContents(),
          [measured.interior.toFixed(2), measured.rim.toFixed(2)]);
      }
    }
  }
}

async function checkDesktopContrast(page) {
  const section = page.locator("#desktop-contrast");
  const measurements = await (await page.request.get(new URL("/source/desktop-contrast.txt", origin).href)).json();
  for (const theme of ["light", "dark"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    const scores = measurements[`${theme}/x11-2/material`].errors;
    for (const [i, style] of ["clear", "regular", "frosted", "corners", "inactive", "groups"].entries()) {
      await section.locator(`input[value=${style}]`).check();
      const view = section.locator(".capture-" + theme + " [data-contrast-view]:visible");
      assert.equal(await view.getAttribute("data-contrast-view"), style);
      const groups = style === "groups";
      if (!groups) {
        const caption = await view.innerText();
        const pair = style === "corners" ? [scores.active.regular, scores.continuous.regular]
          : style === "inactive" ? [scores.inactive_clear.unbent, scores.inactive_clear.restored]
          : [scores.before[style], scores.active[style]];
        for (const score of pair) {
          assert(caption.includes(`Rim ${score.rim.toFixed(2)} · Interior ${score.interior.toFixed(2)}`));
        }
      }
      for (const img of await view.locator("img").all()) await decodeCapture(img);
      // Map the visible area back to source pixels. A valid image can still
      // show the wrong row of the strip, especially when magnified.
      for (const zoom of [2, 1]) {
        await section.locator("[name=contrast-detail]").setChecked(zoom === 2);
        const crops = await sourceCrops(view.locator("img"), ".crop");
        const lens = row => [12, row * 304 + 72, 496 / zoom];
        const native = [452, 285, 496 / zoom];
        const expected = groups ? [20, 22, 25].map(row => [0, row * 304, 520 / zoom])
          : style === "corners" ? [lens(1), native, lens(27)]
          : style === "inactive" ? [lens(31), native, lens(33)]
          : [[0, i * 160, 496 / zoom], native, lens(i)];
        assert.deepEqual(crops, expected);
      }
    }
  }
}

async function checkFrameTimes(page) {
  const framesStudy = page.locator("#frame-times");
  const resultLink = await framesStudy.locator("a[href^='/source/']").getAttribute("href");
  const framesReport = await (await page.request.get(new URL(resultLink, origin).href)).json();
  assert.deepEqual(framesReport,metal,"The timing link should serve the same measured runs");
  assert.equal(framesReport.runs.length, 32);
  assert((await framesStudy.innerText()).includes(metalOS));
  for (const width of [3840, 1920]) {
    await framesStudy.locator(`input[name=metal-width][value="${width}"]`).check();
    for (const hz of [60, 120]) {
      await framesStudy.locator(`input[name=metal-hz][value="${hz}"]`).check();
      const panel = framesStudy.locator("[data-size]:visible");
      assert.equal(await panel.count(), 1);
      assert.equal(await panel.getAttribute("data-size"), String(width));
      assert.equal(await panel.getAttribute("data-hz"), String(hz));
      const rows = panel.locator("tbody tr");
      const expected = framesReport.runs.filter(r => r.width === width && r.target_hz === hz);
      assert.equal(await rows.count(), 8);
      const shared = expected.find(r => r.controls === 24 && r.mode === "shared");
      const summary = await panel.locator("p").innerText();
      assert(summary.includes(shared.latency_p95_ms.toFixed(2)+" ms"));
      assert(summary.includes(shared.over_budget+" of "+shared.presented));
      assert(summary.includes((1000/hz).toFixed(2)+" ms"));
      for (const r of expected) {
        const label = {opaque: "Opaque", independent: "Individual", shared: "Shared rows"}[r.mode];
        const row = rows.filter({hasText: `${r.controls} · ${label}`});
        assert.deepEqual(await row.locator("td").allTextContents(),
          [r.gpu_p95_ms.toFixed(2)+" ms", r.latency_p95_ms.toFixed(2)+" ms", r.delivered_hz.toFixed(1)+" Hz"]);
      }
    }
  }
}

async function checkCaptures(page) {
  await page.goto(new URL("/showcase/studies/", origin).href);
  const queued = page.locator("#button-input [data-queued]");
  const reports = await queued.locator("a").evaluateAll(links => links.map(a => a.href));
  assert.equal(reports.length, 2);
  for (const [column, url] of reports.entries()) {
    const { reversed, summary } = await (await page.request.get(url)).json();
    assert.equal(reversed, column === 1);
    assert.equal(summary.queued.transactions, 0);
    assert.equal(summary.queued.correct_returns, summary.queued.trials);
    const cells = await queued.locator(`tbody td:nth-child(${column + 2})`).allTextContents();
    assert.deepEqual(cells, ["swiftui", "gpui", "layer", "queued"].map(key =>
      summary[key].display.median_ms.toFixed(1) + " ms"));
  }
  const restart = page.locator("#button-input [data-queued-restart]");
  const traces = await restart.locator("a").evaluateAll(links => links.map(a => a.href));
  assert.equal(traces.length, 2);
  for (const [index, url] of traces.entries()) {
    const { reversed, independent_processes, summary } = await (await page.request.get(url)).json();
    assert.equal(reversed, index === 1);
    assert.equal(independent_processes, 16);
    for (const rate of ["60", "120"]) {
      for (const run of Object.values(summary[rate])) {
        assert.equal(run.correct_before_restart, run.trials);
        assert.equal(run.correct_endpoints, run.trials);
      }
      const { queued } = summary[rate];
      assert.equal(queued.transactions, 0);
      for (const stream of [queued.stream, queued.display]) assert.deepEqual(stream.restart.first_step, [1, 1]);
      assert.deepEqual(queued.metal.restart.first_step, rate === "60" ? [3, 3] : [4, 4]);
    }
  }
  const studies = ["#window-focus", "#increase-contrast", "#glass-button", "#button-sizes", "#button-tones", "#button-focus", "#button-recovery", "#button-traversal", "#nested-sheets", "#sheet-recovery", "#glass-sheet", "#glass-menu", "#segmented-picker", "#toolbar-groups", "#toolbar-trio", "#toolbar-layouts", "#toolbar-contours", "#toolbar-rim", "#toolbar-refraction", "#toolbar-content", "#toolbar-field", "#toolbar-overlap"].map(id => page.locator(id));
  const edges = page.locator("#button-edges");
  const interruptions = page.locator("#sheet-interruptions");
  const childTurns = page.locator("#nested-interruptions");
  const nestedMotion = page.locator("#nested-motion");
  const sheetMotion = page.locator("#sheet-motion");
  const switchStudy = page.locator("#glass-switch");
  const turns = page.locator("#switch-motion");
  const phone = turns.locator("figure").last();
  await decodeCapture(phone.locator("img"));
  const [normalURL, reducedURL, touchURL] = await phone.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
  assert.notEqual(normalURL, reducedURL);
  for (const url of [normalURL, reducedURL]) assert((await page.request.head(url)).ok());
  const touch = await (await page.request.get(touchURL)).json();
  for (const mode of ["standard", "reduced"]) {
    assert.equal(touch[mode]["switch-on"].held.rim_span_pt, 58);
    assert(touch[mode]["switch-off"].released.center_pt < 0);
  }
  await checkDesktopContrast(page);
  const clearRim = page.locator("#clear-rim");
  const clearResults = await (await page.request.get(new URL("/source/clear-rim.txt", origin).href)).json();
  for (const mode of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${mode}]`).check();
    for (const scene of ["shifted", "2b8a85", "steps"]) {
      await clearRim.locator(`input[value="${scene}"]`).check();
      const row = clearRim.locator("[data-rim-scene]:visible");
      assert.equal(await row.getAttribute("data-rim-scene"), scene);
      assert.equal(await row.locator("img").count(), 3);
      const score = clearResults[mode][scene];
      assert(score.held_out);
      assert((await row.innerText()).includes(score.after.rim.toFixed(2)));
      for (const whole of [true, false]) {
        await clearRim.locator('[name="rim-whole"]').setChecked(whole);
        const cropped = await row.locator("img").first().evaluate(img => img.clientWidth > img.parentElement.clientWidth);
        assert.equal(cropped, !whole);
      }
    }
  }
  await checkWindowsContrast(page);
  await checkButtonReflection(page);
  await checkToolbarReflection(page);
  await checkLayerTravel(page);
  await checkMetalSnapshots(page);
  await checkLinuxSnapshots(page);
  const buffers = page.locator("#metal-buffering");
  const bufferReport = await (await page.request.get(new URL("/source/buffering-results.txt", origin).href)).json();
  assert.equal(bufferReport.runs.length, 48);
  for (const mode of ["shared", "independent", "opaque"]) {
    await buffers.locator(`input[value="${mode}"]`).check();
    const table = buffers.locator("table:visible");
    assert.equal(await table.count(), 1);
    const samples = bufferReport.runs.filter(r => r.width === 3840 && r.target_hz === 120 && r.mode === mode);
    assert.equal(samples.length, 4);
    assert.deepEqual(await table.locator("tbody td").allTextContents(),
      samples.flatMap(r => [String(r.drawables), r.latency_p95_ms.toFixed(1)+" ms", r.delivered_hz.toFixed(1)+" Hz"]));
  }
  await checkFrameTimes(page);
  const slider = page.locator("#glass-slider");
  const sliderImages = slider.locator("img");
  assert.equal(await sliderImages.count(), 3);
  for (const [index, img] of (await sliderImages.all()).entries()) {
    await decodeCapture(img);
    assert.equal(await img.evaluate(el => el.naturalWidth), index === 0 ? 808 : 720);
  }
  const sliderLinks = await slider.locator("a[href^='/source/']").evaluateAll(links => links.map(a => a.href));
  assert.equal(sliderLinks.length, 7);
  for (const url of sliderLinks) assert((await page.request.head(url)).ok(), url);
  for (const url of sliderLinks.slice(-2)) {
    const report = await (await page.request.get(url)).json();
    assert.equal(Object.keys(report.runs).length, 4);
    for (const run of Object.values(report.runs)) {
      for (const drag of Object.values(run.motion.drags)) {
        const widths = drag.width_pt;
        assert(Math.max(...widths.slice(0, 2)) > widths[4] && Math.min(...widths.slice(2, 4)) < widths[4]);
      }
      const values = Object.fromEntries(run.pointer.events.map(e => [e.event, e.value]));
      assert.deepEqual([values.escape, values["late-up"], values.release, values["idle-move"]], [35, 35, 60, 60]);
    }
  }
  const measurement = await (await page.request.get(sliderLinks[0])).json();
  assert.equal(Object.keys(measurement.width_error_pt).length, 5);
  assert((await slider.locator("figcaption").first().innerText()).includes(`at most ${Math.max(...Object.values(measurement.width_error_pt))} pt`));
  const interaction = page.locator("#press-and-drag");
  const video = interaction.locator("video");
  assert(await video.isVisible());
  assert(await video.evaluate(el => el.controls && !el.autoplay && el.paused));
  for (const asset of [await video.getAttribute("poster"), await video.locator("source").getAttribute("src"),
      await interaction.getByText("Watch with Reduce Motion").getAttribute("href")]) {
    const response = await page.request.head(new URL(asset, origin).href);
    assert(response.ok(), asset);
  }
  for (const appearance of ["light", "dark"]) {
    await page.locator(`input[name=appearance][value=${appearance}]`).check();
    const nestedScroll = page.locator("#nested-scroll-routing");
    for (const direction of ["vertical", "horizontal"]) {
      await nestedScroll.locator(`input[name=nested-page][value=${direction}]`).check();
      const nestedFigure = nestedScroll.locator("figure:visible");
      assert.equal(await nestedFigure.count(), 1);
      const nestedLinks = await nestedFigure.locator("a").evaluateAll(links => links.map(a => a.href));
      const nestedData = (await (await page.request.get(nestedLinks[0])).json())[direction][appearance].precise;
      const nestedLinux = await (await page.request.get(nestedLinks[1])).json();
      const optics = (await (await page.request.get(nestedLinks[2])).json()).nested[direction][appearance];
      for (const scale of [1, 2]) {
        assert.equal(nestedLinux["wayland-" + scale].compared, 54);
        assert.equal(nestedLinux["x11-" + scale].compared, 17);
      }
      for (const stage of ["inner-first", "inner-edge", "cross-mid-forward", "cross-mid-tie"]) {
        await nestedScroll.locator('input[value="' + stage + '"]').check();
        const error = nestedData.regular_lens_error_srgb[stage];
        assert.deepEqual(optics.metal[stage].after, error);
        const caption = await nestedFigure.locator("figcaption").innerText();
        assert(caption.includes(`from ${optics.metal[stage].before.rim.toFixed(1)} to ${error.rim.toFixed(1)} out of 255`));
        assert(caption.includes(`interior difference is ${error.interior.toFixed(1)}/255`));
        const panels = nestedFigure.locator(".windows > div");
        for (const [i, kind] of ["swiftui", "gpui"].entries()) {
          const panel = panels.nth(i);
          const image = panel.locator("img:visible");
          await image.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth === 1040, await image.elementHandle());
          const [outer, column, row] = nestedData[kind][stage];
          assert.equal(await panel.locator("small:visible").innerText(), `Page ${outer} pt · Column ${column} pt · Row ${row} pt`);
        }
      }
      const matched = nestedData.compared - nestedData.mismatches.length;
      assert((await nestedFigure.locator("figcaption").innerText()).includes(`matches ${matched} of ${nestedData.compared}`));
      await nestedScroll.locator('input[value="wheel-stop"]').check();
      const win = await (await page.request.get(nestedLinks[3])).json();
      assert.equal(win.page, direction);
      assert((await nestedFigure.locator("figcaption").innerText()).includes(`matched ${win.steps - win.different_positions.length} of ${win.steps}`));
      const panels = nestedFigure.locator(".windows:visible > div");
      for (const [i, data] of [win.swiftui_positions_pt, win.positions_pt].entries()) {
        const img = panels.nth(i).locator("img");
        await decodeCapture(img);
        const [outer, column, row] = data["inner-edge"];
        assert.equal(await panels.nth(i).locator("small").innerText(), `Page ${outer} pt · Column ${column} pt · Row ${row} pt`);
      }
    }
    const wheel = page.locator("#wheel-through-glass");
    const wheelFigure = wheel.locator("figure:visible");
    const wheelLinks = await wheelFigure.locator("a").evaluateAll(nodes => nodes.map(a => a.href));
    const wheelAxes = (await (await page.request.get(wheelLinks[0])).json())[appearance];
    const wheelMotion = (await (await page.request.get(wheelLinks[1])).json())[appearance];
    const linuxWheel = await (await page.request.get(wheelLinks[2])).json();
    assert((await page.request.head(wheelLinks[4])).ok());
    assert.equal(wheelAxes.compared, 20);
    assert.equal(wheelMotion.forward.gpui.v.fast.missing, 0);
    assert.equal(linuxWheel["wayland-2"].h.perpendicular_pt, 0);
    for (const [state, caption] of [["h-across", "starting position"], ["h-mostly-along", "32 pt to the left"], ["v-mostly-along", "32 pt up"]]) {
      await wheel.locator('input[value="' + state + '"]').check();
      const pair = wheelFigure.locator("img:visible");
      assert.equal(await pair.count(), 2);
      for (const img of await pair.all()) {
        await img.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth === 1040, await img.elementHandle());
        const top = await img.evaluate(el => {
          const viewport = el.parentElement.getBoundingClientRect();
          return (viewport.top - el.getBoundingClientRect().top) * 520 / viewport.width;
        });
        const titleHeight = (await img.getAttribute("height")) === "770" ? 32 : 0;
        assert(Math.abs(top - titleHeight - (state.startsWith("v-") ? 192 : 16)) < 1);
      }
      assert((await wheelFigure.locator("figcaption").innerText()).includes(caption));
    }
    const shapes = page.locator("#shape-outlines");
    const shapeFigure = shapes.locator("figure:visible");
    const shapeLinks = await shapeFigure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
    const shapeMac = (await (await page.request.get(shapeLinks[0])).json())[appearance];
    const shapeLinux = await (await page.request.get(shapeLinks[1])).json();
    assert.equal(new URL(shapeLinks[2]).hash, "#draw-shapes");
    assert.deepEqual(shapeLinux["wayland-2"].hits, shapeMac.hits);
    for (const state of ["tall", "curves", "shift", "clipped", "border", "wide"]) {
      await shapes.locator('input[value="' + state + '"]').check();
      const shots = shapeFigure.locator("img:visible");
      assert.equal(await shots.count(), 4);
      for (const img of await shots.all()) {
        await img.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
        const position = await img.evaluate(el => {
          const frame = el.parentElement.getBoundingClientRect();
          return (frame.top - el.getBoundingClientRect().top) * 520 / frame.width - (el.parentElement.classList.contains("metal") ? 32 : 0);
        });
        assert(Math.abs(position - (state === "wide" ? 228 : 8)) < 1);
      }
      const caption = await shapeFigure.locator("figcaption").innerText();
      if (state === "shift") {
        const positions = shapes.locator('input[name="shape-offset"]');
        assert.equal(await positions.count(), 5);
        for (const i of [0, 1, 2, 3, 4, 0]) {
          await positions.nth(i).check();
          assert.equal(await shots.count(), 4);
          for (const img of await shots.all()) {
            assert.equal(await img.getAttribute("data-frame"), "shift-" + i);
            await decodeCapture(img);
          }
        }
        for (const mode of ["continuous", "circular"]) {
          assert(caption.includes(shapeMac.shifts[mode].changes.rim.toFixed(2)));
        }
      } else if (state === "clipped") {
        assert(caption.includes("32 of 32 fast moves"));
        const url = await shapeFigure.getByText("Recorded frame checks").evaluate(link => link.href);
        const { gpui } = (await (await page.request.get(url)).json())[appearance];
        assert.equal(gpui.sweeps.fast.observed.length, 8);
        assert.equal(gpui.lens_phase_checks, gpui.frames * 9);
        const buffers = await shapeFigure.getByText("Compare buffer counts").evaluate(link => link.href);
        const trials = (await (await page.request.get(buffers)).json())[appearance];
        assert.equal(trials.reverse["3"].sweeps.fast.missing, appearance === "light" ? 1 : 0);
      } else if (state === "curves") {
        for (const value of Object.values(shapeMac.curves.glass_rim_mean)) {
          assert(caption.includes(value.toFixed(2)));
        }
      } else {
        const fraction = state === "border" ? shapeLinux["x11-1"].states.border.ellipse.grid_max : shapeMac.states[state].default.overlap;
        assert(caption.includes((fraction * 100).toFixed(2) + "%"));
      }
      assert(caption.includes(shapeMac.score.hits + " clicks"));
    }
    await shapes.locator('input[value="Windows"]').check();
    await shapes.locator('input[value="win-border"]').check();
    const winShapes = shapes.locator(".windows-drawing figure:visible");
    const shapeURL = await winShapes.locator(".study-links a").evaluate(a => a.href);
    const winReport = await (await page.request.get(shapeURL)).json();
    const borderText = await winShapes.locator("figcaption p:visible").innerText();
    assert(borderText.includes((winReport.states.border.ellipse.overlap * 100).toFixed(2) + "%"));
    assert.equal(await winShapes.locator("img:visible").count(), 2);
    await shapes.locator('input[value="Mac and Linux"]').check();
    const tables = page.locator("#table-rows");
    for (const [state, selected, firstWidth] of [
      ["child", 14, 242], ["numeric", 2, 242], ["reverse", 2, 242],
      ["wider", 2, 278], ["close-click", 14, 242], ["last", 13, 242],
      ["hidden", 2, 329], ["shown", 2, 248], ["menu-down", 2, 248], ["menu-up", 2, 248],
      ["edge-bottom", 2, 248], ["edge-drop", 2, 248], ["edge-return", 2, 248],
      ["nested", 14, 248], ["branch", 1, 248],
    ]) {
      await tables.locator(`input[value="${state}"]`).check();
      const active = tables.locator("[data-table]:visible");
      assert.equal(await active.getAttribute("data-table"), state);
      const outline = active.locator("details[data-outline]:visible");
      assert.equal(await outline.getAttribute("data-outline"), state);
      await outline.locator("summary").click();
      const focused = outline.locator("tr[data-focused=true] th");
      if (state === "close-click" || state === "edge-bottom") {
        assert.equal(await focused.count(), 0);
        assert((await outline.locator("summary").innerText()).includes("focus · outline"));
      } else {
        const names = {1: "Albums", 2: "Cascade", 13: "Wind", 14: "Blue Hour"};
        assert.equal(await focused.innerText(), names[selected]);
      }
      assert.equal(await outline.locator("thead th").count(), state === "hidden" ? 5 : 6);
      if (state === "numeric") {
        assert.equal(await outline.locator("tr[data-focused=true] td").last().innerText(), "15 pt");
      }
      await outline.locator("summary").click();
      const captures = active.locator(".table-captures > figure:visible");
      const paneCount = appearance === "light" ? 5 : 4;
      assert.equal(await captures.count(), state === "edge-bottom" ? paneCount - 1 : paneCount);
      for (const figure of await captures.all()) {
        await decodeCapture(figure.locator("img"));
        const report = await (await page.request.get(new URL(await figure.locator("a").getAttribute("href"), origin).href)).json();
        assert.equal(report.appearance, appearance);
        const measurement = report.frames[state] ?? report.edits[state];
        assert.equal(measurement.selection, selected);
        assert.equal(measurement.widths[0], firstWidth);
        if (state === "edge-bottom") {
          assert.equal(measurement.insertion, 318);
          assert.equal(measurement.moves, 2);
          assert(!measurement.visible.includes(2));
        }
        if (state === "edge-drop") {
          assert.equal(measurement.visible.at(-1), 2);
          assert.equal(measurement.moves, 3);
        }
        if (state === "edge-return") assert.equal(measurement.visible[0], 2);
        if (state === "branch") assert.deepEqual(measurement.visible.slice(0, 5), [3, 2, 1, 15, 14]);
        if (state === "close-click") assert.deepEqual(report.frames[state].highlighted, []);
      }
    }
    const sidebar = page.locator("#sidebar-selection");
    const sidebarFigure = sidebar.locator("figure:visible");
    const sidebarLinks = await sidebarFigure.locator("a").evaluateAll(nodes => nodes.map(a => a.href));
    const sidebarData = (await (await page.request.get(sidebarLinks[0])).json())[appearance];
    const sidebarLinux = await (await page.request.get(sidebarLinks[1])).json();
    assert.equal(sidebarLinux["wayland-2"].score.matched_states, sidebarData.score.matched_states);
    assert.equal(sidebarLinux["x11-1"].access.actions, 2);
    assert((await page.request.head(sidebarLinks[2])).ok());
    if (appearance === "light") {
      const report = await (await page.request.get(sidebarLinks[4])).json();
      assert.deepEqual(report.headings, ["Favorites", "Library"]);
      assert.equal(report.score.matched_states, sidebarData.score.matched_states);
    }
    for (const state of ["folded", "reopened", "inserted", "parent"]) {
      await sidebar.locator('input[value="' + state + '"]').check();
      const shots = sidebarFigure.locator("img:visible");
      assert.equal(await shots.count(), appearance === "light" ? 5 : 4);
      assert.equal(await sidebarFigure.locator("img." + state + ":visible").count(), appearance === "light" ? 5 : 4);
      for (const img of await shots.all()) {
        await img.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
        assert(await img.evaluate(el => Math.abs(el.clientWidth / el.parentElement.clientWidth - 520 / 248) < .02));
      }
      const description = await sidebarFigure.locator("figcaption").innerText();
      const outline = sidebarFigure.locator("details[data-outline]:visible");
      assert.equal(await outline.getAttribute("data-outline"), state);
      await outline.locator("summary").click();
      const expected = {parent: ["Design"], folded: [], reopened: ["Design"], inserted: ["Saved"]};
      assert.deepEqual(await outline.locator("tr[data-focused=true] th").allTextContents(), expected[state]);
      await outline.locator("summary").click();
      assert(description.includes(sidebarData.score.matched_states + " stops"));
      assert(description.includes({folded: "no visible highlight", reopened: "highlighted again", inserted: "103", parent: "Design is selected"}[state]));
    }
    const scrollCase = sidebar.locator(".scroll-test");
    const lastRow = scrollCase.locator("img:visible");
    assert.equal(await lastRow.count(), 3);
    for (const img of await lastRow.all()) {
      await decodeCapture(img);
    }
    for (const link of await scrollCase.locator("a").all()) {
      const url = new URL(await link.getAttribute("href"), origin);
      const report = await (await page.request.get(url.href)).json();
      assert.equal(report.max_offset_error, 0);
      assert.equal(report.viewport_height - report.states.projects.windows.highlight_bottom, 10);
    }
    if (appearance === "light") {
      await checkMaterial(page);
      await checkGroupedForm(page);
      await checkLightbox(page);
      await checkPostcard(page);
      await checkDispatch(page);
      await checkAtlas(page);
      await checkQuill(page);
      await checkAlmanac(page);
      await checkDaybreak(page);
      await checkFolio(page);
      await checkStudio(page);
    }
    await checkNotebook(page, appearance);
    await checkPalette(page, appearance);
    await checkScrollBars(page, appearance);
    const collections = page.locator("#collection-layout");
    const visible = collections.locator("figure:visible");
    const { scores: collectionReport, linux: grids, measured, href: collectionLink } =
      await checkDesktopFrames(page, visible, appearance);
    assert.equal(await collectionLink("Try the Web collection"), "/showcase/collections/");
    assert.deepEqual(measured.hits, collectionReport.swiftui.hits);
    assert.equal(grids["wayland-2"].score.max_visible, collectionReport.score.max_visible);
    assert((await page.request.head(await collectionLink("See the swatch browser"))).ok());
    for (const state of ["center", "end", "initial"]) {
      await collections.locator('input[value="' + state + '"]').check();
      assert.equal(await visible.locator("img:visible").count(), 5);
      assert.equal(await visible.locator('img[data-frame="' + state + '"]:visible').count(), 5);
      for (const img of await visible.locator("img:visible").all()) await decodeCapture(img);
      const caption = await visible.locator("figcaption").innerText();
      assert(caption.includes(collectionReport.score.max_visible + " distinct cells"));
      assert(caption.includes(collectionReport.wheel.grid_displacement_pt + " pt"));
      assert(caption.includes({center: "item 61", end: "1,243", initial: "sixth item"}[state]));
    }
    const fields = page.locator("#single-line-fields");
    const fieldsFigure = fields.locator("figure:visible");
    const fieldLinks = await fieldsFigure.locator(".study-links a").evaluateAll(links => links.map(a => a.href));
    const fieldMac = (await (await page.request.get(fieldLinks[0])).json())[appearance].score;
    const fieldLinux = await (await page.request.get(fieldLinks[1])).json();
    assert.equal(new URL(fieldLinks[2]).hash, "#edit-single-line-fields");
    for (const state of ["pair", "paste", "three", "select", "previous", "extend-word", "select-word"]) {
      await fields.locator('input[value="' + state + '"]').check();
      const images = fieldsFigure.locator("img:visible");
      assert.equal(await images.count(), 4);
      for (const img of await images.all()) {
        await decodeCapture(img);
        assert.equal(await img.getAttribute("data-step"), state);
        assert(await img.evaluate(el => el.naturalWidth === Number(el.getAttribute("width"))
          && el.naturalHeight === Number(el.getAttribute("height"))));
      }
      const caption = await fieldsFigure.locator("figcaption").innerText();
      assert(caption.includes(fieldMac.states + " steps"));
      assert.equal(await fieldsFigure.locator('figcaption > span[data-step="' + state + '"]:visible').count(), 1);
      if (state === "previous") {
        for (const {accessibility} of Object.values(fieldLinux)) {
          assert.equal(accessibility.matched_roles_labels_and_focus, fieldMac.states);
          assert.deepEqual(accessibility.text_interface_states, {name: fieldMac.states, password: 0});
          assert.equal(accessibility.matched_plain_text_and_selection, fieldMac.states + 2);
        }
        assert(caption.includes("AT-SPI client"));
      }
      if (state.endsWith("-word")) {
        assert(caption.includes("space"));
        for (const img of await images.all()) {
          assert(await img.evaluate(el => {
            const crop = el.parentElement.getBoundingClientRect();
            const box = el.getBoundingClientRect();
            return box.width > 2.9 * crop.width && box.left < crop.left && box.top < crop.top;
          }));
        }
      }
      if (state === "three") {
        assert(caption.includes(fieldMac.max_mask_edge_error_pt + " pt on Mac"));
        assert(caption.includes(Math.max(...Object.values(fieldLinux).map(r => r.score.max_mask_edge_error_pt)) + " pt on Linux"));
      }
    }
    const history = page.locator("#editing-history");
    const historyFigure = history.locator("figure:visible");
    const historyLinks = await historyFigure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
    const historyMac = (await (await page.request.get(historyLinks[0])).json())[appearance].score;
    const historyLinux = await (await page.request.get(historyLinks[1])).json();
    assert.equal(historyMac.max_selection_edge_error_pt, 0);
    for (const step of ["drag-left", "second", "append", "undo-edit", "stale-redo", "undo-delete"]) {
      await history.locator('input[value="' + step + '"]').check();
      const images = historyFigure.locator("img:visible");
      assert.equal(await images.count(), 4);
      for (const img of await images.all()) {
        await decodeCapture(img);
        assert.equal(await img.getAttribute("data-step"), step);
      }
      const caption = await historyFigure.locator("figcaption").innerText();
      assert(caption.includes(historyMac.states + " steps"));
      assert.equal(await historyFigure.locator('figcaption [data-step="' + step + '"]:visible').count(), 1);
      if (step === "undo-edit") {
        assert(caption.includes(Math.max(...Object.values(historyLinux).map(r => r.score.max_selection_edge_error_pt)) + " pt"));
      }
    }
    {
      const widths = page.locator("#field-typography");
      const widthFigure = widths.locator("figure:visible");
      const widthLinks = await widthFigure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const [widthMac, originalWidths, currentWidths] = await Promise.all(widthLinks.map(async url => (await page.request.get(url)).json()));
      const original = originalWidths["wayland-2"].score;
      const current = currentWidths["wayland-2"].score;
      assert.equal(widthMac[appearance].score.max_selection_edge_error_pt, 0);
      assert(current.mean_absolute_delta_pt < original.mean_absolute_delta_pt);
      for (const key of ["email", "numbers", "narrow", "wide", "pairing"]) {
        await widths.locator('input[value="' + key + '"]').check();
        const rows = widthFigure.locator("[data-sample]:visible");
        assert.equal(await rows.count(), 4);
        for (const row of await rows.all()) {
          assert.equal(await row.getAttribute("data-sample"), key);
          const img = row.locator("img");
          await decodeCapture(img);
        }
        for (const [index, score] of [[2, original], [3, current]]) {
          const delta = score.right_edge_delta_pt[key];
          assert((await rows.nth(index).innerText()).includes(Math.abs(delta) + " pt " + (delta > 0 ? "longer" : "shorter")));
        }
      }
    }
    const searchStudy = page.locator("#search-completion");
    const searchFigure = searchStudy.locator("figure:visible");
    const searchLinks = await searchFigure.locator(".study-links a").evaluateAll(links => links.map(a => a.href));
    const searchMac = (await (await page.request.get(searchLinks[0])).json())[appearance].score;
    const searchWindows = await (await page.request.get(searchLinks[2])).json();
    assert.equal(searchWindows.access.states, 9);
    assert.equal(new URL(searchLinks[3]).hash, "#search-a-collection");
    for (const state of ["prefix", "second", "complete", "filtered", "miss"]) {
      await searchStudy.locator('input[value="' + state + '"]').check();
      const pictures = searchFigure.locator("img:visible");
      assert.equal(await pictures.count(), 5);
      for (const img of await pictures.all()) {
        await decodeCapture(img);
        assert.equal(await img.getAttribute("class"), state);
      }
      const caption = await searchFigure.locator("figcaption").innerText();
      assert(caption.includes(searchMac.query_scope_results_and_focus + " steps"));
      assert.equal(await searchFigure.locator("figcaption > span." + state + ":visible").count(), 1);
      if (state === "filtered") assert(caption.includes(searchMac.different_scope_highlights.length + " SwiftUI frames"));
      if (state === "complete") assert(caption.includes("twice"));
    }
    const navigation = page.locator("#navigation-path");
    const navFigure = navigation.locator("figure:visible");
    const navLinks = await navFigure.locator(".study-links a").evaluateAll(links => links.map(a => a.href));
    const navMac = (await (await page.request.get(navLinks[0])).json())[appearance].score;
    const navLinux = await (await page.request.get(navLinks[1])).json();
    const navWindows = await (await page.request.get(navLinks[2])).json();
    const navFocus = await (await page.request.get(navLinks[3])).json();
    assert.equal(navFocus.matched_states, 13);
    assert.equal(new URL(navLinks[4]).hash, "#navigate-between-views");
    for (const state of ["album", "restore", "collapsed", "library", "keyboard", "favorites"]) {
      await navigation.locator('input[value="' + state + '"]').check();
      const pictures = navFigure.locator("img:visible");
      assert.equal(await pictures.count(), state === "keyboard" ? 3 : 5);
      for (const img of await pictures.all()) {
        await decodeCapture(img);
        assert.equal(await img.getAttribute("class"), state);
      }
      const caption = await navFigure.locator("figcaption").innerText();
      if (state === "keyboard") {
        assert(caption.includes(navFocus.matched_states + " steps"));
        assert(caption.includes(navFocus.shared_rings.length + " visible rings"));
      } else {
        assert(caption.includes(navMac.matched_events + " changes"));
        assert(caption.includes(navMac.states + " settled views"));
      }
      assert.equal(await navFigure.locator("figcaption > span." + state + ":visible").count(), 1);
      if (state === "keyboard") {
        assert(caption.includes("moves the ring to View photo"));
        assert((await pictures.last().getAttribute("alt")).includes("before the fix"));
      }
      if (state === "collapsed") {
        for (const score of [navMac, ...Object.values(navLinux).map(row => row.score)]) {
          assert.equal(score.shift_pt, navWindows.score.shift_pt);
        }
        assert(caption.includes(navWindows.score.shift_pt + " pt to the left in every capture"));
      }
    }
    const forms = page.locator("#settings-form");
    const dragStudy = forms.locator(".drag");
    const dragShots = dragStudy.locator("img:visible");
    assert.equal(await dragShots.count(), 3);
    for (const shot of await dragShots.all()) {
      await decodeCapture(shot);
    }
    const dragWidths = await (await page.request.get(new URL(await dragStudy.locator("a").getAttribute("href"), origin).href)).json();
    assert(dragWidths.left.windows.held_rim_pt > dragWidths.left.windows.released_face_pt);
    assert((await dragStudy.innerText()).includes(dragWidths.left.swiftui.held_rim_pt + " pt in SwiftUI"));
    const form = forms.locator("figure:visible");
    const formLinks = await form.locator("a").evaluateAll(links => links.map(a => a.href));
    const formData = (await (await page.request.get(formLinks[0])).json())[appearance];
    const formLinux = await (await page.request.get(formLinks[1])).json();
    assert.equal(new URL(formLinks[2]).hash, "#build-a-settings-form");
    if (appearance === "light") {
      const report = await (await page.request.get(formLinks[3])).json();
      assert.equal(report.score.max_edge_error_pt, 0);
      assert.equal(report.callbacks.length, 21);
      assert(Math.abs(report.travel_pt.drag - 18) <= 0.5);
    }
    for (const state of ["wide", "compact", "mirrored", "silent", "settings"]) {
      await forms.locator('input[value="' + state + '"]').check();
      const pictures = form.locator("img:visible");
      assert.equal(await pictures.count(), appearance === "light" ? 5 : 4);
      for (const img of await pictures.all()) {
        await decodeCapture(img);
        assert.equal(await img.getAttribute("class"), state);
      }
      const text = await form.locator("figcaption").innerText();
      assert(text.includes(formData.score.matched_events + " events"));
      if (["settings", "silent"].includes(state)) {
        assert(text.includes(formLinux["x11-1"].score.switch_offset_pt + " pt"));
      } else {
        assert(text.includes(formData.swiftui.states[state].tiles.first[state === "mirrored" ? 2 : 0] + " pt"));
      }
    }
    {
      const paths = page.locator("#vector-paths");
      const frame = paths.locator("figure:visible");
      for (const shape of ["15", "65", "95"]) {
        await paths.locator('input[value="' + shape + '"]').check();
        const example = paths.locator(".backdrop img:visible");
        assert.equal(await example.getAttribute("data-path"), shape);
        await decodeCapture(example);
      }
      const { scores, linux, measured, href } = await checkDesktopFrames(page, frame, appearance);
      assert.equal(new URL(await href("Draw a path"), origin).hash, "#draw-a-path-in-a-canvas");
      assert.deepEqual(measured.hits, scores.hits);
      for (const step of ["standard", "offset", "reversed"]) {
        await paths.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 5);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-frame"), step);
          await decodeCapture(img);
        }
        const text = await frame.locator("figcaption").innerText();
        assert(text.includes(scores.score.probes + " pointer checks"));
        assert(text.includes((linux["x11-1"].score.stroke_grid_limit * 100).toFixed(2) + "%"));
        assert.equal(await frame.locator("figcaption [data-frame]:visible").getAttribute("data-frame"), step);
      }
    }
    {
      const study = page.locator("#library-settings");
      const figure = study.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const reports = (await (await page.request.get(links[0])).json())[appearance];
      assert(reports.gpui.window_size_pt.every((v, i) => Math.abs(v - reports.swiftui.window_size_pt[i]) <= 1));
      assert.equal((await (await page.request.get(links[1])).json())["wayland-2"].states, 13);
      assert.equal(new URL(links[2]).hash, "#share-a-settings-window");
      if (appearance === "light") {
        const report = await (await page.request.get(links[3])).json();
        assert.equal(report.screenshots_with_confirmed_text, 13);
        assert.deepEqual(report.strength_percent, [50, 75, 100]);
      }
      for (const step of ["tracking", "refocused", "second"]) {
        await study.locator('input[value="' + step + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 5 : 4);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-settings"), step);
          await decodeCapture(img);
        }
        assert.equal(await figure.locator("figcaption [data-settings]:visible").getAttribute("data-settings"), step);
      }
    }
    {
      const study = page.locator("#settings-access");
      const url = await study.locator(".study-links a").first().getAttribute("href");
      const report = await (await page.request.get(new URL(url, origin).href)).json();
      assert.deepEqual(report.slider_percent, [50, 75, 80, 100]);
      for (const state of ["slider-right", "second-return", "first-return"]) {
        await study.locator('input[value="' + state + '"]').check();
        const images = study.locator("img:visible");
        assert.equal(await images.count(), 2);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-settings-access"), state);
          await decodeCapture(img);
        }
        assert.equal(await study.locator("figcaption p:visible").getAttribute("data-settings-access"), state);
      }
    }
    {
      const study = page.locator("#field-ranges");
      const report = await (await page.request.get(new URL("/source/windows-field-ranges.txt", origin).href)).json();
      const undo = report.plain["unicode-undo"];
      assert.equal(undo.selected, "🌊e\u0301");
      assert((await study.locator("figcaption").innerText()).includes(`offset ${undo.start_utf16} with length ${undo.length_utf16}`));
      const captures = study.locator("img");
      assert.equal(await captures.count(), 2);
      for (const frame of await captures.all()) {
        await decodeCapture(frame);
      }
    }
    {
      const study = page.locator("#library-accessibility");
      const report = await (await page.request.get(new URL("/source/library-accessibility-windows.txt", origin).href)).json();
      for (const state of ["list-focus", "reviewed", "removed"]) {
        await study.locator('input[value="' + state + '"]').check();
        const images = study.locator("img:visible");
        assert.equal(await images.count(), 2);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-access"), state);
          await decodeCapture(img);
        }
        assert((await study.locator("figcaption").innerText()).includes(report.assistive_actions[state].focus[1]));
      }
    }
    {
      const actions = page.locator("#library-actions");
      const figure = actions.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const report = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#act-on-a-library-row");
      assert.equal(report.swiftui.shift_f10_opens, false);
      assert.equal(linux["wayland-2"].states, 16);
      assert.equal(linux["wayland-2"].focus_in_confirmation, "dialog");
      for (const state of ["menu", "other-alert", "confirmation"]) {
        await actions.locator('input[value="' + state + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 5 : 4);
        for (const img of await images.all()) {
          assert.equal(await img.locator("..").getAttribute("data-action"), state);
          await decodeCapture(img);
        }
        assert.equal(await figure.locator("figcaption [data-action]:visible").getAttribute("data-action"), state);
      }
    }
    {
      const study = page.locator("#toolbar-capsule");
      for (const state of ["rest", "pressed"]) {
        await study.locator(`input[value="${state}"]`).check();
        const panel = study.locator("figure:visible [data-contour]:visible");
        assert.equal(await panel.getAttribute("data-contour"), state);
        const image = panel.locator("img");
        await decodeCapture(image);
      }
    }
    {
      const study = page.locator("#toolbar-press-motion");
      const figure = study.locator("figure:visible");
      const clip = figure.locator("video");
      assert.equal(await clip.getAttribute("preload"), "none");
      for (const asset of await clip.evaluate(v => [v.poster, v.querySelector("source").src])) {
        assert((await page.request.head(asset)).ok());
      }
      for (const phase of ["press", "reverse", "outside", "release", "hover"]) {
        await study.locator('input[value="' + phase + '"]').check();
        assert.equal(await figure.locator('[data-phase="' + phase + '"]:visible').count(), 4);
      }
      for (const image of await figure.locator("img").all()) {
        await decodeCapture(image);
      }
    }
    {
      const study = page.locator("#toolbar-drag");
      const figure = study.locator("figure:visible");
      for (const state of ["rest", "pressed", "cancelled", "committed"]) {
        await study.locator('input[value="' + state + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 3 : 2);
        for (const img of await images.all()) {
          await decodeCapture(img);
        }
        const expected = state === "committed" ? "Lagoon" : "Lake";
        assert((await figure.locator("small:visible").allTextContents()).every(line => line.includes(expected + " selected")));
      }
    }
    {
      const library = page.locator("#library-windows");
      const figure = library.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const mac = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#open-a-searchable-library-window");
      for (const state of ["narrow", "second", "restored"]) {
        await library.locator('input[value="' + state + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 5 : 4);
        for (const img of await images.all()) {
          assert.equal(await img.locator("..").getAttribute("data-step"), state);
          await decodeCapture(img);
        }
        assert.equal(await figure.locator("figcaption [data-step]:visible").getAttribute("data-step"), state);
        const caption = await figure.locator("figcaption").innerText();
        assert(caption.includes(mac.gpui.comparison.max_toolbar_center_difference_pt[0] + " pt on Mac"));
        assert(caption.includes(linux["x11-1"].comparison.max_toolbar_center_difference_pt[0] + " pt on Linux"));
      }
    }
    {
      const timing = page.locator("#first-clear-draw figure:visible");
      const evidence = await (await page.request.get(new URL("/source/clear-timing.txt", origin).href)).json();
      const scores = evidence[appearance];
      assert.equal(await timing.locator("tbody tr").count(), 4);
      assert((await timing.locator("figcaption").innerText()).includes(Math.round(scores.swiftui.first.events[0].stable_ms[1])));
      const cells = timing.locator("tbody tr").last().locator("td");
      const runs = scores["wayland-2"];
      assert((await cells.nth(0).innerText()).includes(Math.round(runs.repeat.general.events[0].stable_ms[1])));
      assert((await cells.nth(1).innerText()).includes(Math.round(runs.first.ordinary.events[0].stable_ms[1])));
    }
    {
      const chart = page.locator("#clear-capsules");
      const figure = chart.locator("figure:visible");
      const report = await (await page.request.get(new URL("/source/clear-capsules.txt", origin).href)).json();
      for (const [size, key] of [["small", "72x32"], ["medium", "104x48"], ["large", "140x64"]]) {
        await chart.locator('input[value="' + size + '"]').check();
        const selected = figure.locator("[data-clear-size]:visible");
        assert.equal(await selected.getAttribute("data-clear-size"), size);
        const images = selected.locator("img");
        assert.equal(await images.count(), 3);
        for (const image of await images.all()) {
          await image.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth === 1120, await image.elementHandle());
          await image.evaluate(el => el.decode());
        }
        const scores = report[appearance].chart.gpui;
        const caption = await selected.locator("p").innerText();
        assert(caption.includes(scores.before[key + "/horizontal"].rim.toFixed(1) + " to " + scores.after[key + "/horizontal"].rim.toFixed(1)));
        assert(caption.includes(size === "large" ? "face it rose" : "face it fell"));
      }
    }
    {
      const bitmaps = page.locator("#bitmap-images");
      const figure = bitmaps.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const mac = (await (await page.request.get(links[0])).json())[appearance];
      const linux = (await (await page.request.get(links[1])).json())["wayland-2"];
      const rim = (await (await page.request.get(links[2])).json())[appearance];
      const sources = {};
      for (const treatment of ["crop", "overflow", "tint", "previous", "glass"]) {
        await bitmaps.locator('input[value="' + treatment + '"]').check();
        const crops = figure.locator(".bitmap-crop:visible");
        assert.equal(await crops.count(), 3);
        for (const crop of await crops.all()) {
          assert.equal(await crop.getAttribute("data-bitmap"), treatment);
          const image = crop.locator("img");
          await crop.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth === 1120, await image.elementHandle());
          assert(await crop.evaluate(el => el.firstElementChild.getBoundingClientRect().width > el.clientWidth));
        }
        const caption = await figure.locator("figcaption").innerText();
        sources[treatment] = await crops.locator("img").evaluateAll(nodes => nodes.map(n => n.currentSrc));
        const version = treatment === "previous" ? "before" : "after";
        const metric = ["glass", "previous"].includes(treatment)
          ? [rim.gpui.bitmap[version].rim.toFixed(1), rim["wayland-2"].bitmap[version].rim.toFixed(1)]
          : [mac.max_edge_error_pt + " pt", linux.max_edge_error_pt + " pt"];
        assert(caption.includes(metric[0] + " on Mac and " + metric[1] + " on Wayland"));
      }
      for (const index of [1, 2]) assert.notEqual(sources.previous[index], sources.glass[index]);
    }
    {
      const fills = page.locator("#gradient-fills");
      const frame = fills.locator("figure:visible");
      for (const shape of ["angular", "radial", "linear"]) {
        await fills.locator('input[value="' + shape + '"]').check();
        const example = fills.locator(".backdrop img:visible");
        assert.equal(await example.getAttribute("data-fill"), shape);
        await decodeCapture(example);
      }
      const links = await frame.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const scores = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#place-color-behind-glass");
      for (const step of ["standard", "shifted", "translucent"]) {
        await fills.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 4);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-fill"), step);
          await decodeCapture(img);
        }
        const text = await frame.locator("figcaption").innerText();
        const key = step === "translucent" ? "translucent" : "opaque";
        const worst = Math.max(scores.score[key], ...Object.values(linux).map(r => r.score[key]));
        assert(text.includes(worst.toFixed(2) + " out of 255"));
      }
    }
    for (const [id, study, stages, width] of [
      ["bitmap-images", "images", ["start", "end", "overflow", "edge", "glass"], 560],
      ["gradient-fills", "gradients", ["standard", "shifted", "translucent"], 560],
      ["shape-outlines", "shapes", ["tall", "border", "curves", "shift-2", "clipped"], 520],
    ]) {
      const section = page.locator("#" + id);
      await section.locator('input[value="Windows"]').check();
      const figure = section.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      const url = await figure.getByText("Windows measurements").evaluate(a => a.href);
      const data = await (await page.request.get(url)).json();
      assert.equal(data.windows_dpi, 96);
      for (const stage of stages) {
        await section.locator(`input[name="${study}-windows-frame"][value="win-${stage}"]`).check();
        const pair = figure.locator("img:visible");
        assert.equal(await pair.count(), stage === "edge" ? 3 : 2);
        for (const [index, img] of (await pair.all()).entries()) {
          await decodeCapture(img);
          assert.equal(await img.evaluate(el => el.naturalWidth), width * (index ? 1 : 2));
          assert.equal(await img.evaluate(el => el.closest("a").href), await img.evaluate(el => el.currentSrc));
        }
        assert.equal(await figure.locator("figcaption > span." + stage + ":visible").count(), 1);
      }
      const caption = await figure.locator("figcaption").innerText();
      if (study === "shapes") assert(caption.includes(data.clipped.positions + " stops"));
      if (study === "gradients") assert(caption.includes(data.score.swatches.toFixed(2) + "/255"));
      if (study === "images") assert(caption.includes(data.glass_rim_mae.toFixed(2) + "/255"));
      await section.locator('input[value="Mac and Linux"]').check();
    }
    {
      const adaptive = page.locator("#adaptive-layout");
      const frame = adaptive.locator("figure:visible");
      const { scores, linux, measured, href } = await checkDesktopFrames(page, frame, appearance);
      assert.equal(new URL(await href("Build an adaptive view"), origin).hash, "#adapt-to-available-space");
      for (const run of [...Object.values(linux), measured]) assert.deepEqual(run.hits, scores.swiftui.hits);
      for (const step of ["exact", "narrow", "short", "compact", "fallback"]) {
        await adaptive.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 5);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-frame"), step);
          await decodeCapture(img);
        }
        const caption = await frame.locator("figcaption").innerText();
        const { ancestor, window } = scores.swiftui.states[step].bars;
        assert(caption.includes(ancestor[2] + " pt from its parent") && caption.includes(window[2] + " pt from the window"));
        assert(caption.includes(scores.score.hits + " hits per run"));
      }
    }
    {
      const split = page.locator("#split-views");
      const frame = split.locator("figure:visible");
      const { scores, linux, measured, href } = await checkDesktopFrames(page, frame, appearance);
      assert.equal(await href("Try Web dividers"), "/showcase/splits/");
      assert.equal(new URL(await href("Build a split view"), origin).hash, "#resize-two-panes");
      assert.equal(linux["wayland-2"].accessibility.external_changes, 2);
      assert.equal(measured.accessibility.external_changes, 2);
      for (const step of ["initial", "grip", "leading", "trailing", "top", "bottom"]) {
        await split.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 5);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-frame"), step);
          await decodeCapture(img);
        }
        const caption = await frame.locator("figcaption").innerText();
        const [width, height] = scores.swiftui.leading_sizes_pt[step];
        assert(caption.includes(width + " pt wide") && caption.includes(height + " pt tall"));
        assert(caption.includes(scores.score.pointer_states + " pointer states"));
      }
    }
    const stacks = page.locator("#stack-layout");
    const figure = stacks.locator("figure:visible");
    const reports = await figure.locator("a").evaluateAll(links => links.map(a => a.href));
    const native = (await (await page.request.get(reports[0])).json())[appearance];
    const linux = await (await page.request.get(reports[1])).json();
    const windowsStacks = await (await page.request.get(reports[3])).json();
    assert.deepEqual(windowsStacks.hits, native.swiftui.hits);
    for (const size of ["compact", "wide"]) {
      await stacks.locator('input[value="' + size + '"]').check();
      assert.equal(await figure.locator("img:visible").count(), 5);
      assert.equal(await figure.locator("img." + size + ":visible").count(), 5);
      for (const image of await figure.locator("img:visible").all()) {
        await decodeCapture(image);
      }
      const text = await figure.innerText();
      assert(text.includes(native.swiftui.states[size].spacers_pt[0].toString()));
      assert(text.includes(linux["wayland-1"].score.max_edge_error_pt + " pt"));
    }
    const travel = await checkClip(page, page.locator("#slider-travel"), appearance);
    assert(await travel.locator("video").evaluate(el => el.clientHeight - el.clientWidth * 684 / 848 >= 50));
    const travelURL = await travel.locator("a").first().evaluate(link => link.href);
    const { summary } = await (await page.request.get(travelURL)).json();
    const text = await travel.innerText();
    for (const mode of ["layer", "smooth"]) {
      assert(text.includes(summary[mode].travel_mae_pt.toFixed(2)));
    }
    assert(summary.smooth.intermediate > 0 && summary["smooth-double"].intermediate === 0);
    assert(summary.smooth.travel_mae_pt < summary.layer.travel_mae_pt);
    const stepped = page.locator("#stepped-slider figure:visible");
    assert.equal(await stepped.count(), 1);
    assert(await stepped.evaluate((el, theme) => el.classList.contains("capture-" + theme), appearance));
    assert.equal(await stepped.locator("img").count(), 3);
    for (const img of await stepped.locator("img").all()) {
      await decodeCapture(img);
      assert.equal(await img.evaluate(el => el.naturalWidth), 280);
    }
    const steppedURL = await stepped.locator("a").first().evaluate(link => link.href);
    const steppedReport = await (await page.request.get(steppedURL)).json();
    assert((await stepped.innerText()).includes(steppedReport.summary.smooth.center_mae_pt.toFixed(2)));
    const tracking = page.locator("#slider-tracking figure:visible");
    assert.equal(await tracking.count(), 1);
    assert(await tracking.evaluate((el, theme) => el.classList.contains("capture-" + theme), appearance));
    const stills = tracking.locator("img");
    assert.equal(await stills.count(), 3);
    for (const img of await stills.all()) {
      await decodeCapture(img);
      assert.equal(await img.evaluate(el => el.naturalWidth), 720);
    }
    assert((await tracking.innerText()).includes("20 pt"));
    const sliderFilm = slider.locator("video:visible");
    assert.equal(await sliderFilm.count(), 1);
    assert((await sliderFilm.getAttribute("aria-label")).includes(appearance + " mode"));
    assert(await sliderFilm.evaluate(el => el.controls && el.paused && !el.autoplay));
    for (const asset of [await sliderFilm.getAttribute("poster"), await sliderFilm.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok());
    }
    const sliderScores = await (await page.request.get(new URL("/source/slider-motion.txt", origin).href)).json();
    assert((await slider.locator("figure.capture-" + appearance).innerText()).includes(sliderScores[appearance].after.mean_pt.toFixed(2) + " pt"));
    const tint = page.locator("#system-tint");
    const curves = await (await page.request.get(new URL("/source/preferences.txt", origin).href)).json();
    for (const [index, stop] of [...curves.tint_percent, "reduced"].entries()) {
      await tint.locator(`input[value="${stop}"]`).check();
      const figure = tint.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      assert.equal(await tint.locator("[data-tint]:visible").getAttribute("data-tint"), String(stop));
      const expected = curves.appearances[appearance].regular_strength_percent[index];
      assert.equal(await figure.locator(".tint-pair span").last().innerText(),
        stop === "reduced" ? "GPUI opaque" : `GPUI at ${expected}%`);
      const pair = figure.locator("img");
      assert.equal(await pair.count(), 2);
      await figure.scrollIntoViewIfNeeded();
      for (const image of await pair.all()) {
        await image.evaluate(img => img.decode());
        assert.deepEqual(await image.evaluate(img => [img.naturalWidth, img.naturalHeight]), [1400, 794]);
      }
    }
    const opaque = page.locator("#opaque-foreground");
    const pairs = await (await page.request.get(new URL("/source/paired-opaque.txt", origin).href)).json();
    for (const stop of [0, 50, 100]) {
      await opaque.locator(`input[value="${stop}"]`).check();
      const figure = opaque.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      assert.equal(await opaque.locator("[data-opaque]:visible").getAttribute("data-opaque"), String(stop));
      const sample = pairs[appearance].samples[stop / 5];
      const caption = await figure.locator("figcaption").innerText();
      assert(caption.includes(sample.contrast.toFixed(2)+":1"));
      assert(caption.includes(sample.ink ? "white text" : "black text"));
      assert(caption.includes(pairs[appearance].scenes.steps[stop].paired.rim.toFixed(2)));
      await figure.scrollIntoViewIfNeeded();
      assert.equal(await figure.locator("img").count(), 2);
      for (const image of await figure.locator("img").all()) {
        await image.evaluate(img => img.decode());
        assert.deepEqual(await image.evaluate(img => [img.naturalWidth, img.naturalHeight]), [1400, 794]);
      }
    }
    const waiting = page.locator("#waiting-progress figure:visible");
    assert.equal(await waiting.count(), 1);
    const activityClip = waiting.locator("video");
    assert((await activityClip.getAttribute("aria-label")).includes(appearance + " mode"));
    assert(await activityClip.evaluate(el => el.controls && el.paused && !el.autoplay && el.clientHeight >= el.clientWidth / 2 + 50));
    for (const asset of [await activityClip.getAttribute("poster"), await activityClip.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok());
    }
    const activity = await (await page.request.get(new URL("/source/activity.txt", origin).href)).json();
    const activityTiming = activity[appearance];
    for (const value of [activityTiming.gpui.barMs + " ms", activityTiming.swiftui.spinnerMs + " ms", activityTiming.rgbMAE.spinner.toFixed(2)]) {
      assert((await waiting.innerText()).includes(value));
    }
    const timerStudy = page.locator("#timed-progress");
    for (const state of ["active", "inactive"]) {
      await timerStudy.locator(`input[value="${state}"]`).check();
      const panel = timerStudy.locator("figure:visible");
      assert.equal(await panel.count(), 1);
      const timerFilm = panel.locator("video");
      assert((await timerFilm.getAttribute("aria-label")).includes(`in ${state} windows in ${appearance} mode`));
      assert(await timerFilm.evaluate(el => el.controls && el.paused && !el.autoplay));
      for (const asset of [await timerFilm.getAttribute("poster"), await timerFilm.locator("source").getAttribute("src")]) {
        assert((await page.request.head(new URL(asset, origin).href)).ok());
      }
      const scores = await (await page.request.get(new URL(`/source/timed-${state}.txt`, origin).href)).json();
      assert.equal(scores[appearance].key, state === "active");
      for (const score of Object.values(scores[appearance].meanErrorPt)) {
        assert((await panel.innerText()).includes(score.toFixed(2) + " pt"));
      }
    }
    await timerStudy.locator('input[value="windows"]').check();
    const wakeDetails = timerStudy.locator("figure:visible");
    for (const img of await wakeDetails.locator("img").all()) {
      await decodeCapture(img);
      assert.equal(await img.evaluate(el => el.naturalWidth), 360);
    }
    assert.equal(await wakeDetails.locator("img").count(), 2);
    const wakeReport = await (await page.request.get(new URL("/source/timer-wake.txt", origin).href)).json();
    assert((await wakeDetails.innerText()).includes(`${wakeReport.before[appearance].samples} samples`));
    await timerStudy.locator('input[value="active"]').check();
    const indicators = page.locator("#glass-indicators");
    const indicatorReport = await (await page.request.get(new URL("/source/indicators.txt", origin).href)).json();
    for (const i of [0, 3, 6, 9]) {
      await indicators.locator(`input[value="${i}"]`).check();
      const figure = indicators.locator("figure:visible");
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      await figure.scrollIntoViewIfNeeded();
      assert.equal(await figure.locator("img").count(), 2);
      for (const img of await figure.locator("img").all()) {
        await img.evaluate(el => el.decode());
        assert((await img.getAttribute("alt")).includes(indicatorReport.levels[i] + "%"));
        assert.equal(await img.evaluate(el => el.naturalWidth), 720);
      }
      assert(await figure.evaluate(el => {
        const box = el.getBoundingClientRect();
        return [...el.querySelectorAll(".crop")].every(crop => {
          const bounds = crop.getBoundingClientRect();
          return bounds.height > 40 && bounds.top >= box.top && bounds.bottom <= box.bottom;
        });
      }));
      const text = await figure.locator("figcaption").innerText();
      for (const style of Object.values(indicatorReport[appearance].comparisons))
        assert(text.includes(style.rgbMAE[i].toFixed(2)));
    }
    await indicators.locator('input[value="Windows"]').check();
    const winIndicators = await (await page.request.get(new URL(`/source/indicators-windows-${appearance}.txt`, origin).href)).json();
    for (const i of [0, 3, 6, 9]) {
      await indicators.locator(`input[value="${i}"]`).check();
      const figure = indicators.locator("figure:visible");
      const images = figure.locator("img");
      assert.equal(await images.count(), 2);
      const sizes = await images.evaluateAll(async imgs => Promise.all(imgs.map(async img => {
        await img.decode();
        return img.naturalWidth;
      })));
      assert.deepEqual(sizes, [720, 360]);
      const caption = await figure.locator("figcaption").innerText();
      for (const style of Object.values(winIndicators.comparisons)) assert(caption.includes(style.rgbMAE[i].toFixed(2)));
    }
    await indicators.locator('input[value="macOS"]').check();
    const winGroups = page.locator("#windows-toolbar");
    for (const i of [0, 1, 2, 3]) {
      await winGroups.locator(`input[value="${i}"]`).check();
      const figures = winGroups.locator("figure:visible");
      assert.equal(await figures.count(), 1);
      assert.equal(await figures.locator("img").count(), 2);
      for (const img of await figures.locator("img").all()) {
        await decodeCapture(img);
      }
      assert((await figures.innerText()).includes("Windows measured"));
    }
    for (const [selector, phases] of [
      ["#glass-toggle-button", ["off", "mixed", "on", "on-down", "disabled-on"]],
      ["#links-and-labels", ["rest", "held", "focus", "disabled", "changed-ax"]],
      ["#button-variants", ["Browse", "Details", "Remove", "Save"]],
      ["#prominent-glass-button", ["rest", "held", "drag-out", "reentered", "disabled"]],
    ]) {
      const study = page.locator(selector);
      for (const phase of phases) {
        await study.locator(`input[value="${phase}"]`).check();
        const figure = study.locator("figure:visible");
        assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
        assert.equal(await figure.getAttribute("data-state"), phase);
        const links = selector === "#links-and-labels";
        assert.equal(await figure.locator("img").count(), links ? 4 : 3);
        if (links && phase === "disabled") {
          const url = await figure.getByRole("link", {name: "Windows results"}).getAttribute("href");
          const report = await (await page.request.get(new URL(url, origin).href)).json();
          assert.equal(report.appearance, appearance);
          assert.equal(report.states["disabled-ax"].enabled, false);
          assert.equal(report.states["changed-ax"].opens, 4);
          assert.equal(report.states["changed-ax"].focused, false);
          assert.equal(report.states["default-ax"].focused, true);
          assert.equal(new URL(report.states.reopened.destination).hash, "#top");
        }
        for (const img of await figure.locator("img").all()) {
          // A checked radio can be in view while its lazy capture is still offscreen.
          await decodeCapture(img);
          const windowsLink = links && (await img.getAttribute("alt")).startsWith("Glassloom on Windows,");
          assert.equal(await img.evaluate(el => el.naturalWidth), windowsLink ? 360 : 720);
        }
      }
    }
    const checkbox = page.locator("#glass-checkbox figure:visible");
    assert.equal(await checkbox.getAttribute("class"), "capture-" + appearance);
    await checkbox.scrollIntoViewIfNeeded();
    assert.equal(await checkbox.locator("img").count(), 12);
    for (const img of await checkbox.locator("img").all()) {
      await img.evaluate(el => el.decode());
      assert.equal(await img.evaluate(el => el.naturalWidth), 720);
    }
    const stepper = page.locator("#glass-stepper figure:visible");
    const timings = (await (await page.request.get(new URL("/source/stepper.txt", origin).href)).json())[appearance];
    assert.equal(await stepper.getAttribute("class"), "capture-" + appearance);
    await stepper.scrollIntoViewIfNeeded();
    assert.equal(await stepper.locator("img").count(), 8);
    for (const img of await stepper.locator("img").all()) {
      await img.evaluate(el => el.decode());
      assert.equal(await img.evaluate(el => el.naturalWidth), 720);
    }
    const caption = await stepper.locator("figcaption").innerText();
    for (const { timing } of [timings.swiftui, timings.gpui]) {
      assert(caption.includes(timing.firstRepeatMs + " ms"));
      assert(caption.includes(timing.medianIntervalMs + " ms"));
    }
    const ranges = page.locator("#windows-ranges");
    const rangeFrames = ranges.locator("figure:visible");
    const [arrows, track] = await Promise.all((await rangeFrames.locator("a").all()).map(async link => {
      const url = await link.evaluate(a => a.href);
      const report = await (await page.request.get(url)).json();
      assert.equal(report.appearance, appearance);
      return report.states;
    }));
    for (const [stage, count, strength] of [["rest", "rest", "rest"], ["raise", "repeat-end", "snap"],
                                           ["lower", "Home", "left"], ["restored", "restored", "restored"]]) {
      await ranges.locator('input[value="' + stage + '"]').check();
      const row = rangeFrames.locator("[data-range]:visible");
      assert.equal(await row.getAttribute("data-range"), stage);
      assert.deepEqual(await row.locator("strong").allTextContents(), [String(arrows[count]), track[strength] + "%"]);
      for (const image of await row.locator("img").all()) await decodeCapture(image);
    }
    const linked = page.locator("#linked-ranges");
    for (const scale of [100, 125, 150, 200]) {
      await linked.locator(`input[name=linked-scale][value="${scale}"]`).check();
      const visible = linked.locator(".linked-samples:visible figure:visible");
      assert.equal(await visible.count(), 2);
      assert(await linked.evaluate(section => {
        const box = section.getBoundingClientRect();
        return [...section.querySelectorAll("figure")].every(figure => {
          const item = figure.getBoundingClientRect();
          return !item.width || (item.top >= box.top && item.bottom <= box.bottom);
        });
      }), "Linked samples must remain inside their section");
      const reports = await Promise.all((await visible.locator("a").all()).map(async link => {
        const url = await link.evaluate(a => a.href);
        return (await page.request.get(url)).json();
      }));
      assert.deepEqual(reports.map(r => r.backend), ["AT-SPI", "UI Automation"]);
      assert.equal(await visible.last().getAttribute("class"), "capture-" + appearance);
      for (const stage of ["middle", "high", "low", "restored"]) {
        await linked.locator(`input[name=linked-stage][value="${stage}"]`).check();
        const measured = [reports[0].frames[stage], reports[1].frames[scale * .96 + "-" + stage]];
        assert.deepEqual(await visible.locator("strong").allTextContents(),
          measured.map(row => row.stripe_contrast.toFixed(1)));
        for (const image of await visible.locator("img").all()) {
          await decodeCapture(image);
          assert.equal(await image.evaluate(img => img.naturalWidth), 4 * scale);
        }
      }
    }
    const interruptedButton = page.locator("#button-interruptions");
    for (const kind of ["reenabled", "reinserted", "window"]) {
      await interruptedButton.locator(`input[value="${kind}"]`).check();
      const figure = interruptedButton.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      assert.equal(await figure.locator("strong").textContent(),
        kind === "reinserted" ? "Both cancelled the click." : "Both fired once.");
      await figure.scrollIntoViewIfNeeded();
      assert.equal(await figure.locator("img").count(), 6);
      for (const img of await figure.locator("img").all()) {
        await img.evaluate(el => el.decode());
        assert.equal(await img.evaluate(el => el.naturalWidth), 720);
      }
    }
    const solid = page.locator("#opaque-button");
    const solidReport = await (await page.request.get(new URL("/source/opaque-button.txt", origin).href)).json();
    for (const [style, stop] of [["clear", 0], ["regular", 50]]) {
      await solid.locator(`input[value="${style}"]`).check();
      for (const phase of ["rest", "held", "drag-out", "reentered", "released"]) {
        await solid.locator(`input[value="${phase}"]`).check();
        const shown = solid.locator("figure:visible");
        assert.equal(await shown.count(), 1);
        assert.equal(await shown.getAttribute("class"), "capture-" + appearance);
        const sample = solidReport[appearance].gpui[stop][phase];
        assert((await shown.locator("figcaption").innerText()).includes(sample.contrast.toFixed(2)+":1"));
        assert.equal(await shown.locator("img").count(), 2);
        assert(await shown.evaluate(figure => {
          const bounds = figure.getBoundingClientRect();
          return [...figure.querySelectorAll(".crop")].every(crop => {
            const box = crop.getBoundingClientRect();
            return box.height > 50 && box.top >= bounds.top && box.bottom <= bounds.bottom;
          });
        }));
        for (const img of await shown.locator("img").all()) {
          await decodeCapture(img);
          assert.equal(await img.evaluate(el => el.naturalWidth), 720);
        }
      }
    }
    const surfaceRecovery = page.locator("#surface-recovery");
    for (const key of ["before", "linux", "metal", "swift"]) {
      await surfaceRecovery.locator(`input[value="${key}"]`).check();
      const still = surfaceRecovery.locator("img:visible");
      assert.equal(await still.count(), 1);
      assert.equal(await still.getAttribute("class"), "capture-" + appearance);
      assert.equal(await surfaceRecovery.locator("figure:visible").getAttribute("data-capture"), key);
      await decodeCapture(still);
      assert.equal(await still.evaluate(img => img.naturalWidth), 1400);
    }
    const sheet = page.locator(`#glass-sheet .mac-panel .capture-${appearance}`);
    const [sheetURL, sheetExample] = await sheet.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const sheetData = (await (await page.request.get(sheetURL)).json())[appearance];
    assert.equal(sheetData.stops, 18);
    assert.equal(sheetData.presentations, sheetData.confirmed + sheetData.cancelled);
    for (const key of ["open", "glass"]) {
      assert((await sheet.innerText()).includes(sheetData.panel_mae[key].toFixed(2)));
    }
    assert((await (await page.request.get(sheetExample)).text()).includes("GlassSheet::present"));
    const nested = page.locator(`#nested-sheets .capture-${appearance}`);
    const [nestedURL, rustURL, swiftURL] = await nested.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const sequence = (await (await page.request.get(nestedURL)).json())[appearance];
    assert.equal(sequence.checkpoints, 17);
    assert.equal(sequence.focus.back, sequence.focus.review);
    assert.equal(sequence.focus.apply, sequence.focus.review);
    assert.equal(sequence.counts.applied, 1);
    assert.equal(sequence.counts.layers, 1);
    assert.equal(sequence.counts.places, 1);
    assert((await nested.innerText()).includes(sequence.fallback));
    assert((await (await page.request.get(rustURL)).text()).includes("parent.review("));
    assert((await (await page.request.get(swiftURL)).text()).includes(".sheet(isPresented: $model.reviewing)"));
    const recovery = page.locator(`#sheet-recovery .capture-${appearance}`);
    const [recoveryURL, recoveryRust, recoverySwift] = await recovery.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const order = (await (await page.request.get(recoveryURL)).json())[appearance];
    assert.equal(order.checkpoints, 12);
    assert.equal(order.previous.focus.fallback, order.focus.places);
    assert.equal(order.focus.fallback, order.focus.route);
    assert.equal(order.focus.next, order.focus.places);
    assert.equal(order.focus.wrap, order.focus.route);
    assert((await recovery.innerText()).includes(order.fallback));
    assert((await (await page.request.get(recoveryRust)).text()).includes("fn successors"));
    assert((await (await page.request.get(recoverySwift)).text()).includes('Button("Route")'));
    await recovery.locator("img").scrollIntoViewIfNeeded();
    await page.waitForFunction(theme => {
      const image = document.querySelector(`#sheet-recovery .capture-${theme} img`);
      return image.complete && image.naturalWidth === 720 && image.naturalHeight === 840;
    }, appearance);
    const sizes = page.locator(`#button-sizes .capture-${appearance}`);
    const [sizesURL, sizesRust, sizesSwift] = await sizes.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const measurement = (await (await page.request.get(sizesURL)).json())[appearance];
    assert.equal(Object.keys(measurement.rows).length, 10);
    assert(measurement.ring_iou > measurement.previous.ring_iou);
    assert((await sizes.innerText()).includes(`${(measurement.ring_iou * 100).toFixed(1)}%`));
    assert((await (await page.request.get(sizesRust)).text()).includes("pub enum GlassButtonSize"));
    assert((await (await page.request.get(sizesSwift)).text()).includes(".controlSize(sizes["));
    await sizes.locator("img").scrollIntoViewIfNeeded();
    await page.waitForFunction(theme => {
      const image = document.querySelector(`#button-sizes .capture-${theme} img`);
      return image.complete && image.naturalWidth === 800 && image.naturalHeight === 790;
    }, appearance);
    const tones = page.locator(`#button-tones .capture-${appearance}`);
    const [toneURL, metalURL, wgpuURL] = await tones.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const { mean_rgb_error, backdrops } = (await (await page.request.get(toneURL)).json())[appearance];
    assert(backdrops.plum.gpui.mae.ink < backdrops.plum.previous.mae.ink);
    for (const metric of ["ink", "rim"]) {
      const before = mean_rgb_error.previous[metric], after = mean_rgb_error.gpui[metric];
      assert(after < before);
      assert((await tones.innerText()).includes(`from ${before.toFixed(2)} to ${after.toFixed(2)}`));
    }
    assert((await (await page.request.get(metalURL)).text()).includes("MTLBlendOperation::ReverseSubtract"));
    assert((await (await page.request.get(wgpuURL)).text()).includes("wgpu::BlendOperation::ReverseSubtract"));
    await tones.locator("img").scrollIntoViewIfNeeded();
    await page.waitForFunction(theme => {
      const image = document.querySelector(`#button-tones .capture-${theme} img`);
      return image.complete && image.naturalWidth === 800 && image.naturalHeight === 816;
    }, appearance);
    const buttonDetail = page.locator(`#button-detail .capture-${appearance}`);
    const detailClip = buttonDetail.locator("video");
    assert(await detailClip.isVisible());
    assert.equal(await detailClip.getAttribute("height"), "604");
    assert.deepEqual(await detailClip.evaluate(async v => {
      const poster = new Image();
      poster.src = v.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight];
    }), [800, 604]);
    assert(await detailClip.evaluate(v => v.controls && !v.autoplay && v.paused));
    for (const url of await detailClip.evaluate(v => [v.poster, v.querySelector("source").src])) {
      assert((await page.request.head(url)).ok());
    }
    const [detailURL, detailMetal, detailWGSL] = await buttonDetail.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const detailData = (await (await page.request.get(detailURL)).json())[appearance];
    assert.deepEqual(detailData.offsets_pt, [0, 17, 43, 17, 0]);
    for (const { previous, gpui } of Object.values(detailData.scenes)) {
      assert(gpui.mae.side < previous.mae.side && gpui.mae.ink < previous.mae.ink);
    }
    assert((await buttonDetail.innerText()).includes(detailData.scenes.rocket.gpui.mae.side.toFixed(2)));
    assert((await (await page.request.get(detailMetal)).text()).includes("0.53 * r"));
    assert((await (await page.request.get(detailWGSL)).text()).includes("0.49 * r"));
    const scrolling = page.locator(`#button-scroll .capture-${appearance}`);
    const scrollClip = scrolling.locator("video");
    assert(await scrollClip.isVisible());
    assert.deepEqual(await scrollClip.evaluate(async video => {
      const poster = new Image();
      poster.src = video.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight, video.controls, video.paused, video.autoplay];
    }), [744, 560, true, true, false]);
    assert((await page.request.head(await scrollClip.locator("source").evaluate(node => node.src))).ok());
    const [scrollURL, scrollRepeatURL, scrollReplayURL] = await scrolling.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [scrollURL, scrollRepeatURL]) {
      const photos = Object.values((await (await page.request.get(url)).json())[appearance].photos);
      assert.equal(photos.length, 3);
      assert(photos.every(p => p.matched >= 80 && p.errors.gpui.ink < 4));
      if (url === scrollURL) {
        const caption = await scrolling.innerText();
        assert(caption.includes((photos.reduce((n, p) => n + p.errors.gpui.ink, 0) / photos.length).toFixed(2)));
        assert(caption.includes(photos.reduce((n, p) => n + p.runs.gpui.presented, 0) + " of 288"));
      }
    }
    assert((await (await page.request.get(scrollReplayURL)).text()).includes("func replayScroll"));
    const validation = page.locator(`#button-validation .capture-${appearance}`);
    const validationClip = validation.locator("video");
    assert(await validationClip.isVisible());
    assert.deepEqual(await validationClip.evaluate(async v => {
      const image = new Image();
      image.src = v.poster;
      await image.decode();
      return [image.naturalWidth, image.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [520, 324, true, false, true]);
    assert((await page.request.head(await validationClip.locator("source").evaluate(n => n.src))).ok());
    const [firstPhoto, secondPhoto, linuxPhoto] = await validation.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [firstPhoto, secondPhoto]) {
      const study = (await (await page.request.get(url)).json())[appearance].photos.astronaut;
      assert(study.matched >= 80 && study.outside.includes("ink"));
      assert.equal(study.outside.includes("face"), appearance === "light");
      if (url === firstPhoto) {
        const text = await validation.innerText();
        assert(text.includes(study.errors.gpui.ink.toFixed(2)));
        for (const run of Object.values(study.runs)) {
          assert(text.includes(run.timing_ms.request_to_view.median.toFixed(1) + " ms"));
        }
      }
    }
    const linuxRuns = await (await page.request.get(linuxPhoto)).json();
    assert.equal(linuxRuns.appearance, appearance);
    for (const scale of ["1", "2"]) assert.equal(linuxRuns.scales[scale].matched, 96);
    const contrastStudy = page.locator(`#button-contrast .capture-${appearance}`);
    const contrastClip = contrastStudy.locator("video");
    assert(await contrastClip.isVisible());
    assert.deepEqual(await contrastClip.evaluate(async v => {
      const image = new Image();
      image.src = v.poster;
      await image.decode();
      return [image.naturalWidth, image.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [744, 484, true, false, true]);
    assert((await page.request.head(await contrastClip.locator("source").evaluate(n => n.src))).ok());
    const [normalRun, reversedRun, frameAPI] = await contrastStudy.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [normalRun, reversedRun]) {
      const study = (await (await page.request.get(url)).json())[appearance];
      const { astronaut, camera } = study.photos;
      assert.deepEqual(study.schedule_order, url === normalRun ? ["default", "layer"] : ["layer", "default"]);
      assert.equal(astronaut.outside.length, 0);
      assert(camera.outside.includes("face"));
      for (const photo of [astronaut, camera]) {
        assert(photo.identical_schedule_steps >= photo.matched);
        assert.deepEqual(photo.errors.gpui, photo.errors.layer);
      }
      if (url === normalRun) {
        const text = await contrastStudy.innerText();
        assert(text.includes(astronaut.errors.gpui.ink.toFixed(2)) && text.includes(camera.errors.gpui.face.toFixed(2)));
      }
    }
    assert((await (await page.request.get(frameAPI)).text()).includes("pub fn request_glass_frame"));
    const inputStudy = page.locator(`#button-input .capture-${appearance}`);
    const inputClip = inputStudy.locator("video");
    assert(await inputClip.isVisible());
    assert.deepEqual(await inputClip.evaluate(async v => {
      const poster = new Image();
      poster.src = v.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [520, 560, true, false, true]);
    assert((await page.request.head(await inputClip.locator("source").evaluate(n => n.src))).ok());
    const [firstInput, repeatInput, inputReplay, presentationURL] = await inputStudy.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [firstInput, repeatInput]) {
      const study = (await (await page.request.get(url)).json())[appearance];
      assert.deepEqual(study.schedule_order, url === firstInput ? ["default", "layer"] : ["layer", "default"]);
      const { drag, wheel, brick } = study.photos;
      for (const sample of [drag, wheel, brick]) {
        assert(sample.identical_schedule_steps >= sample.matched);
        assert(sample.default_vs_swiftui.matched >= sample.matched);
        const misses = appearance === "dark" && sample !== brick ? ["side_change"] : [];
        assert.deepEqual(sample.default_vs_swiftui.outside, misses);
        assert.deepEqual(sample.errors.gpui, sample.errors.layer);
        assert(sample.runs.layer.layer_call_us.median > 0);
        for (const run of Object.values(sample.runs)) assert.equal(run.timing_ms.handled, 96);
      }
      assert.deepEqual(brick.outside, []);
      if (url === firstInput) {
        const copy = await inputStudy.innerText();
        assert(!/\.[A-Z]/.test(copy));
        assert(copy.includes(drag.default_vs_swiftui.errors.face.toFixed(2)) && copy.includes(String(brick.default_vs_swiftui.matched)));
        if (appearance === "dark") assert(copy.includes(drag.default_vs_swiftui.errors.side_change.toFixed(2)));
      }
    }
    assert((await (await page.request.get(inputReplay)).text()).includes("probe_button_input"));
    const presentation = (await (await page.request.get(presentationURL)).json()).summary;
    const inputText = await inputStudy.innerText();
    for (const schedule of [presentation.gpui, presentation.layer]) {
      assert.equal(schedule.correct_returns, schedule.trials);
      assert.equal(schedule.submitted, schedule.presented + schedule.skipped + schedule.pending);
      assert(inputText.includes(String(schedule.metal.positions)));
      assert(inputText.includes(schedule.metal.median_ms.toFixed(1)));
    }
    assert(presentation.layer.metal.positions < presentation.gpui.metal.positions);
    assert(presentation.layer.metal.median_ms < presentation.gpui.metal.median_ms);
    const stripes = page.locator(`#button-stripes .capture-${appearance}`);
    const stripeClip = stripes.locator("video");
    assert(await stripeClip.isVisible());
    assert.deepEqual(await stripeClip.evaluate(async v => {
      const poster = new Image();
      poster.src = v.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [744, 356, true, false, true]);
    assert((await page.request.head(await stripeClip.locator("source").evaluate(n => n.src))).ok());
    const [firstStripe, repeatStripe, linuxStripe, restingFrames] = await stripes.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const settled = (await (await page.request.get(restingFrames)).json())[`${appearance}/swiftui/stripes`];
    assert.equal(settled.samples.fresh.stream, 384);
    assert.equal(settled.samples.fresh.still, 384);
    if (appearance === "light") {
      const caption = await stripes.innerText();
      for (const sample of [settled.samples.initial, settled.samples.fresh]) {
        assert(sample.face_mae >= 3 && caption.includes(sample.face_mae.toFixed(2)));
      }
    } else {
      assert.equal(settled.samples.fresh.face_mae, 0);
    }
    for (const url of [firstStripe, repeatStripe]) {
      const study = (await (await page.request.get(url)).json())[appearance];
      assert.deepEqual(study.rate_order, url === firstStripe ? [60, 120] : [120, 60]);
      for (const rate of [60, 120]) {
        const sample = study.photos[rate];
        for (const group of [sample, sample.default_vs_swiftui]) {
          assert.deepEqual(group.outside, ["side_change"]);
        }
        assert.deepEqual(sample.capture_outside, appearance === "light" ? ["swiftui"] : []);
        assert(sample.identical_schedule_steps >= sample.matched);
        for (const run of Object.values(sample.runs)) {
          assert.equal(run.timing_ms.handled, 384);
          assert.equal(run.display_link.requested_hz, rate);
        }
        if (url === firstStripe) {
          const { previous, gpui } = sample.errors;
          for (const key of ["ink", "face", "face_change", "side_change"]) assert(gpui[key] < previous[key]);
          const copy = await stripes.innerText();
          if (rate === 60) {
            const rows = stripes.locator("tbody tr");
            const keys = ["ink", "face", "face_change", "side", "side_change"];
            assert.equal(await rows.count(), keys.length);
            for (const [i, key] of keys.entries()) {
              assert.deepEqual(await rows.nth(i).locator("td").allTextContents(),
                [previous[key].toFixed(2), gpui[key].toFixed(2), "< " + sample.limits[key].toFixed(2)]);
            }
          }
          if (rate === 120) assert(copy.includes(sample.runs.gpui.display_link.delivered_hz.toFixed(1)));
        }
      }
    }
    const stripePhotos = (await (await page.request.get(new URL("/source/button-stripes-photos.txt", origin).href)).json())[appearance].photos;
    for (const row of Object.values(stripePhotos)) assert.deepEqual(row.default_vs_swiftui.outside, []);
    assert((await stripes.innerText()).includes(stripePhotos.drag.default_vs_swiftui.errors.side_change.toFixed(2)));
    const desktops = await (await page.request.get(linuxStripe)).json();
    assert.equal(desktops.appearance, appearance);
    for (const data of Object.values(desktops.scales)) {
      assert.equal(data.matched, 96);
      assert.equal(data.runs.wayland.pattern, "stripes");
    }
    const buttons = page.locator(`#button-focus .capture-${appearance}`);
    const [focusReport, focusHandler, focusReplay] = await buttons.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const { on, off } = (await (await page.request.get(focusReport)).json())[appearance];
    assert.equal(on.matched + off.matched, 36);
    assert.deepEqual(on.phases["click-soundings"], { focus: ["Route"], ring: ["Route"], action: "Soundings" });
    assert.equal(on.phases["space-down"].action, "Route");
    assert.equal(on.phases["tab-space"].action, "Soundings");
    assert.deepEqual(off.phases["space-down"], { focus: [], ring: [], action: null });
    assert((await buttons.innerText()).includes(`up from ${on.previous_matches + off.previous_matches}`));
    assert((await (await page.request.get(focusHandler)).text()).includes("fn focus_for_navigation"));
    assert((await (await page.request.get(focusReplay)).text()).includes("func replayFocus"));
    const availability = page.locator(`#button-recovery .capture-${appearance}`);
    const [reportUrl, handlerUrl, replayUrl] = await availability.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const availabilityData = (await (await page.request.get(reportUrl)).json())[appearance];
    assert.equal(availabilityData.on.matched, 22);
    assert.equal(availabilityData.off.matched, 23);
    const disabled = availabilityData.on.differences["disable-space"];
    assert.equal(disabled.swiftui.action, "Route");
    assert.equal(disabled.gpui.action, null);
    assert.equal(availabilityData.on.gpui["remove-space"].action, "Soundings");
    assert.deepEqual(availabilityData.on.gpui["remove-restore"].ring, ["Soundings"]);
    assert((await availability.innerText()).includes("45 of 46"));
    assert((await (await page.request.get(handlerUrl)).text()).includes("fn prepare_removal"));
    assert((await (await page.request.get(replayUrl)).text()).includes("GLASS_BUTTON_RECOVERY"));
    const grid = page.locator(`#button-traversal .capture-${appearance}`);
    const [keysUrl, gridUrl, nativeGridUrl] = await grid.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const gridData = (await (await page.request.get(keysUrl)).json())[appearance];
    assert.equal(gridData.on.matched + gridData.off.matched, 74);
    assert.deepEqual(gridData.on.previous_mismatches, ["empty-next", "empty-next-space"]);
    const phases = gridData.on.phases;
    assert.equal(phases["pair-space"].action, "Large Route");
    assert.equal(phases["wrap-space"].action, "Mini Soundings");
    assert.equal(phases["host-space"].action, "Small Route");
    assert.deepEqual(phases["empty-restore"].ring, []);
    assert.equal(phases["empty-restore-space"].action, null);
    assert.equal(phases["empty-next-space"].action, "Mini Route");
    assert.equal(gridData.off.phases["empty-next-space"].action, null);
    assert((await grid.innerText()).includes("74 checkpoints"));
    assert((await (await page.request.get(gridUrl)).text()).includes("GlassButton::prepare_removals"));
    assert((await (await page.request.get(nativeGridUrl)).text()).includes("model.hiddenStops"));
    const edgeFigure = await checkClip(page, edges, appearance);
    const [edgeReport, hitTest, phoneLink] = await edgeFigure.locator("a").evaluateAll(links => links.map(a => a.href));
    const outcomes = (await (await page.request.get(edgeReport)).json())[appearance];
    assert.equal(outcomes.matched, outcomes.clicks + outcomes.drags);
    assert.equal(outcomes.matched, 85);
    assert((await edgeFigure.innerText()).includes(`up from ${outcomes.previous_matches}`));
    assert(Object.values(outcomes.rows).every(row => row.swiftui.outline_width_range_pt === 0));
    assert((await (await page.request.get(hitTest)).text()).includes("fn admits("));
    assert.equal(new URL(phoneLink).hash, "#press-and-drag");
    await checkNestedMotion(page, nestedMotion, appearance);
    await checkChildTurns(page, childTurns, appearance);
    await checkInterruptions(page, interruptions, appearance);
    const transition = sheetMotion.locator(`.capture-${appearance}`);
    const movie = transition.locator("video");
    assert.equal(await sheetMotion.locator("video:visible").count(), 1);
    assert(await movie.isVisible() && await movie.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const asset of [await movie.getAttribute("poster"), await movie.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
    }
    const [motionData, motionCode] = await transition.locator("a").evaluateAll(links => links.map(a => a.href));
    const timingData = (await (await page.request.get(motionData)).json())[appearance];
    assert(timingData.standard.ring_error_ms < timingData.standard.previous.ring_error_ms);
    assert.equal(timingData.reduced.travel_mae_pt, 0);
    for (const mode of ["standard", "reduced"]) {
      assert((await transition.innerText()).includes(timingData[mode].ring_error_ms.toFixed(1)));
    }
    assert((await (await page.request.get(motionCode)).text()).includes("enum Motion"));
    const menu = page.locator(`#glass-menu .mac-panel .capture-${appearance}`);
    const [reportURL, exampleURL] = await menu.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const menuData = (await (await page.request.get(reportURL)).json())[appearance];
    assert.equal(menuData.stops, 30);
    assert.equal(menuData.actions, 4);
    assert.equal(menuData.highlight_centers_pt.drag, 205);
    assert((await menu.innerText()).includes(menuData.panel_mae.toFixed(2)));
    assert((await (await page.request.get(exampleURL)).text()).includes("GlassMenu::new"));
    for (const [kind, stages, matched] of [["menu", ["skip", "drag", "drop-outside"], 30], ["sheet", ["open", "tab", "escape"], 18]]) {
      const study = page.locator("#glass-" + kind);
      await study.locator('input[value="Windows"]').check();
      const figure = study.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      const url = await figure.getByText("Windows measurements").getAttribute("href");
      const data = await (await page.request.get(new URL(url, origin).href)).json();
      assert.equal(data.matched_states, matched);
      for (const stage of stages) {
        await study.locator(`input[name="${kind}-input"][value="${stage}"]`).check();
        const frames = figure.locator("img:visible");
        assert.equal(await frames.count(), 2);
        for (const [index, img] of (await frames.all()).entries()) {
          await decodeCapture(img);
          assert.equal(await img.evaluate(el => el.naturalWidth), index ? 360 : 720);
        }
        assert.equal(await figure.locator("figcaption > ." + stage + ":visible").count(), 1);
        assert(data.results[stage].focus);
      }
      await study.locator('input[value="Mac"]').check();
    }
    const toggle = switchStudy.locator(`.capture-${appearance}`);
    assert.equal(await switchStudy.locator("video:visible").count(), 1);
    const [releaseURL, scores, holdout, example, rimURL] = await toggle.locator("a").evaluateAll(links => links.map(a => a.href));
    const releaseData = await (await page.request.get(releaseURL)).json();
    assert.equal(releaseData.summary.gpui.count, 20);
    for (const app of ["swiftui", "previous", "gpui"]) {
      assert((await toggle.innerText()).includes(Math.round(releaseData.summary[app].median_ms) + " ms"));
    }
    for (const mode of ["settle", "motion", "holdout"]) {
      await switchStudy.locator('input[value="' + mode + '"]').check();
      const panel = toggle.locator("video:visible");
      assert.equal(await panel.getAttribute("class"), mode);
      assert(await panel.evaluate(el => el.controls && !el.autoplay && el.paused));
      for (const asset of [await panel.getAttribute("poster"), await panel.locator("source").getAttribute("src")]) {
        assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
      }
      if (mode === "settle") continue;
      const { summary } = await (await page.request.get(mode === "motion" ? scores : holdout)).json();
      const caption = await toggle.innerText();
      for (const app of ["previous", "gpui"]) {
        const row = summary[app];
        assert.equal(row.all.count, 24);
        assert(caption.includes(row.all.center_mae_pt.toFixed(3)));
        assert(caption.includes(row.all.span_mae_pt.toFixed(3)));
        assert(caption.includes(row.delays[mode === "motion" ? "150" : "120"].center_mae_pt.toFixed(3)));
      }
    }
    await switchStudy.locator('input[value="edge"]').check();
    assert.equal(await toggle.locator("video:visible").count(), 0);
    assert.equal(await toggle.locator("img:visible").count(), 3);
    for (const img of await toggle.locator("img").all()) await img.evaluate(el => el.decode());
    const colors = await (await page.request.get(rimURL)).json();
    assert((await toggle.innerText()).includes(colors[appearance].plum.gpui.reflection.toFixed(2)));
    await switchStudy.locator('input[value="settle"]').check();
    assert(await toggle.locator("video.settle").isVisible());
    assert((await (await page.request.get(example)).text()).includes("GlassSwitch::new"));
    const releases = page.locator("#switch-release");
    for (const gesture of ["late-left", "restored", "lift", "startup"]) {
      await releases.locator(`input[value="${gesture}"]`).check();
      const panel = releases.locator("figure:visible");
      assert.equal(await panel.count(), 1);
      assert.equal(await panel.getAttribute("class"), "capture-" + appearance);
      const movie = panel.locator("video");
      assert(await movie.evaluate(el => el.controls && el.paused && !el.autoplay));
      for (const asset of [await movie.getAttribute("poster"), await movie.locator("source").getAttribute("src")]) {
        assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
      }
      const [mac, linux] = await panel.locator("a").evaluateAll(links => links.map(a => a.href));
      const data = (await (await page.request.get(mac)).json())[appearance];
      if (gesture === "startup") {
        const { first, previous_exact_held_ms: previous, previous_core_gone_ms: fade } = data.immediate["x11-2"];
        assert(first.exact_held_ms[1] < previous[0]);
        const caption = await panel.innerText();
        for (const ms of [first.core_gone_ms[1], first.exact_held_ms[1], previous[1], fade[1]]) {
          assert(caption.includes(Math.round(ms) + " ms"));
        }
        for (const row of Object.values(data.startup)) {
          assert(row.reused && row.first.intermediate_deciles >= 2);
        }
        continue;
      }
      if (gesture === "lift") {
        const before = data.cold["x11-2"].first.core_gone_ms[1];
        const after = data.prepared["x11-2"].first.core_gone_ms[1];
        assert(before > after);
        assert.equal(Object.keys(data.early).length, 4);
        const caption = await panel.innerText();
        for (const ms of [before, after]) assert(caption.includes(Math.round(ms) + " ms"));
        continue;
      }
      assert.equal(data.gpui.matched, data.cases);
      assert.notEqual(data.before.releases[gesture], data.swiftui.releases[gesture]);
      assert((await panel.innerText()).includes(`${data.before.matched} of ${data.cases}`));
      const travel = await (await page.request.get(linux)).json();
      assert.equal(travel.appearance, appearance);
      assert.equal(Object.keys(travel.windows).length, 4);
    }
    const reversal = turns.locator(`.capture-${appearance}`);
    assert.equal(await turns.locator("video:visible").count(), 1);
    const replay = reversal.locator("video");
    assert(await replay.isVisible() && await replay.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const asset of [await replay.getAttribute("poster"), await replay.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
    }
    const [turnURL, repeatURL] = await reversal.locator("a").evaluateAll(links => links.map(a => a.href));
    const turnsData = (await (await page.request.get(turnURL)).json())[appearance];
    const repeat = (await (await page.request.get(repeatURL)).json())[appearance];
    assert.equal(repeat.standard.gpui.changes, 2);
    for (const entry of [turnsData.standard, turnsData.reduced]) {
      assert((await reversal.innerText()).includes(entry.gpui.center_mae_pt.toFixed(2)));
      assert.equal(entry.gpui.changes, entry.swiftui.changes);
    }
    assert(turnsData.reduced.gpui.min_white_width_pt >= 31);
    assert(turnsData.reduced.gpui.center_mae_pt < turnsData.reduced.previous.center_mae_pt);
    const layout = page.locator(`#toolbar-layouts .capture-${appearance}`);
    const links = await layout.locator("figcaption a").evaluateAll(items => items.map(a => a.href));
    assert.equal(links.length, 3);
    const row = await page.request.get(links[0]);
    assert(row.ok() && row.headers()["content-type"].startsWith("image/png"));
    for (const [index, axis] of ["vertical", "horizontal"].entries()) {
      const report = await (await page.request.get(links[index + 1])).json();
      assert.equal(report.axis, axis);
      assert(Math.max(...report[appearance].max_error_pt_by_row) <= 2);
    }
    const contour = page.locator(`#toolbar-contours .capture-${appearance}`);
    const report = await (await page.request.get(new URL(await contour.locator("figcaption a").getAttribute("href"), origin).href)).json();
    const { before, after } = report.mixed[appearance];
    assert(after.profile_mae_pt < before.profile_mae_pt);
    assert((await contour.innerText()).includes(after.profile_mae_pt.toFixed(2)));
    const rim = page.locator(`#toolbar-rim .capture-${appearance}`);
    const detail = rim.locator("picture img");
    await decodeCapture(detail);
    assert.equal(await detail.evaluate(img => img.naturalWidth), 336);
    assert.notEqual(await detail.evaluate(img => img.currentSrc), await rim.locator("a").first().evaluate(a => a.href));
    const measurements = await (await page.request.get(await rim.locator("figcaption a").evaluate(el => el.href))).json();
    for (const mode of ["mixed", "vertical"]) {
      const result = measurements[mode][appearance];
      for (const score of Object.values(result.apart)) assert(score.after < score.before);
      assert.equal(result.apart.rim.pixels, 21456);
      assert.equal(Object.keys(result.linux_side_drop_rgb).length, 4);
      if (mode === "mixed") assert((await rim.innerText()).includes(result.apart.rim.after.toFixed(2)));
    }
    const overlap = page.locator(`#toolbar-overlap .capture-${appearance}`);
    const [stack, horizontal, vertical] = await overlap.locator("figcaption a").evaluateAll(items => items.map(a => a.href));
    const column = await page.request.get(stack);
    assert(column.ok() && column.headers()["content-type"].startsWith("image/png"));
    for (const [axis, url] of Object.entries({ horizontal, vertical })) {
      const data = await (await page.request.get(url)).json();
      assert.equal(data.axis, axis);
      const sample = data[appearance];
      assert.equal(sample.cross_sections, 5760);
      assert(sample.profile_mae_pt < 0.6);
      assert.deepEqual(sample.gpui.click_counts, sample.swiftui.click_counts);
      assert.equal(sample.gpui.click_counts.length, 15);
      assert.deepEqual(sample.gpui.click_counts.slice(-3), [[2, 4, 3], [2, 4, 4], [2, 5, 4]]);
    }
    const motion = page.locator(`#toolbar-groups .capture-${appearance} video`);
    const reduced = page.locator(`#toolbar-groups .capture-${appearance}`).getByText("Check macOS Reduce Motion");
    const recording = (await (await page.request.get(await reduced.evaluate(el => el.href))).json())[appearance];
    assert.equal(recording.reduced_by, "system");
    for (const app of [recording.swiftui, recording.gpui]) {
      assert.equal(app.intermediate_frames, 0);
      assert.deepEqual(app.presented_gaps_pt, [4, 32, 4, 32]);
    }
    assert(await motion.isVisible());
    assert(await motion.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const asset of [await motion.getAttribute("poster"), await motion.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
    }
    for (const study of studies) {
      const image = study.locator(`.capture-${appearance} img:visible`);
      assert(await image.isVisible());
      await decodeCapture(image);
      assert.equal(await study.locator("figure:visible").count(), 1);
    }
    const lines = page.locator("#toolbar-lines");
    await lines.scrollIntoViewIfNeeded();
    const comparison = lines.locator("figure:visible");
    const images = comparison.locator("img");
    assert.equal(await images.count(), 2);
    await page.waitForFunction(el => [...el.querySelectorAll("img")].every(img => img.complete && img.naturalWidth > 0), await comparison.elementHandle());
    await images.evaluateAll(imgs => Promise.all(imgs.map(img => img.decode())));
    const data = (await (await page.request.get(await comparison.getByText("Check all four widths").evaluate(a => a.href))).json())[appearance];
    const widths = [...data.slate, ...data.sand];
    const mean = widths.reduce((sum, row) => sum + row.overlap.response.after, 0) / widths.length;
    assert((await comparison.innerText()).includes(mean.toFixed(2)));
    const narrow = lines.locator("input[value='1']");
    await narrow.check();
    await narrow.focus();
    for (let i = 0; i < 4; i++) {
      if (i) await page.keyboard.press("ArrowRight");
      const offsets = await images.evaluateAll(imgs => imgs.map(img => {
        const frame = img.parentElement.getBoundingClientRect();
        return (frame.top-img.getBoundingClientRect().top)/frame.height;
      }));
      assert(offsets.every(v => Math.abs(v-i) < .01));
    }
    const field = page.locator(`#toolbar-field .capture-${appearance}`);
    assert.equal(await field.locator("img").evaluate(el => el.naturalWidth), 416);
    assert.equal(await field.locator("video:visible").getAttribute("width"), "336");
    const [liveUrl, fieldUrl, shiftUrl] = await field.locator(".content-clip a, figcaption a").evaluateAll(links => links.map(a => a.href));
    const live = (await (await page.request.get(liveUrl)).json())[appearance];
    assert(live.face < live.previous_step);
    assert((await field.innerText()).includes(live.face.toFixed(2)));
    const photos = (await (await page.request.get(fieldUrl)).json())[appearance];
    const runs = [...photos.chelsea, ...photos.rocket];
    assert.equal(runs.length, 6);
    assert(runs.every(r => r.bare === 0 && r.rim_correlation > .5));
    const average = runs.reduce((sum, r) => sum + r.after.overlap, 0) / runs.length;
    assert((await field.innerText()).includes(average.toFixed(2)));
    const shift = (await (await page.request.get(shiftUrl)).json()).dark;
    assert(shift["left-right-shift"].after < shift["left-right-shift"].before);
    const content = page.locator(`#toolbar-content .capture-${appearance}`);
    assert.equal(await content.locator("video:visible").count(), 2);
    for (const scene of ["text", "photo"]) {
      const clip = content.locator(".content-clip").filter({ hasText: `View ${scene} measurements` });
      const video = clip.locator("video:visible");
      assert.equal(await video.getAttribute("width"), "336");
      assert(await video.evaluate(v => v.controls && !v.autoplay && v.paused));
      for (const url of await video.evaluate(v => [v.poster, v.querySelector("source").src])) {
        assert((await page.request.head(url)).ok());
      }
      const data = await (await page.request.get(await clip.locator("a").evaluate(el => el.href))).json();
      assert.equal(data.scene, scene);
      const score = data[appearance];
      assert(score.after_mae.face < score.before_mae.face);
      assert((await clip.innerText()).includes(score.after_mae.face.toFixed(2)));
    }
    const layers = await (await page.request.get(await content.locator("figcaption a").evaluate(el => el.href))).json();
    assert(layers[appearance].shifted.rim_correlation > .65);
    const scroll = page.locator(`#toolbar-refraction .capture-${appearance}`);
    assert.equal(await scroll.locator("img").evaluate(el => el.naturalWidth), 488);
    const film = scroll.locator("video");
    assert(await film.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const url of await film.evaluate(el => [el.poster, el.querySelector("source").src])) {
      assert((await page.request.head(url)).ok());
    }
    const [timing, rowUrl, columnUrl] = await scroll.locator("figcaption a").evaluateAll(nodes => nodes.map(a => a.href));
    const run = (await (await page.request.get(timing)).json())[appearance];
    assert((await scroll.innerText()).includes(String(run.matched_steps)));
    assert(run.face_rgb_mae < run.previous_step_rgb_mae);
    for (const [axis, url] of Object.entries({ horizontal: rowUrl, vertical: columnUrl })) {
      const measurement = await (await page.request.get(url)).json();
      assert.equal(measurement.axis, axis);
      assert(measurement[appearance].bend_mae_pt.after < 1);
    }
  }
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
  assert(await page.locator("#toolbar-groups video:visible").isVisible());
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
      await page.goto(new URL("/showcase/studies/#frame-times", origin).href);
      await checkFrameTimes(page);
      assert.deepEqual(errors, []);
      console.log(engine.name()+" passed the Metal comparisons, timing table and linked report.");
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
      console.log(engine.name() + " passed the film, chapter, caption and material comparisons.");
      continue;
    }
    await page.setViewportSize({ width: 375, height: 812 });
    for (const id of ["#toolbar-layouts", "#toolbar-overlap", "#nested-sheets", "#sheet-recovery", "#button-sizes", "#button-tones", "#button-detail", "#button-scroll", "#button-validation", "#button-contrast", "#button-input", "#button-stripes", "#button-focus", "#button-recovery", "#button-traversal", "#button-edges"]) {
      await page.goto(new URL("/showcase/studies/" + id, origin).href);
      const study = page.locator(id);
      await study.locator("figure:visible :is(img, video)").waitFor();
      assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      const links = study.locator("figure:visible figcaption a");
      assert.equal(await links.count(), ["#button-stripes", "#button-input"].includes(id) ? 4 : 3, id);
      assert(await links.evaluateAll(items => items.every(link => link.getBoundingClientRect().height >= 44)), id);
    }
    const missing = await page.goto(new URL("/missing-glass-example/", origin).href);
    assert.equal(missing.status(), 404);
    assert.equal(await page.locator('meta[name="robots"]').getAttribute("content"), "noindex");
    assert.equal(await page.locator('link[rel="canonical"]').count(), 0);
    assert.equal(await page.locator("main h1").innerText(), "Page not found");
    assert.equal(await page.locator("main .site-button--primary").getAttribute("href"), "/");
    await checkComponents(page);
    await checkCoastline(page);
    await checkLibrarySpeech(page);
    await checkDisplayStep(page);
    await checkAdaptiveRedraws(page);
    await checkInputPairs(page);
    await checkPulses(page);
    await checkRestart(page);
    await checkPacing(page);
    await checkMaterials(page);
    await checkShowcase(page);
    await checkCaptures(page);
    const fallback = await browser.newPage({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false, hasTouch: true });
    await fallback.goto(origin);
    await fallback.locator('main a[href="/showcase/"]').click();
    await fallback.waitForURL("**/showcase/");
    assert.equal(await fallback.locator(".highlight video[controls]:visible").count(), 4);
    await fallback.locator('main a[href="/showcase/studies/"]').click();
    await fallback.waitForURL("**/showcase/studies/");
    await fallback.locator('input[name=appearance][value="dark"]').check();
    await fallback.locator('input[name=library-speech][value=button]').check();
    assert.equal(await fallback.locator('#library-speech [data-speech=button] audio[controls]:visible').count(), 2);
    const bitmap = fallback.locator("#bitmap-images");
    await bitmap.locator('input[value="overflow"]').check();
    assert.equal(await bitmap.locator('figure.capture-dark .bitmap-crop[data-bitmap="overflow"]:visible').count(), 3);
    await bitmap.locator('input[value="Windows"]').check();
    await bitmap.locator('input[value="win-glass"]').check();
    assert.equal(await bitmap.locator(".windows-drawing figure:visible img:visible").count(), 2);
    await bitmap.locator('input[value="Mac and Linux"]').check();
    await fallback.locator('input[name=display-app][value=updates-direct]').check();
    await fallback.locator('input[name=display-frame][value=Before]').check();
    assert.equal(await fallback.locator("#display-step figure:visible").count(), 1);
    assert(await fallback.locator('#display-step [data-rate="60"][data-app=updates-direct] .capture-dark').isVisible());
    await fallback.locator('input[name=pair-stream][value=single]').check();
    assert.equal(await fallback.locator("#input-pairs .pair-count:visible").count(), 8);
    await fallback.locator('input[name=pair-stream][value=dual]').check();
    assert.equal(await fallback.locator("#input-pairs .pair-count:visible").count(), 12);
    await fallback.locator('input[name=pair-rate][value="120"]').check();
    await fallback.locator('input[name=pair-mode][value=even]').check();
    assert.equal(await fallback.locator("#input-pairs figure:visible").count(), 1);
    assert(await fallback.locator('#input-pairs [data-pair-stream=dual][data-pair-rate="120"][data-pair-mode=even] .capture-dark').isVisible());
    await fallback.locator('input[name=adaptive-order][value=original]').check();
    await fallback.locator('input[name=adaptive-rate][value="120"]').check();
    await fallback.locator('input[name=adaptive-phase][value=return]').check();
    assert.equal(await fallback.locator("#adaptive-redraws figure:visible").count(), 1);
    assert(await fallback.locator('#adaptive-redraws [data-order=original][data-rate="120"][data-phase=return] .capture-dark').isVisible());
    await fallback.locator('input[name=pulse-rate][value="120"]').check();
    await fallback.locator('input[name=pulse-gap][value="25"]').check();
    assert.equal(await fallback.locator("#wheel-pulses figure:visible").count(), 1);
    assert(await fallback.locator('#wheel-pulses [data-rate="120"][data-gap="25"] .capture-dark').isVisible());
    await fallback.locator('input[name=restart-rate][value="60"]').check();
    await fallback.locator('input[name=restart-policy][value=updates]').check();
    assert(await fallback.locator('#scroll-restart [data-rate="60"][data-policy=updates] .capture-dark').isVisible());
    assert.equal(await fallback.locator("#scroll-restart figure:visible").count(), 1);
    await fallback.locator('input[name=pacing-rate][value="120"]').check();
    await fallback.locator('input[name=pacing-order][value=reverse]').check();
    assert(await fallback.locator('#button-pacing [data-order=reverse][data-rate="120"] .capture-dark').isVisible());
    assert.equal(await fallback.locator("#button-pacing figure:visible").count(), 1);
    assert.deepEqual(errors, []);
    console.log(engine.name() + " passed the layout, keyboard, capture and no-script checks.");
  } finally {
    await browser.close();
  }
}

async function checkClip(page, study, appearance) {
  const interrupted = study.locator(`.capture-${appearance}`);
  const clip = interrupted.locator("video");
  assert.equal(await study.locator("video:visible").count(), 1);
  assert(await clip.isVisible() && await clip.evaluate(el => el.controls && !el.autoplay && el.paused));
  for (const asset of [await clip.getAttribute("poster"), await clip.locator("source").getAttribute("src")]) {
    assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
  }
  return interrupted;
}

async function checkChildTurns(page, study, appearance) {
  const figure = await checkClip(page, study, appearance);
  const [report, verifier] = await figure.locator("a").evaluateAll(links => links.map(a => a.href));
  const { standard, reduced } = (await (await page.request.get(report)).json())[appearance];
  for (const run of [standard, reduced]) {
    assert.deepEqual(Object.keys(run.stops), ["early", "rapid", "early-late", "rapid-late"]);
    assert.equal(run.checkpoints, 11);
    assert.deepEqual(run.counts, { opens: 1, reviews: 6, declined: 5, applied: 1, cancelled: 1, places: 0, layers: 0 });
  }
  assert.equal(reduced.travel_mae_pt, 0);
  assert(standard.ring_error_ms < standard.previous.ring_error_ms);
  const caption = await figure.innerText();
  assert(caption.includes(standard.previous.ring_error_ms.toFixed(1)));
  assert(caption.includes(standard.previous.travel_mae_pt.toFixed(2)));
  assert(caption.includes(standard.ring_error_ms.toFixed(1)));
  assert(caption.includes(standard.travel_mae_pt.toFixed(2)));
  assert((await (await page.request.get(verifier)).text()).includes("def check_turn"));
}

async function checkNestedMotion(page, study, appearance) {
  const figure = await checkClip(page, study, appearance);
  const [report, code] = await figure.locator("a").evaluateAll(links => links.map(a => a.href));
  const { standard, reduced } = (await (await page.request.get(report)).json())[appearance];
  assert.equal(Object.keys(standard.stops).length, 4);
  assert(standard.ring_error_ms < standard.previous.ring_error_ms);
  assert(standard.parent_ink_mae < standard.previous.parent_ink_mae);
  assert.equal(reduced.travel_mae_pt, 0);
  const caption = await figure.innerText();
  assert(caption.includes(standard.travel_mae_pt.toFixed(2)));
  assert(caption.includes(reduced.ring_error_ms.toFixed(0)));
  assert((await (await page.request.get(code)).text()).includes("sample_nested"));
}

async function checkInterruptions(page, study, appearance) {
  const interrupted = await checkClip(page, study, appearance);
  const [report, code] = await interrupted.locator("a").evaluateAll(links => links.map(a => a.href));
  const events = (await (await page.request.get(report)).json())[appearance];
  assert.equal(events.checkpoints, 8);
  for (const app of ["swiftui", "gpui"]) {
    assert.equal(events[app].layers_actions, 1);
    assert((await interrupted.innerText()).includes(events[app].restore.focus_ms.toFixed(0)));
  }
  assert((await (await page.request.get(code)).text()).includes("ReopenSheet"));
}
