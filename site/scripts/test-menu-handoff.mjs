// Replay the packaged menu at the iOS and iPadOS 27.3 Layers anchors.
// Compare the painted clip separately from command hit targets.
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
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
const study = new URL("../../evidence/interaction/convergence/menu/",import.meta.url);
const returns = JSON.parse(await readFile(new URL("return.json",study),"utf8"));
for (const [i,model] of ["iPhone","iPad"].entries()) {
  const input = new URL("study/"+model+"/light/gesture-18.json",study);
  const points = JSON.parse(await readFile(input,"utf8"));
  devices[i].points = points.filter(p=>p.delivered!=null);
  devices[i].samples = returns[model].samples;
}

async function examine({x,y,h,points,samples}) {
  const {mountCommands} = await import("/index.mjs");
  const bar = document.querySelector("nav");
  bar.style.cssText = "position:fixed;left:"+x+"px;top:"+y+"px";
  const actions = [];
  const row = label=>({label,id:label,enabled:()=>label!=="Satellite",run:()=>actions.push(label)});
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
  const size = (node=panel) => {
    // Clip space beyond the border box belongs to the shadow.
    const inset = getComputedStyle(node).clipPath.split(" round ")[0]
      .match(/-?[\d.]+(?=px)/g).map(v=>Math.max(0,Number(v)));
    const [top,right=top,bottom=top,left=right] = inset;
    const {width,height} = node.getBoundingClientRect();
    return [width-left-right,height-top-bottom];
  };
  function quickReturn(reduced) {
    // The native film has no release clock. Align the first maximum
    // width with the Web dismissal and sample the same elapsed times.
    bar.style.left = x+"px";
    bar.style.top = y+"px";
    let began;
    for (const p of points) {
      const time = p.delivered*1000;
      seek(button,time-(began ?? points[0].delivered*1000));
      if (began!=null) seek(panel,time-began);
      button.dispatchEvent(new PointerEvent("pointer"+p.phase,{pointerType:"touch",pointerId:7,
        isPrimary:true,clientX:p.x,clientY:p.y,bubbles:true,cancelable:true,buttons:p.phase==="up"?0:1}));
      if (began==null && panel.matches(":popover-open")) began = time;
    }
    const shell = document.querySelector(".gl-menu-return");
    if (actions.length!==1 || actions[0]!=="Terrain" || panel.matches(":popover-open") || Boolean(shell)===reduced)
      throw Error("Fast slide missed Terrain or ended on the wrong surface");
    if (reduced) return;
    const [closing] = shell.getAnimations();
    const duration = closing.effect.getTiming().duration;
    const bounds = time => {
      if (time>=duration) return [119,h];
      seek(shell,time);
      return size(shell);
    };
    let width=0, height=0;
    for (const [ms,w,h] of samples) {
      const [cw,ch] = bounds(ms);
      width += Math.abs(cw-w);
      height += Math.abs(ch-h);
    }
    const narrowest = data => data.reduce((a,b)=>a[1]<=b[1]?a:b)[0];
    const pinch = narrowest(Array.from({length:Math.ceil(duration)},(_,t)=>[t,...bounds(t)]));
    // Re-grip at maximum contraction, where the opener and the
    // translucent return are both visible. Neither can flash on reopen.
    const before = bounds(pinch);
    seek(button,pinch);
    const alpha = opacity(button);
    const resumed = show();
    if (!resumed || shell.isConnected || actions.length!==1) throw Error("Failed to re-grip the fast return");
    const after = size();
    if (before.some((v,i)=>Math.abs(v-after[i])>.1) || Math.abs(alpha-opacity(button))>.002)
      throw Error("Return jumped at its narrowest point");
    return {duration,pinch,nativePinch:narrowest(samples),count:samples.length,
      width:width/samples.length,height:height/samples.length};
  }
  const report = {reversals:0,misses:[],maxJump:0};
  try {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      if (show() || opacity(button)!==.8 || opacity(panel)!==1) throw Error("Reduced motion opened with a transition");
      menu.close();
      if (document.querySelector(".gl-menu-return")) throw Error("Reduced motion animated the return");
      quickReturn(true);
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
    if (actions.length) throw Error("Unexpected action");
    report.return = quickReturn(false);
    menu.destroy();
    if (document.querySelector(".gl-menu-return") || button.getAnimations().length)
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
        const {count,pinch,nativePinch,width:widthError,height:heightError} = result.return;
        assert.equal(count,width===402 ? 21 : 22);
        assert(Math.abs(pinch-nativePinch)<25,"Menu narrowed too early or too late");
        assert(widthError<10 && heightError<16,"Menu lost the recorded return path");
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
