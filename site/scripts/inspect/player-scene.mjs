// Synthetic input, control steps and their surface share a virtual clock.
// Renderer initialization, presentation and screenshots stay on real time.
function playerScene(id,name,role,module,scenarios) {
  return {id,name,role,path:"/player.html",virtual:true,scenarios,
    source:"site/scripts/inspect/fixtures/player.html#"+id,implementation:"ports/web/"+module+".mjs"};
}
export const playerScenes = {
  "player/position":playerScene("position","Position","slider","media-slider",["stretch-return","regrip"]),
  "player/repeat":playerScene("repeat","Repeat","switch","switch",["drag-on","drag-cancel"]),
  "player/play":playerScene("play","Play","button","button",["press-exit","triple-tap"]),
};

function installClock({id,hz}) {
  const field = document.getElementById(id), player = window.player;
  const face = id === "play" ? field.firstElementChild :
    field.parentElement.querySelector(id === "repeat" ? ".gl-switch-thumb" : ".gl-media-thumb");
  const start = field.getBoundingClientRect();
  const center = box => box.x + box.width/2;
  let now = 0, next = 1, sequence = 0, pointer = 0;
  const owns = (x,y) => field.contains(document.elementFromPoint(x,y));
  const frames = new Map();
  const stamp = () => 1000+now;
  // Finite differences of the displayed silhouette in CSS px/s. These
  // measure geometry, independently of the spring's internal velocity.
  let previous = face.getBoundingClientRect(), centerSpeed = 0, widthSpeed = 0;
  const pressX = center(previous), y = start.y+start.height/2;
  function event(type,dx) {
    if (type==="down") {
      // Synthetic dispatch bypasses browser hit testing. Refuse a new
      // grip if a sibling or overlay, even a transparent one, owns it.
      if (!owns(pressX+dx,y) || field.matches(":disabled") ||
          field.closest('[aria-disabled="true"],[inert]')) return false;
      pointer++;
    }
    const e = new PointerEvent("pointer"+type,{pointerType:"touch",pointerId:pointer,isPrimary:true,
      clientX:pressX+dx,clientY:y,bubbles:true,cancelable:true,buttons:type==="up" || type==="cancel" ? 0 : 1});
    Object.defineProperty(e,"timeStamp",{value:stamp()});
    field.dispatchEvent(e);
    return true;
  }
  function tick(at,deliver) {
    now = at;
    const queued = [...frames.keys()];
    for (const key of queued) {
      const callback = frames.get(key);
      frames.delete(key);
      callback?.(stamp());
    }
    // A surface can sample the next control step itself. Register its
    // callback on this same queue, even when we batch several ticks.
    player.flush();
    // A regular replay batches ticks between checkpoints. A matrix
    // delivers each tick separately and samples the face after flush.
    if (!deliver) speed(face.getBoundingClientRect());
  }
  function speed(box) {
    centerSpeed = (center(box)-center(previous))*hz;
    widthSpeed = (box.width-previous.width)*hz;
    previous = box;
  }
  function read(measure=false) {
    const box = field.getBoundingClientRect(), shape = face.getBoundingClientRect();
    if (measure) speed(shape);
    const knob = id !== "play";
    const value = id === "position" ? field.valueAsNumber : id === "repeat" ? field.checked : null;
    const round = n => Math.round(n*1000)/1000;
    const output = document.querySelector('output[for="position"]');
    const rect = output?.getBoundingClientRect();
    const readout = !!rect && output.value === document.getElementById("position").value+"%" &&
      output.contains(document.elementFromPoint(center(rect),rect.y+rect.height/2)) &&
      output.checkVisibility({opacityProperty:true,visibilityProperty:true});
    return {ms:now,value,readout,centerSpeed:round(centerSpeed),widthSpeed:round(widthSpeed),
      width:round(shape.width),height:round(shape.height),center:round(center(shape)),centerY:round(shape.y+shape.height/2),
      lift:round(Number(knob ? face.dataset.lift || 0 : face.style.getPropertyValue("--gl-touch-pressure"))),
      bounds:[box.x,box.y,box.width,box.height],hit:owns(center(box),box.y+box.height/2),
      events:{...player.events},pending:frames.size,invalidations:player.invalidations,
      material:player.materials[id] ?? null};
  }
  async function advance({ms,type,dx=0}, deliver=false) {
    const request = window.requestAnimationFrame, cancel = window.cancelAnimationFrame;
    const original = Object.getOwnPropertyDescriptor(performance,"now");
    try {
      Object.defineProperty(performance,"now",{configurable:true,value:stamp});
      window.requestAnimationFrame = fn => { frames.set(++sequence,fn); return sequence; };
      window.cancelAnimationFrame = n => frames.delete(n);
      while (next*1000/hz <= ms) tick(next++*1000/hz,deliver);
      now = ms;
      if (type) {
        if (!event(type,dx)) return {blocked:true};
        player.flush();
      }
    } finally {
      window.requestAnimationFrame = request;
      window.cancelAnimationFrame = cancel;
      if (original) Object.defineProperty(performance,"now",original);
      else delete performance.now;
    }
    if (deliver) {
      // A pointer change and the next control step can share a real paint.
      // Measure the real callback interval independently of the replay.
      if (type) return {blocked:false};
      await new Promise(resolve=>requestAnimationFrame(resolve));
      return read(true);
    }
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    return read();
  }
  async function sample(step) {
    const samples = [];
    const canvas = document.getElementById("lens");
    // Do not count checkpoint screenshots or protocol round trips as
    // rendering work. Time only consecutive deliveries inside a segment.
    let previous, state;
    while (next*1000/hz <= step.ms) {
      state = await advance({ms:next*1000/hz},true);
      const delivered = performance.now();
      const visible = canvas.checkVisibility({opacityProperty:true,visibilityProperty:true});
      samples.push({...state,visible,interval:previous==null ? null : delivered-previous});
      previous = delivered;
    }
    // Keep the last delivered tick as the checkpoint. The inspector
    // still takes fresh stability reads on either side of each screenshot.
    if (step.type) state = await advance(step,true);
    return {state:state ?? read(),samples};
  }
  return {read,advance,sample};
}

