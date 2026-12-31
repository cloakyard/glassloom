// Replay the packaged menu at the iOS and iPadOS 27.3 Layers anchors.
// Compare the painted clip separately from command hit targets.
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, firefox, webkit} from "playwright";
import sharp from "sharp";

const folder = process.argv[2];
const appearance = process.argv.includes("--dark") ? "dark" : "light";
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
  {width:402,height:874,scale:3,x:231+2/3,y:221+1/3,h:51+1/3},
  {width:820,height:1180,scale:2,x:440.5,y:374.5,h:51.5},
];
const study = new URL("../../evidence/interaction/convergence/menu/",import.meta.url);
const read = async path => JSON.parse(await readFile(new URL(path,study),"utf8"));
const dark = appearance==="dark" && await read("dark/samples.json");
const markers = (await read("dark/markers.json"))[appearance];
// These regression ceilings preserve the observed misses. Columns give sample count,
// mean absolute errors in width and height, then peak-aligned timing error in ms.
const limits = {
  light:{
    402:{lift:[44,1.25,.5],quick:[21,4.5,4.1,10],marker:[21,6,7,5],upward:[22,3.7,3.6,13]},
    820:{lift:[43,1.15,.41],quick:[22,4.4,3.9,10],marker:[22,8.5,6.5,23],upward:[24,6.6,4,12]},
  },
  dark:{
    402:{lift:[42,1.17,.43],quick:[20,3.6,4.3,10],marker:[20,8.6,9.5,18],upward:[20,4.4,4.3,10]},
    820:{lift:[48,1.86,1.16],quick:[21,12,15.6,16],marker:[21,4.2,3.1,13],upward:[19,3.6,3.6,10]},
  },
};
function checkPath(path,[count,width,height,timing],name) {
  assert.equal(path.count,count,name+" sample count changed");
  assert(path.width<width && path.height<height,name+" lost the recorded shape");
  if (timing) assert(Math.abs(path.pinch-path.nativePinch)<timing,name+" narrowed too early or too late");
}
for (const [i,model] of ["iPhone","iPad"].entries()) {
  const lift = dark ? dark[model].lift : (await read("lift.json"))[model];
  devices[i].lift = lift;
  devices[i].drop = dark ? lift[18].trough.slice(1) : await nativeDrop(model,devices[i].scale);
  for (const [name,id,file] of [["quick",18,"return.json"],["upward",17,"settled.json"]]) {
    const input = await read("study/"+model+"/"+appearance+"/gesture-"+id+".json");
    const {samples,peakMs} = dark ? dark[model].return[id] : (await read(file))[model];
    const [[red],,[blue]] = markers[model][id];
    const points = input.filter(p=>p.delivered!=null);
    assert.equal(points.at(-1).phase,"up","Blue includes cancellations");
    assert(Math.abs(blue-red-(points.at(-1).delivered-points[0].delivered)*1000)<10,
      "Marker interval drifted from app delivery");
    const lead = peakMs - blue;
    assert(lead>=0 && lead<30,"End marker outside the recorded return");
    devices[i][name] = {points,samples,lead};
  }
}

