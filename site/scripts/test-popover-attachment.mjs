// Run against an extracted package. Record real top-layer paint at the
// native scales, separately from pointer layout and frame-count probes.
import assert from "node:assert/strict";
import {mkdir,readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
const save = process.argv.indexOf("--frames");
if (save>0) await mkdir(process.argv[save+1],{recursive:true});
const modules = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(modules.length,1);
const reference = path=>readFile(new URL("../../evidence/"+path,import.meta.url));
const fixtures = [
  {device:"iPhone",width:402,height:874,dpr:3,base:1540,y:526},
  {device:"iPad",width:820,height:1180,dpr:2,base:1317,y:672},
];
const body = `<!doctype html><link rel="stylesheet" href="/layout.css">
  <style>
    html{color-scheme:light dark;background:light-dark(white,black);font:17px system-ui}
    body{margin:0} main{position:fixed;inset:0}
    #trigger{position:fixed;transform:translateX(-50%)}
    #trigger span{width:100%;padding:0;min-height:inherit}
    #outside{position:fixed;left:8px;top:8px}
    dialog.gl-popover{width:108px;height:68px;padding:0}
    #detail{width:100%;height:100%;border-radius:inherit;color:light-dark(#007aff,#449bff)}
    #detail span{background:none;box-shadow:none;padding:0}
  </style>
  <main></main>
  <button id="outside"><span>Outside</span></button>
  <button id="trigger"><span>Choose detail</span></button>
  <dialog aria-label="Details"><button id="detail"><span>Show hills</span></button></dialog>`;

async function setup({x,y,pointer}) {
  const {mountGlassButton,mountPopover} = await import("/index.mjs");
  const opener = document.querySelector("#trigger"), dialog = document.querySelector("dialog");
  const boundary = document.querySelector("main"), initial = document.querySelector("#detail");
  const fallbackFocus = document.querySelector("#outside");
  Object.assign(opener.style,{left:x+"px",top:y+"px",width:pointer?"88px":"148px",minHeight:pointer?"36px":"44px"});
  if (pointer) {
    opener.firstElementChild.textContent = "Details";
    Object.assign(dialog.style,{width:"264px",height:"216px"});
  }
  for (const button of document.querySelectorAll("button")) mountGlassButton(button);
  const state = window.ui = {opener,dialog,boundary,outside:0,reads:0,closed:[],edge:pointer?"bottom":"top"};
  for (const node of [opener,dialog,boundary]) {
    const get = node.getBoundingClientRect.bind(node);
    node.getBoundingClientRect = ()=>{ state.reads++; return get(); };
  }
  fallbackFocus.onclick = ()=>state.outside++;
  state.mount = options=>{
    state.control?.destroy();
    state.control = mountPopover({opener,dialog,initial,boundary,fallbackFocus,edge:()=>state.edge,
      onShow(){
        // Freeze before the first paint to inspect exactly the same times.
        const animation = state.animation = dialog.getAnimations()[0];
        if (animation) { animation.pause(); animation.currentTime = 0; }
      },onClose:reason=>state.closed.push(reason),...options});
  };
  state.mount();
}
const wait = (page,count=4)=>page.evaluate(async count=>{
  while (count--) await new Promise(requestAnimationFrame);
},count);

async function open(browser,{width,height,dpr=1},colorScheme) {
  const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:dpr,hasTouch:true,colorScheme});
  page.setDefaultTimeout(3000);
  await page.route("http://localhost/**",route=>{
    const path = new URL(route.request().url()).pathname;
    return path==="/" ? route.fulfill({body,contentType:"text/html"}) :
      route.fulfill({path:join(folder,modules[0],path)});
  });
  await page.goto("http://localhost/");
  return page;
}

