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
const lifts = JSON.parse(await readFile(new URL("lift.json",study),"utf8"));
const returns = JSON.parse(await readFile(new URL("return.json",study),"utf8"));
const settled = JSON.parse(await readFile(new URL("settled.json",study),"utf8"));
for (const [i,model] of ["iPhone","iPad"].entries()) {
  devices[i].lift = Object.values(lifts[model]).flatMap(path=>path.samples);
  for (const [name,id,samples] of [["quick",18,returns],["upward",17,settled]]) {
    const input = new URL("study/"+model+"/light/gesture-"+id+".json",study);
    const points = JSON.parse(await readFile(input,"utf8")).filter(p=>p.delivered!=null);
    devices[i][name] = {points,samples:samples[model].samples};
  }
}

async function examine({x,y,h,lift,quick,upward}) {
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
  function regrip(mirrored,round) {
    // Change direction several times before the panel settles. Reusing
    // the stretched outline must neither reset nor compound the stretch.
    bar.style.left = (mirrored ? 10 : x)+"px";
    bar.style.top = (mirrored ? innerHeight-h-10 : y)+"px";
    button.style.width = (round ? h : 119)+"px";
    show();
    seek(panel,40);
    const opening = size();
    let shoulder, maxShift=0, maxFade=0;
    const compare = (a,b) => {
      for (let i=0;i<2;i++) maxShift = Math.max(maxShift,Math.abs(a[i]-b[i]));
    };
    for (const [t,fraction] of [[205.25,.69],[68.5,.72],[72.25,.58],[93.75,.79],[165.5,.81]]) {
      seek(panel,t);
      seek(button,t);
      const start = size();
      menu.close();
      const shell = document.querySelector(".gl-menu-return");
      seek(shell,0);
      compare(start,size(shell));
      const time = shell.getAnimations()[0].effect.getTiming().duration*fraction;
      seek(shell,time);
      seek(button,time);
      const before = size(shell), alpha = opacity(button);
      show();
      if (shell.isConnected) throw Error("Previous return survived a re-grip");
      compare(before,size());
      maxFade = Math.max(maxFade,Math.abs(opacity(button)-alpha));
      seek(panel,40);
      shoulder ??= size();
      compare(shoulder,size());
    }
    seek(panel,0);
    menu.close();
    button.style.width = "119px";
    return {opening,shoulder,maxShift,maxFade};
  }
  function commandReturn({points,samples},reduced,fromRow=false) {
    // The films have no release clock. Align the full opening (the last
    // wide frame for an already settled menu) with the Web dismissal.
    bar.style.left = x+"px";
    bar.style.top = y+"px";
    const previous = actions.length;
    if (fromRow) {
      show();
      for (const a of panel.getAnimations()) a.finish();
      for (const a of button.getAnimations()) a.finish();
    }
    const source = document.elementFromPoint(points[0].x,points[0].y)?.closest("button");
    if (source!==(fromRow ? panel.children[1] : button)) throw Error("Missed menu gesture origin");
    let began;
    for (const p of points) {
      const time = p.delivered*1000;
      if (!fromRow) {
        seek(button,time-(began ?? points[0].delivered*1000));
        if (began!=null) seek(panel,time-began);
      }
      source.dispatchEvent(new PointerEvent("pointer"+p.phase,{pointerType:"touch",pointerId:7,
        isPrimary:true,clientX:p.x,clientY:p.y,bubbles:true,cancelable:true,buttons:p.phase==="up"?0:1}));
      if (began==null && panel.matches(":popover-open")) began = time;
    }
    const shell = document.querySelector(".gl-menu-return");
    const expected = fromRow ? "Contours" : "Terrain";
    if (actions.length!==previous+1 || actions[previous]!==expected || panel.matches(":popover-open") ||
        Boolean(shell)===reduced)
      throw Error("Slide missed its command or ended on the wrong surface");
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
    if (!resumed || shell.isConnected || actions.length!==previous+1) throw Error("Failed to re-grip the return");
    const after = size();
    if (before.some((v,i)=>Math.abs(v-after[i])>.1) || Math.abs(alpha-opacity(button))>.002)
      throw Error("Return jumped at its narrowest point");
    seek(panel,0);
    menu.close();
    return {duration,pinch,nativePinch:narrowest(samples),count:samples.length,
      width:width/samples.length,height:height/samples.length};
  }
  function press(pointerType) {
    const send = (phase,dy=0) => button.dispatchEvent(new PointerEvent("pointer"+phase,
      {pointerType,pointerId:21,isPrimary:true,clientX:x+59,clientY:y+25+dy,
        bubbles:true,cancelable:true,buttons:phase==="cancel"?0:1}));
    send("down");
    return send;
  }
  function triggerLift() {
    const send = press("touch");
    const hold = button.getAnimations().find(a=>a.effect.getKeyframes().some(f=>f.scale));
    let width = 0, height = 0;
    for (const [ms,w,h] of lift) {
      seek(button,ms);
      const rect = button.getBoundingClientRect();
      width += Math.abs(w-rect.width);
      height += Math.abs(h-rect.height);
    }
    send("cancel");
    const count = lift.length;
    return {count,hold:hold.effect.getTiming().duration,width:width/count,height:height/count};
  }
  function slideLift(reduced) {
    // Open from partial and full pressure. The painted button should
    // not jump even though the panel uses its original layout anchor.
    let jump = 0, count = 0, settling = 0;
    const rest = button.getBoundingClientRect();
    for (const pointerType of ["touch","pen"]) for (const ms of [45,93,158,198]) {
      const send = press(pointerType);
      if (reduced && button.getAnimations().length) throw Error("Reduced motion lifted the trigger");
      seek(button,ms);
      const before = button.getBoundingClientRect();
      send("move",15);
      if (!panel.matches(":popover-open")) throw Error("No slide reveal");
      if (reduced && (button.getAnimations().length || panel.getAnimations().length))
        throw Error("Reduced motion animated the slide");
      seek(button,0);
      const after = button.getBoundingClientRect();
      jump = Math.max(jump,Math.abs(before.width-after.width),Math.abs(before.height-after.height));
      seek(button,20);
      const mid = button.getBoundingClientRect().width;
      if (mid>rest.width && mid<after.width) settling++;
      seek(button,40);
      if (button.getBoundingClientRect().width!==rest.width) throw Error("Lift outlasted the pinch");
      seek(panel,0);
      send("cancel",15);
      if (panel.matches(":popover-open") || button.getAnimations().length) throw Error("Slide leaked");
      count++;
    }
    return {jump,count,settling};
  }
  const report = {reversals:0,misses:[],maxJump:0};
  try {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      slideLift(true);
      if (show() || opacity(button)!==.8 || opacity(panel)!==1) throw Error("Reduced motion opened with a transition");
      menu.close();
      if (document.querySelector(".gl-menu-return")) throw Error("Reduced motion animated the return");
      commandReturn(quick,true);
      commandReturn(upward,true,true);
      return {reduced:true};
    }
    report.lift = triggerLift();
    report.slide = slideLift(false);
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
    report.grips = [regrip(false,false),regrip(true,false),regrip(true,true)];
    if (actions.length) throw Error("Unexpected action");
    report.return = commandReturn(quick,false);
    report.settled = commandReturn(upward,false,true);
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
        assert.equal(result.lift.count,width===402 ? 44 : 43);
        assert.equal(result.lift.hold,200);
        assert(result.lift.width<1.6 && result.lift.height<.6,"Held menu drifted from the trigger");
        assert.equal(result.slide.count,8);
        assert.equal(result.slide.settling,result.slide.count);
        assert(result.slide.jump<.1,"Trigger changed size at handoff");
        assert.equal(result.reversals,9);
        assert(result.maxJump<.002);
        assert(Math.abs(result.drop[0]-device.drop[0])<4);
        assert(Math.abs(result.drop[1]-device.drop[1])<10);
        assert(result.drop.every((size,i)=>Math.abs(size-result.mirrored[i])<.1));
        const {count,pinch,nativePinch,width:widthError,height:heightError} = result.return;
        assert.equal(count,width===402 ? 21 : 22);
        assert(Math.abs(pinch-nativePinch)<10,"Menu narrowed too early or too late");
        assert(widthError<6 && heightError<5,"Menu lost the recorded return path");
        assert.equal(result.settled.count,width===402 ? 22 : 24);
        assert(Math.abs(result.settled.pinch-result.settled.nativePinch)<15,"Settled return timing changed");
        assert(result.settled.width<7 && result.settled.height<8,"Settled return lost its shape");
        const [normal,mirrored,round] = result.grips;
        assert(result.grips.every(r=>r.maxShift<.1 && r.maxFade<.002),"Re-grip changed the return");
        assert(normal.shoulder.every((size,i)=>Math.abs(size-mirrored.shoulder[i])<.1));
        assert(round.shoulder.every((size,i)=>Math.abs(size-round.opening[i])<.1));
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
