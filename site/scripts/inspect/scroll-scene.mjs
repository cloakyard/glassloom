import {setTimeout as delay} from "node:timers/promises";
import {compareRepaint} from "./repaint.mjs";
import {quiet,withTouch} from "./contact.mjs";

export const scrollScenes = {
  "scroll/soundings":{name:"Soundings",path:"/scroll.html",
    source:"site/scripts/inspect/fixtures/scroll.html#water",implementation:"ports/web/surface.mjs",
    scenarios:["wheel-overlap","touch-scroll","hold-scroll"]},
};

function monitor(pointerType) {
  const field = document.getElementById("moving");
  const events = {down:0,cancel:0,trusted:true};
  for (const type of ["pointerdown","pointercancel","pointermove"]) {
    field.addEventListener(type,e => {
      events.trusted &&= e.isTrusted && e.pointerType===pointerType;
      if (type==="pointerdown") { events.down++; events.started = e.timeStamp; }
      if (type==="pointercancel") events.cancel++;
      if (type==="pointermove" && events.started!=null && events.firstMoveMs==null) {
        events.firstMoveMs = Math.round(e.timeStamp-events.started);
        events.firstMoveWidth = field.firstElementChild.getBoundingClientRect().width;
      }
    });
  }
  return () => {
    const {actions,frames,paints,paintedY,centers} = window.soundings.trace;
    function measure(id) {
      const el = document.getElementById(id), rect = el.getBoundingClientRect(), face = el.firstElementChild;
      const x = rect.x+rect.width/2, y = rect.y+rect.height/2;
      return {x,y,width:rect.width,height:rect.height,hit:el.contains(document.elementFromPoint(x,y)),
        visible:el.checkVisibility({opacityProperty:true,visibilityProperty:true}),
        shadow:getComputedStyle(face).boxShadow!=="none",
        pressure:Number(face.style.getPropertyValue("--gl-pressure")),
        faceWidth:face.getBoundingClientRect().width,glassY:centers[id] ?? null};
    }
    const {started,...input} = events;
    return {scrollY:document.getElementById("water").scrollTop,paintedY,frames,paints,actions,input,
      readout:document.querySelector("output")?.value==="Actions "+(actions.fixed+actions.moving),
      moving:measure("moving"),fixed:measure("fixed")};
  };
}

// Use the browser's own scroll arbitration. Begin the stroke at the requested
// dwell even when the previous frame was slow. Record actual delivery too.
async function stroke(touch,x,y,dy,hold,speed,rest) {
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
  await touch.lift();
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
  const monitorHandle = await page.evaluateHandle(monitor,wheel ? "mouse" : "touch");
  const read = () => monitorHandle.evaluate(fn=>fn());
  let start;
  async function sample(phase,fixed=0,moving=0) {
    // Mouse pressure can continue animating even with no face transform.
    const point = await quiet(page,read,p=>!p.fixed.pressure && !p.moving.pressure);
    start ??= point;
    observations.checkpoints.push({phase,...point});
    const {scrollY,paintedY} = point;
    const verify = (prop,...args) => check(phase+"."+prop,...args);
    verify("backdrop",paintedY,scrollY);
    verify("readout",point.readout,true);
    verify("trusted",point.input.trusted,true);
    for (const id of ["fixed","moving"]) {
      const {x,y,width,height,hit,visible,glassY,pressure,faceWidth} = point[id];
      verify(id+".size",[width,height],">=44",Math.min(width,height)>=44);
      verify(id+".visible",visible,true);
      verify(id+".x",x,start[id].x);
      verify(id+".y",y,start[id].y-(id==="moving" ? scrollY : 0));
      verify(id+".pressure",pressure,0);
      verify(id+".settled",faceWidth,width,Math.abs(faceWidth-width)<.05);
      if (renderer!=="opaque") verify(id+".glassY",glassY,y,glassY!==null && Math.abs(glassY-y)<.05);
      const covered = id==="moving" && Math.abs(y-point.fixed.y)<point.fixed.height/2;
      verify(id+".hit",hit,!covered);
      verify(id+".actions",point.actions[id],id==="fixed" ? fixed : moving);
    }
    const bytes = await onCheckpoint(phase,point,read);
    return {point,bytes};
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
  if (wheel) {
    const span = Math.round(moving.y-fixed.y);
    await page.mouse.move(20,moving.y);
    await page.mouse.wheel(0,span);
  } else {
    const hold = scenario==="hold-scroll" ? 720 : 80;
    observations.requested = {holdMs:hold,travel:Math.min(148,moving.y-8),speed:300,endHoldMs:700};
    await withTouch(page,t => stroke(t,moving.x,moving.y,-observations.requested.travel,hold,300,700));
  }
  const {point,bytes} = await sample("scrolled");
  const plain = capture==="frames" ? await withoutShadow("scrolled-no-shadow",point) : null;
  check("scroll.travel",point.scrollY,">50",point.scrollY>50);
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
  }
  if (wheel) {
    await page.mouse.click(fixed.x,fixed.y);
    await sample("activated",1);
    await page.mouse.move(20,moving.y);
    await page.mouse.wheel(0,-Math.ceil(point.scrollY+20));
  } else {
    const y = Math.max(12,moving.y-130);
    await withTouch(page,t => stroke(t,24,y,Math.min(208,2*moving.y-y-8),100,450,350));
  }
  const {point:reset} = await sample("reset",Number(wheel));
  check("reset.offset",reset.scrollY,0);
  if (wheel) await page.mouse.click(moving.x,moving.y);
  else await page.touchscreen.tap(moving.x,moving.y);
  await sample("final",Number(wheel),1);
  return {checks,observations};
}
