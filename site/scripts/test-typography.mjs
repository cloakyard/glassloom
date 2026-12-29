// Run against the same markup as the iOS/iPadOS Dynamic Type probe.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium, firefox, webkit} from "playwright";

const root = process.argv[2] || fileURLToPath(new URL("../../ports/web", import.meta.url));
const baseline = process.argv[3] === "--baseline";
const html = await readFile(new URL("../../reference/typography/index.html", import.meta.url), "utf8");
const {outputFiles} = await build({stdin:{resolveDir:resolve(root),contents:`
  export {mountPicker} from "./picker.mjs";
  export {mountGlassButton} from "./button.mjs";
`},
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});

// Use a real press so the regression is checked while the lens owns the ink.
async function heldPicker(page,dir) {
  const result = await page.evaluate(async dir=>{
    document.documentElement.dir = dir;
    document.documentElement.style.fontSize = "16px";
    const group = document.createElement("div");
    group.className = "gl-segmented";
    group.style.width = "300px";
    group.setAttribute("role","radiogroup");
    group.innerHTML = ["On","Off","Auto"].map(label=>'<button role="radio">'+label+'</button>').join("");
    document.body.replaceChildren(group);
    window.scrollTo(0,0);
    // Pending viewport changes from the layout sweep cancel a held contact.
    // Deliver them before pressing the first segment.
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const picker = controls.mountPicker(group,()=>{});
    const [strip,lens] = picker.layers;
    picker.update(0);
    const first = group.firstElementChild;
    const box = first.getBoundingClientRect();
    first.dispatchEvent(new PointerEvent("pointerdown",{pointerId:2,pointerType:"touch",isPrimary:true,
      clientX:box.left+box.width/2,clientY:box.top+box.height/2,cancelable:true,bubbles:true}));
    for (let i=0;i<90 && Number(group.style.getPropertyValue("--gl-lift"))<.9;i++)
      await new Promise(resolve=>requestAnimationFrame(resolve));
    function read() {
      const ink = strip.material(group.getBoundingClientRect(),2,false);
      strip.present({live:true});
      return {key:ink.foregroundKey,ownsInk:group.hasAttribute("data-gl-picker-ink"),lens:lens.enabled()};
    }
    try {
      const short = read();
      first.style.letterSpacing = "1px";
      first.style.fontStyle = "italic";
      const styled = read();
      document.documentElement.style.fontSize = "32px";
      first.textContent = "Wiederherstellen";
      const wrapped = read(), repeated = read();
      const visible = getComputedStyle(first).opacity==="1" && first.offsetHeight>44;
      first.textContent = "On";
      const restored = read();
      return {dir,short,styled,wrapped,repeated,visible,restored};
    } finally {
      picker.destroy();
      group.remove();
    }
  },dir);
  if (!baseline) {
    const {short,styled,wrapped,repeated,visible,restored} = result;
    assert.ok(short.ownsInk && styled.ownsInk && short.key!==styled.key,JSON.stringify(result));
    assert.ok(visible && wrapped.lens && !wrapped.ownsInk && restored.ownsInk,JSON.stringify(result));
    assert.deepEqual(wrapped,repeated);
  }
  return result;
}

const results = [], pickers = [];
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({hasTouch:true});
    await page.route("http://localhost/**", route => {
      const path = new URL(route.request().url()).pathname.slice(1);
      if (!path) return route.fulfill({body:html,contentType:"text/html"});
      if (/^[a-z]+\.css$/.test(path)) return route.fulfill({path:resolve(root,path)});
      return route.abort();
    });
    await page.goto("http://localhost/");
    await page.addScriptTag({content:outputFiles[0].text});
    // The simulator loads static HTML and CSS. Check its Share action against
    // the mounted control and keep that live control for the layout sweep.
    const sameAction = await page.evaluate(() => {
      const send = document.getElementById("send");
      const fixture = send.cloneNode(true);
      send.classList.remove("gl-button");
      window.sendControl = controls.mountGlassButton(send);
      return send.isEqualNode(fixture);
    });
    assert.ok(sameAction,"The simulator fixture must match the mounted Share action");
    for (const width of [320,402,820]) {
      await page.setViewportSize({width,height:800});
      for (const dir of ["ltr","rtl"]) {
        await page.emulateMedia({colorScheme:dir==="ltr" ? "light" : "dark"});
        let initial;
        for (const scale of [1,2]) {
          const row = await page.evaluate(({dir,scale}) => {
            document.documentElement.dir = dir;
            document.documentElement.style.fontSize = 16*scale+"px";
            return measure();
          }, {dir,scale});
          if (scale===1) initial = row.sizes;
          const failed = Object.keys(initial).filter(key => key!=="native" && Math.abs(row.sizes[key]-scale*initial[key])>.01);
          const result = {engine:engine.name(),version:browser.version(),dir,scale,...row,failed};
          results.push(result);
          if (!baseline) {
            assert.equal(row.width,width);
            assert.ok(row.sizes.body>=17*scale && row.sizes.headline>=row.sizes.message, JSON.stringify(result));
            assert.ok(row.sizes.send>=15*scale, JSON.stringify(result));
            assert.deepEqual([...row.overflow, ...row.short, ...row.mismatch, ...failed], [], JSON.stringify(result));
          }
        }
      }
    }
    await page.evaluate(() => sendControl.destroy());
    for (const dir of ["ltr","rtl"]) pickers.push({engine:engine.name(),...await heldPicker(page,dir)});
  } finally { await browser.close(); }
}
console.log(JSON.stringify({results,pickers},null,2));
