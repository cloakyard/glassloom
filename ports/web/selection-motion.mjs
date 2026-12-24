import {controlLift,createSpring} from "./spring.mjs";

// The binding, finger and travelling face can have different positions.
// A re-grip takes the visible position, and a quiet hold needs no timer.
export function selectionMotion(win,signal,goal,paint,spring) {
  const timing = {duration:245,bounce:.18,minimumLift:82,...spring};
  const pressure = controlLift(timing), travel = createSpring(timing);
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const contrast = win.matchMedia("(forced-colors: active), (prefers-contrast: more)");
  let frame = 0, position = goal(), velocity = 0, last = 0, tracking = false;
  function schedule() {
    if (frame || signal.aborted) return;
    last = win.performance.now();
    frame = win.requestAnimationFrame(draw);
  }
  function draw(now) {
    frame = 0;
    const target = goal();
    const still = !timing.duration || reduced.matches || contrast.matches;
    const sample = still ? {lift:0,moving:false} : pressure.sample(now);
    if (!tracking) {
      const point = still ? {value:target,velocity:0} :
        travel.sample(position,target,velocity,Math.max(0,now-last));
      position = point.value;
      velocity = point.velocity;
    }
    last = now;
    const moving = !tracking && (Math.abs(position-target)>.001 || Math.abs(velocity)>.05);
    if (!moving && !tracking) { position = target; velocity = 0; }
    paint(position,Math.min(1,sample.lift),moving || tracking);
    if (!signal.aborted && (moving || sample.moving)) frame = win.requestAnimationFrame(draw);
  }
  for (const media of [reduced,contrast]) media.addEventListener("change",()=>{
    pressure.reset();
    schedule();
  },{signal});
  signal.addEventListener("abort",()=>win.cancelAnimationFrame(frame),{once:true});
  return {
    get contrast() { return contrast.matches; },
    press() {
      if (!frame) position = goal();
      pressure.press(win.performance.now());
      schedule();
      return position;
    },
    move(value) {
      tracking = true;
      position = value;
      velocity = 0;
      schedule();
    },
    settle(from) {
      if (!frame) position = from;
      schedule();
    },
    release(cancelled) {
      tracking = false;
      pressure.release(win.performance.now(),cancelled);
      schedule();
    },
    refresh:schedule,
  };
}
