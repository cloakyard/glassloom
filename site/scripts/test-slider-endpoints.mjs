// Run node site/scripts/test-slider-endpoints.mjs from the checkout.
// Use the shipped module and stylesheet, the timeline colors and a real
// Chromium touch stream. Leave thumb size, motion and pickup at defaults.
import assert from "node:assert/strict";
import {setTimeout as delay} from "node:timers/promises";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";
import sharp from "sharp";
import {quiet,withTouch} from "./inspect/contact.mjs";
import {build,sources} from "./inspect/package.mjs";

const html = `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/layout.css">
<style>
  :root { color-scheme:light dark; background:light-dark(white, black); }
  body { margin:0; }
  .timeline { margin:120px auto; width:280px; color:light-dark(#0088ff, #0091ff);
    --gl-media-track:light-dark(#00000019, #ffffff19); }
</style>
<div class="timeline"><input aria-label="Level" type="range" min="0" max="1" step=".25" value="0"></div>`;

async function fixture(direction) {
  const {mountMediaSlider} = await import("/index.mjs");
  document.documentElement.dir = direction;
  const field = document.querySelector("input");
  const edits = [], inputs = [], changes = [], pointers = [];
  for (const name of ["pointerdown","pointermove","pointercancel","pointerup"]) {
    document.addEventListener(name,e=>pointers.push(e.isTrusted && e.pointerType==="touch" ? name : "untrusted"),true);
  }
  field.oninput = ()=>inputs.push(field.valueAsNumber);
  field.onchange = ()=>changes.push(field.valueAsNumber);
  const {rail,thumb} = mountMediaSlider(field,{
    onBegin:()=>edits.push("begin"),onEnd:()=>edits.push("end"),onCancel:()=>edits.push("cancel")
  });
  return () => {
    const {x,y,width,height} = field.getBoundingClientRect();
    function box(el) {
      const rect = el.getBoundingClientRect();
      return [rect.x-x,rect.y-y,rect.width,rect.height];
    }
    return {field:{x,y,width,height},coarse:matchMedia("(any-pointer:coarse)").matches,
      value:field.valueAsNumber,rail:box(rail),thumb:box(thumb),lift:thumb.hasAttribute("data-lift"),
      edits,inputs,changes,pointers};
  };
}

async function pixels(page,clip,scale,dark,full,left) {
  // Include the outside edge too, so the viewport of the capture cannot
  // hide subpixel rounding that paints past the end of the field.
  const png = await page.screenshot({clip:{...clip,x:clip.x-4,width:clip.width+8}});
  const {data,info} = await sharp(png).removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.deepEqual([info.width,info.height],[288*scale,44*scale]);
  const pixel = (x,y=22)=>{
    const offset = (Math.floor(y*scale)*info.width+Math.floor((x+4)*scale))*3;
    return [...data.subarray(offset,offset+3)];
  };
  const expected = full ? [0,dark ? 145 : 136,255] : Array(3).fill(dark ? 25 : 230);
  // Mirror the *device pixel* index so both rail ends sample the same
  // distance inside the rounded edge even at an even scale.
  const near = distance=>{
    const i = Math.floor(distance*scale);
    return pixel(((left ? i : 280*scale-1-i)+.5)/scale);
  };
  const colors = {cap:near(18.5),edge:near(37.5),firstRail:near(38.5),exposed:near(48),center:pixel(140),
    opposite:near(261.5),end:near(278.5),rim:near(280-.5/scale)};
  assert.deepEqual(colors.cap,[255,255,255]);
  for (const sample of [colors.exposed,colors.center,colors.opposite,colors.end]) {
    assert(sample.every((v,i)=>Math.abs(v-expected[i])<=1),JSON.stringify(colors));
  }
  // At the first exposed rail the cap casts a small shadow.
  assert(colors.firstRail.every((v,i)=>Math.abs(v-expected[i])<=18),JSON.stringify(colors));
  // The outermost pixel may be antialiased. The track still reaches it.
  assert(colors.rim.some(v=>Math.abs(v-(dark ? 0 : 255))>10),JSON.stringify(colors));
  const rows = Array.from({length:44*scale},(_,i)=>i)
    .filter(i=>pixel(140,i/scale).some(v=>v!==(dark ? 0 : 255)));
  assert.equal(rows.length,6*scale);
  assert.equal(rows[0],19*scale);
  // White on black provides contrast for an independent optical measure.
  // Scan the cap through its center at the half-white coverage threshold.
  if (!dark) return {colors};
  const xs = Array.from({length:info.width},(_,i)=>i-4*scale)
    .filter(i=>Math.min(...pixel((i+.5)/scale))>=128);
  const ys = Array.from({length:info.height},(_,i)=>i)
    .filter(i=>Math.min(...pixel(left ? 18.5 : 261.5,(i+.5)/scale))>=128);
  const optical = {x:xs[0]/scale,y:ys[0]/scale,width:xs.length/scale,height:ys.length/scale,
    center:(xs[0]+xs.at(-1)+1)/(2*scale)};
  assert.equal(xs.at(-1)-xs[0]+1,xs.length);
  assert.equal(ys.at(-1)-ys[0]+1,ys.length);
  assert.deepEqual(optical,{x:left ? 0 : 243,y:10,width:37,height:24,center:left ? 18.5 : 261.5});
  return {colors,optical};
}

