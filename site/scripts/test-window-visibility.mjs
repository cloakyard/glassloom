// Without an argument, grade the archived Web results against both native runs.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";

const folder = process.argv[2];
const file = name=>readFile(new URL("../../evidence/verification/window-visibility/"+name,import.meta.url),"utf8");
const expected = [
  ["insert controls",true,true],
  ["button hide tools",true,false],
  ["menu show tools",true,true],
  ["menu hide tools",true,false],
  ["button show tools",true,true],
  ["button hide desk",false,true],
  ["menu show desk",true,true],
  ["minimize desk",false,true],
  ["menu restore desk",true,true],
  ["menu hide desk",false,true],
  ["button show desk",true,true],
  ["close tools",true,false],
  ["close desk",false,false],
  ["button reopen tools",false,true],
  ["menu reopen desk",true,true],
];
const titles = {desk:"Writing Desk",tools:"Desk Tools"};
const native = {};
for (const appearance of ["light","dark"]) {
  const report = JSON.parse(await file(appearance+".json"));
  assert.equal(report.appearance,appearance);
  assert.equal(report.os,"Version 27.3.1 (Build 26C91)");
  for (const field of ["increaseContrast","reduceMotion","reduceTransparency"]) assert.equal(report[field],false);
  assert.equal(report.steps.length,expected.length);
  native[appearance] = report.steps.map((row,index)=>{
    const [action,desk,tools] = expected[index];
    assert.equal(row.action,action);
    assert.equal(row.scale,2);
    assert.equal(row.key,desk ? titles.desk : "Catalog");
    if (action==="menu restore desk") assert.equal(row.restoredSameWindow,true);
    const result = {action,key:row.key};
    for (const [id,shown] of Object.entries({desk,tools})) {
      const label = (shown ? "Hide " : "Show ")+titles[id];
      const state = shown ? "shown" : id==="desk" && action==="minimize desk" ? "minimized" : "closed";
      const {earlyLabel,earlyEnabled,...control} = row[id];
      assert.equal(earlyLabel,"Show Window");
      assert.equal(earlyEnabled,false);
      assert.deepEqual(control,{state,button:label,enabled:true,menu:label,menuEnabled:true});
      result[id] = [control.state,control.button,control.menu];
    }
    return result;
  });
}

async function replay(titles) {
  const {createWindowGroup,mountGlassButton} = await import("/index.mjs");
  const home = document.querySelector("#home"), host = document.querySelector("main");
  const group = createWindowGroup(host,{detached:()=>false,returnFocus:home});
  const scenes = {}, buttons = {}, menus = {}, specs = {}, mounted = [];
  for (const [id,title] of Object.entries(titles)) {
    specs[id] = {title,utility:id==="tools",mount(handle) {
      scenes[id] = handle;
      handle.element.textContent = title;
    }};
  }
  home.focus();
  group.show("desk",specs.desk);
  group.show("tools",specs.tools);
  for (const [id,spec] of Object.entries(specs)) {
    const button = buttons[id] = document.querySelector("nav").appendChild(document.createElement("button"));
    button.append(document.createElement("span"));
    mounted.push(mountGlassButton(button));
    const menu = menus[id] = document.querySelector('[role="menu"]').appendChild(document.createElement("button"));
    menu.setAttribute("role","menuitem");
    group.bindVisibility(button,id,spec);
    group.bindVisibility(menu,id,spec);
  }
  const rows = [];
  function record(action) {
    const focused = document.activeElement;
    const key = focused===home ? home.textContent : focused.getAttribute("aria-label");
    const row = {action,key};
    for (const id of Object.keys(specs)) {
      const el = scenes[id].element;
      const shown = !!el.getClientRects().length;
      const state = shown ? "shown" : el.isConnected ? "minimized" : "closed";
      if (group.isOpen(id)!==el.isConnected || group.isVisible(id)!==shown) throw Error("Wrong scene state");
      for (const b of [buttons[id],menus[id]]) {
        if (b.disabled || b.getAttribute("aria-expanded")!==String(shown)) throw Error("Wrong command state");
      }
      row[id] = [state,buttons[id].textContent,menus[id].textContent];
    }
    rows.push(row);
  }
  // Like the in-process AXPress and menu actions, click() delivers an
  // activation without transferring keyboard focus to the command first.
  record("insert controls");
  buttons.tools.click(); record("button hide tools");
  menus.tools.click(); record("menu show tools");
  menus.tools.click(); record("menu hide tools");
  buttons.tools.click(); record("button show tools");
  buttons.desk.click(); record("button hide desk");
  menus.desk.click(); record("menu show desk");
  const original = scenes.desk;
  original.minimize(); record("minimize desk");
  menus.desk.click(); record("menu restore desk");
  const restoredSameWindow = original===scenes.desk && !original.signal.aborted;
  menus.desk.click(); record("menu hide desk");
  buttons.desk.click(); record("button show desk");
  scenes.tools.close(); record("close tools");
  scenes.desk.close(); record("close desk");
  buttons.tools.click(); record("button reopen tools");
  menus.desk.click(); record("menu reopen desk");
  group.destroy();
  mounted.forEach(m=>m.destroy());
  return {rows,restoredSameWindow};
}

const engines = ["chromium","firefox","webkit"], runs = [];
if (folder) {
  const playwright = await import("playwright");
  const entries = (await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(entries.length,1);
  const [version] = entries;
  for (const engine of engines) {
    const browser = await playwright[engine].launch();
    try {
      for (const appearance of Object.keys(native)) {
        const page = await browser.newPage({colorScheme:appearance,viewport:{width:1180,height:900},deviceScaleFactor:2});
        await page.route("http://localhost/**",route=>{
          const path = new URL(route.request().url()).pathname;
          return path==="/" ? route.fulfill({contentType:"text/html",body:
            '<!doctype html><meta name="color-scheme" content="light dark"><link rel="stylesheet" href="/layout.css">'+
            '<button id="home">Catalog</button><nav></nav><div role="menu"></div><main></main>'}) :
            route.fulfill({path:join(folder,version,path)});
        });
        await page.goto("http://localhost/");
        const result = await page.evaluate(replay,titles);
        assert.deepEqual(await page.pageErrors(),[]);
        runs.push({version,engine,build:browser.version(),appearance,...result});
        await page.close();
      }
    } finally {await browser.close();}
  }
} else {
  runs.push(...(await file("web.jsonl")).trim().split("\n").map(row=>JSON.parse(row)));
}
const required = new Set(engines.flatMap(name=>Object.keys(native).map(mode=>name+"-"+mode)));
assert.equal(new Set(runs.map(r=>r.version)).size,1);
for (const run of runs) {
  assert.match(run.version,/^glassloom-[a-f0-9]{16}$/);
  assert(run.build && required.delete(run.engine+"-"+run.appearance));
  assert.equal(run.restoredSameWindow,true);
  assert.deepEqual(run.rows,native[run.appearance]);
}
assert.equal(required.size,0);
if (folder) runs.forEach(run=>console.log(JSON.stringify(run)));
else console.log("Verified 30 SwiftUI and 90 Web visibility states across both appearances.");
