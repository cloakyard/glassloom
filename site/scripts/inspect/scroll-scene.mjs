import {setTimeout as delay} from "node:timers/promises";
import {compareRepaint} from "./repaint.mjs";
import {quiet,withTouch} from "./contact.mjs";

export const scrollScenes = {
  "scroll/soundings":{name:"Soundings",path:"/scroll.html",
    source:"site/scripts/inspect/fixtures/scroll.html#water",implementation:"ports/web/surface.mjs",
    scenarios:["wheel-overlap","touch-scroll","hold-scroll","touch-resize"]},
};

function monitor({pointerType,resize}) {
  const field = document.getElementById("moving");
  const events = {down:0,up:0,cancel:0,trusted:true};
  let pointer;
  // Chromium hands the pointer stream to scrolling before the underlying
  // touch ends. Watch both streams without preventing compositor scrolling.
  if (resize) {
    const touch = events.touch = {active:0,start:0,cancel:0,end:0,sameContact:true,resizeHeld:false};
    let id;
    for (const type of ["touchstart","touchmove","touchcancel","touchend"]) {
      window.addEventListener(type,e => {
        events.trusted &&= e.isTrusted;
        if (type==="touchstart") id = e.changedTouches[0].identifier;
        if (type!=="touchmove") touch[type.slice(5)]++;
        touch.active = e.touches.length;
        touch.sameContact &&= e.changedTouches.length===1 && e.changedTouches[0].identifier===id &&
          touch.active<=1 && (!touch.active || e.touches[0].identifier===id);
      },{passive:true,capture:true});
    }
    window.addEventListener("resize",e => {
      if (e.isTrusted && touch.active===1 && events.cancel===1) touch.resizeHeld = true;
    });
  }
  for (const type of ["pointerdown","pointerup","pointercancel","pointermove"]) {
    field.addEventListener(type,e => {
      events.trusted &&= e.isTrusted && e.pointerType===pointerType;
      if (type==="pointerdown") { events.down++; events.started = e.timeStamp; pointer = e.pointerId; }
      if (type==="pointerup") events.up++;
      if (type==="pointercancel") events.cancel++;
      if (type==="pointermove" && events.started!=null && events.firstMoveMs==null) {
        events.firstMoveMs = Math.round(e.timeStamp-events.started);
        events.firstMoveWidth = field.firstElementChild.getBoundingClientRect().width;
      }
    });
  }
  return () => {
    const {actions,frames,paints,paintedY,paintedSize,centers} = window.soundings.trace;
    function backing(id) {
      const el = document.getElementById(id);
      return el.hidden ? null : [el.width,el.height];
    }
    function measure(id) {
      const el = document.getElementById(id), rect = el.getBoundingClientRect(), face = el.firstElementChild;
      const x = rect.x+rect.width/2, y = rect.y+rect.height/2;
      return {x,y,width:rect.width,height:rect.height,hit:el.contains(document.elementFromPoint(x,y)),
        visible:el.checkVisibility({opacityProperty:true,visibilityProperty:true}),
        shadow:getComputedStyle(face).boxShadow!=="none",
        pressure:Number(face.style.getPropertyValue("--gl-pressure")),
        faceWidth:face.getBoundingClientRect().width,glassX:centers[id]?.x ?? null,glassY:centers[id]?.y ?? null};
    }
    const {started,...input} = events;
    input.captured = pointer!=null && field.hasPointerCapture(pointer);
    return {scrollY:document.getElementById("water").scrollTop,paintedY,paintedSize,frames,paints,actions,input,
      viewport:[innerWidth,innerHeight],art:backing("art"),lens:backing("lens"),
      readout:document.querySelector("output")?.value==="Actions "+(actions.fixed+actions.moving),
      moving:measure("moving"),fixed:measure("fixed")};
  };
}

// Use the browser's own scroll arbitration. Begin the stroke at the requested
// dwell even when the previous frame was slow. Record actual delivery too.
async function stroke(touch,x,y,dy,hold,speed,rest,interrupt) {
  await touch.start(x,y);
  await delay(hold);
  const duration = Math.abs(dy)*1000/speed;
  const start = performance.now();
  for (;;) {
    const t = Math.min(1,(performance.now()-start+16)/duration);
    await touch.move(x,y+dy*t);
    if (t===1) break;
    await delay(12);
  }
  await delay(rest);
  if (interrupt) {
    await interrupt();
    await touch.cancel();
  } else await touch.lift();
}

