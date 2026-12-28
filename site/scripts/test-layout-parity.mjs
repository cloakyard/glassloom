// Compare measured SwiftUI stack poses, clipping and live focus through reflow.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile, writeFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium, webkit, firefox} from "playwright";
import sharp from "sharp";
import {boxes, compareStacks} from "./test-layout.mjs";
import {tabKey} from "./tab-key.mjs";

const root = new URL("../../",import.meta.url);
const read = path => readFile(new URL(path,root),"utf8");
const native = JSON.parse(await read("evidence/verification/layout/native-switches.json"));
const fields = JSON.parse(await read("evidence/verification/layout/native-fields.json"));
const reference = JSON.parse(await read("evidence/verification/layout/metal/results.json"));
const original = JSON.parse(await read("evidence/interaction/stacks/results.json"));
for (const theme of ["light","dark"]) {
  // The existing mask grader uses the earlier Apple images as its baseline.
  for (const key of ["states","hits"]) {
    assert.deepEqual(reference[theme].swiftui[key],original[theme].swiftui[key]);
  }
}
const url = new URL("/showcase/layout/",process.env.SITE_URL || "http://127.0.0.1:4321");
const os = process.platform==="darwin" ? execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim() : process.platform;
const report = {os,scale:2,reference:native.os,engines:{}};

// Match StackPanel.swift. Keep the Web switch's full 63 × 44 hit area
// centered on the smaller native allocation. Empty spacers and dividers
// must not add focus stops or text to either row.
const layout = await read("ports/web/layout.css");
const panel = editors => `<!doctype html><style>
  ${layout}
  :root { color-scheme: light dark; font:13px system-ui }
  body { margin:0; width:520px; height:352px; display:grid; place-items:center }
  canvas { position:absolute; inset:0; width:520px; height:352px; pointer-events:none }
  main { width:336px; height:136px; border-radius:24px }
  .gl-column { width:288px; gap:16px }
  .gl-row { width:100%; height:24px }
  .gl-spacer { min-inline-size:16px }
  input[type=text] { box-sizing:border-box; width:168px; height:24px }
  .allocation { width:54px; height:24px }
</style><canvas aria-hidden="true"></canvas><canvas hidden aria-hidden="true"></canvas>
<main class="gl-layers"><div class="gl-column">
${(editors ? ["Name","City"] : ["Show previews","Play sounds"]).map((name,i)=>`
<div class="gl-row"><span aria-hidden="true">${name}</span><span class="gl-spacer"></span>
${editors ? `<input type="text" aria-label="Enter ${name.toLowerCase()}" placeholder="Enter ${name.toLowerCase()}">` :
`<div class="gl-layers allocation"><span><input aria-label="${name}" type="checkbox" role="switch" ${i?"":"checked"}></span></div>`}</div>`
).join('<span class="gl-divider"></span>')}
</div></main>`;
const bundle = await build({write:false,bundle:true,loader:{".wgsl":"text"},stdin:{
  resolveDir:fileURLToPath(root),contents:`
  import {mountSurface,shapeLayer} from "./ports/web/surface.mjs";
  import {mountSwitch} from "./ports/web/switch.mjs";
  import shader from "./shaders/glass.wgsl";
  const [art,canvas] = document.querySelectorAll("canvas");
  let surface;
  const controls = [...document.querySelectorAll("input[type=checkbox]")].map(input =>
    mountSwitch(input,{invalidate:()=>surface?.invalidate()}));
  surface = mountSurface({art,canvas,shader,webgpu:false,
    layers:[shapeLayer(document.querySelector("main"),()=>({strength:.5})),...controls.flatMap(c=>c.layers)],
    paintBackdrop(canvas) {
      const ctx = canvas.getContext("2d");
      ctx.fillStyle="#205978";
      ctx.fillRect(0,0,canvas.width,canvas.height);
      const scale = canvas.width/520;
      ctx.beginPath();
      ctx.arc(155*scale,105*scale,165*scale,0,Math.PI*2);
      ctx.fillStyle="#348f98";
      ctx.fill();
    },onState({backend}) { document.body.dataset.backend=backend; }
  });
`}});

async function checkPanel(page, reference) {
  const editors=reference.fields;
  const fixture = new URL("/stack-panel?fields="+editors,url).href;
  await page.route(fixture,route=>route.fulfill({body:panel(editors),contentType:"text/html"}));
  await page.goto(fixture);
  await page.addScriptTag({content:bundle.outputFiles[0].text});
  await page.locator('body[data-backend="WebGL 2"]').waitFor();
  const role=editors ? "textbox":"switch";
  const controls=page.getByRole(role);
  const steps = [];
  const keys={"type-first":"a",tab:"Tab","type-second":"b",backtab:"Shift+Tab"};
  // Mac Keyboard Navigation was off. Compare focus using the text fields.
  const trace=editors ? reference.states : reference.states.slice(0,3);
  assert.deepEqual(trace.map(st=>st.step),editors ?
    ["initial","focus-first","type-first","tab","type-second","backtab"] : ["initial","press-0","press-1"]);
  for (const {step,controls:expected,appFocus} of trace) {
    // Dispatch default activation without moving focus, as AXPress does.
    if (step.startsWith("press-")) await controls.nth(Number(step.at(-1))).evaluate(el=>el.click());
    else if (step==="focus-first") await controls.first().focus();
    else if (step!=="initial") await page.keyboard.press(keys[step]);
    const state = await controls.evaluateAll(inputs=>inputs.map(el=>{
      const b=el.getBoundingClientRect();
      return {center:[b.x+b.width/2,b.y+b.height/2],focused:document.activeElement===el,
        value:el.type==="text" ? el.value : String(Number(el.checked)),enabled:!el.disabled};
    }));
    assert.equal(state.length,2);
    const snapshot = await page.locator("main").ariaSnapshot();
    for (const [i,{name,enabled,focused,value,bounds:[x,y,w,h]}] of expected.entries()) {
      assert.equal(await page.getByRole(role,{name,exact:true}).count(),1);
      assert(snapshot.includes(role+' "'+name+'"'),snapshot);
      if (!editors) assert.equal(await controls.nth(i).isChecked(),value==="1");
      assert.deepEqual(state[i],{center:[x+w/2,y+h/2],focused,enabled,value},step+" "+name);
    }
    assert.equal(state.findIndex(el=>el.focused),appFocus);
    steps.push({step,focus:appFocus,values:state.map(el=>el.value)});
  }
  return steps;
}