// Compare only the 40 x 13 pt region from the panel edge to the button.
// Decode both sources in the same renderer to avoid color-space mismatch.
async function measure({web,native,dpr,x,base,dark}) {
  async function strip(src,cx,top) {
    const image = new Image();
    image.src = "data:image/png;base64,"+src;
    await image.decode();
    const canvas = document.createElement("canvas"), ctx = canvas.getContext("2d");
    const w = canvas.width = 40*dpr, h = canvas.height = 13*dpr;
    ctx.drawImage(image,cx-w/2,top,w,h,0,0,w,h);
    const rgba = ctx.getImageData(0,0,w,h).data;
    const red = rgba.filter((_,i)=>i%4===0);
    const widths = [];
    for (let row=1;row<=11;row++) {
      const start = row*dpr*w;
      widths.push(red.slice(start,start+w).filter(c=>c>20).length/dpr);
    }
    return {rgb:rgba.filter((_,i)=>i%4!==3),widths};
  }
  const a = await strip(native,x*dpr,base), b = await strip(web,90*dpr,92*dpr);
  const round = n=>Math.round(n*100)/100;
  const mae = values=>round(values.reduce((s,v)=>s+Math.abs(v),0)/values.length);
  return {rgbMAE:mae(Array.from(b.rgb,(v,i)=>v-a.rgb[i])),...(dark && {
    widths:b.widths.map(round),native:a.widths.map(round),widthMAE:mae(b.widths.map((v,i)=>v-a.widths[i]))})};
}

