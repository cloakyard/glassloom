// The ordinary grid is a layout container. Test its painted children, then
// measure the active field while a new ragged row appears and disappears.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import sharp from "sharp";

const shared = process.argv.includes("--shared");
const intrinsic = process.argv.includes("--intrinsic");
const [modulePath,reference] = process.argv.slice(2).filter(arg=>arg!=="--intrinsic" && arg!=="--shared");
const native = new URL("../../evidence/verification/grid/web/swiftui/",import.meta.url);
const read = name => readFile(reference ? resolve(reference,name) : new URL(name,native));
const fields = JSON.parse(await read("fields.json"));
const layout = await readFile(modulePath ? join(modulePath,"layout.css") :
  new URL("../../ports/web/layout.css",import.meta.url),"utf8");
const viewport = {width:440,height:312}, deviceScaleFactor = 2;
const rgb = async image => {
  const {data,info} = await sharp(image).removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.deepEqual([info.width,info.height,info.channels],[880,624,3]);
  return data;
};
const color = i => [40+20*i,120,230-20*i];
function tile(i,w,h,baseline) {
  const guide = baseline ? `<i style="height:${baseline}px"></i>` : "";
  return `<div data-tile="${i}" style="background:rgb(${color(i)});
    ${w ? "width:"+w+"px;" : ""}${h ? "height:"+h+"px;" : ""}">${guide}</div>`;
}
const shell = (dir,columns,content) => `<!doctype html><html dir="${dir}"><style>
  ${layout}
  :root {color-scheme:light dark}
  body {margin:0;height:100vh;display:grid;place-items:center;background:light-dark(white,#1e1e1e)}
  main {--gl-columns:repeat(${columns},max-content);--gl-column-gap:12px}
  .gl-grid-row {align-items:center;justify-items:start}
  </style>${content}</html>`;
// SwiftUI lets a first baseline project outside the proposed row. Give
// the row its tallest natural height before the browser aligns the guides.
// The --intrinsic run retains the unmodified CSS Grid measurement.
const heights = [56,44,64];
const proposal = intrinsic ? "" : "block-size:max("+heights.map(h=>h+"px").join(",")+");align-content:end";
const tiles = (dir,mode) => shell(dir,3,`<style>
  body {align-items:${mode==="overhang"?"end":"center"}}
  [data-tile] {font-size:0;line-height:0}
  [data-tile] i {display:inline-block;width:1px}
  .guide {align-items:first baseline;${proposal}}
  .gl-grid-row > :nth-child(2) {justify-self:end}
  [data-tile="5"] {align-self:stretch}
  [data-tile="8"] {--gl-span:3;justify-self:stretch}
  [data-tile="9"] {--gl-span:2;justify-self:stretch}
  .gl-grid-row > [data-tile="10"] {justify-self:start}
</style>
<main class="gl-grid">
  <div class="gl-grid-row guide">${tile(0,80,heights[0],36)+tile(1,60,heights[1],28)+tile(2,60,heights[2],mode==="center"?40:10)}</div>
  <div class="gl-grid-row">${tile(3,66,60)+tile(4,100,48)+tile(5,88)}</div>
  <div class="gl-grid-row rule">${tile(8,0,2)}</div>
  <div class="gl-grid-row">${tile(9,0,44)+tile(10,56,44)}</div>
</main>`);
const added = `<div class="gl-grid-row added">${tile(6,116,44)+tile(7,132,44)}</div>`;
const editors = shell("ltr",2,`<style>
  input {box-sizing:border-box;width:168px;height:24px}
  span {width:80px}
  .added span {width:120px;height:40px}
</style>
<main class="gl-grid">
  ${["Name","City"].map(label=>`<div class="gl-grid-row"><span aria-hidden="true">${label}</span>
    <input aria-label="Enter ${label.toLowerCase()}"></div>`).join("")}
</main>
<script>
  const [nameField,city] = document.querySelectorAll("input");
  document.querySelector("main").addEventListener("input",()=>{
    const old = document.querySelector(".added");
    if (nameField.value && !city.value) {
      if (!old) city.parentElement.insertAdjacentHTML("beforebegin",
        '<div class="gl-grid-row added"><span>Address</span></div>');
    } else old?.remove();
  });
</script>`);

