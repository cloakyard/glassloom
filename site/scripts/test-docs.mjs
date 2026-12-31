import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium, firefox, webkit } from "playwright";
import { groups, includeChapter, sourcePreview } from "../src/docs/sidebar.mjs";

const origin = process.env.SITE_URL || "http://127.0.0.1:4321";
const topics = groups.flatMap(([, entries]) => entries.filter(([slug]) => includeChapter(slug)).map(([slug]) => `/docs/${slug}/`));

// Verify the archive revision and exact path linked for every platform.
const root = new URL("../../", import.meta.url);
const {revision, reports} = JSON.parse(await readFile(new URL("docs/studies.json", root)));
const catalog = JSON.parse(await readFile(new URL("docs/swiftui-components.json", root), "utf8"));
const platforms = ["macOS", "Linux", "Windows", "Web"];
const targets = catalog.filter(group => !group.reference).flatMap(group => group.items);
const verified = targets.filter(item => platforms.every(p => item[p]?.status === "Verified"));

async function checkControlCatalog(page) {
  const {controls, deferred} = JSON.parse(await readFile(new URL("docs/control-catalog.json", root), "utf8"));
  const owners = new Map();
  for (const [name, info] of Object.entries(controls)) {
    for (const key of [name, ...(info.variants ?? []), ...Object.keys(info.actions ?? {})]) {
      assert(!owners.has(key), key);
      owners.set(key, name);
    }
  }
  assert.deepEqual([...owners.keys(), ...Object.keys(deferred)].sort(), targets.map(t => t.name).sort());
  await page.setViewportSize({width: 390, height: 844});
  await page.goto("/roadmap/#deferred-capabilities");
  const deferredTable = page.locator("#deferred-capabilities ~ .table-scroll, #deferred-capabilities ~ table").first();
  const deferredRows = await deferredTable.locator("tbody tr").evaluateAll(rows =>
    rows.map(row => Array.from(row.cells, cell => cell.textContent.trim())));
  assert.deepEqual(deferredRows, Object.entries(deferred).map(([name, capability]) => {
    const role = targets.find(t => t.name === name);
    const verified = platforms.filter(p => role[p]?.status === "Verified").length;
    return [name, capability, verified + "/" + platforms.length];
  }));
  await page.goto("/components/");
  const query = page.locator("#catalog-search");
  await query.waitFor();
  const visible = page.locator(".catalog-row:visible");
  const ids = () => visible.evaluateAll(rows => rows.map(row => row.id.slice("control-".length)));
  assert.deepEqual(await ids(), targets.map(t => t.name).filter(name => controls[name]));
  const anchors = await page.locator(".catalog-row a").evaluateAll(links => links.map(a => a.getAttribute("href")));
  assert.deepEqual(anchors.filter(link => link.startsWith("/components/")).sort(),
    [...owners.keys()].map(name => "/components/verification/#role-"+name).sort());
  for (const link of new Set(anchors.filter(link => link.startsWith("/docs/")))) {
    const [path, section] = link.split("#");
    assert(topics.includes(path), link);
    if (section) assert((await (await page.request.get(path)).text()).includes(`id="${section}"`), link);
  }
  const rust = new Map(targets.map(item => [item.name, item.rust.split(", ")]));
  const displayed = await visible.evaluateAll(rows => rows.map(row => row.querySelector("dd code").textContent));
  assert.deepEqual(displayed, (await ids()).map(id => [...new Set(
    [...owners].filter(([, owner]) => owner === id).flatMap(([key]) => rust.get(key))
  )].join(", ")));
  for (const [term, owner] of [["PasteButton","Button"], ["ImportFromDevicesCommands","CommandGroup"],
    ["NewDocumentButton","DocumentGroup"], ["InspectorCommands","CommandGroup"], ["ToolbarCommands","CommandGroup"],
    ["Toggle toolbar","CommandGroup"], ["LazyVGrid","LazyVGrid"], ["GlassRenameButton","TextField"], ["LazyHGrid","LazyVGrid"], ["GlassCheckbox","Toggle"],
    ["mountTouchSlider","Slider"], ["mountPicker","Picker"], ["AngularGradient","LinearGradient"]]) {
    await query.fill(term);
    assert.deepEqual(await ids(), [owner], term);
  }
  await query.fill("MultiDatePicker");
  assert.equal(await visible.count(), 0);
  await page.locator("#catalog-clear").click();
  assert.equal(await visible.count(), Object.keys(controls).length);
  assert(await query.evaluate(el => document.activeElement === el));
  await query.fill("PasteButton");
  await visible.getByRole("link", {name:"Paste", exact:true}).click();
  await page.waitForURL("**/components/verification/#role-PasteButton");
  await page.locator("#role-PasteButton").getByRole("link", {name:"Button", exact:true}).click();
  await page.waitForURL("**/components/#control-Button");
  await page.goto("/components/#release-priorities");
  await page.waitForURL("**/components/verification/#release-priorities");
}

