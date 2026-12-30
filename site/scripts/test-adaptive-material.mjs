// Exercise the packaged surface and CSS in a real document, including the
// composited pixels below the ink. No dev server or saved captures required.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readdir, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";
import {checkMaterialPreferences} from "./check-material-preferences.mjs";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";

const apple = process.argv.includes("--apple-gpu");

const html = `<!doctype html><link rel="stylesheet" href="/layout.css">
<style>
  body { color: rgb(92, 43, 156) }
  main { position: absolute; left: 37px; top: 23px; width: 360px; height: 96px }
  canvas { position: absolute; inset: 0; width: 100%; height: 100% }
  main > div { position: absolute; top: 20px; left: 18px; width: 144px; height: 56px;
    display: grid; place-items: center; border-radius: 28px; font: 16px/20px system-ui }
  main > div:last-child { left: 198px }
</style><main><canvas></canvas><canvas id="glass" hidden></canvas><div>North</div><div>South</div></main>`;

async function mount({backend, adaptiveMaterial}) {
  const {mountSurface, shapeLayer, setAdaptiveMaterial, loadShader} = await import("/index.mjs");
  const [art, canvas, ...panels] = document.querySelector("main").children;
  const test = window.test = {frames:0, paints:0, colors:["black","white"], opaque:false, setAdaptiveMaterial};
  const source = {
    backdropKey:() => test.colors,
    paintBackdrop(el) {
      test.paints++;
      const ctx = el.getContext("2d");
      const [left,right] = test.colors;
      ctx.fillStyle = left;
      ctx.fillRect(0,0,el.width,el.height);
      ctx.fillStyle = right;
      ctx.fillRect(el.width/2,0,el.width/2,el.height);
      // Remove the central sample under a single plate without changing
      // its neighbors. Other samples still point to an opaque background.
      if (test.hole) ctx.clearRect(el.width*.225,el.height*.4,el.width*.05,el.height*.2);
      if (test.empty) ctx.clearRect(0,0,el.width,el.height);
    },
  };
  const layers = panels.map((el,i) => ({
    ...shapeLayer(el, (_box,_scale,dark) => {
      el.finish = dark;
      if (test.clear) return {strength:0};
      // A wrong shader tone on the standard material should also fail
      // the measured contrast, even if the DOM switched correctly.
      return i ? {strength:.5} : {standard:{thickness:"regular"}};
    }),
    present({live,dark,contrast}) { el.shown = {live,dark,contrast}; },
  }));
  test.source = source;
  test.layers = layers;
  test.surface = mountSurface({...source, art, canvas, layers, shader:loadShader, pixelRatio:1.5,
    webgpu:backend==="WebGPU", webgl:backend==="WebGL 2", appearance:()=>"light",
    adaptiveMaterial, opaque:()=>test.opaque,
    onState(state) { test.state = state; test.frames++; },
  });
}

function luminance(rgb) {
  const [r,g,b] = Array.from(rgb,byte => {
    const v = byte / 255;
    return v <= .04045 ? v / 12.92 : ((v+.055)/1.055)**2.4;
  });
  return .2126*r + .7152*g + .0722*b;
}

