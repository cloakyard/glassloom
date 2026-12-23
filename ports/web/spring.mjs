// The same analytical response as GlassSpring. Public time is in ms,
// velocities in units per second, independent of the event/display rate.
export function createSpring({duration = 350, bounce = 0} = {}) {
  if (!Number.isFinite(duration) || duration < 0 || !Number.isFinite(bounce) || bounce < 0 || bounce >= 1)
    throw new RangeError("Expected nonnegative milliseconds and bounce in [0, 1)");
  const omega = duration ? 2000*Math.PI/duration : 0;
  if (!Number.isFinite(omega)) throw new RangeError("Spring duration is too small");
  const decay = omega*(1-bounce);
  const frequency = omega*Math.sqrt(bounce*(2-bounce));
  function sample(from,to,velocity,elapsed) {
    if (!Number.isFinite(elapsed) || elapsed < 0 || !Number.isFinite(from) ||
        !Number.isFinite(to) || !Number.isFinite(velocity))
      throw new RangeError("Expected finite spring values and nonnegative time");
    if (!omega) return {value:to,velocity:0};
    if (!elapsed) return {value:from,velocity};
    const t = elapsed/1000, a = from-to;
    const envelope = Math.exp(-decay*t);
    if (!envelope) return {value:to,velocity:0};
    const s = frequency ? Math.sin(frequency*t)/frequency : t;
    const c = frequency ? Math.cos(frequency*t) : 1;
    return {
      value:to+envelope*(a*c+(velocity+decay*a)*s),
      velocity:envelope*(velocity*c-(decay*decay*a+frequency*frequency*a+decay*velocity)*s),
    };
  }
  return {sample,omega};
}

// A short tap can start and end between two frames. Give its pressure
// pulse time to rise without delaying selection, seeking or cancellation.
// Evaluate the release analytically, even after a skipped display frame.
export function createLift(response, minimumMs = 72) {
  let from = 0, target = 0, velocity = 0, start = 0, release = Infinity;
  const at = now => response.sample(from,target,velocity,Math.max(0,now-start));
  function retarget(next,now) {
    const point = at(now);
    start = now;
    // The visible face cannot shrink below rest. A new contact during
    // the hidden undershoot should start from the displayed surface.
    from = Math.max(0,point.value);
    velocity = point.value < 0 ? 0 : point.velocity;
    target = next;
    release = Infinity;
  }
  return {
    press(now) {
      if (now >= release) retarget(0,release);
      retarget(1,now);
    },
    release(now, cancelled = false) {
      if (target) release = cancelled ? now : Math.max(now,start+minimumMs);
    },
    sample(now) {
      if (now >= release) retarget(0,release);
      const p = at(now);
      const moving = release !== Infinity || (response.omega && (now-start)*response.omega < 14000 &&
        (Math.abs(p.value-target) > .001 || Math.abs(p.velocity) > .05));
      if (!moving) { from = target; velocity = 0; }
      return {lift:moving ? Math.max(0,p.value) : target, moving:!!moving};
    },
    reset() { from = target = velocity = start = 0; release = Infinity; },
  };
}
