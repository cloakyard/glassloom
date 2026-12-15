// Loaded only by test-web-access.mjs in its private desktop and empty home.
import assert from "node:assert/strict";
import {execFileSync, spawn} from "node:child_process";
import {once} from "node:events";
import {setTimeout as wait} from "node:timers/promises";
import {chromium, firefox} from "playwright";

// The last browser may still be releasing its XIM context. Select the
// desired engine explicitly and wait until Fcitx reports it for this field.
async function useInputMethod(name) {
  const remote = (...args) => execFileSync("fcitx5-remote", args, {encoding: "utf8"}).trim();
  for (let i = 0; i < 30; i++) {
    if (remote("-n") === name) return;
    remote("-s", name);
    await wait(100);
  }
  assert.fail("Fcitx did not switch to " + name + " from " + remote("-n"));
}

async function replay(engine, origin, x, search) {
  const browser = await engine.launch({headless: false,
    executablePath: engine === chromium ? process.env.GLASS_CHROMIUM : undefined});
  try {
    const page = await browser.newPage({viewport: null});
    await page.goto(new URL(search ? "/showcase/search/" : "/showcase/library/", origin).href);
    const field = page.getByRole(search ? "combobox" : "searchbox", {name: "Find places"});
    await field.waitFor();
    x("windowfocus", "--sync", x("search", "--onlyvisible", "--name", search ? "Place search" : "Place Library").split("\n").at(-1));
    await page.waitForFunction(() => document.hasFocus());
    await field.click();
    await field.evaluate(el => {
      window.changes = [];
      for (const type of ["compositionstart", "compositionend", "input"]) {
        el.addEventListener(type, event => {
          window.changes.push(type === "input" && event.isComposing ? "preedit" : type);
        });
      }
    });
    await wait(400);
    const history = {};
    async function sample(name, command, value, expected, count) {
      x(command, "--delay", "115", value);
      await wait(440);
      const state = await field.evaluate((el, search) => ({
        value: el.value, places: document.querySelectorAll(search ? "#results li" : '[role=option]:not([hidden])').length,
        ...(search && {suggestions: document.querySelectorAll("#suggestions [role=option]").length,
          expanded: el.getAttribute("aria-expanded"), empty: !document.querySelector("[data-unavailable]").hidden}),
        focused: el === document.activeElement, events: window.changes.splice(0),
      }), search);
      assert(state.focused, name);
      assert.equal(state.places, count, engine.name() + " " + name + " " + JSON.stringify(state));
      if (search) {
        assert.equal(state.suggestions, expected === null ? 0 : count, name);
        assert.equal(state.expanded, String(state.suggestions > 0), name);
        assert.equal(state.empty, count === 0, name);
      }
      if (expected === null) {
        assert(state.events.includes("compositionstart") && state.events.includes("preedit"));
        assert(!state.events.includes("compositionend"));
        x("search", "--onlyvisible", "--name", "^Fcitx5 Input Window$");
        state.candidates = true;
      } else {
        assert.equal(state.value, expected, name);
      }
      history[name] = state;
    }
    await sample("seed", "type", "la", "la", 3);
    await useInputMethod("pinyin");
    await sample("mark", "type", "zhongguo", null, 3);
    await sample("commit", "key", "space", "la中国", 0);
    await sample("cancel", "type", "shui", null, 0);
    await sample("discard", "key", "Escape", "la中国", 0);
    for (const step of ["commit", "discard"]) assert(history[step].events.includes("compositionend"));
    await useInputMethod("keyboard-us");
    // Chromium can keep a separate undo stop for the cancelled composition.
    x("key", "ctrl+z");
    await wait(350);
    const firstUndo = await field.inputValue();
    if (firstUndo === "la中国") x("key", "ctrl+z");
    await page.waitForFunction(search => search
      ? document.querySelectorAll("#results li").length === 3 && document.querySelectorAll("#suggestions [role=option]").length === 3
      : document.querySelector("[data-count]").textContent === "3 places", search, {timeout: 3000});
    const undoText = await field.inputValue();
    assert(["l", "la"].includes(undoText), "Unexpected undo text " + undoText);
    console.log(engine.name(), "native undo stops", firstUndo, undoText);
    await sample("redo", "key", "ctrl+y", "la中国", 0);
    console.log(engine.name(), "Pinyin composition, filtering, cancellation, undo and redo passed", firstUndo);
    return {version: browser.version(), history, firstUndo, undoText};
  } finally {
    await browser.close();
  }
}

export async function checkIME(origin, x, search = false) {
  // Reuse the same Pinyin dictionary and preedit configuration as the Linux toolbar replay.
  execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c",
    "from toolbar_xim import configure; from pathlib import Path; configure(Path.home())"],
    {cwd: new URL("../../ports/linux/", import.meta.url)});
  process.env.GTK_IM_MODULE = "xim";
  process.env.XMODIFIERS = "@im=fcitx";
  const server = spawn("fcitx5", ["-D", "-u", "classicui", "--disable=all",
    "--enable=xcb,xim,keyboard,classicui,pinyin,punctuation,dbus"], {stdio: "ignore"});
  const done = once(server, "exit");
  try {
    for (let i = 0; i < 50; i++) {
      if (execFileSync("xprop", ["-root", "XIM_SERVERS"], {encoding: "utf8"}).includes("@server=fcitx")) break;
      await wait(100);
    }
    await wait(750);
    assert.equal(server.exitCode, null, "Fcitx failed to start");
    const report = {inputMethod: "Fcitx 5 Pinyin, GTK XIM, Xvfb", browsers: {}};
    for (const engine of [firefox, chromium]) report.browsers[engine.name()] = await replay(engine, origin, x, search);
    return report;
  } finally {
    server.kill();
    await done;
  }
}
