// Compare actual backing pixels and browser hit tests against offscreen SwiftUI.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import sharp from "sharp";
import {chromium, firefox, webkit} from "playwright";

const baseline = process.argv.includes("--baseline");
const [dir, captures] = process.argv.slice(2).filter(s => s !== "--baseline");
const modules = dir ? resolve(dir) : fileURLToPath(new URL("../../ports/web", import.meta.url));
const native = captures ? resolve(captures) :
  fileURLToPath(new URL("../../evidence/verification/shape-parity/swiftui", import.meta.url));
const {hits, os} = JSON.parse(await readFile(join(native, "input.json")));
const src = "data:text/javascript;base64," + (await readFile(join(modules, "canvas.mjs"))).toString("base64");
const tiles = ["circular", "continuous", "capsule", "circle", "uneven", "nested"];
const width = 160, height = 128;
const raw = p => sharp(p).ensureAlpha().extractChannel(3).raw().toBuffer();

async function start(page, dir) {
  await page.setContent(`<!doctype html><html dir="${dir}"><body style="margin:0">
    <canvas role="img" aria-label="Drawing" style="display:block;width:160px;height:128px"></canvas>
    <button>Inspect drawing</button><output></output></body></html>`);
  await page.evaluate(async ({src, dir, baseline, width, height}) => {
    const {createContainerShape, mountCanvas} = await import(src);
    const art = document.querySelector("canvas");
    const theme = matchMedia("(prefers-color-scheme: dark)").matches ? "white" : "black";
    const parent = {x: 0, y: 0, width, height};
    const uneven = {topLeading: 12, bottomLeading: 38, bottomTrailing: 26, topTrailing: 54};
    const rtl = dir === "rtl";
    let kind = "circular", step = 0;
    const scene = mountCanvas(art, {width, height, minRasterScale: 4, draw(d) {
      if (kind === "line") {
        const line = new Path2D("M2 68 L40 26 L73 92 C120 110 99 10 144 56");
        const clip = new Path2D();
        clip.ellipse(80, 64, 73, 54, 0, 0, Math.PI * 2);
        const matrix = rtl ? [-.95,.18,.10,.87,148,2] : [.95,.18,-.10,.87,12,2];
        const style = [
          {miterLimit:4},
          {cap:"round", join:"round", dash:[24,16], dashPhase:7},
          {cap:"square", join:"bevel", dash:[44,20], dashPhase:20}
        ][step];
        d.clipped(clip, l => {
          const ink = p => p.stroke(line, theme, 10, {...style, id:"line"});
          if (baseline) { l.context.transform(...matrix); ink(l); }
          else l.transformed(matrix, ink);
        });
        // A later mutation must not change this frame's painted hit region.
        line.rect(20, 20, 120, 60);
        if (style.dash) style.dash[0] = 1;
        return;
      }
      const delta = 4*step, left = rtl ? 5+delta : 22-delta;
      const child = {x:left, y:8+delta, width:133, height:102};
      const inner = {x:left+5, y:13+delta, width:123, height:92};
      const style = kind === "continuous" ? "continuous" : "circular";
      const shape = ["capsule","circle"].includes(kind) ? kind : "rectangle";
      const radius = kind === "uneven" && !baseline ? uneven : shape === "rectangle" ? 38 : 64;
      const outer = createContainerShape(parent, radius, {direction:dir, style, shape});
      const nested = createContainerShape(child, 24, {style:"continuous"});
      if (baseline) {
        // ShapeParity.swift uses ContainerRelativeShape, including for
        // continuous containers. ConcentricRectangle has separate margins.
        const path = kind === "nested" ? nested.relative(inner) : outer.relative(child);
        d.fill(path, theme, {id:kind});
      } else {
        d.container(outer, group => {
          if (kind === "nested") {
            group.container(nested, layer => layer.fill(layer.relative(inner), theme, {id:kind}));
          } else {
            group.fill(group.relative(child), theme, {id:kind});
          }
        });
      }
    }});
    const read = (x,y) => {
      const b = art.getBoundingClientRect();
      return scene.hitTest(b.x+x*b.width/width,b.y+y*b.height/height);
    };
    window.slice = (name, i) => {
      kind = name; step = i; scene.redraw();
      const probes = Array.from({length:256}, (_,index) =>
        Number(read(index % 16 * 10+5, Math.floor(index/16)*8+4) === name));
      return {png:art.toDataURL().split(",")[1], probes};
    };
    art.addEventListener("pointerdown", e => {
      const id = scene.hitTest(e.clientX,e.clientY);
      document.querySelector("output").textContent = id ?? "";
      window.contact = [e.isTrusted, e.pointerType, id];
    });
    document.querySelector("button").onclick = () => {
      document.querySelector("output").textContent = read(...window.point) ?? "";
    };
    window.scene = scene;
  }, {src, dir, baseline, width, height});
}