async function checkComponentReports(page) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/components/verification/");
  const filter = page.locator("#component-status");
  const rows = page.locator(".component-row:visible");
  const platform = page.locator("#component-platform");
  const names = () => rows.locator("dt a").allTextContents();
  let checked = 0;
  for (const [i, p] of platforms.entries()) {
    await platform.selectOption(String(i));
    await filter.selectOption("");
    const links = await rows.evaluateAll((items, index) => items.map(row => {
      const anchor = row.querySelectorAll(".component-evidence > :is(span,a)")[index];
      return {
        name: row.querySelector("dt a").textContent,
        status: row.querySelector("dt span").textContent,
        label: anchor.textContent, url: anchor.href,
      };
    }), i);
    assert.deepEqual(links.map(row => row.name), targets.map(item => item.name), p);
    for (const [index, {name, status, label, url}] of links.entries()) {
      const entry = targets[index][p];
      assert.equal(status, p + " · " + (entry?.status ?? "Planned"), name);
      assert.equal(label, status, name);
      if (!entry) {
        assert.equal(url, undefined, name);
        continue;
      }
      const archived = Object.hasOwn(reports, entry.evidence);
      if (!archived) assert.match(entry.evidence, /^docs\/verification\/[a-z0-9][a-z0-9_-]*\.md$/);
      const ref = archived ? revision : "dev";
      assert.equal(url, `https://github.com/cloakyard/glassloom/blob/${ref}/${entry.evidence}`, name + " " + p);
      checked++;
    }
    await filter.selectOption("Verified");
    assert.deepEqual(await names(), targets.filter(item => item[p]?.status === "Verified").map(item => item.name), p);
    await filter.selectOption("open");
    assert.deepEqual(await names(), targets.filter(item => item[p]?.status !== "Verified").map(item => item.name), p);
  }
  await platform.selectOption("");
  assert.equal(await rows.count(), targets.length - verified.length);
  await filter.selectOption("Verified");
  assert.deepEqual(await names(), verified.map(item => item.name));
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  return checked;
}