async function show(page, html, columns, mode) {
  if (!shared) return page.setContent(html);
  await page.evaluate(()=>window.grid?.destroy());
  await page.setContent(html);
  await page.evaluate(async ({columns, mode})=>{
    const mod = await import("https://grid.test/intrinsic-grid.mjs");
    const mount = await mod.loadIntrinsicGrid();
    const host = document.querySelector("main");
    host.style.cssText = "width:440px;height:312px";
    if (mode) {
      document.querySelector(".guide").style.cssText = "block-size:auto;align-content:normal";
      for (const [i, guide] of [36,28,mode === "center" ? 40 : 10].entries())
        document.querySelector('[data-tile="'+i+'"]').dataset.glBaseline = guide;
      for (const [i, axis, span] of [[5,"height",1],[8,"width",3],[9,"width",2]]) {
        const item = document.querySelector('[data-tile="'+i+'"]');
        item.dataset.glFill = axis;
        item.dataset.glSpan = span;
      }
    }
    window.grid = mount(host,{columns,columnGap:12,trailingColumns:mode?[1]:[],bottom:mode==="overhang"});
  },{columns,mode});
}

async function compareTiles(page,appearance,dir,mode) {
  await show(page,tiles(dir,mode),3,mode);
  const results = [];
  for (const step of ["initial","inserted","restored"]) {
    const inserted = step==="inserted";
    const key = [appearance,dir,inserted?"inserted":"initial",mode].join("-");
    const expected = await rgb(await read(key+".png"));
    const frames = await page.evaluate(async ({step,added})=>{
      const snap = ()=>Array.from(document.querySelectorAll("[data-tile]"),node=>{
        const {x,y,width,height} = node.getBoundingClientRect();
        return [+node.dataset.tile,x,y,width,height];
      });
      if (step==="inserted") document.querySelector(".rule").insertAdjacentHTML("beforebegin",added);
      if (step==="restored") document.querySelector(".added").remove();
      window.grid?.update();
      const frames = [snap()];
      for (let n=0;n<2;++n) {
        await new Promise(requestAnimationFrame);
        frames.push(snap());
      }
      return frames;
    },{step,added});
    assert.deepEqual(frames[1],frames[0]);
    assert.deepEqual(frames[2],frames[0]);
    const boxes = frames[0];
    assert.equal(boxes.length,inserted?11:9);
    const actual = await rgb(await page.screenshot());
    let different = 0;
    for (let i=0;i<actual.length;i+=3)
      if (Math.abs(actual[i]-expected[i])>1 || Math.abs(actual[i+1]-expected[i+1])>1 ||
          Math.abs(actual[i+2]-expected[i+2])>1) ++different;
    // Extra stress case. In a centered grid SwiftUI lets the first row
    // project above the proposal when its combined ascent and descent
    // exceed the tallest tile. Record the full difference before testing
    // whether one vertical translation explains every changed pixel.
    const pitch = viewport.width * deviceScaleFactor * 3;
    let dy = 0;
    if (intrinsic && mode==="centered-overhang" && different) {
      const top = pixels=>Math.floor(pixels.indexOf(Buffer.from(color(0)))/pitch);
      dy = top(actual)-top(expected);
      assert(dy>=0 && dy<=13*deviceScaleFactor,key+" unexpected displacement "+dy);
      const bytes = dy*pitch;
      assert(actual.subarray(bytes).equals(expected.subarray(0,expected.length-bytes)),key);
      assert(actual.subarray(0,bytes).equals(expected.subarray(expected.length-bytes)),key);
    } else assert.equal(different,0,key+" "+JSON.stringify(boxes));
    // Raster agreement alone does not exercise browser hit testing.
    await page.evaluate(()=>{
      window.hits = [];
      document.onclick = e=>window.hits.push(e.target.closest("[data-tile]")?.dataset.tile ?? null);
    });
    for (const [i,x,y,w,h] of boxes) {
      const center = (2*y+h-dy)*pitch+(2*x+w)*3;
      assert.deepEqual([...expected.subarray(center,center+3)],color(i));
      await page.mouse.click(x+w/2,y+h/2);
    }
    // In the incomplete row the third track is empty.
    if (inserted) {
      const [,x,,w] = boxes.find(([i])=>i===5);
      const [,,y,,h] = boxes.find(([i])=>i===7);
      await page.mouse.click(x+w/2,y+h/2);
    }
    const hits = await page.evaluate(()=>window.hits);
    assert.deepEqual(hits,[...boxes.map(([i])=>String(i)),...(inserted?[null]:[])]);
    results.push({step,different,verticalShift:dy/deviceScaleFactor,boxes,hits});
  }
  assert.deepEqual(results[0].boxes,results[2].boxes);
  return results;
}

