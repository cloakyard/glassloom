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
  // Stop at the crossing even when an entire lobe falls between frames.
  // A compressible cap can follow the first negative lobe back to rest.
  function firstZero(from,velocity,rebound = false) {
    if (!omega || (from===0 && velocity<=0)) return 0;
    const b = velocity+decay*from;
    if (!frequency) return b*from<0 ? -1000*from/b : Infinity;
    const phase = Math.atan2(from*frequency,-b);
    // Below rest, the next zero already ends the compression. Don't
    // select a crossing in the past or add a second negative arc.
    return 1000*(phase+(rebound || phase<0 ? Math.PI : 0))/frequency;
  }
  return {sample,omega,firstZero};
}

// Sample all three lengths on one clock. Keep the launch state fixed until
// a retarget so dropping intermediate frames cannot alter the trajectory.
export function createGlassMorph() {
  const omega = 2*Math.PI/.35;
  const axis = () => ({value:0, velocity:0, from:0, launch:0, target:0});
  const w = axis(), h = axis(), r = axis();
  let last = -Infinity, start = 0, active = false;
  function advance(a,t,envelope) {
    const delta = a.from-a.target;
    const coefficient = a.launch+omega*delta;
    a.value = a.target+(delta+coefficient*t)*envelope;
    a.velocity = (a.launch-omega*coefficient*t)*envelope;
  }
  function resting(a) {
    return Math.abs(a.value-a.target)<=.01 && Math.abs(a.velocity)<=.1;
  }
  function aim(a,target) {
    a.from = a.value;
    a.launch = a.velocity;
    a.target = target;
  }
  function settle(a) {
    a.value = a.from = a.target;
    a.velocity = a.launch = 0;
  }
  function stop() {
    settle(w);
    settle(h);
    settle(r);
    active = false;
  }
  function sample({width,height,radius},timeMs,reduceMotion=false) {
    if (!Number.isFinite(width) || width<=0 || !Number.isFinite(height) || height<=0 ||
        !Number.isFinite(radius) || !Number.isFinite(timeMs))
      throw new RangeError("Expected positive finite dimensions, a finite radius and a finite time");
    radius = Math.max(0,Math.min(radius,width/2,height/2));
    const first = last===-Infinity;
    last = Math.max(last,timeMs);
    // Even on reversal, sample the previous destination at this instant
    // before changing course. A disabled animation forgets its momentum.
    if (active && !reduceMotion) {
      const t = (last-start)/1000;
      if (t>=1) stop();
      else if (t>0) {
        const envelope = Math.exp(-omega*t);
        advance(w,t,envelope);
        advance(h,t,envelope);
        advance(r,t,envelope);
        if (resting(w) && resting(h) && resting(r)) stop();
      }
    }
    if (width!==w.target || height!==h.target || radius!==r.target) {
      aim(w,width);
      aim(h,height);
      aim(r,radius);
      start = last;
      active = true;
      if (first || resting(w) && resting(h) && resting(r)) stop();
    }
    if (reduceMotion && active) stop();
    // Rounding belongs to the visible shape. Keep the original spring
    // coordinates and speeds for the next change of direction.
    return {width:w.value,height:h.value,radius:Math.max(0,Math.min(r.value,w.value/2,h.value/2)),active};
  }
  return {sample};
}

// Smooth signed displacement over elapsed input time. A quiet hold ages
// the old speed fully, but the first move after it is recent travel.
// Integrating distance also preserves moves with identical timestamps.
const oneWindow = -Math.expm1(-1);
// For an actual projected value, integrate the entire sample interval.
// Treating a low-rate stream as a series of quiet holds inflates speed.
export function dragSpeed(speed,distance,elapsed,windowMs,continuous = false) {
  if (!windowMs) return 0;
  const interval = Math.max(Number.EPSILON,windowMs);
  const age = Math.max(0,elapsed)/interval;
  const lost = -Math.expm1(-age);
  const weight = age > 1 && !continuous ? oneWindow : age ? lost/age : 1;
  return (1-lost)*speed+distance*1000/interval*weight;
}

// A video or scroll can queue a paint before the first contact. Share
// one set of control steps across this window's surfaces. Whichever
// callback runs first samples the set, leaving new work for the next
// frame. Each surface keeps its own place behind any GPU readback.
const batches = new WeakMap();
export function motionFrame(win) {
  const pending = batches.get(win);
  if (pending) return pending;
  let steps, tick;
  function sample(time) {
    if (batches.get(win)!==batch) return;
    batches.delete(win);
    if (tick===undefined) return;
    win.cancelAnimationFrame(tick);
    // A long input task can leave the next callback stamped before
    // the stall. Keep normal frame times, but never replay more than
    // one 60 Hz interval of lag. Sample once for all controls and surfaces.
    time = Math.max(time,win.performance.now()-1000/60);
    for (const step of steps) {
      steps.delete(step);
      // A host callback may destroy another control or throw. Like
      // separate animation callbacks, the remaining steps still run.
      try { step(time); } catch (error) { win.reportError(error); }
    }
  }
  const batch = {sample,request(step) {
    (steps ??= new Set()).add(step);
    if (tick===undefined) tick = win.requestAnimationFrame(sample);
    return () => {
      if (steps.delete(step) && !steps.size && batches.get(win)===batch) {
        win.cancelAnimationFrame(tick);
        tick = undefined;
      }
    };
  }};
  batches.set(win,batch);
  return batch;
}