// Record the actual inline palette in the same task that swaps the stack.
// A next-frame screenshot alone would miss the hidden canvas interval.
async function handoff({backend,apple}) {
  const {mountSurface,materialLayer,loadShader,thicknesses} = await import("/index.mjs");
  const [art,canvas,first,second] = document.querySelector("main").children;
  for (const panel of [first,second]) {
    panel.className = "gl-material";
    panel.tabIndex = 0;
    panel.innerHTML = 'Day trip<span class="gl-material-secondary">Today</span>';
  }
  first.focus();
  const plates = thicknesses.map(name => materialLayer(first,name));
  const other = materialLayer(second,"regular");
  for (const plate of [...plates,other]) plate.protectText = true;
  let appearance = "light", high = false, draws = 0, state, changes = 0;
  const surface = mountSurface({
    art,canvas,shader:loadShader,layers:[plates[0],other],adaptiveMaterial:true,
    webgpu:backend==="WebGPU", webgl:backend==="WebGL 2",
    appearance:()=>appearance, increaseContrast:()=>high,
    paintBackdrop(el) {
      const ctx = el.getContext("2d");
      ctx.fillStyle = "black";
      ctx.fillRect(0,0,el.width,el.height);
      ctx.fillStyle = "white";
      ctx.fillRect(el.width/2,0,el.width/2,el.height);
    },
    onState(next) { state = next; draws++; },
  });
  const live = backend!=="Opaque";
  const ready = async () => {
    const count = draws, start = performance.now();
    do {
      await new Promise(requestAnimationFrame);
      if (state?.reason || performance.now()-start>10000) throw Error(JSON.stringify(state));
    } while (draws===count || (live && state.backend!==backend));
    if (canvas.hidden===live) throw Error("Unexpected visibility");
  };
  const rgb = n => `rgb(${n}, ${n}, ${n})`;
  const check = (panel,index,hidden=true) => {
    const dark = appearance==="dark";
    const face = high ? (dark?0:210)+10*index : (dark?32:222)+6*index;
    const primary = high ? (dark?255:0) : (dark?[232,233,233,234,235]:[67,69,71,72,74])[index];
    const secondary = high ? (dark?[178,181,184,187,190]:[51,54,56,58,61])[index] :
      (dark?[156,162,168,174,180]:[95,101,104,108,112])[index];
    const css = getComputedStyle(panel);
    const actual = [css.backgroundColor,css.color,getComputedStyle(panel.lastChild).color];
    if (canvas.hidden!==hidden || panel.hasAttribute("data-gl-tone") || document.activeElement!==first ||
        actual.some((value,i)=>value!==rgb([face,primary,secondary][i])))
      throw Error(JSON.stringify({backend,appearance,high,index,actual,changes}));
    changes++;
  };
  await ready();
  let renderer;
  if (apple && backend==="WebGPU") renderer = window.__glassloomAdapter();
  if (backend==="WebGL 2") {
    const gl = canvas.getContext("webgl2");
    const debug = gl.getExtension("WEBGL_debug_renderer_info");
    if (debug) renderer = gl.getParameter(debug.UNMASKED_RENDERER_WEBGL);
  }
  for (appearance of ["light","dark"]) for (high of [false,true]) {
    surface.invalidate();
    await ready();
    for (let i=0;i<plates.length;i++) {
      if (live && (first.dataset.glTone!=="dark" || second.dataset.glTone!=="light"))
        throw Error("Adaptive plates did not recover");
      surface.setLayout({layers:[plates[i],other]});
      check(first,i);
      check(second,2);
      // Reuse a cached plate twice before any animation frame can run.
      const j = (i+1)%plates.length;
      surface.setLayout({layers:[plates[j]]});
      check(first,j);
      check(second,2);
      surface.setLayout({layers:[plates[i],other]});
      check(first,i);
      await ready();
    }
    // The second plate keeps the canvas live when the first is omitted.
    plates[4].enabled = () => false;
    surface.invalidate();
    await ready();
    check(first,4,!live);
    delete plates[4].enabled;
    first.style.width = "0px";
    second.parentElement.dataset.glFit = "";
    second.inert = true;
    surface.invalidate();
    await ready();
    check(first,4,!live);
    check(second,2,!live);
    first.style.width = "";
    delete second.parentElement.dataset.glFit;
    second.inert = false;
    surface.invalidate();
    await ready();
    if (live && first.dataset.glTone!=="dark") throw Error("Re-enabled plate did not recover");
    surface.setLayout({layers:[other]});
    check(first,4);
    await ready();
    check(first,4,!live);
    surface.setLayout({layers:[plates[0],other]});
    await ready();
  }
  surface.destroy();
  check(first,0);
  check(second,2);
  return {changes,renderer};
}

