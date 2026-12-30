// Run only on a disposable X display and accessibility bus. Inspect Orca's own
// generated words, excluding the reader's raw event and keystroke diagnostics.
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync, spawn} from "node:child_process";
import {once} from "node:events";
import {mkdir, mkdtemp, readFile, rm, stat, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {setTimeout as wait} from "node:timers/promises";
import {chromium, firefox, webkit} from "playwright";

const origin = new URL(process.env.SITE_URL || "http://127.0.0.1:4321");
assert(["localhost", "127.0.0.1"].includes(origin.hostname), "Serve the local showcase on loopback");
const x = (...args) => execFileSync("xdotool", args, {encoding: "utf8"}).trim();
const key = chord => x("key", "--clearmodifiers", chord);
const folders = process.argv.includes("--folders");
const search = process.argv.includes("--search");
const toolbar = process.argv.includes("--toolbar");
const atlas = process.argv.includes("--atlas");
const splits = process.argv.includes("--splits");
const waypoints = process.argv.includes("--waypoints");
const inspector = process.argv.includes("--inspector");
const table = process.argv.includes("--table");
const almanac = process.argv.includes("--almanac");
const interaction = process.argv.includes("--interaction");
const separate = interaction || inspector || waypoints || almanac || table || search || toolbar || atlas || splits;
const fixture = interaction ? "interaction-access" : inspector ? "inspector-access" : waypoints ? "waypoints-access" : almanac ? "almanac-access" : table ? "table-access"
  : splits ? "splits-access" : atlas ? "atlas-access" : folders ? "folder-access"
  : search ? "search-access" : toolbar ? "toolbar-access" : "access";
const output = new URL("../../evidence/web/" + fixture + ".json", import.meta.url);

async function isolated(engine) {
  const dir = await mkdtemp(join(tmpdir(), "glassloom-reader-"));
  const display = spawn("Xvfb", ["-displayfd", "1", "-screen", "0", "1440x1000x24", "-nolisten", "tcp"]);
  try {
    const [bytes] = await Promise.race([once(display.stdout, "data"), once(display, "exit")]);
    const number = String(bytes).trim();
    assert(Buffer.isBuffer(bytes) && /^\d+$/.test(number), "Xvfb did not allocate a display");
    const env = {...process.env, DISPLAY: ":" + number, GDK_BACKEND: "x11", HOME: dir,
      XDG_RUNTIME_DIR: dir, XDG_CONFIG_HOME: join(dir, ".config"), XDG_CACHE_HOME: join(dir, ".cache"),
      XDG_DATA_HOME: join(dir, ".local/share"), GSETTINGS_BACKEND: "memory", ACCESSIBILITY_ENABLED: "1",
      GTK_A11Y: "atspi", MOZ_ACCESSIBILITY_ATK: "1"};
    for (const name of ["AT_SPI_BUS_ADDRESS", "DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "NO_AT_BRIDGE"]) delete env[name];
    const args = ["--", process.execPath, process.argv[1], "--session", dir, ...process.argv.slice(2)];
    if (engine) args.push("--engine", engine.name());
    execFileSync("dbus-run-session", args,
      {env, stdio: "inherit", timeout: table || interaction ? 300000 : 180000});
    if (engine) return JSON.parse(await readFile(join(dir, "result.json"), "utf8"));
  } finally {
    display.kill();
    await rm(dir, {recursive: true, force: true, maxRetries: 3});
  }
}

async function libraryActions(page, engine, step) {
  await page.goto(new URL("/showcase/library/", origin).href);
  const find = page.getByRole("searchbox", {name: "Find places"});
  await find.waitFor();
  const id = x("search", "--onlyvisible", "--name", "Place Library").split("\n").at(-1);

  // Let the page-load summary finish before entering the form.
  await wait(3600);
  const list = "[role=listbox]";
  x("windowfocus", "--sync", id);
  const startButton = page.locator("[data-open-settings]");
  if (engine === webkit) {
    // A DOM focus call alone doesn't transfer focus from MiniBrowser's address bar.
    for (let i = 0; i < 20; i++) {
      key("Tab");
      await wait(320);
      if (await startButton.evaluate(el => document.hasFocus() && document.activeElement === el)) break;
    }
    assert(await startButton.evaluate(el => document.hasFocus() && document.activeElement === el));
  } else await startButton.focus();
  await wait(650);
  await step("find", "Tab", "input[type=search]", "Find places");
  assert(await page.evaluate(() => document.hasFocus()));
  // MiniBrowser can otherwise leave Orca in browse mode and consume Down.
  if (engine === webkit) {
    await step("sticky", () => x("keydown", "Insert", "key", "--delay", "140", "a", "a", "keyup", "Insert"),
      "input[type=search]", "Focus mode is sticky");
  }
  if (engine === webkit) key("p");
  else await find.fill("p"); // Avoid single-letter commands outside sticky focus mode.
  await page.waitForFunction(() => document.querySelector("[data-count]").textContent === "1 place");
  assert.equal(await find.inputValue(), "p");
  await wait(500);
  await step("list", "Tab", list, "Places");
  await step("select", "Down", list, "Pine");
  assert.equal(await page.locator("[data-title]").textContent(), "Pine");
  // The GTK MiniBrowser can take Shift+F10 for its own location entry.
  async function menu(name, activate) {
    if (engine === webkit) {
      await step(name + "-link", "Tab", '[aria-label="New library tab"]', "New library tab");
      await step(name + "-trigger", "Tab", "[data-actions]", "Place actions");
    }
    await step(name, engine === webkit ? activate : "shift+F10", "[data-review]", "Mark for review");
  }
  await menu("menu", "space");
  await step("review", "Return", "[data-accept]", "Review Pine");
  await step("return", "Escape", list, "Pine");
  await step("settings", "ctrl+comma", "[name=profile]", "Profile");
  await step("previews", "Tab", "[name=previews]", "Show previews");
  await step("close", "Escape", list, "Pine");

  // Exercise browser zoom accelerators rather than emulating a device scale.
  const frame = () => page.evaluate(() => ({
    width: innerWidth, scale: +devicePixelRatio.toFixed(3),
    fits: document.documentElement.scrollWidth <= innerWidth + 1,
    focus: document.activeElement.getAttribute("role"),
    selection: document.querySelector("[aria-selected=true]")?.getAttribute("aria-label"),
  }));
  const start = await frame();
  const zoom = [start];
  for (let i = 0; i < 10 && zoom.at(-1).scale < start.scale * 1.95; i++) {
    key("ctrl+equal");
    await wait(350);
    const next = await frame();
    assert(next.fits && next.width < zoom.at(-1).width && next.focus === "listbox" && next.selection === "Pine",
      JSON.stringify(next));
    zoom.push(next);
  }
  assert(zoom.at(-1).scale >= start.scale * 1.95);
  key("ctrl+0");
  await wait(500);
  assert.deepEqual(await frame(), start);
  console.log(engine.name(), "zoom and reset passed at", zoom.at(-1).scale);

  // Reuse the same target as the review alert. A cached accessible
  // prompt must never suggest this destructive action is another review.
  await menu("reopen", "Return");
  await step("remove", "Down", "[data-remove]", "Remove place");
  await step("question", "Return", "#question", "Remove Pine");
  await step("cancel", "Tab", "[data-cancel]", "Cancel");
  await step("confirm", "Tab", "[data-accept]", "Remove button");
  await step("empty", "Return", list, "No matches");
  assert.equal(await page.locator("[data-count]").textContent(), "0 places");
  assert.equal(await page.locator("[data-title]").textContent(), "No selection");
  assert.equal(await page.locator("[data-totals]").textContent(), "Reviews: 0 · Removed: 1");
  assert.equal(await page.locator(list).getAttribute("aria-activedescendant"), null);
  await find.fill("");
  assert.equal(await page.locator("[data-count]").textContent(), "3 places");
  assert.equal(await page.locator(list).getAttribute("aria-describedby"), "commands");
  return zoom;
}

async function replay(engine, dir) {
  const executablePath = engine === chromium ? process.env.GLASS_CHROMIUM :
    engine === webkit ? process.env.GLASS_WEBKIT : undefined;
  const debug = join(dir, engine.name() + ".debug");
  const intervals = [];
  let zoom, mask, details;
  let browser, reader, done;
  async function startReader() {
    reader = spawn("orca", ["--debug-file=" + debug], {stdio: "ignore"});
    done = once(reader, "exit");
    for (let i = 0; i < 80; i++) {
      if ((await readFile(debug, "utf8").catch(() => "")).includes("SPEECH OUTPUT:")) break;
      await wait(100);
    }
  }
  try {
    // WebKitGTK can replace its accessibility root on first navigation.
    // Attach to the document under test instead of the discarded blank tab.
    const attachAfterLoad = interaction && engine === webkit;
    if (!attachAfterLoad) await startReader();
    browser = await engine.launch({executablePath, headless: false, args: engine === chromium ?
      ["--force-renderer-accessibility=complete", "--window-size=1220,960"] : []});
    const page = await browser.newPage({viewport: null});
    page.setDefaultTimeout(5500);
    await page.addInitScript(disableGlassAPIs);
    if (attachAfterLoad) {
      await page.goto(new URL("/showcase/interaction/", origin).href, {timeout:45000});
      await startReader();
    }
    async function step(name, action, expected, label) {
      const awaitSpeech = table || interaction || toolbar || splits;
      // DOM focus can arrive before Orca attaches to the document. Sending
      // Insert+A twice during the page summary leaves the radio group in
      // browse mode. Wait for the reader's first slider announcement. A
      // buffered log still gets the usual strict sticky-mode check below.
      if (interaction && name==="sticky") {
        const deadline = Date.now()+8500;
        while (Date.now()<deadline) {
          if (/SPEECH OUTPUT: '[^'\n]*Sun position/.test(await readFile(debug,"utf8"))) break;
          await wait(200);
        }
        await wait(500);
      }
      const offset = awaitSpeech ? (await stat(debug)).size : 0;
      const start = Date.now();
      if (typeof action === "string") key(action);
      else await action();
      await page.waitForFunction(selector => document.activeElement.matches(selector), expected)
        .catch(async () => assert.fail(name + " focused " + await page.evaluate(() => document.activeElement.outerHTML.slice(0, 94))));
      // GTK and rebuilt menus can emit the new name after focus. Keep
      // the next key and its speech outside this interval.
      const slow = interaction || almanac || table || atlas || splits || toolbar || ((folders || search) && engine === webkit);
      // In WebKitGTK the journal's landmark and entry can arrive in
      // separate batches. Finish both before activating the next page.
      const paneDelay = engine === webkit ? 4200 : 3000;
      await wait(waypoints || inspector ? paneDelay : slow ? 1600 : 740);
      // Page summaries, rebuilt menus and rows can keep AT-SPI busy after
      // focus changes. Await the utterance before the next key. The final
      // timestamp checks still reject speech from another action.
      if (awaitSpeech) {
        const loading = name === "sticky" || name === "first" || (interaction && name === "frost");
        const toggle = interaction && (name==="frosted" || name==="clear");
        const deadline = loading ? 30000 : interaction && !toggle ? 4000 : 8500;
        while (Date.now() - start < deadline) {
          const output = (await readFile(debug)).subarray(offset).toString();
          if (output.split("\n").some(line => {
            const text = line.match(/SPEECH OUTPUT: '(.*?)'(?: |$)/)?.[1];
            return toggle ? text?.split(/\W+/).includes(label) : text?.includes(label);
          })) break;
          await wait(200);
        }
      } else if (name === "sticky") {
        // Page-load speech can still be draining. An arrow sent before
        // Orca confirms focus mode may move its reading cursor instead.
        for (let i = 0; i < 40; ++i) {
          if ((await readFile(debug, "utf8")).includes("SPEECH OUTPUT: '" + label)) break;
          await wait(150);
        }
      }
      intervals.push({name, start, duration: Date.now() - start, label});
    }
    if (interaction) {
      const {checkInteractionAccess} = await import("./web-pane-access.mjs");
      details = await checkInteractionAccess({page, origin, x, key, step, engine: engine.name()});
    } else if (folders) {
      const {checkFolderAccess} = await import("./web-folder-access.mjs");
      mask = await checkFolderAccess({page, origin, x, key, step, webkit: engine === webkit});
    } else if (search) {
      const {checkSearchAccess} = await import("./web-search-access.mjs");
      details = await checkSearchAccess({page, origin, x, key, step, webkit: engine === webkit});
    } else if (inspector || waypoints || almanac || table || atlas || splits) {
      const {checkInspectorAccess, checkAlmanacAccess, checkAtlasAccess, checkSplitAccess, checkTableAccess, checkWaypointsAccess} =
        await import("./web-pane-access.mjs");
      const check = inspector ? checkInspectorAccess : waypoints ? checkWaypointsAccess : almanac ? checkAlmanacAccess
        : table ? checkTableAccess : atlas ? checkAtlasAccess : checkSplitAccess;
      details = await check({page, origin, x, key, step, engine: engine.name()});
    } else if (toolbar) {
      const {checkToolbarAccess} = await import("./web-toolbar-access.mjs");
      details = await checkToolbarAccess({page, origin, x, key, step, engine: engine.name()});
    } else zoom = await libraryActions(page, engine, step);
    assert.equal(reader.exitCode, null);
  } finally {
    if (reader) {
      reader.kill();
      key("Tab");
      await Promise.race([done, wait(5000, undefined, {ref: false})]);
      if (reader.exitCode === null) reader.kill("SIGKILL");
    }
    await browser?.close();
  }
  // Orca can buffer debug records until shutdown. Only compare words
  // produced during each action, never the next action or the closing Tab.
  const log = await readFile(debug, "utf8");
  assert(log.includes("ORCA: Shutdown complete"), "Incomplete reader log");
  const speech = [...log.matchAll(/^(\d\d):(\d\d):(\d\d)\.(\d{3})\d* - SPEECH OUTPUT: '(.*?)'(?: |$)/gm)];
  if (folders) {
    const {checkMaskedSpeech} = await import("./web-folder-access.mjs");
    checkMaskedSpeech(speech.map(match => match[5]));
  }
  const steps = {};
  for (const {name, start, duration, label} of intervals) {
    const sizes = [], landmarks = [];
    const matches = speech.flatMap(([, h, m, s, ms, text]) => {
      const when = new Date(start).setHours(+h, +m, +s, +ms);
      const age = (when - start + 86400000) % 86400000;
      if (age > duration) return [];
      if (toolbar && label.endsWith(" pixels")) {
        for (const [,percent] of text.matchAll(/(\d+) percent/g)) {
          assert(Number(percent) <= 100, engine.name() + " impossible width " + text);
        }
      }
      if ((waypoints || inspector) && /width [0-9]+ pixels/.test(text)) sizes.push(text);
      if (waypoints && ["highlands", "choose", "note"].includes(name)) {
        // A new button or heading can be correct even while the preceding
        // region still announces the old journal or entry.
        if (text.includes("landmark")) landmarks.push(text);
        assert.doesNotMatch(text, /Coast|Low tide/, engine.name() + " stale journal");
        if (name === "note" && !text.includes("heading")) return [];
      }
      if (["question", "cancel", "confirm"].includes(name)) {
        assert.doesNotMatch(text, /Review Pine|Mark this place for review/i, engine.name() + " stale prompt");
      }
      if (name === "empty") assert.doesNotMatch(text, /Shift\+F10/, "Empty list offered row commands");
      if (almanac && name === "choose" && text.includes("not pressed")) return [];
      if (interaction && (name === "frosted" || name === "clear")) {
        return text.split(/\W+/).includes(label) ? [text] : [];
      }
      if (interaction && label.endsWith(" position")) {
        // Orca can speak the label separately from the role and value.
        // Keep these fragments within the same focus action.
        if (/(?:Sun|Lens) position/.test(text)) {
          assert(text.includes(label), engine.name() + " stale slider name " + text);
        }
        return text.includes(label) || /\b(?:slider|percent)\b|^\d+$/.test(text) ? [text] : [];
      }
      if (interaction && /^\d+$/.test(label)) {
        const values = text.match(/\b\d+\b/g) ?? [];
        assert(values.every(value => value === label), engine.name() + " stale slider value " + text);
        return values.length ? [text] : [];
      }
      if (inspector && /^\d+$/.test(label)) {
        // Count the number itself, independent of the role and selection
        // phrases. The key name by itself cannot satisfy this check.
        return (text.match(/\b\d+(?:\.\d+)?\b/g) ?? []).map(number => {
          assert.equal(number, label, engine.name() + " stale width on " + name);
          return text;
        });
      }
      return text.includes(label) ? [text] : [];
    });
    if (interaction && label.endsWith(" position")) {
      const value = label === "Lens position" ? "80" : "50";
      assert(matches.some(text => text.includes(label)), engine.name() + " missed " + label);
      const values = matches.flatMap(text => text.match(/\b\d+\b/g) ?? []);
      assert.deepEqual([...new Set(values)], [value], engine.name() + " " + name + " " + JSON.stringify(matches));
    }
    if (inspector && /^\d+$/.test(label)) {
      assert.equal(matches.length, 1, engine.name() + " " + name + " " + JSON.stringify(matches));
    }
    steps[name] = {target: label, utterances: [...new Set(matches)]};
    if (landmarks.length) steps[name].landmarks = landmarks;
    if ((waypoints || inspector) && details.ranges[name]) {
      const {current} = details.ranges[name];
      steps[name].sizes = sizes;
      assert(sizes.every(text => text.includes("width " + current + " pixels")), name);
      if (engine === webkit) assert(sizes.length <= 1, name);
      else assert.equal(sizes.length, 1, engine.name() + " " + name + " " + JSON.stringify(sizes));
    } else if (waypoints || inspector) assert.deepEqual(sizes, [], name);
    console.log(engine.name(), name, matches[0]?.slice(0, 75) || "(no matching utterance)");
  }
  for (const [name, result] of Object.entries(steps)) {
    if (interaction && engine === chromium && name === "backToLens") {
      assert.deepEqual(details.returningRadio, {name:result.target,checked:true});
    }
    else if (waypoints && details.nativeFocus?.[name]) assert(details.nativeFocus[name].name.includes(result.target));
    else if (toolbar && details?.menuFocus?.[name]) assert.equal(details.menuFocus[name].name, result.target);
    else if (almanac && engine === chromium && ["leap", "forward"].includes(name)) {
      assert.equal(details.nativeFocus[name].name, result.target);
    }
    else if (table && details.nativeRows[name]) assert(details.nativeRows[name][0].name.includes(result.target));
    else assert(result.utterances.length, engine.name() + " missed " + name);
  }
  if (separate) return {version: browser.version(), steps, ...details};
  if (folders) return {version: browser.version(), steps, mask};
  return {version: browser.version(), route: engine === webkit ? "Tab to search, type p, Down, Tab to Place actions, Space and Return" : "Down and Shift+F10",
    steps, zoom, reset: true};
}

const engines = [chromium, firefox, webkit];
const ime = process.argv.includes("--ime");
if (process.argv[2] !== "--session") {
  if (process.argv.includes("--write")) await mkdir(new URL(".", output), {recursive:true});
  if (separate && !ime) {
    // A previous browser's accessibility session can divert the arrow
    // keys in Firefox. Give each replay a fresh bus and reader.
    const browsers = {};
    for (const engine of engines) browsers[engine.name()] = await isolated(engine);
    // Check the number in the field announcement itself. Hearing the
    // range description ("of 13") or a typed digit cannot satisfy it.
    if (table) {
      for (const [engine, {steps}] of Object.entries(browsers)) {
        for (const [name, expected] of [["position", "1"], ["readBack", "13"]]) {
          const numbers = steps[name].utterances.flatMap(text => text.match(/\b\d+\b/g) ?? []);
          assert.deepEqual([...new Set(numbers)], [expected], engine + " " + name);
        }
      }
    }
    const report = {reader: execFileSync("orca", ["--version"], {encoding: "utf8"}).trim(),
      environment: "Isolated Xvfb and AT-SPI per browser, opaque surfaces, generated speech text", browsers};
    if (process.argv.includes("--write")) await writeFile(output, JSON.stringify(report, null, 2) + "\n");
  } else await isolated();
} else if (ime) {
  const {checkIME} = await import("./web-ime.mjs");
  const report = await checkIME(origin, x, search);
  if (process.argv.includes("--write")) await writeFile(new URL(search ? "search-ime.json" : "ime.json", output), JSON.stringify(report, null, 2) + "\n");
} else if (separate) {
  const engine = engines.find(type => type.name() === process.argv.at(-1));
  const dir = process.argv[3];
  await writeFile(join(dir, "result.json"), JSON.stringify(await replay(engine, dir)));
} else {
  const report = {reader: execFileSync("orca", ["--version"], {encoding: "utf8"}).trim(),
    environment: "Xvfb, AT-SPI, opaque surfaces, generated speech text", browsers: {}};
  for (const engine of engines) report.browsers[engine.name()] = await replay(engine, process.argv[3]);
  if (process.argv.includes("--write")) await writeFile(output, JSON.stringify(report, null, 2) + "\n");
}