for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext({ baseURL: origin });
    const page = await context.newPage();
    await page.goto("/docs/");
    assert.equal(await page.getByText("Local Metal dependency", { exact: true }).count(), 0);
    const menu = page.getByRole("navigation", { name: "Main" });
    for (const url of topics) {
      const published = ["/docs/try-glassloom-02/", "/docs/install-from-cratesio/"].includes(url);
      assert.equal(await menu.locator(`a[href="${url}"]`).count(), published ? 0 : 1, url);
    }

    await page.keyboard.press("ControlOrMeta+k");
    const search = page.getByRole("dialog", { name: "Search" });
    await search.getByRole("textbox").fill("GlassCheckbox");
    await search.getByRole("link", { name: /Add a checkbox/i }).first().click();
    assert.equal(new URL(page.url()).pathname, "/docs/add-a-checkbox/");
    await page.getByRole("heading", { name: "Add a checkbox", exact: true }).waitFor();
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await search.getByRole("textbox").fill("opaque_backdrop");
    await search.getByRole("link", { name: /Add a glass menu/i }).first().waitFor();
    // Pagefind can match a long string containing the project name.
    // Keep the empty-state query free of words in the guide.
    await search.getByRole("textbox").fill("zzzzqhzzzgqxxxyz");
    await search.getByText(/no results/i).waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await search.isVisible(), false);

    await page.setViewportSize({ width: 375, height: 812 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    const pre = page.locator("pre").first();
    assert(await pre.evaluate(el => el.scrollWidth > el.clientWidth && getComputedStyle(el).overflowX === "auto"));
    await page.getByRole("button", { name: "Menu", exact: true }).click();
    await menu.locator('a[href="/docs/"]').click();
    await page.waitForURL("**/docs/");

    const staticPage = await (await browser.newContext({ baseURL: origin, javaScriptEnabled: false })).newPage();
    // A small-screen reader can reach the right setup without opening the menu
    // or running the scripts used for search and syntax highlighting.
    await staticPage.setViewportSize({ width: 375, height: 812 });
    const main = staticPage.getByRole("main");
    for (const platform of ["macOS", "Windows", "Linux", "Web"]) {
      await staticPage.goto("/docs/");
      await main.getByRole("link", { name: platform, exact: true }).click();
      await staticPage.waitForLoadState("domcontentloaded");
      const url = new URL(staticPage.url());
      assert.equal(url.pathname, platform === "Web" ? "/docs/run-the-web-preview/" : "/docs/try-glassloom-03/");
      const anchor = platform === "Web" ? "install-glassloom-web-with-npm" : platform.toLowerCase() + "-03";
      assert.equal(url.hash, "#" + anchor);
      await main.locator(url.hash).waitFor();
      assert(await staticPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), platform);
    }
    if (sourcePreview) {
      await staticPage.goto("/");
      await staticPage.getByRole("link", {name:"Build your first app"}).click();
      await staticPage.waitForURL("**/docs/try-glassloom-03/#run-the-development-slider");
      await staticPage.goto("/docs/platform-support/");
    } else {
      await staticPage.goto("/docs/install-from-cratesio/");
      await main.locator('a[href="/docs/platform-support/#recheck-the-archived-comparisons"]').click();
    }
    await main.locator("#recheck-the-archived-comparisons").waitFor();
    // Both source starters must select dev. A default clone gives readers the
    // published branch, which lacks the editor generator and new Rust APIs.
    await staticPage.goto("/docs/");
    await main.getByRole("link", { name: "0.3 development guide", exact: true }).click();
    await staticPage.waitForURL("**/docs/try-glassloom-03/");
    const inspector = 'a[href^="https://github.com/cloakyard/glassloom/blob/dev/docs/agent-inspection.md#"]';
    assert(await main.locator(inspector).count());
    const clones = await main.locator("pre").filter({ hasText: "git clone" }).allTextContents();
    assert.equal(clones.length, 2);
    assert.match(await main.innerText(), /\b0\.3\.0 is a source preview\b/);
    await main.locator("#integrate-03-into-a-rust-app").waitFor();
    for (const id of ["macos-setup","windows-setup","linux-setup","use-a-cargo-workspace"]) {
      assert.equal(await main.locator("#"+id).count(),1,"Missing development setup "+id);
    }
    for (const name of ["slider", "field-cards", "adaptive-toolbar", "preferences", "forms", "touch-targets",
      "indicators", "scroll-glass", "glass-studio", "library", "fieldwork", "lightbox", "tab-search"]) {
      assert(await main.locator("td code").filter({ hasText: new RegExp(`^${name}$`) }).count(), name);
    }
    await main.locator("#build-and-export-all-starters").waitFor();
    assert.match(await main.innerText(), /scripts\/check-starters --export-bins/);
    for (const clone of clones) assert.match(clone, /git clone[^\n]*--branch dev\b/);
    assert(await staticPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await main.getByRole("link", { name: "create the tone editor", exact: true }).click();
    await staticPage.waitForURL("**/docs/run-the-web-preview/#try-the-react-editor-on-dev");
    await main.locator("#try-the-react-editor-on-dev").waitFor();
    await main.locator("#install-glassloom-web-with-npm").waitFor();
    for (const text of ["npm install @cloakyard/glassloom", "npm install --no-save ./cloakyard-glassloom-0.3.0.tgz",
      'from "@cloakyard/glassloom/slider"']) {
      assert(await main.locator("pre").filter({hasText:text}).count(),text);
    }
    const source = main.locator("pre").filter({hasText:"git clone"});
    assert.match(await source.innerText(), /git clone[^\n]*--branch dev\b/);
    await main.locator("#check-the-controls").waitFor();
    await staticPage.setViewportSize({ width: 1280, height: 720 });
    await staticPage.goto("/docs/");
    await main.getByRole("link", { name: "Cargo setup", exact: true }).click();
    if (sourcePreview) await staticPage.waitForURL("**/docs/try-glassloom-03/#integrate-03-into-a-rust-app");
    else assert.equal(await staticPage.locator("h1").innerText(), "Start a standalone app");
    await staticPage.locator('a[href="/docs/use-the-linux-wgpu-port/"]').filter({ hasText: "Vulkan" }).click();
    assert.equal(await staticPage.locator("h1").innerText(), "Use the Linux wgpu port");
    // Repository-relative paths would resolve on the documentation host.
    for (const route of ["/guide/", "/roadmap/#glassloom-03"]) {
      await staticPage.goto(route);
      if (route.startsWith("/roadmap/")) {
        await staticPage.locator("#glassloom-03").waitFor();
        assert(await staticPage.locator('a[href^="https://github.com/cloakyard/glassloom/blob/dev/docs/agent-protocol.md"]').count());
      }
      const unresolved = staticPage.locator('a[href^="../"], a[href^="integration.md"], a[href^="roadmap.md"], a[href^="research.md"], a[href^="agent-inspection.md"], a[href^="agent-protocol.md"]');
      assert(await staticPage.locator(inspector).count(), route);
      assert.deepEqual(await unresolved.evaluateAll(links => links.map(a => a.getAttribute("href"))), [], route);
    }
    for (const anchor of ["replay-linked-range-input", "anchor-a-popover-and-edit-a-color",
      "compare-tab-motion-on-mac", "check-the-development-packages-on-mac"]) {
      const link = staticPage.locator(`a[href^="/docs/"][href$="#${anchor}"]`);
      await link.click();
      await staticPage.locator(`#${anchor}`).waitFor();
      assert.equal(new URL(staticPage.url()).hash, "#" + anchor);
      await staticPage.goBack();
    }
    assert.equal(await staticPage.locator("#glassloom-03").innerText(), "Glassloom 0.3");
    for (const anchor of ["replay-slider-motion", "replay-switch-motion", "measure-group-refraction", "compare-overlapping-toolbars", "tune-glass-by-appearance", "capture-a-native-layer-sweep"]) {
      const link = staticPage.locator(`a[href="/docs/give-users-an-appearance-setting/#${anchor}"]`);
      assert.equal(await link.count(), 1, anchor);
      await link.click();
      // The fragment URL can commit before the browser has parsed the heading.
      await staticPage.waitForLoadState("domcontentloaded");
      assert.equal(new URL(staticPage.url()).hash, "#" + anchor);
      assert.equal(await staticPage.locator("#" + anchor).count(), 1, anchor);
      await staticPage.goBack();
    }
    await checkControlCatalog(page);
    const checked = await checkComponentReports(page);
    console.log(`${engine.name()} passed docs search, navigation, mobile code, no-script and ${checked} component evidence links.`);
  } finally {
    await browser.close();
  }
}
