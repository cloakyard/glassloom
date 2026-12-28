// Exercise the packaged API against the SwiftUI fixture without opening any URL.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, readFile, writeFile, rm, mkdtemp, readdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const reference = join(root,"evidence/interaction/links/navigation");
const output = process.argv[2];
assert(output,"Pass an empty output directory for the measurements");
await mkdir(output,{recursive:true});
assert.deepEqual(await readdir(output),[]);
const read = async file => JSON.parse(await readFile(file,"utf8"));
const work = await mkdtemp(join(tmpdir(),"glassloom-links-"));
const themes = ["light","dark"];
const engines = [chromium,webkit,firefox];

async function compare(browser, folder, theme) {
  const page = await browser.newPage({viewport:{width:360,height:340},deviceScaleFactor:2,colorScheme:theme});
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror",error => errors.push(error.message));
  const name = browser.browserType().name();
  const directory = join(output,name,theme);
  await mkdir(directory,{recursive:true});
  const [first, ...labels] = await read(join(reference,theme,"swiftui/first-ax.json"));
  const [replacement] = await read(join(reference,theme,"swiftui/changed-ax.json"));
  const html = `<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/layout.css">
    <style>
      :root{color-scheme:light dark;background:light-dark(#f5f5f7,#1f2126);font:13px/16px system-ui}
      body{margin:15px 0 0}
      div{height:70px;display:grid;place-items:center}
      i{background:#f80;width:14px;height:14px;border-radius:50%}
    </style>
    <div><a class="gl-link" href="${first.url}" draggable="false">${first.name}</a></div>
    ${labels.map(({name},i)=>`<div><span class="gl-label" data-style="${["both","title","icon"][i]}"><i aria-hidden="true"></i><span class="gl-text">${name}</span></span></div>`).join("")}
    <button>Next</button>
    <script type="module">
      import {setLinkDestination} from "/index.mjs";
      const link = document.querySelector("a");
      window.destination = url => setLinkDestination(link,url);
      window.opened = [];
      link.addEventListener("click",e => {
        e.preventDefault();
        if (link.hasAttribute("href")) opened.push(link.href);
      });
    </script>`;
  const assets = new Set(await readdir(folder));
  await page.route("**/*",route => {
    const path = new URL(route.request().url()).pathname.slice(1);
    if (!path) return route.fulfill({body:html,contentType:"text/html"});
    if (!assets.has(path)) return route.abort();
    return route.fulfill({path:join(folder,path),contentType:path.endsWith(".css")?"text/css":"text/javascript"});
  });
  await page.goto("http://127.0.0.1/");
  const link = page.getByRole("link",{name:first.name,exact:true});
  const active = () => link.evaluate(a => a===document.activeElement);
  const opened = () => page.evaluate(()=>window.opened);
  const destination = url => page.evaluate(url=>window.destination(url),url);
  const capture = state => page.screenshot({path:join(directory,state+".png")});
  const names = [];
  for (const [i,label] of labels.entries()) {
    const el = page.locator(".gl-label").nth(i);
    const accessible = await el.ariaSnapshot();
    assert(accessible.includes(label.name),accessible);
    names.push(label.name);
    assert.equal(await el.evaluate(e=>e.tabIndex),-1);
  }
  await capture("rest");
  await link.hover();
  await capture("hover");
  await page.mouse.down();
  await capture("held");
  await page.mouse.move(20,50,{steps:4});
  await capture("outside");
  await page.mouse.up();
  await link.hover();
  await page.mouse.down();
  await page.mouse.move(20,50,{steps:4});
  await page.mouse.move(180,50,{steps:4});
  await capture("back");
  await page.mouse.up();
  await capture("release");
  await page.mouse.click(235,50);
  for (const y of [120,190,260]) await page.mouse.click(180,y);
  assert.deepEqual(await opened(),[first.url]);
  await page.getByRole("button").focus();
  const traversal = (await tabKey(page)).replace("Tab","Shift+Tab");
  await page.keyboard.press(traversal);
  assert(await active(),name+" failed keyboard entry");
  await capture("focus");
  await page.keyboard.press("Space");
  assert.deepEqual(await opened(),[first.url]);
  await page.keyboard.press("Enter");
  assert.deepEqual(await opened(),[first.url,first.url]);
  await destination(null);
  assert(await link.isDisabled());
  assert.equal(await link.getAttribute("href"),null);
  await capture("disabled");
  await page.mouse.click(180,50);
  await link.evaluate(el=>el.click());
  await page.keyboard.press("Enter");
  assert.deepEqual(await opened(),[first.url,first.url]);
  const tabStops = [null,"0","-1","3"];
  for (const stop of tabStops) {
    // No style flush or intervening frame between deactivation and retarget.
    const trace = await link.evaluate((a,{stop,url})=>{
      destination(url);
      if (stop===null) a.removeAttribute("tabindex");
      else a.setAttribute("tabindex",stop);
      a.focus();
      const focused = () => document.activeElement===a;
      const before = focused();
      destination(null);
      const retained = focused();
      destination(null);
      a.focus();
      const refocused = focused();
      destination(url);
      return [before,retained,refocused,focused(),a.getAttribute("tabindex")];
    },{stop,url:replacement.url});
    assert.deepEqual(trace,[true,false,false,false,stop]);
  }
  await link.evaluate(a=>a.removeAttribute("tabindex"));
  await link.click();
  assert.deepEqual(await opened(),[first.url,first.url,replacement.url]);
  const rebound = await link.evaluate((a,url)=>{
    a.tabIndex = 0;
    a.focus();
    a.addEventListener("blur",()=>{
      a.tabIndex = -1;
      destination(url);
      document.querySelector("button").focus();
    },{once:true});
    destination(null);
    return [a.href,a.tabIndex,a.hasAttribute("aria-disabled"),document.activeElement.localName];
  },first.url);
  assert.deepEqual(rebound,[first.url,-1,false,"button"]);
  assert.deepEqual(errors,[]);
  const report = {engine:name,version:browser.version(),theme,scale:2,names,
    destinations:await opened(),tabStops,traversal,activation:"Enter",disabledFocus:false};
  await writeFile(join(directory,"events.json"),JSON.stringify(report,null,2)+"\n");
  await page.close();
  console.log(name,theme,"links, labels and focus passed");
}

try {
  const version = execFileSync(process.execPath,[join(root,"ports/web/build.mjs"),join(work,"web")],{encoding:"utf8"}).trim();
  for (const engine of engines) {
    const browser = await engine.launch();
    try {
      for (const theme of themes) await compare(browser,join(work,"web",version),theme);
    } finally { await browser.close(); }
  }
} finally { await rm(work,{recursive:true,force:true}); }
