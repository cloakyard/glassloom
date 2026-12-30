// Compare command callbacks and replacement work in two extracted Web modules.
import assert from "node:assert/strict";
import {join, resolve, basename} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const args = process.argv.slice(2);
assert.equal(args.length, 2, "Pass the previous and current glassloom-<hash> module directories");
const dirs = {before:resolve(args[0]), after:resolve(args[1])};
const modules = Object.fromEntries(Object.entries(dirs).map(([key, dir]) => [key, basename(dir)]));

async function measure() {
  const result = {};
  for (const version of ["before", "after"]) {
    const {mountCommands} = await import("/" + version + "/commands.mjs");
    const root = document.body;
    const bar = root.appendChild(document.createElement("div"));
    let reads = 0, checks = 0, runs = 0;
    const command = {
      id:"pin", label:"Pin", shortcut:"Ctrl+P",
      enabled(target) { checks++; return target.safe; },
      run() { runs++; },
    };
    const commands = mountCommands(root, {
      bar, apple:false, menus:[{label:"Notes", groups:[{id:"note", items:[command]}]}],
      context() { reads++; return {safe:true}; },
    });
    result[version] = {};
    for (const input of ["toolbar", "shortcut"]) {
      reads = checks = runs = 0;
      for (let i = 0; i < 1000; i++) {
        if (input === "toolbar") commands.invoke("pin");
        else root.dispatchEvent(new KeyboardEvent("keydown", {bubbles:true, cancelable:true, ctrlKey:true, key:"p"}));
      }
      result[version][input] = {reads, checks, runs};
    }
    commands.destroy();
    bar.remove();

    const {createTextDocument} = await import("/" + version + "/text-document.mjs");
    const initial = "x\n".repeat(4096);
    // Older revisions allocate one style map on creation. Current plain
    // documents defer it. Measure initialization separately from each edit.
    const Bytes = window.Uint8Array;
    let buffers = 0;
    try {
      window.Uint8Array = new Proxy(Bytes, {
        construct(target,args) {
          const array = Reflect.construct(target,args);
          if (array.byteLength === initial.length) buffers++;
          return array;
        },
      });
      const doc = createTextDocument(initial);
      result[version].initialBuffers = buffers;
      buffers = 0;
      let changes = 0;
      for (let i=0; i<10; i++) {
        for (const value of ["x\n","x\r","x\r\n"]) changes += doc.replaceAll("x\n",value);
      }
      result[version].unchanged = {changes,buffers,bytes:buffers*doc.text.length,dirty:doc.dirty};
      buffers = 0;
      result[version].changed = {changes:doc.replaceAll("x\n","y\n"),buffers};
      // A formatted edit remains the positive control for the counter.
      doc.select(0,1);
      doc.format("bold");
      buffers = 0;
      result[version].formatted = {changes:doc.replaceAll("y\n","z\n"),buffers};
      doc.select(0,1);
      result[version].formatted.bold = doc.marked("bold");
    } finally {
      window.Uint8Array = Bytes;
    }
  }
  return result;
}

for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage();
    await page.route("https://commands.test/**", route => {
      const path = new URL(route.request().url()).pathname;
      if (path === "/") return route.fulfill({contentType:"text/html", body:"<!doctype html><body></body>"});
      const parts = /^\/(before|after)\/([\w.-]+\.mjs)$/.exec(path);
      return parts ? route.fulfill({path:join(dirs[parts[1]], parts[2])}) : route.abort();
    });
    await page.goto("https://commands.test/");
    const result = await page.evaluate(measure);
    for (const input of ["toolbar", "shortcut"]) {
      assert.equal(result.before[input].runs, 1000);
      assert.deepEqual(result.after[input], {reads:1000, checks:1000, runs:1000});
    }
    for (const {initialBuffers,changed,formatted} of Object.values(result)) {
      assert.ok(initialBuffers === 0 || initialBuffers === 1);
      assert.deepEqual(changed, {changes:4096,buffers:initialBuffers});
      assert.deepEqual(formatted, {changes:4096,buffers:1,bold:true});
    }
    assert.deepEqual(result.after.unchanged,{changes:0,buffers:0,bytes:0,dirty:false});
    assert.deepEqual(await page.pageErrors(), []);
    console.log(JSON.stringify({engine:engine.name(), version:browser.version(), modules, result}));
  } finally {
    await browser.close();
  }
}