async function touch(browser,info,fixture,theme) {
  const {width,y,device,base,dpr} = fixture, x = width/2;
  const page = await open(browser,fixture,theme);
  await page.evaluate(setup,{x,y});
  const tap = ()=>page.touchscreen.tap(x,y+20);
  await tap();
  assert.equal(await page.getByRole("dialog",{name:"Details"}).count(),1);
  const motion = await page.evaluate(()=>{
    const {animation:a,dialog,opener} = ui;
    if (!a) return null;
    const duration = a.effect.getTiming().duration;
    const samples = [0,1/8,1/4,1/2,.9].map(fraction=>{
      a.currentTime = duration*fraction;
      const style = getComputedStyle(dialog);
      return [Math.round(duration*fraction),Number(style.scale),Number(style.opacity),
        dialog.getBoundingClientRect().bottom-opener.getBoundingClientRect().top];
    });
    return {duration,samples};
  });
  if (!baseline) {
    assert(motion && motion.duration>0);
    assert(motion.samples.every(([,,,gap])=>Math.abs(gap+13)<.51),JSON.stringify(motion));
    assert(motion.samples[0][1]<.96 && motion.samples.at(-1)[1]>.99);
    assert(motion.samples[0][2]===0 && motion.samples.at(-1)[2]>.99);
    assert(motion.samples.every(([,scale,opacity],i)=>!i ||
      (scale>=motion.samples[i-1][1] && opacity>=motion.samples[i-1][2])));
  }
  // Interrupt mid-reveal, then re-open immediately while the old close
  // event may still be queued. The old animation must stay cancelled.
  await page.evaluate(()=>{
    ui.previous = ui.animation;
    if (ui.animation) ui.animation.currentTime = 80;
    ui.control.dismiss();
  });
  await tap();
  const ready = await page.evaluate(()=>{
    ui.animation?.finish();
    return [ui.previous?.playState,ui.dialog.open,document.activeElement.id,
      ui.opener.getAttribute("aria-expanded"),ui.opener.getAttribute("aria-controls")===ui.dialog.id];
  });
  if (!baseline) assert.deepEqual(ready,["idle",true,"detail","true",true]);
  await wait(page);
  await page.waitForTimeout(480); // Allow the button lift to settle.
  const clip = {x:x-90,y:y-105,width:180,height:158};
  const path = save>0 ? join(process.argv[save+1],[info.engine,device,theme].join("-")+".png") : undefined;
  const web = await page.screenshot({clip,path});
  const native = await reference("verification/button-ownership/"+device+"/"+theme+"/testDialogs Detail popover.png");
  const profile = await page.evaluate(measure,{web:web.toString("base64"),native:native.toString("base64"),
    x,base,dpr,dark:theme==="dark"});
  if (!baseline) {
    assert(profile.rgbMAE<10,JSON.stringify(profile));
    if (theme==="dark") assert(profile.widthMAE<1.5);
  }
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(()=>document.activeElement.id),"detail");
  let ax;
  if (info.engine==="chromium") {
    const session = await page.context().newCDPSession(page);
    const {nodes} = await session.send("Accessibility.getFullAXTree");
    ax = nodes.filter(node=>!node.ignored && ["button","dialog"].includes(node.role.value))
      .map(node=>[node.role.value,node.name.value]);
    assert.deepEqual(ax,[["dialog","Details"],["button","Show hills"]]);
    await session.detach();
    await withTouch(page,async hand=>{
      await hand.start(35,25);
      await page.waitForTimeout(180);
      await hand.move(115,25);
      await hand.move(35,25);
      await hand.lift();
      await hand.start(35,25);
      await hand.cancel();
    });
    assert.deepEqual(await page.evaluate(()=>[ui.dialog.open,ui.closed,ui.outside]),[true,["action"],0]);
  }
  await page.touchscreen.tap(35,25);
  await wait(page,2);
  assert.deepEqual(await page.evaluate(()=>[ui.dialog.open,ui.outside,document.activeElement.id,ui.closed]),
    [false,0,"trigger",["action","outside"]]);
  // Resize the panel and switch the motion preference during a
  // paused reveal. A fresh touch and a pointer must respect the new mode.
  await tap();
  await page.evaluate(()=>{
    if (ui.animation) ui.animation.currentTime = 55;
    ui.dialog.style.width = "148px";
  });
  await wait(page);
  const delta = await page.evaluate(()=>{
    const panel = ui.dialog.getBoundingClientRect(), anchor = ui.opener.getBoundingClientRect();
    return [(panel.left+panel.right-anchor.left-anchor.right)/2,panel.bottom+13-anchor.top];
  });
  assert(delta.every(v=>Math.abs(v)<.51),JSON.stringify(delta));
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.waitForFunction(()=>matchMedia("(prefers-reduced-motion: reduce)").matches);
  await wait(page,3);
  assert.equal(await page.evaluate(()=>ui.dialog.getAnimations().length),0);
  await page.evaluate(()=>ui.control.dismiss());
  await tap();
  assert.equal(await page.evaluate(()=>ui.dialog.getAnimations().length),0);
  await page.keyboard.press("Escape");
  await wait(page,2);
  assert.deepEqual(await page.evaluate(()=>[ui.dialog.open,ui.closed.at(-1),document.activeElement.id]),[false,"escape","trigger"]);
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.waitForFunction(()=>!matchMedia("(prefers-reduced-motion: reduce)").matches);
  await page.mouse.click(x,y+20);
  assert.deepEqual(await page.evaluate(()=>[ui.dialog.open,ui.dialog.hasAttribute("data-gl-touch"),ui.dialog.getAnimations().length]),
    [true,false,0]);
  await page.mouse.click(35,25);
  assert.deepEqual(await page.evaluate(()=>[ui.dialog.open,ui.outside,document.activeElement.id]),[false,0,"trigger"]);
  assert.deepEqual(await page.pageErrors(),[]);
  const closed = await page.evaluate(()=>ui.closed);
  console.log(JSON.stringify({...info,device,theme,motion,profile,ax,delta,closed}));
  await page.close();
}

