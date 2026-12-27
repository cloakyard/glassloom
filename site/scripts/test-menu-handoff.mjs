// Replay the packaged menu at the iOS and iPadOS 27.3 Layers anchors.
// Compare the painted clip separately from command hit targets.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, firefox, webkit} from "playwright";
import sharp from "sharp";

const folder = process.argv[2];
assert(folder,"Pass the extracted Web package or the output folder of ports/web/build.mjs");
const [version] = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert(version,"Missing Web package");
// Light stripes and the shadow are darker than the lifted drop. Reject
// isolated highlights by requiring more than six points of coverage.
async function nativeDrop(model,scale) {
  const url = new URL("../../evidence/interaction/convergence/menu/"+model+".png",import.meta.url);
  const {data,info:{width,height}} = await sharp(fileURLToPath(url)).extractChannel("green")
    .raw().toBuffer({resolveWithObject:true});
  const x = new Uint16Array(width), y = new Uint16Array(height);
  for (let i=0; i<data.length; i++) if (data[i]>=226) {
    x[i%width]++;
    y[Math.floor(i/width)]++;
  }
  const span = a => {
    const covered = n=>n>6*scale;
    return (a.findLastIndex(covered)-a.findIndex(covered)+1)/scale;
  };
  return [span(x),span(y)];
}
const devices = [
  {width:402,height:874,scale:3,x:231+2/3,y:221+1/3,h:51+1/3,drop:await nativeDrop("iPhone",3)},
  {width:820,height:1180,scale:2,x:440.5,y:374.5,h:51.5,drop:await nativeDrop("iPad",2)},
];

async function examine({x,y,h}) {
  const {mountCommands} = await import("/index.mjs");
  const bar = document.querySelector("nav");
  bar.style.cssText = "position:fixed;left:"+x+"px;top:"+y+"px";
  let actions = 0;
  const row = label=>({label,id:label,enabled:()=>label!=="Satellite",run:()=>actions++});
  const menu = mountCommands(document.body,{bar,menus:[{label:"Layers",groups:[
    {id:"view",items:["Contours","Relief","Terrain","Satellite"].map(row)},
    {id:"other",items:[row("Reset")]}]}]});
  const [button] = menu.triggers, panel = document.querySelector("[role=menu]");
  button.style.cssText = "box-sizing:border-box;width:119px;height:"+h+"px";
  const show = () => {
    button.dispatchEvent(new PointerEvent("pointerdown",{pointerType:"touch",isPrimary:true}));
    button.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1}));
    return panel.getAnimations()[0];
  };
  const seek = (node,time) => {
    for (const effect of node.getAnimations()) {
      effect.pause();
      effect.currentTime = time;
    }
  };
  const box = el => {
    const {x,y,width,height} = el.getBoundingClientRect();
    return [x,y,width,height].join(",");
  };
  const opacity = el => Number(getComputedStyle(el).opacity);
  const size = () => {
    const inset = getComputedStyle(panel).clipPath.split(" round ")[0].match(/-?[\d.]+(?=px)/g).map(Number);
    const {width,height} = panel.getBoundingClientRect();
    return [width-inset[1]-(inset[3] ?? inset[1]),height-inset[0]-(inset[2] ?? inset[0])];
  };
  const report = {reversals:0,misses:[],maxJump:0};
  try {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      if (show() || opacity(button)!==.8 || opacity(panel)!==1) throw Error("Reduced motion opened with a transition");
      menu.close();
      if (document.querySelector(".gl-menu-return")) throw Error("Reduced motion animated the return");
      return {reduced:true};
    }
    for (const t of [8.5,17,33.5,40,54,55,59.25,90,223.5]) {
      const opening = show();
      const item = panel.querySelector("button");
      const target = box(item);
      seek(panel,t);
      seek(button,t);
      if (t===40) report.drop = size();
      if (target!==box(item) || !opening) throw Error("Menu moved the row");
      const clip = getComputedStyle(panel).clipPath;
      const alpha = opacity(button);
      menu.close();
      if (panel.childElementCount || panel.matches(":popover-open")) throw Error("Commands survived dismissal");
      const shell = document.querySelector(".gl-menu-return");
      if (!shell) { report.misses.push(t); continue; }
      if (!shell.inert || shell.childElementCount || shell.getAttribute("aria-hidden")!=="true") throw Error("Live return");
      seek(shell,0);
      seek(button,0);
      if (clip!==getComputedStyle(shell).clipPath) throw Error("Jump on close at "+t+" "+clip+" "+getComputedStyle(shell).clipPath);
      report.maxJump = Math.max(report.maxJump,Math.abs(alpha-opacity(button)));
      const [reverse] = shell.getAnimations();
      const time = reverse.effect.getTiming().duration*.32;
      seek(shell,time);
      seek(button,time);
      const expected = t*(1-reverse.effect.getComputedTiming().progress);
      const before = opacity(button);
      const resumed = show();
      if (Math.abs(resumed.currentTime-expected)>.5 || shell.isConnected) throw Error("Restart on reopen");
      report.maxJump = Math.max(report.maxJump,Math.abs(before-opacity(button)));
      // Explicitly return to time zero before the next independent trial.
      seek(panel,0);
      menu.close();
      report.reversals++;
    }
    // A mirrored or upward-opening trigger should narrow equally.
    bar.style.left = "10px";
    bar.style.top = (innerHeight-h-10)+"px";
    show();
    seek(panel,40);
    report.mirrored = size();
    menu.close();
    menu.destroy();
    if (actions || document.querySelector(".gl-menu-return") || button.getAnimations().length)
      throw Error("Unexpected action or unfinished menu");
    return report;
  } finally {
    if (panel.isConnected) menu.destroy();
  }
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const device of devices) for (const reduced of [false,true]) {
      const {width,height,scale} = device;
      const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,hasTouch:true,
        isMobile:engine!==firefox,reducedMotion:reduced?"reduce":"no-preference"});
      await page.route("http://localhost/**",route=>{
        const path = new URL(route.request().url()).pathname;
        if (path==="/") return route.fulfill({contentType:"text/html",body:'<!DOCTYPE html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="commands.css"><style>nav button{opacity:.8}</style><nav></nav>'});
        return route.fulfill({path:join(folder,version,path)});
      });
      await page.goto("http://localhost/");
      const result = await page.evaluate(examine,device);
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(version,engine.name(),browser.version(),width,JSON.stringify({native:device.drop,...result}));
      if (!reduced && !process.argv.includes("--baseline")) {
        assert.equal(result.reversals,9);
        assert(result.maxJump<.002);
        assert(Math.abs(result.drop[0]-device.drop[0])<4);
        assert(Math.abs(result.drop[1]-device.drop[1])<10);
        assert(result.drop.every((size,i)=>Math.abs(size-result.mirrored[i])<.1));
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