function timeline(scenario, span) {
  const edge = span/2+36;
  const start = [{phase:"initial",ms:0},{type:"down",ms:0},{phase:"pickup",ms:100},{phase:"held",ms:650}];
  switch (scenario) {
    case "triple-tap":
      // Soundings, iPhone 17 light, retaps/phone-light.json, group 6.
      // Keep both up/down gaps between ticks. Check the last shared
      // 60/120 Hz sample before each lift, even if no frame saw the gap.
      return [{phase:"initial",ms:0},{type:"down",ms:0},{phase:"pickup",ms:5000/60},
        {type:"up",ms:86.301},{type:"down",ms:87.629},{phase:"second",ms:8000/60},
        {type:"up",ms:136.137},{type:"down",ms:137.395},{phase:"held",ms:200},
        {type:"up",ms:202.759},{phase:"release",ms:250},{phase:"recoil",ms:400},
        {phase:"final",ms:1100}];
    case "stretch-return":
      return [...start,{type:"move",dx:edge,ms:650},{phase:"stretched",ms:700},{phase:"end",ms:1150},
        {type:"move",ms:1150},{phase:"returned",ms:1200},{type:"up",ms:1200},{phase:"release",ms:1250},
        {phase:"recoil",ms:1500},{phase:"final",ms:2200}];
    case "regrip":
      return [...start,{type:"move",dx:edge,ms:650},{type:"up",dx:edge,ms:675},
        {phase:"landing",ms:700},{type:"down",dx:(span-37)/2,ms:700},
        {phase:"caught",ms:750},{type:"cancel",dx:(span-37)/2,ms:750},{phase:"final",ms:1750}];
    case "drag-on":
    case "drag-cancel":
      return [...start,{type:"move",dx:42,ms:650},{phase:"end",ms:1150},
        {type:scenario === "drag-on" ? "up" : "cancel",dx:42,ms:1150},
        {phase:"release",ms:1200},{phase:"final",ms:2150}];
    case "press-exit":
      return [...start,{type:"move",dx:span/2+85,ms:650},{phase:"exited",ms:1150},
        {type:"move",ms:1150},{phase:"reentered",ms:1800},{type:"cancel",ms:1800},
        {phase:"release",ms:1850},{phase:"final",ms:2800}];
    default: throw new Error("Unknown player interaction");
  }
}