// Deliveries can trail the finger by an entire press. Age the optical
// response from input time, without rewinding past a displayed frame or
// advancing beyond this document's clock on a foreign timestamp.
export function motionClock(win) {
  let last = 0;
  const frame = time => last = Math.max(last,time);
  return {
    frame,
    request(step) { return motionFrame(win).request(step); },
    cancel(ticket) { if (ticket) ticket(); },
    // A discarded gesture has no position or velocity left to inherit.
    // A fresh press can already be waiting in that same event queue.
    reset() { last = 0; },
    input(stamp) {
      const now = win.performance.now();
      return frame(Number.isFinite(stamp) && stamp>=0 ? Math.min(now,stamp) : now);
    },
  };
}

// A short tap can start and end between two frames. Give its pressure
// pulse time to rise without delaying selection, seeking or cancellation.
// Evaluate the release analytically, even after a skipped display frame.
export function createLift(response, minimumMs = 72, landing = response, precision = .001) {
  if (!Number.isFinite(minimumMs) || minimumMs < 0)
    throw new RangeError("Expected a nonnegative minimum lift time");
  let from = 0, target = 0, velocity = 0, start = 0, release = Infinity;
  let curve = response, landed = Infinity, recovery, rebound, compressOnRelease;
  // A drag can keep painting after its pressure has settled. A capped
  // read may sleep earlier, while an uncapped face still shows overshoot.
  let settledAt = 0, cappedAt = Infinity, crestEnd = Infinity;
  const at = now => now>=landed ? {value:0,velocity:0} :
    curve.sample(from,target,velocity,Math.max(0,now-start));
  function retarget(next,now) {
    const point = at(now);
    start = now;
    settledAt = cappedAt = crestEnd = Infinity;
    // at() has already stopped at the selected crossing. Preserve the
    // visible compression and velocity if the user catches a returning cap.
    from = point.value;
    velocity = point.velocity;
    target = next;
    curve = next ? response : recovery || landing;
    // Choose any state-dependent return once at the turn, even when
    // the display skipped the entire press.
    if (!next && typeof curve==="function") curve = curve(from,velocity);
    // Catching a cancelled, descending plate can take it below rest
    // during the new press. Show that arc before the next release.
    if (next && response.compressible) rebound = true;
    // A cancellation below rest must finish that existing arc.
    if (!next) rebound = compressOnRelease || (rebound && from<0);
    landed = next ? Infinity : now+curve.firstZero(from,velocity,rebound);
    recovery = undefined;
    release = Infinity;
  }
  return {
    // Read the old face at input time, even if its release began
    // between frames. Preserve the signed velocity for the next grip.
    motion(now) {
      if (now >= release) retarget(0,release);
      const p = at(now);
      return !rebound && p.value<0 ? {value:0,velocity:0} : p;
    },
    press(now, displayed, speed = 0) {
      if (now >= release) retarget(0,release);
      retarget(1,now);
      // A travelling highlight can still be raised after its original
      // pressure pulse has ended. Start a new grip at that visible height.
      if (displayed!==undefined) {
        from = displayed;
        velocity = speed;
        if (displayed<0) rebound = true;
      }
    },
    // A custom return can either compress past rest (plate, slider)
    // or stop at the first crossing (released tab magnifier).
    release(now, cancelled = false, returnCurve, compress = !!returnCurve) {
      if (!target) return;
      recovery = cancelled ? undefined : returnCurve;
      compressOnRelease = !cancelled && compress;
      release = cancelled ? now : Math.max(now,start+minimumMs);
    },
    sample(now, cap = false) {
      if (now >= release) retarget(0,release);
      if (release===Infinity) {
        if (now>=settledAt) return {lift:target,moving:false};
        if (cap && now>=cappedAt && now<crestEnd) return {lift:1,moving:crestEnd!==Infinity};
      }
      const p = at(now);
      // Spring energy decreases even through reversals. Bound both the
      // remaining speed and excursion instead of timing out a long hold.
      // Sampling must never erase the velocity a later release inherits.
      const tolerance = Math.min(.05,precision*curve.omega);
      // Either component alone can prove motion. Keep the full norm
      // near rest, where two small components can still exceed the limit.
      const excursion = curve.omega*(p.value-target);
      const moving = release !== Infinity ||
        Math.max(Math.abs(p.velocity),Math.abs(excursion)) > tolerance ||
        Math.hypot(p.velocity,excursion) > tolerance;
      // Only the damped springs expose firstZero. The nonlinear button
      // load does not have this decreasing-energy guarantee.
      if (!moving && curve.firstZero) settledAt = now;
      // A capped lens hides the overshoot. At the next crossing its
      // speed bounds every later speed and, divided by omega, every
      // later displacement. Sleep only if both are already negligible.
      // Keep the analytical state for a release during the hidden arc.
      if (cap && target && moving && release===Infinity && p.value>=1 && curve.firstZero) {
        const crossing = curve.firstZero(p.value-1,p.velocity);
        // Until this crossing the capped value stays exactly one.
        // A visible second lobe still needs the original frame schedule.
        const visible = crossing!==Infinity &&
          Math.abs(curve.sample(p.value,1,p.velocity,crossing).velocity)>tolerance;
        cappedAt = now;
        crestEnd = visible ? now+crossing : Infinity;
        return {lift:1,moving:visible};
      }
      // Catching a descending face can carry it just below zero. Only
      // a compressible solid cap or plate can display that part of the arc.
      const value = moving ? p.value : target;
      const lift = rebound ? value : Math.max(0,value);
      // Only the rising side of a released compression is returning to
      // rest. Use the analytical velocity even after a missed frame.
      if (lift<0 && !target && p.velocity>0) return {lift,moving,recovering:true};
      return {lift:cap ? Math.min(1,lift) : lift, moving};
    },
    reset() {
      from = target = velocity = start = settledAt = 0;
      release = landed = cappedAt = crestEnd = Infinity;
      curve = response;
      recovery = rebound = compressOnRelease = undefined;
    },
  };
}

