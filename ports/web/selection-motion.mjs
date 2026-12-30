import {controlLift,createSpring,motionClock} from "./spring.mjs";

// The binding, finger and travelling face can have different positions.
// A re-grip takes the visible position, and a quiet hold needs no timer.
export function selectionMotion(win,signal,goal,paint,spring,track,wake) {
  const timing = {duration:245,bounce:.18,minimumLift:82,...spring};
  const pressure = controlLift(timing), travel = createSpring(timing);
  // A finger moves the target continuously. Dampen that chase without
  // removing the spring or its velocity when the finger lets go.
  const follow = createSpring({duration:timing.followDuration ?? timing.duration});
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const contrast = win.matchMedia("(forced-colors: active), (prefers-contrast: more)");
  let frame = 0, position = goal(), displayed = position, velocity = 0, grip;
  let destination = position;
  const clock = motionClock(win);
  let sampledAt = 0, activation, travelStart, opticalMotion = false;
  const instant = () => !timing.duration || reduced.matches || contrast.matches;
  // Only the two-stop rail has elastic overtravel. Keep its solid
  // thumb inside the stops both on a preference change and on new input.
  const limit = value => track && reduced.matches && value!=null ? Math.max(0,Math.min(1,value)) : value;
  function schedule(now = win.performance.now(),optical = false) {
    if (signal.aborted) return;
    if (!frame) {
      sampledAt = Math.max(sampledAt,now);
      frame = clock.request(draw);
    } else if (opticalMotion) return;
    // A grip can catch a CSS-only animation. Keep the queued control
    // callback and put its surface behind it before the next frame.
    // Waiting for paint() would leave the glass a full tick behind.
    if (optical && !instant()) {
      opticalMotion = true;
      wake?.();
    }
  }
  function crossing(target,on,lo,hi) {
    while (hi-lo>.125) {
      const mid = (lo+hi)/2;
      if (Number(follow.sample(position,target,velocity,mid).value>=.5)===on) hi = mid;
      else lo = mid;
    }
    return (lo+hi)/2;
  }
  // Integrate up to each change of direction, even if several contacts
  // arrive in a single frame. Only draw() touches the DOM.
  function advance(now,target,still) {
    const response = grip == null ? travel : follow;
    const dt = now-sampledAt;
    // Lift and rail tint can outlast travel. Keep both clocks running,
    // but don't integrate a stationary face. A reversal can pass through
    // its destination with speed still to shed.
    if (position===target && velocity===0) {
      track?.(grip==null ? target : Number(target>=.5),dt,still);
      sampledAt = now;
      return;
    }
    const point = still ? {value:target,velocity:0} : response.sample(position,target,velocity,dt);
    if (track) {
      // A binding changes the rail immediately. Under direct contact,
      // split the interval at the thumb's crossing instead of tinting
      // the whole preceding frame. Only a crossing needs extra samples.
      const on = grip==null ? target : Number(point.value>=.5);
      let before = 0;
      const {omega} = follow;
      if (grip!=null && !still && omega && dt>0) {
        if (on!==Number(position>=.5)) {
          before = crossing(target,on,0,dt);
          track(1-on,before,false);
        } else if ((on ? velocity<0 : velocity>0) && velocity*point.velocity<=0) {
          // The critically damped follower has at most one turning point.
          // A quick reversal can cross the centre and come back entirely
          // between paints. Split only when the extremum reaches the far side.
          const turn = 1000*velocity/(omega*(velocity+omega*(position-target)));
          if (turn>0 && turn<dt && Number(follow.sample(position,target,velocity,turn).value>=.5)!==on) {
            const enter = crossing(target,1-on,0,turn);
            before = crossing(target,on,turn,dt);
            track(on,enter,false);
            track(1-on,before-enter,false);
          }
        }
      }
      track(on,dt-before,still);
    }
    position = point.value;
    velocity = point.velocity;
    sampledAt = now;
  }
  function retarget(value,now) {
    if (frame && grip!=null) advance(Math.max(now,sampledAt),grip,instant());
    grip = value;
    schedule(now,true);
  }
  // Changes from the keyboard, assistive activation or the host can
  // reverse an in-flight spring between paints. Finish the old interval
  // before following the new binding, preserving its release velocity.
  function commit(next) {
    const now = clock.input(activation);
    if (frame && grip==null && next!==destination)
      advance(Math.max(now,sampledAt),destination,instant());
    destination = next;
    schedule(now);
  }
  function draw(now) {
    frame = 0;
    // The animation timestamp can predate a just-delivered pointer event.
    now = clock.frame(Math.max(now,sampledAt));
    // Form reset can change the checkbox after the reset event returns.
    destination = goal();
    const target = grip ?? destination;
    const still = instant();
    const sample = still ? {lift:0,moving:false} : pressure.sample(now,true);
    advance(now,target,still);
    const moving = Math.abs(position-target)>.001 || Math.abs(velocity)>.05;
    if (!moving) {
      // A quiet hold can finish a fraction short of the exact midpoint.
      // Snap the rail to the same side as the final face and release.
      if (track && grip!=null && (position>=.5)!==(target>=.5))
        track(Number(target>=.5),0,still);
      position = target;
      velocity = 0;
      travelStart = undefined;
    }
    displayed = position;
    opticalMotion = !!sample.lift || sample.moving;
    const phase = travelStart===undefined ? Infinity : (now-travelStart)/timing.duration;
    const pending = paint(position,sample.lift,moving || grip != null,velocity,phase);
    if (!signal.aborted && (moving || sample.moving || pending)) frame = clock.request(draw);
  }
  function snap(now) {
    clock.cancel(frame);
    pressure.reset();
    grip = limit(grip);
    draw(now);
  }
  for (const media of [reduced,contrast]) media.addEventListener("change",()=>{
    // A re-grip or a suspended display can beat the next frame.
    // Settle the face and the rail together while input is still live.
    const now = win.performance.now();
    if (instant()) return snap(now);
    pressure.reset();
    // When motion resumes under a held finger, prime the surface just
    // like a new grip. The first lift must land in this frame's paint.
    if (grip!=null) {
      pressure.press(now);
      schedule(now,true);
    }
  },{signal});
  signal.addEventListener("abort",()=>clock.cancel(frame),{once:true});
  return {
    needsFrame:()=>!!frame && !signal.aborted && opticalMotion,
    get contrast() { return contrast.matches; },
    press(stamp) {
      // A re-grip arrests travel at the last displayed position, even
      // when the next event is a hold and no pointermove arrives.
      const now = clock.input(stamp);
      if (!frame || instant()) displayed = goal();
      else if (track) track(destination,Math.max(0,now-sampledAt),instant());
      grip = position = displayed;
      velocity = 0;
      travelStart = undefined;
      sampledAt = now;
      pressure.press(now);
      schedule(now,true);
      return position;
    },
    move(value,time) {
      // Repeated samples at the same stop must not wake a settled
      // surface. An in-flight spring already owns its next frame.
      value = limit(value);
      if (grip===value) return;
      const now = clock.input(time);
      if (!track) travelStart ??= now;
      retarget(value,now);
    },
    settle(from,next) {
      if (from<0 || next<0) {
        // An empty picker has no segment to travel to or from.
        clock.cancel(frame);
        frame = velocity = 0;
        travelStart = undefined;
        pressure.reset();
        opticalMotion = false;
        displayed = position = destination = next;
        paint(next,0,false);
        return;
      }
      if (!frame) displayed = position = from;
      commit(next);
    },
    // A synchronous checkbox change or controlled selection belongs to
    // the lift. Later host renders and keyboard changes keep their own time.
    activate(stamp,action) {
      const previous = activation;
      activation = stamp;
      try { action(); } finally { activation = previous; }
    },
    release(cancelled,stamp) {
      const now = clock.input(stamp);
      if (cancelled && instant() && !signal.aborted) {
        grip = undefined;
        return snap(now);
      }
      pressure.release(now,cancelled);
      retarget(undefined,now);
    },
    get destination() { return destination; },
    refresh(reset = false) {
      const next = goal();
      // A form reset dispatches before the browser updates checked.
      if (reset || next!==destination) commit(next);
    },
  };
}