export async function replayPlayer(page,scene,scenario,onCheckpoint,{hz=60,reducedMotion=false,renderer,matrixBackground}) {
  const checks = [], observations = {clock:"virtual",hz,checkpoints:[]};
  const check = (name,actual,expected,pass=actual===expected) => checks.push({name,actual,expected,pass});
  const field = page.locator("#"+scene.id);
  const named = page.getByRole(scene.role,{name:scene.name,exact:true});
  check("target.id",await field.count(),1);
  check("target.role",await named.count(),1);
  check("target.match",await named.and(field).count(),1);
  if (matrixBackground) {
    check("background.painted",await page.evaluate(name=>window.player.background(name),matrixBackground),true);
    observations.frames = [];
    observations.input = [];
  }
  if (checks.some(c=>!c.pass)) return {checks,observations};
  const clock = await page.evaluateHandle(installClock,{id:scene.id,hz});
  // Keep the handle for the final stability read. The isolated context
  // releases it after that check, including on cancellation.
  const read = () => clock.evaluate(c => c.read());
  for (const step of timeline(scenario,(await field.boundingBox()).width)) {
    let state;
    if (matrixBackground) {
      const result = await clock.evaluate((c,s) => c.sample(s),step);
      observations.frames.push(...result.samples);
      if (step.type) observations.input.push(step);
      state = result.state;
    } else state = await clock.evaluate((c,s) => c.advance(s),step);
    if (state.blocked) {
      check("press.hit",false,true);
      return {checks,observations};
    }
    if (!step.phase) continue;
    observations.checkpoints.push({phase:step.phase,...state});
    await onCheckpoint(step.phase,state,read);
  }
  grade(scene,scenario,observations.checkpoints,reducedMotion,renderer,check);
  return {checks,observations};
}

// The player uses the default touch optics. Check the actual unrounded
// lift so a mismatch is independent of the trajectory's output precision.
export function thumbOptics(lift,slider) {
  return {opacity:lift*(2-lift),magnification:slider ? 1+.08*lift : 1};
}