// Contact, release and re-grip share one clock. Only the optical lift
// observes a minimum duration. The binding always commits on release.
export function controlLift({duration,bounce,minimumLift = 72,releaseDuration = duration,releaseBounce = bounce}) {
  const press = createSpring({duration,bounce});
  const landing = releaseDuration === duration && releaseBounce === bounce
    ? press : createSpring({duration:releaseDuration,bounce:releaseBounce});
  return createLift(press,minimumLift,landing);
}

const settledReturn = createSpring({duration:380,bounce:.48});

// SwiftUI navigation plates rise ahead of the spring during the first
// part of a touch. Load the remaining distance with a short pulse whose
// value and slope vanish at both ends. A turn inside the pulse inherits
// its velocity, even when no frame was painted before release.
const navigationSpring = createSpring({duration:260,bounce:.38});
const navigationLoad = {
  omega:navigationSpring.omega,
  sample(from,to,velocity,ms) {
    const point = navigationSpring.sample(from,to,velocity,ms);
    const span = 80;
    if (ms>0 && ms<span) {
      const t = ms/span, u = t*(1-t), gain = .75*(to-from);
      point.value += gain*u*u;
      point.velocity += gain*u*(1-2*t)*(2000/span);
    }
    return point;
  },
};

export function navigationLift() {
  return createLift(navigationLoad,0,settledReturn);
}

const buttonGain = lift => 2*Math.sqrt(Math.max(0,lift));

// The 27.3 button grows continuously from contact. A brief tap usually
// changes only the tint, while a second grip can catch a rising face.
// Integrate a load increasing with the fifth power of elapsed time.
// The resulting sixth-power envelope has no delay or minimum pulse.
const buttonLoad = {
  omega:40, compressible:true,
  sample(from,to,velocity,ms) {
    if (!ms) return {value:from,velocity};
    const load = (ms*(1+buttonGain(from))/150)**6;
    const remaining = Math.exp(-load);
    // The critically damped velocity term survives a change of target.
    // Zero carry and zero grip need no decay. Keep both products below
    // so a zero launch still has the same sign through the turn.
    const age = ms/25, tail = velocity===0 ? 1 : Math.exp(-age);
    // A rapid re-grip can catch a face that is raised but barely moving.
    // Subtract 20 ms of travel so a fast first turn alone can't trigger
    // the catch. Close a fraction of the remaining gap with a critically
    // damped step, starting at zero displacement and velocity.
    const grip = Math.min(1,buttonGain(from-Math.abs(velocity)/50));
    const u = 2*age, decay = grip===0 ? 0 : Math.exp(-u);
    const caught = grip*(1-(1+u)*decay);
    const rate = grip*80*u*decay;
    return {
      value:from+(to-from)*(-Math.expm1(-load)+remaining*caught)+velocity*ms/1000*tail,
      velocity:(to-from)*remaining*(6*load*1000/ms*(1-caught)+rate)+velocity*(1-age)*tail,
    };
  },
};

// A face still growing at lift needs a stiffer return to arrest its
// rise. Keep the incoming velocity. A settled face uses the old spring.
function buttonReturn(lift,velocity) {
  const w = settledReturn.omega;
  // A lightly loaded face can still carry considerable upward speed.
  // Bound the added stiffness and fade it smoothly into the normal
  // return as the lift catches up to the velocity.
  const gain = buttonGain(lift);
  const excess = Math.max(0,velocity-4*w*Math.max(0,lift));
  const z = 40*(gain*excess);
  const extra = gain*Math.max(0,velocity)-w*Math.expm1(-z*z);
  const omega = w+extra;
  return extra ? createSpring({duration:2000*Math.PI/omega,bounce:.48}) : settledReturn;
}

export function buttonLift() {
  // A re-grip can catch a very small residual and amplify it on the
  // next touch. Keep that position through the change of target.
  return createLift(buttonLoad,0,buttonReturn,1e-10);
}