export async function replayScroll(page,scene,scenario,onCheckpoint,options) {
  const {renderer,capture,reducedMotion} = options;
  const checks = [], observations = {input:scenario==="wheel-overlap" ? "wheel" : "touch",checkpoints:[]};
  const check = (name,actual,expected,pass=actual===expected) => checks.push({name,actual,expected,pass});
  const buttons = page.getByRole("button",{name:scene.name,exact:true});
  check("buttons.named",await buttons.count(),2);
  for (const id of ["fixed","moving"])
    check(id+".unique",await buttons.and(page.locator("#"+id)).count(),1);
  if (checks.some(c=>!c.pass)) return {checks,observations};
  const wheel = scenario==="wheel-overlap";
  const resize = scenario==="touch-resize";
  const monitorHandle = await page.evaluateHandle(monitor,{pointerType:wheel ? "mouse" : "touch",resize});
  const read = () => monitorHandle.evaluate(fn=>fn());
  let start, viewport = options.viewport;
  async function sample(phase,fixed=0,moving=0) {
    // Mouse pressure can continue animating even with no face transform.
    const point = await quiet(page,read,p=>!p.fixed.pressure && !p.moving.pressure);
    start ??= point;
    // Bracket the normal pair with shadow-free captures. Toggling CSS
    // between the normal frames can rerasterize both overlapping shadows.
    // The checkpoint guard also checks that restoring CSS kept this frame.
    const plain = phase==="scrolled" && capture==="frames" ?
      await withoutShadow("scrolled-no-shadow",point) : null;
    // Restoring box-shadow changes computed style before Chromium has
    // finished rasterizing it. Give this normal frame the same settling
    // window as the forced repaint. Keep the original observation for
    // the checkpoint guard, so a late glass update still fails.
    if (plain) await quiet(page,read);
    observations.checkpoints.push({phase,...point});
    const {scrollY,paintedY} = point;
    const verify = (prop,...args) => check(phase+"."+prop,...args);
    verify("backdrop",paintedY,scrollY);
    verify("readout",point.readout,true);
    verify("trusted",point.input.trusted,true);
    const {width:w,height:h} = viewport;
    const dimensions = (name,actual,width,height) =>
      verify(name,actual,[width,height],actual?.[0]===width && actual?.[1]===height);
    if (resize) {
      dimensions("viewport",point.viewport,w,h);
      dimensions("paintedSize",point.paintedSize,w,h);
      dimensions("art",point.art,w*options.scale,h*options.scale);
      if (renderer==="opaque") verify("lens",point.lens,null);
      else dimensions("lens",point.lens,w*options.scale,h*options.scale);
      verify("sameContact",point.input.touch.sameContact,true);
      verify("captured",point.input.captured,false);
      verify("pointerup",point.input.up,phase==="final" ? 1 : 0);
    }
    for (const id of ["fixed","moving"]) {
      const {x,y,width,height,hit,visible,glassX,glassY,pressure,faceWidth} = point[id];
      verify(id+".size",[width,height],">=44",Math.min(width,height)>=44);
      verify(id+".visible",visible,true);
      verify(id+".x",x,w/2);
      const expectedY = id==="moving" ? h/2-scrollY : Math.max(40,h/2-250);
      verify(id+".y",y,expectedY,Math.abs(y-expectedY)<.05);
      verify(id+".pressure",pressure,0);
      verify(id+".settled",faceWidth,width,Math.abs(faceWidth-width)<.05);
      if (renderer!=="opaque") {
        verify(id+".glassX",glassX,x,glassX!==null && Math.abs(glassX-x)<.05);
        verify(id+".glassY",glassY,y,glassY!==null && Math.abs(glassY-y)<.05);
      }
      const covered = id==="moving" && y>=point.fixed.y-point.fixed.height/2 && y<point.fixed.y+point.fixed.height/2;
      verify(id+".hit",hit,!covered);
      verify(id+".actions",point.actions[id],id==="fixed" ? fixed : moving);
    }
    const bytes = await onCheckpoint(phase,point,read);
    if (resize && bytes) {
      dimensions("png",[bytes.readUInt32BE(16),bytes.readUInt32BE(20)],w*options.scale,h*options.scale);
    }
    return {point,bytes,plain};
  }
  // Retain the normal frame and a second pass with just the CSS drop
  // shadows suppressed. Do not move the buttons or invalidate the renderer.
  async function withoutShadow(stage,original) {
    const style = await page.addStyleTag({content:"button.gl-button > span {box-shadow:none!important}"});
    try {
      const point = await read();
      check(stage+".shadowSuppressed",point.fixed.shadow || point.moving.shadow,false);
      check(stage+".sameFrame",point.frames,original.frames);
      check(stage+".sameScroll",point.scrollY,original.scrollY);
      observations.checkpoints.push({phase:stage,...point});
      return await onCheckpoint(stage,point,read);
    } finally {
      await style.evaluate(el=>el.remove());
      await style.dispose();
    }
  }
  await sample("initial");
  if (checks.some(c=>!c.pass)) return {checks,observations};
  const {moving,fixed} = start;
  let resized;
  function contact(phase,point,{start,end,cancel}) {
    const {touch} = point.input;
    for (const [key,value] of Object.entries({active:start-end-cancel,start,end,cancel})) {
      check(phase+".touch."+key,touch[key],value);
    }
  }
  async function shrinkDuringPan() {
    const {point:pan} = await sample("panning");
    contact("panning",pan,{start:1,end:0,cancel:0});
    check("panning.pointercancel",pan.input.cancel,1);
    check("panning.travel",pan.scrollY,">50",pan.scrollY>50);
    // Scroll anchoring can change scrollTop to keep the moving button in
    // place. Validate both targets against the actual new viewport.
    const shrink = size => size-2*Math.min(24,Math.floor(size/16));
    viewport = {width:shrink(viewport.width),height:shrink(viewport.height)};
    await page.setViewportSize(viewport);
    resized = await sample("resized");
    const {point} = resized;
    contact("resized",point,{start:1,end:0,cancel:0});
    check("resized.pointercancel",point.input.cancel,1);
    check("resized.held",point.input.touch.resizeHeld,true);
    check("resized.paint",point.paints,">"+pan.paints,point.paints>pan.paints);
    check("resized.offset",point.scrollY,">0",point.scrollY>0);
  }
  if (wheel) {
    const span = Math.round(moving.y-fixed.y);
    await page.mouse.move(20,moving.y);
    await page.mouse.wheel(0,span);
  } else {
    const hold = scenario==="hold-scroll" ? 720 : 80;
    observations.requested = {holdMs:hold,travel:Math.min(148,moving.y-(resize ? 36 : 8)),speed:300,endHoldMs:700};
    await withTouch(page,t => stroke(t,moving.x,moving.y,-observations.requested.travel,hold,300,700,
      resize ? shrinkDuringPan : undefined));
  }
  const {point,bytes,plain} = await sample("scrolled");
  if (resize) {
    contact("scrolled",point,{start:1,end:0,cancel:1});
    check("scrolled.offset",point.scrollY,resized.point.scrollY);
  } else check("scroll.travel",point.scrollY,">50",point.scrollY>50);
  if (wheel) {
    check("overlap.center",point.moving.y,point.fixed.y,Math.abs(point.moving.y-point.fixed.y)<=1);
  } else {
    check("scroll.began",point.input.down,1);
    check("scroll.handoff",point.input.cancel,1);
    if (scenario==="hold-scroll") {
      const width = moving.width+(reducedMotion ? 0 : 16);
      check("hold.width",point.input.firstMoveWidth,width,Math.abs(point.input.firstMoveWidth-width)<.1);
    }
  }
  // A new artwork key forces the compositor to rebuild the same scene.
  // Comparing actual screen pixels also detects a missed GPU update when
  // DOM geometry and draw requests appear correct.
  await page.evaluate(()=>window.soundings.repaint());
  const fresh = await sample("fresh");
  check("fresh.offset",fresh.point.scrollY,point.scrollY);
  check("fresh.paint",fresh.point.paints,">"+point.paints,fresh.point.paints>point.paints);
  if (capture==="frames") {
    const clean = await withoutShadow("fresh-no-shadow",fresh.point);
    const base = await compareRepaint(plain,clean);
    const delta = await compareRepaint(bytes,fresh.bytes);
    const pixels = bytes.readUInt32BE(16)*bytes.readUInt32BE(20);
    observations.repaint = {...delta,pixels,withoutShadow:base};
    observations.matchesFresh = delta.changedPixels===0;
    check("fresh.shadows",point.fixed.shadow && point.moving.shadow &&
      fresh.point.fixed.shadow && fresh.point.moving.shadow,true);
    check("fresh.pixels",base,{changedPixels:0,maxChannelDelta:0},base.changedPixels===0);
    // Fractional shadow alpha can round by one level on recomposition.
    // Never relax the underlying glass or artwork comparison.
    check("fresh.composite",delta.maxChannelDelta,"<=1",delta.maxChannelDelta<=1);
    // Ending a touch must not conceal a stale frame observed during resize.
    if (resize) {
      const held = await compareRepaint(resized.bytes,fresh.bytes);
      observations.repaint.beforeCancel = held;
      check("resized.composite",held.maxChannelDelta,"<=1",held.maxChannelDelta<=1);
    }
  }
  if (wheel) {
    await page.mouse.click(fixed.x,fixed.y);
    await sample("activated",1);
    await page.mouse.move(20,moving.y);
    await page.mouse.wheel(0,-Math.ceil(point.scrollY+20));
  } else {
    const y = Math.max(12,viewport.height/2-130);
    await withTouch(page,t => stroke(t,24,y,Math.min(208,viewport.height-y-8),100,450,350));
  }
  const {point:reset} = await sample("reset",Number(wheel));
  check("reset.offset",reset.scrollY,0);
  if (resize) contact("reset",reset,{start:2,end:1,cancel:1});
  if (wheel) await page.mouse.click(reset.moving.x,reset.moving.y);
  else await page.touchscreen.tap(reset.moving.x,reset.moving.y);
  const {point:final} = await sample("final",Number(wheel),1);
  if (resize) {
    contact("final",final,{start:3,end:2,cancel:1});
    check("final.down",final.input.down,2);
    check("final.pointercancel",final.input.cancel,1);
    check("final.offset",final.scrollY,0);
  }
  return {checks,observations};
}