async function compare(page, name, step, dir, scale) {
  const label = [name,step,dir,scale].join("-");
  const {png,probes} = await page.evaluate(([n,i]) => window.slice(n,i), [name,step]);
  const [actual, reference] = await Promise.all([raw(Buffer.from(png,"base64")), raw(join(native,label+".png"))]);
  assert.equal(actual.length, width * height * scale * scale);
  assert.equal(actual.length, reference.length);
  let union = 0, intersection = 0;
  for (let i=0; i<actual.length; i++) {
    const a = actual[i] >= 128, b = reference[i] >= 128;
    if (a || b) union++;
    if (a && b) intersection++;
  }
  assert(union > 0);
  const overlap = +(intersection / union).toFixed(5);
  const expected = hits[[name,step,dir].join("-")] ?? probes.map((_,i) => {
    const x = (i%16*10+5)*scale, y = (Math.floor(i/16)*8+4)*scale;
    return Number(reference[y*width*scale+x] >= 128);
  });
  // An integer-coordinate query on a filled contour sits between four
  // pixels. A differing pixel can be an edge ambiguity only if the native
  // samples around this exact coordinate disagree. Path.contains gives
  // point results for strokes and never receives that allowance.
  const errors = [], edges = [];
  for (let i=0; i<probes.length; i++) {
    if (probes[i] === expected[i]) continue;
    const stride = width * scale;
    const k = ((Math.floor(i/16)*8+4)*stride + i%16*10+5)*scale;
    if (name !== "line" && [k-1, k-stride, k-stride-1].some(j => Number(reference[j]>=128) === probes[i])) edges.push(i);
    else errors.push(i);
  }
  if (!baseline) {
    const minimum = name === "line" ? (scale === 1 ? .97 : .985) : (scale === 1 ? .995 : .998);
    assert(overlap >= minimum, label+" overlap "+overlap);
    assert.deepEqual(errors, [], label+" hit mismatch");
  }
  return {overlap, errors, edges, expected, png};
}

async function input(page, name, expected) {
  const canvas = page.getByRole("img", {name:"Drawing"});
  const b = await canvas.boundingBox();
  for (const target of [0,1]) {
    const distance = i => Math.hypot(i%16-7.5,Math.floor(i/16)-7.5);
    const index = target ? expected.flatMap((v,i)=>v?[i]:[]).sort((a,b)=>distance(a)-distance(b))[0] : 0;
    assert(index >= 0);
    const x = b.x + index%16*10+5, y = b.y + Math.floor(index/16)*8+4;
    if (target) await page.evaluate(p => { window.point = p; }, [x-b.x,y-b.y]);
    for (const type of ["mouse","touch"]) {
      if (type === "mouse") await page.mouse.click(x,y);
      else await page.touchscreen.tap(x,y);
      const [trusted,kind,value] = await page.evaluate(() => window.contact);
      assert(trusted && type === kind);
      if (!baseline) assert.equal(value, target ? name : null);
    }
  }
  const button = page.getByRole("button",{name:"Inspect drawing"});
  await page.locator("output").evaluate(el => { el.textContent = ""; });
  await button.press("Enter");
  if (!baseline) assert.equal(await page.locator("output").textContent(), name);
  assert(await button.evaluate(el => el === document.activeElement));
}

// Verify scope restoration, reverse hit order and removal independently from
// the native masks. Keep the direct context's existing line style intact.
async function scopes(page) {
  const got = await page.evaluate(async src => {
    const {createContainerShape, mountCanvas} = await import(src);
    const layer = document.createElement("canvas");
    layer.style.cssText = "position:fixed;top:0;left:0;width:120px;height:100px";
    document.body.append(layer);
    const frame = {x:0,y:0,width:120,height:100};
    const outer = createContainerShape(frame, 42);
    const inner = createContainerShape(frame, 3);
    const line = new Path2D("M0 50 L120 50");
    let show = true;
    const scene = mountCanvas(layer, {width:120,height:100, draw(d) {
      d.container(outer, p => {
        const sentinel = new Error();
        try { p.container(inner, () => { throw sentinel; }); }
        catch (e) { if (e !== sentinel) throw e; }
        p.fill(p.relative(frame), "black", {id:"base"});
      });
      const c = d.context;
      c.lineCap = "square";
      c.setLineDash([8,8]);
      if (show) d.stroke(line, "white", 10, {id:"ink", dash:[20,20], cap:"round"});
      if (c.lineCap !== "square" || c.getLineDash().join(",") !== "8,8") throw new Error("Stroke style escaped");
    }});
    const samples = [[2,2],[30,45],[20,50],[23,50],[30,50],[60,55.5],[60,54.5]];
    const ids = samples.map(p => scene.hitTest(...p));
    show = false;
    scene.redraw();
    ids.push(scene.hitTest(20,50));
    scene.destroy();
    ids.push(scene.hitTest(20,50));
    layer.remove();
    return ids;
  }, src);
  assert.deepEqual(got,[null,"base","ink","ink","base","base","ink","base",null]);
}

const report = {os, baseline, engines:{}};
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  const results = {version: browser.version(), samples:{}};
  report.engines[engine.name()] = results;
  try {
    for (const scale of [1,2]) for (const dir of ["ltr","rtl"]) {
      const page = await browser.newPage({deviceScaleFactor:scale, hasTouch:true, viewport:{width:360,height:320},
        colorScheme: scale===1?"light":"dark", reducedMotion:scale===1?"no-preference":"reduce"});
      const faults = [];
      page.on("pageerror", e => faults.push(e.message));
      await start(page,dir);
      for (const name of [...tiles,"line"]) {
        const key = [name,dir,scale].join("-");
        const row = {overlap:[], errors:[], edges:[]};
        const frames = [];
        results.samples[key] = row;
        for (let step=0; step<=2; step++) {
          const {overlap, errors, edges, expected, png} = await compare(page,name,step,dir,scale);
          row.overlap.push(overlap);
          row.errors.push(errors);
          row.edges.push(edges);
          frames.push(png);
          if (step === 2) await input(page,name,expected);
        }
        // Reverse twice without remounting or waiting for an idle period.
        for (const step of [1,2,0]) {
          const current = await page.evaluate(([n,i]) => window.slice(n,i).png, [name,step]);
          assert(current === frames[step], key+" changed when redrawn");
        }
      }
      await page.evaluate(() => window.scene.destroy());
      if (!baseline) await scopes(page);
      await page.close();
      assert.deepEqual(faults, []);
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report, null, 2));