// A geometry check cannot grade the rim or the transmitted backdrop. These
// bounds check the public controls' default dimensions and event contracts.
function grade({id},scenario,points,reduced,renderer,check) {
  const samples = Object.fromEntries(points.map(sample => [sample.phase,sample]));
  const {initial,pickup,held,end,final} = samples;
  const button = id === "play", slider = id === "position";
  const near = (name,value,target,tolerance=.05) =>
    check(name,value,target,Math.abs(value-target)<=tolerance);
  const positive = (name,value) => check(name,value,">0",value>0);
  const rest = button ? initial.width : 37;
  const raised = button ? rest+16 : slider ? 57 : 58;
  check("target.size",initial.bounds.slice(2),">=44",initial.bounds.slice(2).every(n=>n>=44));
  for (const point of points) {
    const {phase,material,lift,width,height,hit,bounds} = point;
    check(phase+".hit",hit,true);
    check(phase+".readout",point.readout,true);
    check(phase+".bounds",bounds,initial.bounds,bounds.every((n,i)=>n===initial.bounds[i]));
    if (reduced) {
      near(phase+".width",width,rest);
      near(phase+".height",height,initial.height);
      check(phase+".opticalRequests",point.invalidations,0);
    }
    const live = renderer !== "opaque" && (button || lift>0);
    check(phase+".layer",material?.role ?? null,live ? (button ? "button" : slider ? "slider" : "switch") : null);
    if (live && material) {
      near(phase+".lensWidth",material.width,width);
      near(phase+".lensHeight",material.height,height);
      near(phase+".lensCenter",material.center,point.center);
      if (!button) {
        near(phase+".lensLift",material.lift,lift,.001);
        const expected = thumbOptics(material.lift,slider);
        near(phase+".opacity",material.opacity,expected.opacity,.001);
        near(phase+".magnification",material.magnification,expected.magnification,.001);
      }
    }
  }
  if (!button) {
    near("rest.height",initial.height,24);
    near("held.height",held.height,reduced ? 24 : slider ? 37 : 38);
  }
  near("rest.width",initial.width,rest);
  const repeated = scenario==="triple-tap";
  if (!repeated) near("held.width",held.width,reduced ? rest : raised);
  near("held.center",held.center,initial.center);
  check("held.change",held.events.change,0);
  if (!repeated) check("held.quiet",held.pending,0);
  if (!reduced) {
    positive("pickup.growth",pickup.width-rest);
    positive("pickup.remaining",raised-pickup.width);
    if (!repeated) check("held.pressure",held.lift,1);
  }
  near("final.width",final.width,rest);
  check("final.pressure",final.lift,0);
  check("final.quiet",final.pending,0);
  check("final.change",final.events.change,Number(scenario==="drag-on" || scenario==="regrip"));
  if (slider) {
    const stop = initial.center+(initial.bounds[2]-rest)/2;
    check("held.grips",held.events.grips,1);
    check("held.releases",held.events.releases,0);
    check("final.releases",final.events.releases,scenario==="regrip" ? 2 : 1);
    if (scenario === "stretch-return") {
      check("end.value",end.value,100);
      check("end.change",end.events.change,0);
      check("returned.value",samples.returned.value,50);
      check("final.value",final.value,50);
      near("final.center",final.center,initial.center);
      if (!reduced) {
        positive("end.overtravel",end.center-stop);
        positive("moving.stretch",samples.stretched.width-end.width);
        positive("release.visible",samples.release.width-rest);
        positive("recoil.compression",rest-samples.recoil.width);
        check("recoil.cssOnly",final.invalidations,samples.recoil.invalidations);
      }
    } else {
      check("landing.committed",samples.landing.value,100);
      check("landing.change",samples.landing.events.change,1);
      // A missed second touch can look like a catch during the old recoil.
      // Require the control to have taken ownership, even in Reduce Motion.
      check("caught.grips",samples.caught.events.grips,2);
      check("caught.releases",samples.caught.events.releases,1);
      check("caught.value",samples.caught.value,100);
      if (!reduced) {
        positive("caught.lift",samples.caught.lift);
        positive("caught.endTension",samples.caught.center-stop);
      }
      check("final.cancel",final.events.cancel,1);
      check("final.value",final.value,100);
      near("final.center",final.center,stop);
    }
  } else if (!button) {
    const committed = scenario === "drag-on";
    check("end.uncommitted",end.value,false);
    check("end.change",end.events.change,0);
    check("release.change",samples.release.events.change,Number(committed));
    check("release.value",samples.release.value,committed);
    check("end.travel",end.center-initial.center,">18",end.center-initial.center>18);
    check("final.cancel",final.events.cancel,Number(!committed));
    check("final.value",final.value,committed);
    near("final.center",final.center,initial.center+(committed ? 22 : 0));
  } else if (repeated) {
    // The inspector sends pointer events. Native browser click synthesis
    // is outside this clock, so grade feedback independently of activation.
    check("final.cancel",final.events.cancel,0);
    for (const point of [pickup,samples.second,held]) {
      near(point.phase+".center",point.center,initial.center);
      positive(point.phase+".tint",point.lift);
    }
    if (!reduced) {
      positive("second.carry",samples.second.width-pickup.width);
      positive("second.partial",rest+2-samples.second.width);
      positive("third.carry",held.width-samples.second.width-1);
      positive("third.remaining",raised-held.width);
      positive("third.pending",held.pending);
      positive("release.visible",samples.release.width-rest);
      positive("recoil.compression",rest-samples.recoil.width);
    }
  } else {
    check("exited.pressure",samples.exited.lift,0);
    near("exited.width",samples.exited.width,rest);
    check("reentered.pressure",samples.reentered.lift,1);
    near("reentered.width",samples.reentered.width,held.width);
    check("final.cancel",final.events.cancel,1);
    check("final.click",final.events.click,0);
  }
}