async function replay(folder, backend, engine = chromium) {
  const args = backend==="WebGPU" ? ["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"] : ["--use-angle=swiftshader","--enable-unsafe-swiftshader"];
  const browser = backend==="Opaque" ? await engine.launch() :
    apple ? await launch("hardware") : await engine.launch({args});
  try {
    const page = await browser.newPage({viewport:{width:440,height:150},colorScheme:"light",contrast:"no-preference"});
    const errors = [];
    page.on("pageerror",error => errors.push(error.message));
    const files = new Set(await readdir(folder));
    await page.route("**/*",route => {
      const file = new URL(route.request().url()).pathname.slice(1);
      if (!file) return route.fulfill({body:html,contentType:"text/html"});
      if (!files.has(file)) return route.abort();
      const type = file.endsWith(".mjs") ? "text/javascript" : file.endsWith(".css") ? "text/css" : "text/plain";
      return route.fulfill({path:join(folder,file),contentType:type});
    });
    if (apple && backend==="WebGPU") await installAdapterProbe(page,"hardware");
    await page.goto("http://127.0.0.1/");
    const {changes,renderer} = await page.evaluate(handoff,{backend,apple});
    assert.equal(changes,122);
    if (apple && backend==="WebGPU") {
      assert.equal(renderer.vendor,"apple");
      assert.equal(renderer.isFallbackAdapter,false);
    }
    if (apple && backend==="WebGL 2") assert.match(renderer,/ANGLE Metal Renderer: Apple M\d/);
    assert.deepEqual(errors,[]);
    console.log(engine.name(),browser.version(),backend,changes,"material handoff checks passed");
    if (renderer) console.log(renderer);
    const {changes:delivered,interrupted,replacements} = await checkMaterialPreferences(page,backend);
    assert.deepEqual(errors,[]);
    console.log(engine.name(),backend,delivered,"browser preference changes passed including",interrupted,"interrupted paints on five plates");
    console.log(engine.name(),backend,replacements,"material replacements passed during pointer capture");
    if (backend==="Opaque") return;
    await page.reload();
    // Count real CPU canvas reads, without replacing any sampled bytes.
    await page.evaluate(() => {
      const proto = CanvasRenderingContext2D.prototype, read = proto.getImageData;
      window.reads = 0;
      proto.getImageData = function(...args) {
        window.reads++;
        return read.apply(this,args);
      };
    });
    const panels = page.locator("main > div");
    const geometry = () => panels.evaluateAll(nodes => nodes.map(el => {
      const {x,y,width,height} = el.getBoundingClientRect();
      return {x,y,width,height};
    }));
    const boxes = await geometry();
    const initial = await panels.first().evaluate(el => getComputedStyle(el).color);
    async function check(tones, {live=true, contrast=false, moved=false, pixels=false} = {}) {
      await page.waitForFunction(live => test.state?.reason || (test.frames &&
        (live ? test.state.backend : test.state.mode==="Opaque")),live);
      const state = await page.evaluate(() => test.state);
      assert.equal(state.backend,live ? backend : null,state.mode);
      const rows = await panels.evaluateAll(nodes => nodes.map(el => ({
        tone:el.getAttribute("data-gl-tone"),color:getComputedStyle(el).color,finish:el.finish,...el.shown,
      })));
      assert.deepEqual(rows.map(row=>row.tone),tones);
      const positions = await geometry();
      assert.deepEqual(positions,moved ? [...boxes].reverse() : boxes);
      const image = pixels && await sharp(await page.screenshot()).removeAlpha().raw().toBuffer({resolveWithObject:true});
      for (const [i,row] of rows.entries()) {
        assert.equal(row.live,live);
        assert.equal(row.contrast,contrast);
        assert.equal(row.dark,tones[i]==="dark");
        if (live) assert.equal(row.finish,row.dark);
        if (!row.tone) assert.equal(row.color,initial);
        if (!pixels) continue;
        // Sample the unobstructed face beside the label, inside the rim.
        const {x,y,height} = positions[i];
        const start = ((y+height/2)*image.info.width+x+26)*3;
        const face = luminance(image.data.subarray(start,start+3));
        const ink = luminance(row.color.match(/[\d.]+/g));
        const ratio = (Math.max(face,ink)+.05)/(Math.min(face,ink)+.05);
        assert.equal(ink>face,row.dark);
        assert(ratio>=4.5,backend+" "+row.tone+" text contrast "+ratio);
      }
      assert.deepEqual(errors,[]);
    }
    // Require the setter itself to schedule a frame, with no extra invalidate.
    async function change(action, arg) {
      const previous = await page.evaluate(() => test.frames);
      await page.evaluate(action,arg);
      await page.waitForFunction(n => test.frames>n,previous);
    }
    const off = [null,null], normal = ["dark","light"], flipped = ["light","dark"];
    await page.evaluate(mount,{backend});
    await check(off);
    if (apple && backend==="WebGPU") await verifyAdapter(page,"hardware");
    assert.equal(await page.evaluate(() => window.reads),0,"Disabled surfaces must not sample the artwork");
    await change(() => test.setAdaptiveMaterial(true));
    await check(normal,{pixels:true});
    const paints = await page.evaluate(() => test.paints);
    await change(() => {
      test.layers.forEach(({target},i) => target.style.translate = (i ? -180 : 180)+"px");
      test.surface.invalidateLayout();
    });
    await check(flipped,{moved:true,pixels:true});
    assert.equal(await page.evaluate(() => test.paints),paints,"Moving controls must reuse the keyed artwork");
    await change(() => {
      test.layers.forEach(({target}) => target.style.translate = "");
      test.surface.invalidateLayout();
    });
    await check(normal);
    assert.equal(await page.evaluate(() => window.reads),1,"Both panels and geometry updates share one sample grid");
    await change(() => {
      test.colors = ["white","black"];
      test.surface.invalidate();
    });
    await check(flipped,{pixels:true});
    assert.equal(await page.evaluate(() => window.reads),2,"A changed painting needs a fresh sample");
    await change(() => {
      test.hole = true;
      test.colors = ["black","black"];
      test.surface.invalidate();
    });
    await check([null,"dark"]);
    await change(() => {
      test.layers.forEach(({target},i) => target.style.translate = (i ? -180 : 180)+"px");
      test.surface.invalidateLayout();
    });
    await check(["dark",null],{moved:true});
    assert.equal(await page.evaluate(() => window.reads),3);
    await change(() => {
      test.layers.forEach(({target}) => target.style.translate = "");
      test.empty = true;
      test.colors = [...test.colors];
      test.surface.invalidate();
    });
    await check(off);
    for (let i=0;i<3;i++) {
      await change(() => test.surface.invalidateLayout());
      await check(off);
    }
    assert.equal(await page.evaluate(() => window.reads),4,"Reuse a transparent grid without keeping any plate tone");
    await change(() => {
      test.hole = test.empty = false;
      test.colors = ["white","black"];
      test.surface.invalidate();
    });
    await check(flipped,{pixels:true});
    assert.equal(await page.evaluate(() => window.reads),5);
    // The same middle gray should retain either prior tone in the
    // hysteresis band. Blue and red test linear channel weighting.
    for (const [colors,tones,clear=false] of [
      [["#595959","#595959"],flipped],
      [["#999","#777"],["light","light"]],
      [["#f00","#00f"],flipped],
      [["#00f","#f00"],normal],
      [["#595959","#595959"],normal],
      [["white","black"],flipped],
      // Clear glass has the smallest overlap. Approach both boundaries
      // from the less legible side, then keep opposite tones inside the band.
      [["#555","#5b5b5b"],normal,true],
      [["#595959","#595959"],normal,true],
      [["#5b5b5b","#555"],flipped,true],
    ]) {
      await change(({colors,clear}) => {
        test.clear=clear;
        test.colors=colors;
        test.surface.invalidate();
      },{colors,clear});
      await check(tones,{pixels:true});
    }
    await change(() => test.setAdaptiveMaterial(false,document));
    await check(off);
    await change(() => test.surface.setLayout({adaptiveMaterial:true}));
    await check(flipped);
    await change(() => test.surface.setLayout({layers:[
      {...test.layers[0],adaptiveMaterial:false},{...test.layers[1],adaptiveMaterial:true},
    ]}));
    await check([null,"dark"]);
    await change(() => test.surface.setLayout({adaptiveMaterial:false}));
    await check([null,"dark"]);
    await change(() => test.surface.setLayout({layers:test.layers,adaptiveMaterial:undefined}));
    await check(off);
    await change(() => test.setAdaptiveMaterial(true));
    await check(flipped);
    await page.evaluate(() => test.surface.destroy());
    assert.equal(await page.locator("[data-gl-tone]").count(),0);
    await page.evaluate(mount,{backend,adaptiveMaterial:false});
    await check(off);
    await page.evaluate(() => test.surface.destroy());
    await page.evaluate(mount,{backend});
    await check(normal,{pixels:true});
    await page.emulateMedia({contrast:"more"});
    await page.waitForFunction(() => test.layers.every(({target})=>target.shown.contrast));
    await check(normal,{contrast:true,pixels:true});
    await page.emulateMedia({contrast:"no-preference",forcedColors:"active"});
    await page.waitForFunction(() => test.state.mode==="Opaque");
    assert.equal(await page.locator("[data-gl-tone]").count(),0);
    await page.emulateMedia({forcedColors:"none"});
    await check(normal);
    await change(() => { test.opaque=true; test.surface.invalidate(); });
    await check(off,{live:false});
    await change(() => { test.opaque=false; test.surface.invalidate(); });
    await check(normal);
    await page.evaluate(() => test.surface.setBackdrop(null));
    await check(off,{live:false});
    // Revocation discarded the old pixels. An unkeyed replacement must
    // sample each paint even though its identity is always undefined.
    await change(() => test.surface.setBackdrop({paintBackdrop:test.source.paintBackdrop}));
    await check(normal);
    await change(() => { test.colors=["white","black"]; test.surface.invalidate(); });
    await check(flipped);
    // A lifted selection follows the dark plate, even over light artwork.
    // If the plate disappears, both the shader input and the presented ink
    // must use the host appearance on the very first frame.
    await change(() => {
      const [lens,plate] = test.layers;
      test.pairs = [];
      test.plateVisible = true;
      test.surface.setLayout({layers:[
        {...plate,enabled:()=>test.plateVisible},
        {...lens,toneSource:plate.target,present(info) {
          if (info.live) test.pairs.push([lens.target.finish,info.dark]);
        }},
      ]});
    });
    assert.deepEqual(await page.evaluate(()=>test.pairs[0]),[true,true]);
    for (const visible of [false,true,false]) {
      await change(next => {
        test.pairs.length = 0;
        test.plateVisible = next;
        test.surface.invalidateLayout();
      },visible);
      assert.deepEqual(await page.evaluate(()=>test.pairs[0]),[visible,visible]);
    }
    // A source painted later cannot change a submitted lens. Two layers
    // sharing its target can also disagree about following the artwork.
    for (const first of [false,true]) {
      await change(first => {
        const [lens,plate] = test.layers;
        test.pairs = [];
        const track = layer => {
          let submitted;
          return {...layer,material(box,scale,dark) {
            submitted = dark;
            return layer.material(box,scale,dark);
          },present({live,dark}) {
            if (live) test.pairs.push([submitted,dark]);
          }};
        };
        test.surface.setLayout({layers:[
          track({...lens,toneSource:plate.target}),
          track({...plate,adaptiveMaterial:first}),
          track({...plate,adaptiveMaterial:!first}),
        ]});
      },first);
      assert.deepEqual(await page.evaluate(()=>test.pairs.slice(0,3)),
        [[false,false],[first,first],[!first,!first]]);
    }
    await page.evaluate(() => test.surface.destroy());
    assert.equal(await page.locator("[data-gl-tone]").count(),0);
    assert.deepEqual(errors,[]);
    console.log("Chromium",browser.version(),backend,"adaptive material, geometry, contrast and restoration passed");
  } finally { await browser.close(); }
}

const work = await mkdtemp(join(tmpdir(),"glassloom-adaptive-"));
try {
  const build = fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url));
  const supplied = process.env.GLASSLOOM_WEB_PACKAGE;
  const output = supplied ? resolve(supplied) : join(work,"web");
  const versions = supplied ? (await readdir(output)).filter(f=>/^glassloom-[0-9a-f]{16}$/.test(f))
    : [execFileSync(process.execPath,[build,output],{encoding:"utf8"}).trim()];
  assert.equal(versions.length,1);
  const [version] = versions;
  console.log(version);
  if (!apple) {
    for (const engine of [chromium,firefox,webkit]) await replay(join(output,version),"Opaque",engine);
  }
  for (const backend of ["WebGPU","WebGL 2"]) await replay(join(output,version),backend);
} finally { await rm(work,{recursive:true,force:true}); }
