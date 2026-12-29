// Exercise the exported control in a page with only the package stylesheet.
import assert from "node:assert/strict";
import {mkdir,readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";
import {tabKey} from "./tab-key.mjs";

const root = process.argv[2], baseline = process.argv.includes("--baseline");
const modules = (await readdir(root)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(modules.length,1);
const save = process.argv.indexOf("--frames");
if (save>0) await mkdir(process.argv[save+1],{recursive:true});
const start = [34,126,146,255], red = [255,126,146,255];
const replacement = [10,80,50,120];
const native = (theme,file)=>readFile(new URL(
  "../../evidence/interaction/palette/swiftui/"+theme+"/"+file,import.meta.url));
const body = `<!doctype html><link rel="stylesheet" href="/layout.css">
  <style>
    html{color-scheme:light dark;background:light-dark(#e6e8ef,#101419);font:16px system-ui}
    body{margin:0}
    main{position:fixed;inset:0;margin:auto}
    #open{position:absolute;left:56px;top:428px;width:88px;height:44px}
    #open span{width:100%;padding:0}
    #sample{position:fixed;left:240px;top:200px;width:280px;height:140px;
      background:linear-gradient(to right,white 50%,black 50%)}
    #sample div{height:100%}
    #outside{position:fixed;left:4px;top:4px;min-width:44px;min-height:44px}
    #outside span{padding:0 12px}
    @media(min-height:700px){
      #open{left:calc(50% - 44px);top:46px}
      #sample{left:calc(50% - 140px);top:auto;bottom:24px}
    }
  </style>
  <div id="sample"><div></div></div><main>
    <button id="open"><span>Tint</span></button>
  </main><button id="outside"><span>Exit</span></button>`;

async function open(browser,theme,width,height) {
  const page = await browser.newPage({viewport:{width,height},colorScheme:theme,hasTouch:true});
  page.setDefaultTimeout(5000);
  await page.route("http://localhost/**",route=>{
    const path = new URL(route.request().url()).pathname;
    return path==="/" ? route.fulfill({body,contentType:"text/html"}) :
      route.fulfill({path:join(root,modules[0],path)});
  });
  await page.goto("http://localhost/");
  await page.evaluate(async value=>{
    const {mountColorPicker,mountGlassButton} = await import("/index.mjs");
    const button = document.querySelector("#open"), boundary = document.querySelector("main");
    mountGlassButton(button);
    mountGlassButton(document.querySelector("#outside"));
    const state = window.ui = {boundary,button,alpha:true,commits:[],edits:[],outside:0};
    document.querySelector("#outside").onclick = ()=>state.outside++;
    const paint = color=>document.querySelector("#sample div").style.background =
      "#"+color.map(v=>v.toString(16).padStart(2,"0")).join("");
    paint(value);
    state.picker = mountColorPicker({opener:button,label:"Tint",value,boundary,
      supportsOpacity:()=>state.alpha,
      onChange(color) {
        paint(color);
        state.edits.push(color);
        state.intercept?.();
      },
      onCommit(color) { state.commits.push(color); },
    });
    state.panel = document.querySelector("dialog");
    state.inputs = [...state.panel.querySelectorAll("input")];
  },start);
  return page;
}

// Compare the same 30×20 regions of the SwiftUI and Web screenshots,
// on the white and black halves of the swatch respectively.
async function compare([native,web]) {
  async function pixels(png) {
    const image = new Image();
    image.src = "data:image/png;base64,"+png;
    await image.decode();
    const canvas = document.createElement("canvas");
    if (image.width!==760 || image.height!==540) throw Error("Expected 760×540 at 1×");
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext("2d");
    context.drawImage(image,0,0);
    return [295,435].map(x=>context.getImageData(x,260,30,20).data);
  }
  const left = await pixels(native), right = await pixels(web);
  return left.map((block,i)=>Math.max(...Array.from(block,(byte,j)=>Math.abs(byte-right[i][j]))));
}

async function desktop(browser,info) {
  const page = await open(browser,info.theme,760,540);
  const dialog = page.getByRole("dialog",{name:"Tint"}), button = page.locator("#open");
  const frames = JSON.parse(await native(info.theme,"frames.json"));
  assert.deepEqual(JSON.parse(await native(info.theme,"color.json")),{opacity:true,panel:true});
  const errors = {};
  async function compareStep(step) {
    const reference = frames.find(row=>row.step===step);
    const color = reference.rgba.map(v=>Math.round(255*v));
    const current = await page.evaluate(()=>ui.edits.at(-1) ?? ui.picker.value);
    assert.deepEqual(current,color);
    errors[step] = await page.evaluate(compare,[(await native(info.theme,step+".png")).toString("base64"),
      (await page.screenshot()).toString("base64")]);
    assert(Math.max(...errors[step])<=1,JSON.stringify(errors));
  }
  await compareStep("start");
  await button.click();
  const key = k=>page.keyboard.press(k);
  await key("End");
  await compareStep("red");
  const tab = await tabKey(page);
  for (const name of ["Green","Blue","Opacity"]) {
    await key(tab);
    assert.equal(await page.evaluate(()=>document.activeElement.getAttribute("aria-label")),name);
  }
  await dialog.getByRole("slider",{name:"Opacity"}).fill("128");
  await compareStep("half");
  await key("Home");
  await compareStep("clear");
  await key("Escape");
  await dialog.waitFor({state:"hidden"});
  assert.deepEqual(await page.evaluate(()=>[ui.edits.at(-1),ui.picker.value,document.activeElement===ui.button]),[start,start,true]);

  // Force a new session synchronously as native close returns focus.
  const reopen = ()=>button.evaluate(el=>el.addEventListener("focus",()=>ui.picker.open(),{once:true}));
  await button.click();
  await key("End");
  await reopen();
  await page.evaluate(()=>ui.picker.cancel());
  const rolledBack = await page.evaluate(()=>[ui.edits.at(-1),ui.inputs[0].valueAsNumber,ui.panel.open]);
  assert.deepEqual(rolledBack,[baseline?red:start,start[0],true]);
  await key("End");
  await reopen();
  await dialog.getByRole("button",{name:"Done"}).click();
  const saved = baseline ? start : red;
  assert.deepEqual(await page.evaluate(()=>[ui.picker.value,ui.commits,ui.inputs[0].valueAsNumber,ui.panel.open]),
    [saved,[saved],saved[0],true]);
  await page.evaluate(()=>ui.picker.cancel());

  // The RGB-only initial preview can itself cause a host replacement.
  const replaced = await page.evaluate(next=>{
    ui.picker.setValue([20,40,60,80]);
    ui.intercept = ()=>{ ui.intercept = null; ui.picker.setValue(next); };
    ui.alpha = false;
    ui.picker.open();
    return [ui.panel.open,ui.picker.value];
  },replacement);
  assert.deepEqual(replaced,[baseline,replacement]);
  await page.evaluate(()=>{ ui.picker.cancel(); ui.picker.open(); });
  assert.equal(await dialog.getByRole("slider").count(),3);
  await dialog.getByRole("button",{name:"Cancel"}).click();
  assert.deepEqual(await page.evaluate(()=>[ui.edits.at(-1),ui.picker.value]),[replacement,replacement]);
  await button.click();
  await dialog.getByRole("button",{name:"Done"}).press("Space");
  const rgb = [...replacement.slice(0,3),255];
  assert.deepEqual(await page.evaluate(()=>[ui.picker.value,ui.commits]),[rgb,[saved,rgb]]);
  assert.deepEqual(await page.pageErrors(),[]);
  console.log(JSON.stringify({...info,mode:"desktop",errors,rollback:rolledBack[0],saved,resetClosed:!replaced[0],rgb}));
  await page.close();
}

async function mobile(browser,info,width) {
  const tablet = width===820;
  const page = await open(browser,info.theme,width,tablet?1180:874);
  if (tablet) await page.evaluate(()=>{
    document.documentElement.dir = "rtl";
    document.documentElement.style.fontSize = "200%";
    ui.boundary.style.width = "264px";
  });
  const dialog = page.getByRole("dialog",{name:"Tint"});
  await page.locator("#open").tap();
  await page.waitForFunction(()=>ui.panel.open && !ui.panel.getAnimations().length);
  const layout = await page.evaluate(async ()=>{
    const controls = [...ui.inputs,...ui.panel.querySelectorAll("button")];
    const frame = ()=>new Promise(requestAnimationFrame);
    for (let i=0;i<3;i++) await frame();
    let idleWrites = 0;
    const observer = new MutationObserver(list=>idleWrites+=list.length);
    observer.observe(ui.panel,{attributes:true,characterData:true,childList:true,subtree:true});
    for (let i=0;i<12;i++) await frame();
    observer.disconnect();
    return {sliders:ui.panel.querySelectorAll(".gl-media-slider").length,
      buttons:ui.panel.querySelectorAll(".gl-button").length,
      widths:ui.inputs.map(el=>el.offsetWidth),heights:controls.map(el=>el.offsetHeight),
      overflow:ui.panel.scrollWidth-ui.panel.clientWidth,idleWrites};
  });
  assert.equal(layout.sliders,baseline?0:4);
  assert.equal(layout.buttons,baseline?0:2);
  if (!baseline) {
    assert.equal(layout.idleWrites,0);
    assert.equal(layout.overflow,0);
    assert(Math.min(...layout.heights)>=44 && Math.min(...layout.widths)>=200,JSON.stringify(layout));
    assert(await dialog.getByRole("button").evaluateAll(group=>group.every(el=>el.offsetWidth>=44)));
  }
  if (save>0 && info.engine==="chromium")
    await page.screenshot({path:join(process.argv[save+1],width+"-"+info.theme+".png")});
  if (info.engine==="chromium" && !baseline) {
    const session = await page.context().newCDPSession(page);
    const {nodes} = await session.send("Accessibility.getFullAXTree");
    const sliders = nodes.filter(n=>n.role.value==="slider");
    assert.deepEqual(sliders.map(n=>n.name.value),["Red","Green","Blue","Opacity"]);
    assert.deepEqual(sliders.map(n=>n.value.value),start);
    assert.deepEqual(sliders.map(n=>n.properties.find(p=>p.name==="valuemax").value.value),start.map(()=>255));
    assert.deepEqual(await page.evaluate(()=>ui.inputs.map(n=>n.getAttribute("aria-valuetext"))),start.map(n=>n+" of 255"));
    await session.detach();
  }
  if (!baseline) await interactions(page,dialog,info,tablet);
  assert.deepEqual(await page.pageErrors(),[]);
  console.log(JSON.stringify({...info,mode:tablet?"tablet-rtl-200":"phone",layout}));
  await page.close();
}

async function interactions(page,dialog,info,rtl) {
  const state = ()=>page.evaluate(()=>[ui.edits.at(-1),ui.picker.value,ui.commits.length]);
  const box = await dialog.getByRole("slider",{name:"Red"}).boundingBox();
  const x = fraction=>box.x+box.width*(rtl?1-fraction:fraction);
  const y = box.y+box.height/2;
  const mouse = at=>page.mouse.move(x(at),y);
  await mouse(.5);
  await page.mouse.down();
  await mouse(1.04);
  assert.deepEqual(await state(),[red,start,0]);
  await mouse(-.04);
  await page.mouse.up();
  assert.deepEqual(await state(),[[0,126,146,255],start,0]);
  if (info.engine==="chromium") {
    await withTouch(page,async touch=>{
      await touch.start(x(.06),y);
      await touch.move(x(.96),y);
      await page.waitForFunction(()=>ui.edits.at(-1)[0]>200 && ui.panel.querySelector(".gl-media-thumb").hasAttribute("data-lift"));
      await touch.move(x(.4),y);
      await touch.cancel();
      assert.deepEqual(await state(),[[0,126,146,255],start,0]);
      await touch.start(x(.06),y);
      await touch.move(x(.9),y);
      await page.waitForFunction(()=>ui.edits.at(-1)[0]>190);
      const count = await page.evaluate(next=>{ui.picker.setValue(next);return ui.edits.length;},replacement);
      await touch.lift();
      await page.waitForFunction(()=>!ui.panel.open);
      assert.deepEqual(await page.evaluate(()=>[ui.picker.value,ui.edits.length]),[replacement,count]);
    });
    await page.locator("#open").tap();
    await page.waitForFunction(()=>ui.panel.open && !ui.panel.getAnimations().length);
  }
  const saved = info.engine==="chromium"?replacement:start;
  await dialog.getByRole("slider",{name:"Red"}).press("End");
  await page.touchscreen.tap(25,25);
  await dialog.waitFor({state:"hidden"});
  assert.deepEqual(await state(),[saved,saved,0]);
  assert.equal(await page.evaluate(()=>ui.outside),0);
  await page.locator("#open").tap();
  await page.waitForFunction(()=>ui.panel.open && !ui.panel.getAnimations().length);
  if (info.engine==="chromium") {
    const done = await dialog.getByRole("button",{name:"Done"}).boundingBox();
    await withTouch(page,async touch=>{
      await touch.start(done.x+done.width/2,done.y+done.height/2);
      await page.waitForFunction(()=>+ui.panel.querySelector("button:last-child span").style.getPropertyValue("--gl-scale")>1.03);
      await touch.cancel();
    });
    assert.equal(await dialog.isVisible(),true);
  }
  // Replacing a held keyboard action revokes its pending Space release.
  await dialog.getByRole("button",{name:"Done"}).focus();
  await page.keyboard.down("Space");
  await page.evaluate(()=>{
    ui.picker.cancel();
    ui.picker.open();
    ui.panel.querySelector("button:last-child").focus();
  });
  await page.keyboard.up("Space");
  assert.deepEqual(await page.evaluate(()=>[ui.panel.open,ui.commits.length]),[true,0]);
  await page.evaluate(()=>ui.picker.cancel());

  await page.emulateMedia({reducedMotion:"reduce"});
  await page.locator("#open").tap();
  assert.equal(await page.evaluate(()=>ui.panel.getAnimations().length),0);
  await dialog.getByRole("slider",{name:"Blue"}).press("ArrowUp");
  await page.evaluate(()=>ui.button.hidden = true);
  await dialog.waitFor({state:"hidden"});
  assert.deepEqual(await state(),[saved,saved,0]);
  await page.evaluate(()=>ui.picker.destroy());
  assert.equal(await page.locator("dialog").count(),0);
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const theme of ["light","dark"]) {
      const info = {engine:engine.name(),version:browser.version(),module:modules[0],theme};
      await desktop(browser,info);
      for (const width of [402,820]) await mobile(browser,info,width);
    }
  } finally { await browser.close(); }
}