async function compareFields(page) {
  await show(page,editors,2);
  const states = [];
  for (const {step,controls,appFocus} of fields.states) {
    if (step==="focus-first") await page.getByRole("textbox",{name:"Enter name"}).focus();
    else if (step!=="initial")
      await page.keyboard.press({"type-first":"a",tab:"Tab","type-second":"b",backtab:"Shift+Tab"}[step]);
    const snapshot = await page.locator("main").ariaSnapshot();
    assert.equal((snapshot.match(/textbox "/g)||[]).length,2);
    assert(snapshot.indexOf(controls[0].name)<snapshot.indexOf(controls[1].name));
    assert.equal(snapshot.includes("Address"),step==="type-first" || step==="tab");
    const rows = await page.getByRole("textbox").evaluateAll(nodes=>nodes.map(node=>{
      const {x,y,width,height} = node.getBoundingClientRect();
      return {name:node.getAttribute("aria-label"),focused:node===document.activeElement,
        enabled:!node.disabled,value:node.value,bounds:[x,y,width,height]};
    }));
    assert.equal(rows.findIndex(row=>row.focused),appFocus);
    assert.deepEqual(rows,controls.map(({role,...row})=>{
      assert.equal(role,"AXTextField");
      assert(snapshot.includes('textbox "' + row.name + '"'));
      return row;
    }));
    states.push({step,rows,snapshot});
  }
  // Both targets remain reachable after the keyboard sequence.
  for (const field of fields.states.at(-1).controls.toReversed()) {
    const [x,y,w,h] = field.bounds;
    await page.touchscreen.tap(x+w/2,y+h/2);
    assert(await page.getByRole("textbox",{name:field.name}).evaluate(node=>node===document.activeElement));
  }
  return states;
}

// An optional module may be missing or blocked. Keep the CSS form interactive,
// allow a retry and reuse a successful instance on subsequent mounts.
async function checkRecovery(page) {
  await page.setContent(shell("ltr",2,
    '<main class="gl-grid" style="width:400px;height:120px"><div class="gl-grid-row">' +
    '<label for="city">City</label><input id="city"></div></main>'));
  let requests = 0;
  const wasm = "https://grid.test/grid-core.wasm";
  const interrupt = route => ++requests === 1 ? route.fulfill({status:503}) : route.fallback();
  await page.route(wasm,interrupt);
  try {
    await page.evaluate(async () => {
      const mod = await import("https://grid.test/intrinsic-grid.mjs");
      window.load = mod.loadIntrinsicGrid;
    });
    assert.equal(requests,0);
    assert(await page.evaluate(() => window.load().then(()=>false,()=>true)));
    await page.getByLabel("City").fill("Paris");
    const result = await page.evaluate(async () => {
      const host = document.querySelector("main");
      for (let n=0; n<2; n++) {
        const mount = await window.load();
        mount(host,{columns:2}).destroy();
      }
      return [document.activeElement.id,document.querySelector("input").value];
    });
    assert.deepEqual(result,["city","Paris"]);
    assert.equal(requests,2);
  } finally {
    await page.unroute(wasm,interrupt);
  }
}

async function checkLifecycle(page) {
  await page.setContent(shell("ltr", 2,
    '<main style="width:300px;height:120px"><div><b></b><b></b></div></main>' +
    '<section style="width:400px;height:120px"><div></div></section>'));
  const checks = await page.evaluate(async () => {
    const {loadIntrinsicGrid} = await import("https://grid.test/intrinsic-grid.mjs");
    const mount = await loadIntrinsicGrid();
    const a = document.querySelector("main"), b = document.querySelector("section");
    const [first, second] = a.querySelectorAll("b");
    for (const node of [first, second]) node.style.cssText = "width:40px;height:16px;box-sizing:content-box";
    const old = mount(a,{columns:2});
    old.destroy();
    const grid = mount(a,{columns:2});
    old.destroy();
    const alive = a.hasAttribute("data-gl-intrinsic");
    const settle = () => new Promise(resolve => requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const x = node => parseFloat(node.style.getPropertyValue("--gl-cell-x"));
    await settle();
    const ltr = x(first);
    document.documentElement.dir = "rtl";
    await settle();
    const rtl = x(first);
    second.style.borderLeft = "8px solid";
    await settle();
    const resized = x(first);
    const other = mount(b,{columns:1});
    b.firstElementChild.append(first);
    other.update();
    grid.update();
    const moved = x(first);
    grid.destroy();
    const kept = x(first);
    other.destroy();
    first.dataset.glFill = "height";
    first.dataset.glBaseline = 10;
    let rejected = false;
    try { mount(b,{columns:1}); } catch(e) { rejected = e instanceof RangeError; }
    return {alive,ltr,rtl,resized,moved,kept,rejected,clean:!document.querySelector("[data-gl-intrinsic]")};
  });
  assert.deepEqual(checks, {alive:true,ltr:106,rtl:154,resized:158,moved:180,kept:180,rejected:true,clean:true});
  return checks;
}

const report = {os:process.platform==="darwin"?execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim():process.platform,
  viewport,deviceScaleFactor,intrinsic,...(shared ? {shared:true} : {}),engines:{}};
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  const result = report.engines[engine.name()] = {version:browser.version(),cases:{}};
  try {
    for (const colorScheme of ["light","dark"]) for (const reducedMotion of ["no-preference","reduce"]) {
      const page = await browser.newPage({viewport,deviceScaleFactor,colorScheme,reducedMotion,hasTouch:true});
      const errors = [];
      page.on("pageerror",error=>errors.push(error.message));
      if (shared) {
        await page.route("https://grid.test/**",async route=>{
          const name = new URL(route.request().url()).pathname.slice(1);
          if (!name) return route.fulfill({contentType:"text/html",body:"<body></body>"});
          if (!["intrinsic-grid.mjs","grid-core.wasm"].includes(name)) return route.abort();
          const source = modulePath ? join(modulePath,name) : new URL("../../ports/web/"+name,import.meta.url);
          return route.fulfill({contentType:name.endsWith(".wasm")?"application/wasm":"text/javascript",
            body:await readFile(source)});
        });
        await page.goto("https://grid.test/");
        await checkRecovery(page);
      }
      const study = result.cases[colorScheme+"-"+reducedMotion] = {};
      for (const dir of ["ltr","rtl"]) for (const mode of ["center","overhang","centered-overhang"])
        study[dir+"-"+mode] = await compareTiles(page,colorScheme,dir,mode);
      study.fields = await compareFields(page);
      if (shared) {
        assert(await page.evaluate(()=>{
          const host = document.querySelector("main");
          window.grid.destroy();
          return !host.hasAttribute("data-gl-intrinsic") && !host.querySelector('[style*="--gl-cell-"]');
        }));
        study.lifecycle = await checkLifecycle(page);
      }
      assert.deepEqual(errors,[]);
      console.error(engine.name(),colorScheme,reducedMotion,intrinsic?"measured":"passed");
      await page.close();
    }
  } finally { await browser.close(); }
}
// Keep each case on a single line so a trace diff stays local to one run.
console.log(JSON.stringify(report).replaceAll(/,"(light|dark)-(no-preference|reduce)":/g,',\n"$1-$2":'));