function luminance(bytes) {
  const [r,g,b]=Array.from(bytes,v=>v<=10 ? v/3294.6 : ((v/255+.055)/1.055)**2.4);
  return .2126*r+.7152*g+.0722*b;
}

async function keyboard(page,tab) {
  const pin=await page.addStyleTag({content:".viewport:has(> #stacks) {position:fixed; right:0; top:0; z-index:1}"});
  const layers=page.locator("#stacks .clipped");
  const group=await layers.ariaSnapshot();
  const names=["Coral","Blue","Mint"];
  const stops=[];
  await page.locator("#stacks").evaluate(el=>el.parentElement.focus());
  for (const [i,name] of names.entries()) {
    await page.keyboard.press(tab);
    const button=layers.getByRole("button",{name});
    assert(group.includes('button "' + name + '"'));
    assert(await button.evaluate(el=>el===document.activeElement && el.matches(":focus-visible")));
    await page.keyboard.press("Space");
    assert.equal(await page.locator("#hit").textContent(),name+" pressed");
    // The visible outline is clipped on the first two buttons. Read an
    // exposed stroke and its adjacent face in the compositor screenshot.
    // Firefox may change the fractional page scroll offset on focus.
    await page.evaluate(()=>scrollTo({top:0,behavior:"instant"}));
    const {x,y}=await layers.boundingBox();
    const clip={x:Math.round(x),y:Math.round(y),width:80,height:72};
    const {data,info}=await sharp(await page.screenshot({clip})).removeAlpha().raw().toBuffer({resolveWithObject:true});
    assert.deepEqual([info.width,info.height],[160,144]);
    const at=([x,y])=>luminance(data.subarray((y*2*info.width+x*2)*3,(y*2*info.width+x*2)*3+3));
    const a=at([[9,22],[20,11],[32,36]][i]), b=at([[9,28],[26,11],[37,36]][i]);
    const ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    assert(ratio>=3,name+" focus contrast "+ratio);
    stops.push({name,contrast:Number(ratio.toFixed(2))});
  }
  await pin.evaluate(el=>el.remove());
  return stops;
}

// These layout primitives have no implicit animation. A proposal change
// should take effect on the next frame and remain stable through reversal.
async function reflow(page,theme) {
  const frame=page.locator("#stacks");
  const states=reference[theme].swiftui.states;
  const button=frame.getByRole("button",{name:"Mint"});
  await button.focus();
  const actual=[];
  for (const reducedMotion of ["no-preference","reduce"]) {
    await page.emulateMedia({reducedMotion});
    for (const state of ["compact","restored"]) {
      await page.locator("#compact").evaluate(el=>el.click());
      const expected=Object.fromEntries(Object.entries(states[state].tiles).map(([name,t])=>[name,t.bounds]));
      for (let i=0;i<3;i++) {
        await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(resolve)));
        assert.deepEqual(await boxes(frame),expected,state);
        assert(await button.evaluate(el=>document.activeElement===el));
      }
      actual.push({reducedMotion,state,matched:3,focus:"Mint"});
    }
  }
  await page.emulateMedia({reducedMotion:"no-preference"});
  return actual;
}

for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const run=report.engines[engine.name()]={version:browser.version()};
    for (const colorScheme of ["light","dark"]) {
      const page=await browser.newPage({viewport:{width:1240,height:960},deviceScaleFactor:2,colorScheme});
      page.setDefaultTimeout(12000);
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
      await page.goto(url.href);
      await page.locator("#stacks").evaluate(el=>el.scrollIntoView({block:"center"}));
      await page.locator('#stacks .backdrop[data-mode^="WebGL 2"]').waitFor();
      const tab=await tabKey(page);
      const outlines=await keyboard(page,tab);
      const motion=await reflow(page,colorScheme);
      await page.locator("#compact").focus();
      const geometry=await compareStacks(page,colorScheme);
      const switches=await checkPanel(page,native);
      const typing=await checkPanel(page,fields);
      assert.deepEqual(errors,[]);
      run[colorScheme]={...geometry,tab,outlines,motion,switches,typing};
      console.log(engine.name(),colorScheme,geometry.score,outlines);
      await page.close();
    }
  } finally { await browser.close(); }
}
if (process.argv.includes("--write")) {
  await writeFile(new URL("evidence/verification/web-layout/results.json",root),JSON.stringify(report,null,2)+"\n");
}