async function replay(page,viewport,scale,colorScheme,direction) {
  await page.goto("http://localhost/");
  const handle = await page.evaluateHandle(fixture,direction);
  const read = ()=>handle.evaluate(fn=>fn());
  const initial = await read();
  const {field} = initial;
  assert(initial.coarse);
  assert.deepEqual(field,{x:(viewport.width-280)/2,y:120,width:280,height:44});
  const center = value=>18.5+243*(direction==="rtl" ? 1-value : value);
  const check = (state,value,held)=>{
    assert.equal(state.value,value);
    assert.deepEqual(state.field,field);
    assert.deepEqual(state.rail,[0,19,280,6]);
    const width = held ? 57 : 37, height = held ? 37 : 24;
    assert.deepEqual(state.thumb,[center(value)-width/2,22-height/2,width,height]);
    assert.equal(state.lift,held);
  };
  const records = [], strokes = [];
  async function rest(state,value) {
    check(state,value,false);
    const measured = await pixels(page,field,scale,colorScheme==="dark",value===1,center(value)<140);
    records.push({value,thumb:state.thumb,...measured});
  }
  await rest(initial,0);
  const values = [];
  for (const end of [1,0]) {
    await withTouch(page,async touch=>{
      await touch.start(field.x+center(1-end),field.y+22);
      await delay(500);
      const held = await quiet(page,read);
      check(held,1-end,true);
      for (let step=1;step<=4;step++) {
        const value = end ? step/4 : 1-step/4;
        values.push(value);
        await touch.move(field.x+center(value),field.y+22);
        await delay(32);
      }
      await delay(500);
      const dragged = await quiet(page,read);
      check(dragged,end,true);
      assert.deepEqual(dragged.changes,end ? [] : [1]);
      assert.deepEqual(dragged.inputs,values);
      strokes.push({from:held.value,to:dragged.value,held:held.thumb,dragged:dragged.thumb});
      await touch.lift();
    });
    const released = await quiet(page,read,p=>!p.lift && p.thumb[2]===37);
    await rest(released,end);
    assert.deepEqual(released.inputs,values);
    assert.deepEqual(released.changes,end ? [1] : [1,0]);
    assert.deepEqual(released.edits,end ? ["begin","end"] : ["begin","end","begin","end"]);
    assert.deepEqual(released.pointers.filter(p=>p!=="pointermove"),
      end ? ["pointerdown","pointerup"] : ["pointerdown","pointerup","pointerdown","pointerup"]);
  }
  const {inputs,changes,edits,rail} = await read();
  return {viewport,scale,colorScheme,direction,rail,records,strokes,inputs,changes,edits};
}

const bundle = await build(await sources(fileURLToPath(new URL("../../",import.meta.url))));
const browser = await chromium.launch({headless:true});
try {
  const runs = [];
  for (const [width,height,scale] of [[402,874,3],[820,1180,2]]) {
    const viewport = {width,height};
    for (const colorScheme of ["light","dark"]) {
      const page = await browser.newPage({viewport,deviceScaleFactor:scale,hasTouch:true,colorScheme});
      await page.route("http://localhost/**",route=>{
        const name = new URL(route.request().url()).pathname.slice(1);
        if (!name) return route.fulfill({contentType:"text/html",body:html});
        return route.fulfill({contentType:name.endsWith(".css") ? "text/css" : "text/javascript",
          body:bundle.files.get(bundle.version+"/"+name)});
      });
      for (const direction of ["ltr","rtl"]) {
        runs.push(await replay(page,viewport,scale,colorScheme,direction));
      }
      await page.close();
    }
  }
  console.log(JSON.stringify({module:bundle.version,chromium:browser.version(),runs},null,2));
} finally { await browser.close(); }
