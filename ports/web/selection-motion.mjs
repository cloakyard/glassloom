import {controlLift,createSpring} from "./spring.mjs";

// The binding, finger and travelling face can have different positions.
// A re-grip takes the visible position, and a quiet hold needs no timer.
export function selectionMotion(win,signal,goal,paint,spring) {
  const timing = {duration:245,bounce:.18,minimumLift:82,...spring};
  const pressure = controlLift(timing), travel = createSpring(timing);
  // A finger moves the target continuously. Dampen that chase without
  // removing the spring or its velocity when the finger lets go.
  const follow = createSpring({duration:timing.followDuration ?? timing.duration});
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const contrast = win.matchMedia("(forced-colors: active), (prefers-contrast: more)");
  let frame = 0, position = goal(), velocity = 0, last = 0, grip;
  function schedule() {
    if (frame || signal.aborted) return;
    last = win.performance.now();
    frame = win.requestAnimationFrame(draw);
  }
  function draw(now) {
    frame = 0;
    const target = grip ?? goal();
    const still = !timing.duration || reduced.matches || contrast.matches;
    const sample = still ? {lift:0,moving:false} : pressure.sample(now);
    const dt = Math.max(0,now-last);
    const response = grip == null ? travel : follow;
    const point = still ? {value:target,velocity:0} : response.sample(position,target,velocity,dt);
    position = point.value;
    velocity = point.velocity;
    last = now;
    const moving = Math.abs(position-target)>.001 || Math.abs(velocity)>.05;
    if (!moving) { position = target; velocity = 0; }
    const pending = paint(position,Math.min(1,sample.lift),moving || grip != null,dt,still);
    if (!signal.aborted && (moving || sample.moving || pending)) frame = win.requestAnimationFrame(draw);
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
      // A re-grip arrests travel at the last displayed position, even
      // when the next event is a hold and no pointermove arrives.
      grip = position;
      velocity = 0;
      pressure.press(win.performance.now());
      schedule();
      return position;
    },
    move(value) {
      // Repeated samples at the same stop must not wake a settled
      // surface. An in-flight spring already owns its next frame.
      if (grip===value) return;
      grip = value;
      schedule();
    },
    settle(from) {
      if (!frame) position = from;
      schedule();
    },
    release(cancelled) {
      grip = undefined;
      pressure.release(win.performance.now(),cancelled);
      schedule();
    },
    refresh:schedule,
  };
}