async function examine({x,y,h,lift,quick,upward,timed}) {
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
  function commandReturn({points,samples,lead},reduced,fromRow=false) {
    // Compare the same samples from both the peak width and the blue end marker.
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
    const narrowest = data => data.reduce((a,b)=>a[1]<=b[1]?a:b);
    const [nativePinch,nativeWidth,nativeHeight] = narrowest(samples);
    const compare = offset => {
      let width=0, height=0;
      for (const [ms,w,h] of samples) {
        const [cw,ch] = bounds(Math.max(0,ms+offset));
        width += Math.abs(cw-w);
        height += Math.abs(ch-h);
      }
      return {nativePinch:nativePinch+offset,width:width/samples.length,height:height/samples.length};
    };
    const peak = compare(0);
    const marker = lead ? compare(lead) : peak;
    const [pinch] = narrowest(Array.from({length:Math.ceil(duration)},(_,t)=>[t,...bounds(t)]));
    // Compare silhouettes at maximum contraction separately from timing.
    const aligned = timed && compare(pinch-nativePinch);
    // Remaining clip travel one virtual frame before rest. Sampling the
    // actual endpoint would just measure the hard-coded trigger bounds.
    const landing = timed && [60,120].map(hz=>{
      const [width,height] = bounds(duration-1000/hz);
      return {hz,width:Math.abs(119-width),height:Math.abs(h-height)};
    });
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
    return {duration,pinch,count:samples.length,...peak,lead,marker,
      atPinch:[before[0]-nativeWidth,before[1]-nativeHeight],...(timed && {aligned,landing})};
  }
  function press(pointerType) {
    const send = (phase,dy=0) => button.dispatchEvent(new PointerEvent("pointer"+phase,
      {pointerType,pointerId:21,isPrimary:true,clientX:x+59,clientY:y+25+dy,
        bubbles:true,cancelable:true,buttons:phase==="cancel" || phase==="up" ? 0 : 1}));
    send("down");
    return send;
  }
  function triggerLift() {
    const rest = button.getBoundingClientRect();
    const send = press("touch");
    const hold = button.getAnimations().find(a=>a.effect.getKeyframes().some(f=>f.scale));
    let width = 0, height = 0, count = 0;
    const gestures = {};
    for (const [id,{samples}] of Object.entries(lift)) {
      let dw = 0, dh = 0;
      for (const [ms,w,h] of samples) {
        seek(button,ms);
        const rect = button.getBoundingClientRect();
        dw += Math.abs(w-rect.width);
        dh += Math.abs(h-rect.height);
      }
      gestures[id] = {count:samples.length,width:dw/samples.length,height:dh/samples.length};
      width += dw;
      height += dh;
      count += samples.length;
    }
    send("cancel");
    // Let the cancelled lift unwind before the independent slide series
    // measures its resting button. A re-grip is tested in test-menu-tap.
    seek(button,40);
    const settled = button.getBoundingClientRect();
    if (settled.width!==rest.width || settled.height!==rest.height) throw Error("Cancelled lift did not settle");
    return {count,hold:hold.effect.getTiming().duration,width:width/count,height:height/count,gestures};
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
  function slideRelease() {
    // Lift while the opening panel is still translucent. No row is
    // legible yet, so the menu stays open without delivering a command.
    const rest = button.getBoundingClientRect();
    let jump = 0, count = 0;
    for (const pointerType of ["touch","pen"]) for (const ms of [0,8.5,17,33.5]) {
      const send = press(pointerType);
      seek(button,175);
      send("move",15);
      seek(button,ms);
      seek(panel,ms);
      const before = button.getBoundingClientRect();
      const alpha = opacity(button);
      if (!(before.width>rest.width && alpha>0)) throw Error("Missing overlapping lift");
      send("up",15);
      const after = button.getBoundingClientRect();
      if (!panel.matches(":popover-open") || button.hasAttribute("data-gl-menu-pressed") ||
          panel.hasAttribute("data-gl-sliding") || actions.length || opacity(button)!==alpha)
        throw Error("Early release changed command or fade");
      jump = Math.max(jump,Math.abs(before.width-after.width),Math.abs(before.height-after.height));
      seek(button,40);
      if (button.getBoundingClientRect().width!==rest.width) throw Error("Release restarted the lift");
      seek(panel,0);
      menu.close();
      if (button.getAnimations().length) throw Error("Release animation leaked");
      count++;
    }
    // A moving ancestor invalidates the original contact even if
    // the only other change is the continuing scale of the button.
    const send = press("touch");
    seek(button,175);
    send("move",15);
    seek(button,17);
    seek(panel,17);
    bar.style.transform = "translateX(3px)";
    send("up",15);
    bar.style.transform = "";
    if (panel.matches(":popover-open") || button.getAnimations().length || actions.length ||
        document.querySelector(".gl-menu-return")) throw Error("A moved trigger retained the release");
    return {jump,count};
  }
  async function timedHold(pointerType,stall) {
    // Exercise the real timer separately from the frame-stepped slides.
    // Measure delivery to the DOM. This is not the display timestamp.
    const opened = new Promise((resolve,reject)=>{
      const observer = new MutationObserver(()=>{
        if (!panel.matches(":popover-open")) return;
        observer.disconnect();
        clearTimeout(timeout);
        resolve(performance.now());
      });
      const timeout = setTimeout(()=>{
        observer.disconnect();
        reject(Error("Held menu did not open"));
      },3000);
      observer.observe(button,{attributes:true,attributeFilter:["aria-expanded"]});
    });
    const down = performance.now();
    const send = press(pointerType);
    let blocked;
    if (stall) {
      await new Promise(resolve=>setTimeout(resolve,125));
      // A single long task straddles the 200 ms hold deadline.
      const start = performance.now();
      while (performance.now()-start<110) {}
      blocked = [start-down,performance.now()-down];
    }
    const elapsed = (await opened)-down;
    if (elapsed<190 || (blocked && elapsed<blocked[1])) throw Error("Hold deadline missed");
    const lifted = button.getBoundingClientRect().width;
    send("up");
    const jump = Math.abs(lifted-button.getBoundingClientRect().width);
    if (!panel.matches(":popover-open") || actions.length || button.hasAttribute("data-gl-menu-pressed"))
      throw Error("Stationary lift dismissed the menu");
    seek(panel,0);
    menu.close();
    return {pointerType,blocked,elapsed,lifted,jump};
  }
  const report = {reversals:0,misses:[],maxJump:0};
  try {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      slideLift(true);
      if (show() || opacity(button)!==0 || opacity(panel)!==1 || button.getAnimations().length)
        throw Error("Reduced motion did not settle the opener and surface together");
      menu.close();
      if (opacity(button)!==.8 || document.querySelector(".gl-menu-return"))
        throw Error("Reduced motion did not immediately restore the trigger");
      commandReturn(quick,true);
      commandReturn(upward,true,true);
      return {reduced:true};
    }
    report.lift = triggerLift();
    report.slide = slideLift(false);
    report.release = slideRelease();
    if (timed) {
      report.holds = [];
      for (const type of ["touch","pen"]) for (const stall of [false,true])
        report.holds.push(await timedHold(type,stall));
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
      const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,hasTouch:true,colorScheme:appearance,
        isMobile:engine!==firefox,reducedMotion:reduced?"reduce":"no-preference"});
      await page.route("http://localhost/**",route=>{
        const path = new URL(route.request().url()).pathname;
        if (path==="/") return route.fulfill({contentType:"text/html",body:'<!DOCTYPE html><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><link rel="stylesheet" href="commands.css"><style>nav button{opacity:.8}</style><nav></nav>'});
        return route.fulfill({path:join(folder,version,path)});
      });
      await page.goto("http://localhost/");
      assert(await page.evaluate(theme=>matchMedia("(prefers-color-scheme: "+theme+")").matches,appearance));
      const result = await page.evaluate(examine,{...device,timed:process.argv.includes("--timed")});
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(version,engine.name(),browser.version(),width,JSON.stringify({appearance,native:device.drop,...result}));
      if (!reduced && !process.argv.includes("--baseline")) {
        const limit = limits[appearance][width];
        checkPath(result.lift,limit.lift,"Trigger");
        assert.equal(result.lift.hold,200);
        assert.equal(result.slide.count,8);
        assert.equal(result.slide.settling,result.slide.count);
        assert(result.slide.jump<.1,"Trigger changed size at handoff");
        assert.equal(result.release.count,8);
        assert(result.release.jump<.1,"Trigger changed size at early release");
        for (const hold of result.holds??[]) {
          assert(Math.abs(hold.lifted-134.47)<1,"Stationary hold lost the raised trigger");
          assert(hold.jump<.1,"Trigger jumped at stationary lift");
        }
        assert.equal(result.reversals,9);
        assert(result.maxJump<.002);
        assert(Math.abs(result.drop[0]-device.drop[0])<(dark && width===402 ? 6 : 4));
        assert(Math.abs(result.drop[1]-device.drop[1])<10);
        assert(result.drop.every((size,i)=>Math.abs(size-result.mirrored[i])<.1));
        checkPath(result.return,limit.quick,"Fast return");
        assert(Math.abs(result.return.atPinch[1])<(width===402 ? 1 : 4.25),
          "Fast return missed the native height at maximum contraction");
        checkPath({...result.return,...result.return.marker},limit.marker,"Fast return from blue marker");
        checkPath(result.settled,limit.upward,"Settled return");
        for (const path of [result.return,result.settled]) for (const frame of path.landing??[])
          assert(frame.width*frame.hz<240 && frame.height*frame.hz<120,"Abrupt last frame of menu return");
        const [normal,mirrored,round] = result.grips;
        assert(result.grips.every(r=>r.maxShift<.1 && r.maxFade<.002),"Re-grip changed the return");
        assert(normal.shoulder.every((size,i)=>Math.abs(size-mirrored.shoulder[i])<.1));
        assert(round.shoulder.every((size,i)=>Math.abs(size-round.opening[i])<.1));
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
