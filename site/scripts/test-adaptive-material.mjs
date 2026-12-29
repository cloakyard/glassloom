// Exercise the packaged surface and CSS in a real document, including the
// composited pixels below the ink. No dev server or saved captures required.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readdir, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";
import sharp from "sharp";

const html = `<!doctype html><link rel="stylesheet" href="/layout.css">
<style>
  body { color: rgb(92, 43, 156) }
  main { position: absolute; left: 37px; top: 23px; width: 360px; height: 96px }
  canvas { position: absolute; inset: 0; width: 100%; height: 100% }
  main > div { position: absolute; top: 20px; left: 18px; width: 144px; height: 56px;
    display: grid; place-items: center; border-radius: 28px; font: 16px/20px system-ui }
  main > div:last-child { left: 198px }
</style><main><canvas></canvas><canvas hidden></canvas><div>North</div><div>South</div></main>`;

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

async function replay(folder, backend) {
  const args = backend==="WebGPU" ? ["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"] : ["--use-angle=swiftshader","--enable-unsafe-swiftshader"];
  const browser = await chromium.launch({args});
  try {
    const page = await browser.newPage({viewport:{width:440,height:150},colorScheme:"light"});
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
    await page.goto("http://127.0.0.1/");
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
    await page.evaluate(() => test.surface.destroy());
    assert.equal(await page.locator("[data-gl-tone]").count(),0);
    assert.deepEqual(errors,[]);
    console.log("Chromium",browser.version(),backend,"adaptive material, geometry, contrast and restoration passed");
  } finally { await browser.close(); }
}

const work = await mkdtemp(join(tmpdir(),"glassloom-adaptive-"));
try {
  const build = fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url));
  const output = join(work,"web");
  const version = execFileSync(process.execPath,[build,output],{encoding:"utf8"}).trim();
  for (const backend of ["WebGPU","WebGL 2"]) await replay(join(output,version),backend);
} finally { await rm(work,{recursive:true,force:true}); }
