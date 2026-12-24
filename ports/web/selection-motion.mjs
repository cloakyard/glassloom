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
  let frame = 0, position = goal(), displayed = position, velocity = 0, grip;
  let sampledAt = 0, paintedAt = 0;
  const instant = () => !timing.duration || reduced.matches || contrast.matches;
  function schedule(now = win.performance.now()) {
    if (frame || signal.aborted) return;
    sampledAt = paintedAt = now;
    frame = win.requestAnimationFrame(draw);
  }
  // Integrate up to each change of direction, even if several contacts
  // arrive in a single frame. Only draw() advances the rail tint clock.
  function advance(now,target,still) {
    const response = grip == null ? travel : follow;
    const point = still ? {value:target,velocity:0} :
      response.sample(position,target,velocity,now-sampledAt);
    position = point.value;
    velocity = point.velocity;
    sampledAt = now;
  }
  function retarget(value,now) {
    if (frame && grip!=null) advance(Math.max(now,sampledAt),grip,instant());
    grip = value;
    schedule(now);
  }
  function draw(now) {
    frame = 0;
    // The animation timestamp can predate a just-delivered pointer event.
    now = Math.max(now,sampledAt);
    const target = grip ?? goal();
    const still = instant();
    const sample = still ? {lift:0,moving:false} : pressure.sample(now);
    const dt = now-paintedAt;
    paintedAt = now;
    advance(now,target,still);
    const moving = Math.abs(position-target)>.001 || Math.abs(velocity)>.05;
    if (!moving) { position = target; velocity = 0; }
    displayed = position;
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
      // A re-grip arrests travel at the last displayed position, even
      // when the next event is a hold and no pointermove arrives.
      const now = win.performance.now();
      if (!frame) displayed = goal();
      grip = position = displayed;
      velocity = 0;
      sampledAt = now;
      pressure.press(now);
      schedule(now);
      return position;
    },
    move(value) {
      // Repeated samples at the same stop must not wake a settled
      // surface. An in-flight spring already owns its next frame.
      if (grip===value) return;
      retarget(value,win.performance.now());
    },
    settle(from) {
      if (!frame) displayed = position = from;
      schedule();
    },
    release(cancelled) {
      const now = win.performance.now();
      pressure.release(now,cancelled);
      retarget(undefined,now);
    },
    refresh:schedule,
  };
}