async function pointer(browser,info,theme) {
  const page = await open(browser,{width:760,height:540},theme);
  await page.evaluate(setup,{x:380,y:72,pointer:true});
  await page.mouse.click(380,90);
  await wait(page);
  const idle = await page.evaluate(async()=>{
    await new Promise(requestAnimationFrame);
    ui.reads = 0;
    for (let i=0;i<16;i++) await new Promise(requestAnimationFrame);
    return ui.reads;
  });
  if (!baseline) assert.equal(idle,0);
  const native = JSON.parse(await reference("interaction/palette/swiftui/"+theme+"/frames.json"));
  const sides = {below:"bottom",moved:"bottom",above:"top",right:"trailing",left:"leading"};
  const rect = async()=>{
    await wait(page);
    return page.evaluate(()=>{
      const {dialog} = ui, {x,y,width,height} = dialog.getBoundingClientRect();
      return {box:[x,y,width,height],side:dialog.dataset.side,tip:dialog.classList.contains("gl-anchored")};
    });
  };
  async function move(x,y,edge,dir="ltr") {
    await page.evaluate(({x,y,edge,dir})=>{
      ui.edge = edge;
      ui.opener.dir = dir;
      Object.assign(ui.opener.style,{left:x+"px",top:y-18+"px"});
    },{x,y,edge,dir});
    return rect();
  }
  const placements = {};
  for (const {step,anchor,content} of native.filter(row=>row.content)) {
    const current = await move(...anchor,sides[step]);
    assert.deepEqual(current.box,content,step);
    if (!baseline) assert(current.tip);
    placements[step] = current;
    if (theme==="dark" && step!=="moved" && !baseline) {
      // Require paint along the attachment axis on every physical side.
      const [x,y] = anchor, [dx,dy] = {below:[0,1],above:[0,-1],left:[-1,0],right:[1,0]}[step];
      const clip = {x:x+dx*50-4,y:y+dy*24-4,width:8,height:8};
      const png = await page.screenshot({clip});
      const center = await page.evaluate(async src=>{
        const image = new Image();
        image.src = "data:image/png;base64,"+src;
        await image.decode();
        const ctx = document.createElement("canvas").getContext("2d");
        ctx.drawImage(image,0,0);
        return ctx.getImageData(4,4,1,1).data[0];
      },png.toString("base64"));
      assert(center>20,step+" missing tip");
      current.centerRed = center;
    }
  }
  assert.equal((await move(380,270,"leading","rtl")).side,"right");
  assert.equal((await move(380,270,"leading")).side,"left");
  assert.equal((await move(380,450,"bottom")).side,"top");
  assert.deepEqual((await move(52,90,"bottom")).box,[8,121,264,216]);
  assert.equal((await move(0,90,"bottom")).tip,false);
  await move(100,90,"bottom");
  await page.evaluate(()=>ui.boundary.style.transform="translateX(48px)");
  assert.deepEqual((await rect()).box,[56,121,264,216]);
  await page.evaluate(()=>{
    ui.boundary.style.transform = "";
    Object.assign(ui.dialog.style,{width:"50rem",height:"40rem"});
    document.documentElement.style.fontSize = "34px";
  });
  assert.deepEqual(await rect(),{box:[8,8,744,524],side:"center",tip:false});
  await page.evaluate(()=>ui.opener.hidden = true);
  await wait(page);
  assert.deepEqual(await page.evaluate(()=>[ui.dialog.open,ui.closed,document.activeElement.id]),[false,["anchorHidden"],"outside"]);
  await page.evaluate(()=>{
    ui.opener.hidden = false;
    Object.assign(ui.dialog.style,{width:"264px",height:"216px"});
    document.documentElement.style.fontSize = "";
  });
  for (const options of [{arrow:false},{adaptive:true}]) {
    await page.evaluate(options=>{ ui.mount(options); ui.control.open(); },options);
    assert.deepEqual(await rect(),{box:[8,121,264,216],side:"bottom",tip:false});
    await page.keyboard.press("Escape");
    await wait(page,2);
  }
  await page.evaluate(()=>ui.control.destroy());
  assert.deepEqual(await page.evaluate(()=>[ui.dialog.classList.contains("gl-anchored"),
    ui.dialog.style.getPropertyValue("--gl-arrow-mask"),ui.opener.hasAttribute("aria-expanded")]),[false,"",false]);
  assert.deepEqual(await page.pageErrors(),[]);
  console.log(JSON.stringify({...info,theme,idleReadsOver16Frames:idle,placements}));
  await page.close();
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const info = {module:modules[0],engine:engine.name(),version:browser.version()};
    for (const theme of ["dark","light"]) {
      await pointer(browser,info,theme);
      for (const fixture of fixtures) await touch(browser,info,fixture,theme);
    }
  } finally { await browser.close(); }
}
