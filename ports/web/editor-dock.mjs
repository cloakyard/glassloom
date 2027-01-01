import {bindContact,canShowFocus,changedAttribute,choiceAt,claimTouch,watchAncestorScroll} from "./contact.mjs";
import {createLift,createSpring,dragSpeed,motionClock} from "./spring.mjs";
import {availableTab, dockScale, editorBreakpoints, editorDefaults, spaciousDock, tabAccessory, tabGlideLift, tabTransit, watchEditorSpace} from "./editor-space.mjs";

const translate = (x,y) => "translate("+x+"px,"+y+"px)";
const contains = (box,x,y) => x >= box.left && x < box.right && y >= box.top && y < box.bottom;

// Validate before bindTabs installs listeners or changes panel visibility.
export function dockOptions(options) {
  if (options.outsideRelease !== undefined && !["cancel","select"].includes(options.outsideRelease))
    throw new RangeError("Expected outsideRelease to be cancel or select");
  const spring = {...editorDefaults.spring,...options.spring};
  const {duration,reversalImpulse,velocityWindow,lift} = spring;
  if (!Number.isFinite(velocityWindow) || velocityWindow < 0 || !Number.isFinite(reversalImpulse) ||
      reversalImpulse < 0 || reversalImpulse > 1)
    throw new RangeError("Expected a nonnegative velocity window and a reversal impulse from 0 to 1");
  spring.response = createSpring({duration});
  // The tablet reaches a fresh touch destination in about half the
  // phone time. Pressure, drag follow and landing have separate clocks.
  spring.phoneSwitch = createSpring({duration:spring.phoneSwitchDuration ?? duration*.9});
  spring.tabletSwitch = createSpring({duration:spring.tabletSwitchDuration ?? duration*.45});
  // The touch outline is still settling after the center arrives.
  // One free oscillation gives it a softer return than reversing travel.
  const pressPeriod = duration*.65;
  spring.pressPeriod = pressPeriod;
  function outline(period,delay,bounce) {
    const wave = createSpring({duration:spring.switchShapeDuration ?? period,bounce});
    return {wave,delay,end:wave.firstZero(0,wave.omega,true)};
  }
  // The compact bar starts flexing with pressure and stays wide after
  // arrival. The top bar rises later and completes its rebound sooner.
  spring.phoneOutline = outline(duration*2,0,.85);
  spring.tabletOutline = outline(duration*1.3,pressPeriod/4,.75);
  // Both bars carry the trailing rim past the grip on the same clock.
  spring.rimPeriod = spring.switchShapeDuration ?? duration*1.5;
  // In a compact bar the moving rim also carries the symbol tint.
  // A shorter trail matches the phone turns without speeding up the
  // tablet's whole-label handoff. A custom period covers both layouts.
  spring.follow = createSpring({duration:spring.followDuration ?? Math.min(215,duration)});
  spring.phoneFollow = spring.followDuration==null && duration>190
    ? createSpring({duration:190}) : spring.follow;
  const widthPeriod = spring.widthDuration ?? Math.min(300,duration);
  spring.width = createSpring({duration:widthPeriod,bounce:spring.bounce});
  spring.resize = ratio => ratio>1 && spring.widthDuration===undefined
    ? createSpring({duration:widthPeriod*Math.min(2,ratio),bounce:spring.bounce})
    : spring.width;
  spring.pull = createSpring({duration:spring.pullDuration ?? Math.min(300,duration),
    bounce:spring.pullBounce ?? spring.bounce});
  if (!Number.isFinite(lift) || lift < 0 || lift > 4)
    throw new RangeError("Expected a lens lift within the four pixel inset");
  if (spring.edgeTravel !== undefined && (!Number.isFinite(spring.edgeTravel) || spring.edgeTravel < 0))
    throw new RangeError("Expected nonnegative tab edge travel");
  if (spring.widthTransition !== undefined &&
      (!Number.isFinite(spring.widthTransition) || spring.widthTransition <= 0 || spring.widthTransition > 1))
    throw new RangeError("Expected a tab width transition above zero and at most one");
  const press = createSpring({duration:pressPeriod,bounce:spring.bounce});
  // Fraction of a switch's spring energy above that of the press,
  // comparing equal mass and displacement. The same timing choices
  // govern the shoulders both on the way up and at lift.
  spring.excess = motion => motion.omega ? Math.max(0,1-(press.omega/motion.omega)**2) : 0;
  // A slower switch leaves no spare energy for a second width response.
  spring.rimLoad = Math.min(1,2*spring.excess(spring.tabletSwitch));
  if (spring.rimLoad) spring.rim = createSpring({duration,bounce:.8});
  const minimum = spring.minimumLift ?? Math.min(72,duration*.25);
  const release = createSpring({duration:spring.releaseDuration ?? duration*.65,
    bounce:spring.releaseBounce ?? spring.bounce});
  // A settled touch or drag stays wide longer after lift. Keep quick
  // taps on their own clock. The plate can still compress independently.
  spring.touchCurve = (stretch,hold=1) => spring.releaseDuration===undefined
    ? createSpring({duration:pressPeriod+(duration*.95*stretch-pressPeriod)*hold,
        bounce:spring.releaseBounce ?? spring.bounce}) : release;
  spring.touchReturn = spring.touchCurve(1);
  spring.makeLift = () => createLift(press,minimum,release);
  // A drag hands off a fully raised lens. Let it shrink a little more
  // slowly than a tap, independently of the distance left to travel.
  spring.dragReturn = spring.releaseDuration===undefined
    ? createSpring({duration:duration*.8,bounce:spring.releaseBounce ?? spring.bounce}) : release;
  // Both rise under the same finger. On lift the bar returns even when
  // the magnifier still has a long way to travel to its destination.
  spring.plateReturn = createSpring({duration:spring.plateDuration ?? spring.releaseDuration ?? duration,
    bounce:spring.plateBounce ?? spring.releaseBounce ?? options.spring?.bounce ?? .35});
  spring.plate = spring.makeLift();
  return {...options,spring,breakpoints:editorBreakpoints(options.breakpoints)};
}

// The inner face can lift and stretch without moving the contact bounds
// or scaling the selection's translation. The GPU reads this
// same face. A stationary finger needs no frames after the lift settles.
function lensFeedback(face,win,spring,invalidate,advance,span,clock,deflection) {
  let frame = 0, held = false, value = 0, grip;
  let direct = false, input, heldSince, coast;
  let plateLift = 0, plateMoving = false;
  let travel = 0, turnFrom = 0, lastMove = 0, pull = 0, deformation = 0, sweep = 0, strain = 0;
  let smoothing = false, impulse, outline = 0, compression = 0, slip = 0, spread = 0;
  const projection = {rate:0,offset:0,outline:0};
  tabTransit.set(face,projection);
  let transit;
  let rimReturn, rimShift = 0, rimWidth = 0;
  let bend, releasedBend;
  let load = 0, recoil, tension = 0, flex = 0;
  const response = spring.makeLift();
  // The two axes share the same press. Horizontal momentum can shorten
  // the return along the bar while the top and bottom are still raised.
  const normal = spring.makeLift();
  let split = false;
  let verticalLift = 0, releaseStrain = 0, edgeRate = 0;
  let magnifier;
  function setPressure(next) {
    if (next===value) return;
    value = next;
    face.style.setProperty("--gl-lens-lift",String(value));
  }
  // The grip runs out of travel well before the finger stops pulling.
  // Integrate that extra load separately, including between paints.
  function force(now) {
    return recoil ? spring.pull.sample(recoil.value,load,recoil.velocity,Math.max(0,now-recoil.start))
      : {value:load,velocity:0};
  }
  function resist(next,now) {
    if (load===next || !spring.pull.omega) return;
    recoil = {...force(now),start:now};
    load = next;
    schedule();
  }
  // Integrate a 12 ms response to the 65 ms decaying velocity impulse.
  // Keep the same clocks as GlassTabView. A turn passes through neutral
  // even if opposite displacements arrive in a single contact packet.
  function stretchAt(now) {
    const dt = Math.max(0,now-lastMove);
    if (dt>=320) return 0;
    const slow = Math.exp(-dt/65);
    if (!smoothing) return travel*slow;
    const fast = Math.exp(-dt/12);
    return turnFrom*fast+travel*(slow-fast)*(65/53);
  }
  // On a wide bar the shoulders close during travel and open again
  // after the grip slows down. Carry the wave through a reversal. Both
  // shoulders see the same distance, regardless of layout direction.
  function rimAt(wave,now) {
    const dt = Math.max(0,now-wave.time);
    const p = spring.rim.sample(wave.value,0,wave.velocity,dt);
    p.load = wave.load*Math.exp(-2*dt/spring.pressPeriod);
    // Retire with the existing 320 ms velocity tail. Apply the same
    // envelope at the next contact even when no frame has intervened.
    if (dt>220) {
      const fade = 1-ease((dt-220)/100);
      p.value *= fade;
      p.velocity *= fade;
      p.load *= fade;
    }
    return p;
  }
  function displace(at,distance) {
    if (bend && at-bend.time>=320) bend = undefined;
    const p = bend ? rimAt(bend,at) : {value:0,velocity:0,load:0};
    // Each slot of travel loads both responses equally. Their difference
    // starts at zero, so no input step can instantly inflate the lens.
    // Cap stored travel at two slots, including rapid repeated turns.
    const step = Math.min(2-p.load,Math.abs(distance)/Math.max(1,grip.width));
    p.load += step;
    p.value += step;
    p.velocity += step*spring.rim.omega;
    p.start = bend?.start ?? at;
    p.time = at;
    bend = p;
  }
  function sweepStrain(now,drag) {
    // Fade the old sweep through lift, even if the next finger is
    // already down. A new stroke starts loading its own spring at once.
    const releasing = releasedBend && now-releasedBend.lift<65;
    const wave = releasing ? releasedBend : bend;
    if (!wave || now-wave.time>=320) return drag;
    const mix = ease((now-wave.start)/spring.pressPeriod-.25);
    if (!mix) return drag;
    const p = rimAt(wave,now);
    const strain = 1.25*(p.load-p.value)*(1-pull)*value;
    const release = releasing ? 1-ease((now-wave.lift)/65) : 1;
    return drag+(strain-drag)*mix*release*spring.rimLoad;
  }
  function updateOutline(now,pressure) {
    outline = compression = slip = spread = 0;
    if (!impulse) return;
    const elapsed = Math.max(0,now-impulse.start);
    const {curve,speed} = impulse;
    const t = speed ? Math.max(0,elapsed-curve.delay) : 0;
    if ((speed ? t>=curve.end : elapsed>=320) || (!held && !pressure)) {
      impulse = undefined;
      return;
    }
    // Preserve the last painted shape through a second touch.
    if (impulse.from || impulse.compression || impulse.slip || impulse.spread) {
      // At low travel the trailing edge leaves from rest. The critical
      // decay (1+2t) exp(-2t) has the same area as the fast exponential,
      // with zero initial slope. Blend without adding a second clock.
      const t = elapsed/65;
      const fade = Math.exp(-t);
      const carry = rimReturn ? fade*(1+rimReturn.inertia*((1+2*t)*fade-1)) : fade;
      outline = impulse.from*carry;
      compression = impulse.compression*carry;
      slip = impulse.slip*carry;
      spread = impulse.spread*carry;
    }
    // The leading shoulder lands first. The trailing shoulder then
    // recoils, moving the optical center without moving the hit target.
    // Keep the initial lag inside the distance the grip has travelled.
    if (speed && elapsed<spring.rimPeriod) {
      const phase = elapsed/spring.rimPeriod;
      const {motion,distance} = impulse;
      const grip = motion.sample(0,1,0,elapsed);
      // A critical unit step has peak velocity omega/e. Carry its
      // motion through the turn as the pressure wave changes direction.
      const rate = grip.velocity*Math.E/motion.omega;
      const carry = Math.min(1,rate*(3*Math.PI*phase-1));
      const lag = carry-Math.sin(2*Math.PI*phase);
      // Let the rim trail with kinetic energy. Normalize one velocity
      // by this switch's peak and the other by the dock's frequency,
      // so changing the overall duration preserves the shape. Weight
      // both ends of the crossing to leave launch and arrival at rest.
      const pace = Math.min(1,grip.velocity/spring.response.omega);
      const trail = impulse.leverage*rate*pace*grip.value*(1-grip.value);
      const wave = .03*lag*Math.min(1,4*grip.value);
      // While the grip outruns the pressure spring, the shoulders
      // also store energy later in the crossing. Combine that load
      // with the launch lag without adding a second clock. Both
      // edges follow the same fraction, including unequal labels.
      const launch = Math.min(grip.value/2,pace*pace/4)*(1-grip.value)**2;
      const load = impulse.excess*grip.value**3*rate**2;
      const delay = Math.hypot(launch,load);
      const drift = (wave-trail-delay)*Math.min(1,4*(1-phase));
      slip += distance*drift;
      spread += impulse.change*Math.max(-grip.value,Math.min(1-grip.value,drift));
    }
    if (!t) return;
    const wave = curve.wave.sample(0,0,speed,t);
    outline += wave.value*(impulse.tablet ? pressure**4 : pressure);
    // Unload the compact bar as it opens. Arrive at the first crossing
    // with zero compression and zero compression speed.
    const remaining = Math.max(0,1-2*t/curve.end);
    compression = Math.min(1,compression+impulse.load*pressure*remaining**2);
    // A pickup between launch and contraction carries part of the free
    // wave. The rest decays from the last painted pose just like an
    // immediate drag. Neither edge should jump at the phase boundary.
    if (rimReturn?.carry) {
      const {carry,dragAt,pickup} = rimReturn;
      const fade = (1-pickup)*Math.exp(-Math.max(0,now-dragAt)/65);
      outline = outline*pickup+carry.outline*fade;
      slip = slip*pickup+carry.slip*fade;
      spread = spread*pickup+carry.spread*fade;
    }
  }
  function relaxOutline(now,interrupted=false) {
    if (interrupted) catchRim();
    if (impulse?.speed || interrupted) impulse = outline || compression || slip || spread
      ? {start:now,from:outline,compression,slip,spread,speed:0} : undefined;
  }
  // Carry the painted rim into a new press or the first drag sample.
  function catchRim() {
    slip += rimShift;
    spread += rimWidth;
    rimShift = rimWidth = 0;
    rimReturn = undefined;
  }
  // Hand off over half a press period centered on the start of the
  // inward bend. Keep the same fraction for this entire stroke.
  function pickupAt(now) {
    return holdWeight((now-rimReturn.start)/spring.pressPeriod);
  }
  function holdWeight(age) {
    return ease(2*age-1.5);
  }
  // The shoulder recovers over five quarters of the press period.
  // Sample it at contact time too, even if no frame ran since press.
  function shoulderLoad(now) {
    if (!rimReturn?.shoulder) return 0;
    const age = (now-rimReturn.start)/spring.pressPeriod;
    const pickup = rimReturn.pickup ?? pickupAt(now);
    return pickup*(1-ease((age-2)*.8));
  }
  function landRim(now,restraint) {
    rimShift = rimWidth = 0;
    if (!rimReturn) return;
    const {start,curve,speed,reach,span,opening,transfer} = rimReturn;
    const elapsed = Math.max(0,now-start);
    if (rimReturn.shoulder) {
      // A fast switch continues closing at the trailing edge even under
      // a stationary finger. The pressure period sets the delay. Lifting
      // the plate frees the trailing edge before the lens itself falls.
      const t = elapsed/spring.pressPeriod;
      if (t<1) return;
      const fall = 1-ease((t-2)*.8);
      if (!fall) {
        rimReturn = undefined;
        return;
      }
      let rise = ease((t-1)*1.5);
      if (rimReturn.bendAtLift!==undefined)
        rise = rimReturn.bendAtLift+(rise-rimReturn.bendAtLift)*rimReturn.continuation;
      const free = Math.max(0,1-plateLift)*fall;
      const load = rimReturn.dragAt===undefined ? fall : restraint;
      const bend = span*rise*load*Math.sqrt(Math.max(0,value));
      rimWidth = -bend*(1+free);
      // As the plate drops, keep the trailing shoulder in place. At
      // full release the shift covers half the contracted width.
      rimShift = reach*bend*(.375+free*.625);
      return;
    }
    // A quick lift carries the opening wave through the pressure fade.
    const half = curve.end/2;
    const time = Math.max(0,elapsed-curve.delay/2);
    const recovery = Math.max(0,(time-half)/(half*1.5));
    if (recovery>=1) {
      rimReturn = undefined;
      return;
    }
    // Slow the returning arc to zero velocity at rest. The first
    // crossing retains the speed of the freely moving spring.
    const phase = recovery ? half*(1+recovery*(1.5-.5*recovery**2)) : time;
    const wave = curve.wave.sample(0,0,speed,phase).value;
    // The raised lens already has broad shoulders. Feed in the full
    // compression as it lands, without a speed jump at either crossing.
    const rise = ease(time/curve.delay);
    const settled = ease(.5+(time-half)/curve.delay);
    rimWidth = span*wave*rise*(opening+(1-opening)*settled);
    // Recenter over four fifths of the returning half-cycle. The
    // shoulders finish relaxing around an already stationary label.
    const carry = 1-.5*Math.max(0,wave)*plateLift;
    const recenter = ease((time/half-1.5)/.8);
    rimShift = reach*ease(elapsed/transfer)*(1-recenter)*carry;
  }
  function ease(t) {
    t = Math.max(0,Math.min(1,t));
    return t*t*(3-2*t);
  }
  function draw(now) {
    frame = 0;
    now = clock.frame(now);
    const following = held && advance(now);
    if (transit) {
      // A critical switch travels fastest at one time constant. Keep
      // that velocity pulse through lift and carry the painted value
      // into a second switch even when no frame landed between touches.
      const age = Math.max(0,now-transit.start)*transit.omega/1000;
      projection.rate = (transit.carry+transit.drive*age)*Math.exp(-age);
      if (age>=1 && projection.rate<.001) {
        transit = undefined;
        projection.rate = 0;
      }
    }
    if (recoil) {
      const p = force(now);
      const rate = p.velocity/spring.pull.omega;
      if (Math.abs(p.value-load)<.001 && Math.abs(rate)<.001) recoil = null;
      tension = recoil ? Math.max(-1,Math.min(1,p.value)) : load;
      // Strain follows the change in spring energy. Loading lengthens
      // the plate, unloading compresses it, a hold leaves a small bias.
      flex = Math.max(-1,Math.min(1,.15*Math.abs(tension)+(recoil ? 3.5*tension*rate : 0)));
    }
    // A shared press has one analytical trajectory. Keep both input
    // histories so a horizontal throw can still detach the vertical axis
    // at the exact release time, even between two display callbacks.
    const pressurePoint = response.sample(now);
    const {lift,moving} = pressurePoint;
    const rise = split ? normal.sample(now) : pressurePoint;
    const carried = magnifier?.sample(now,true);
    if (carried && !carried.moving && !held) magnifier = undefined;
    // Let a touch plate finish falling under a mouse grip. Track its
    // motion separately because it can pass through zero at speed.
    const plate = (direct || plateMoving) && spring.plate.sample(now,true);
    plateMoving = plate && plate.moving;
    // Keep the first compression on landing. Catch it with its signed
    // velocity on a new press, including between animation frames.
    plateLift = plate ? Math.max(-.15,plate.lift) : 0;
    projection.recovering = !!plate?.recovering;
    const pressure = Math.min(1,lift);
    setPressure(Math.max(pressure,carried?.lift ?? 0));
    verticalLift = Math.max(value,Math.min(1,rise.lift));
    const residual = travel || turnFrom ? stretchAt(now) : 0;
    const stretch = Math.abs(residual) > .01 ? residual : 0;
    // On 27.3 both directions widen during a continuous sweep. Keep
    // signed velocity through the turn and let the stretch fall to
    // zero as the finger reverses. The switch rebound can still narrow.
    // A drag that picks up a contracting rim inherits the squeeze.
    // Transfer that load to the sweep instead of widening on contact.
    const restraint = rimReturn?.dragAt===undefined ? 0 :
      shoulderLoad(now)*(1-ease((now-rimReturn.dragAt)/(1.25*spring.pressPeriod)));
    const drag = stretch*Math.sqrt(Math.abs(stretch))*(1-pull)*pressure*(1-restraint);
    updateOutline(now,pressure);
    sweep = Math.max(-1,Math.min(1,drag+outline));
    // A single half-cycle redistributes the remaining energy between
    // widening and leaning into the stop. A fast switch carries the
    // width through the turn. A slower switch spreads early at the edge.
    let impact = 0, lean = 0;
    edgeRate = 0;
    if (coast) {
      const phase = (now-coast.start)*spring.touchReturn.omega/1000;
      if (phase>=Math.PI || !pressure) coast = undefined;
      else {
        const {energy,edge,load,reach} = coast;
        const wave = Math.sin(phase), front = 1+Math.cos(phase);
        const wall = (1-load)*edge;
        impact = energy*wave*(load+wall*front**2);
        // The leading edge first compresses the lens, then lets it
        // rise while it is still wide. Use the phase derivative of
        // sin(phase) * (1 + cos(phase)) / 2, even on a missed paint.
        edgeRate = Math.min(1,energy)*wall*front*(2*front-3)/2;
        // At speed the trailing shoulder initially holds the rim back.
        // Both terms vanish at the end, even across a missed frame.
        const brake = Math.min(1,2*energy)*(.5*(1-load)+load*front);
        lean = reach*wave*(1-brake);
      }
    }
    const free = sweepStrain(now,Math.abs(drag))+outline;
    strain = Math.max(-1,Math.min(1,free+impact));
    // Only the part of the pulse that visibly widens the lens can
    // compress it vertically. Respect the same limit at saturation.
    releaseStrain = Math.max(0,strain-Math.max(0,free));
    deformation = Math.abs(drag)-pull*pressure;
    const pad = Math.max(-1,Math.min(4,spring.lift*lift));
    const width = span() || grip.width;
    landRim(now,restraint);
    const limit = Math.min(8,width/4);
    // A re-grip moves the painted rim into spread. Keep enough room
    // for both shoulders to close on wide labels without clipping the
    // first frame of the new press. Outward travel retains its limit.
    const inward = Math.max(limit,Math.min(width/8,grip.height/3));
    const x = Math.min(4,pad+Math.abs(stretch))+Math.max(-inward,Math.min(limit,spread/2))+rimWidth/2;
    const y = Math.max(-1,Math.min(4,spring.lift*rise.lift))-.35*Math.abs(stretch);
    // The rail stops the marker, not the raised rim. At most the
    // extra horizontal padding can shift toward the moving shoulder.
    // Keep it in slip so a new press can catch the painted offset.
    const room = Math.max(0,2*x);
    if (room) slip += Math.max(-room,Math.min(room,deflection()));
    // A new impulse or a reversal can be exactly zero at this instant.
    const turning = smoothing && (travel || turnFrom) && now-lastMove<320;
    const animate = moving || rise.moving || carried?.moving || stretch || turning || rimReturn;
    // A re-grip inherits the running pulse. Keep it out of the slip
    // snapshot or the second press would apply the same offset twice.
    // Preserve the free crest before strain clips it. Bound compounded
    // re-grips, and leave a custom outline on its own clock.
    projection.outline = spring.switchShapeDuration===undefined ? Math.min(1.5,outline) : 0;
    projection.offset = slip+lean+rimShift;
    const offset = projection.offset ? "translateX("+projection.offset+"px) " : "";
    face.style.transform = !animate && !held ? "" : offset+"scale("+(1+2*x/width)+","+(1+2*y/grip.height)+")";
    // The layer follows this pending sample even when invalidate() joins
    // an existing paint. Always update the pressure before that paint.
    if (animate || following || recoil || plateMoving || impulse || coast) schedule();
    else {
      transit = undefined;
      projection.rate = turnFrom = travel = 0;
    }
    invalidate?.();
  }
  function schedule() {
    if (!frame) frame = clock.request(draw);
  }
  return {
    shoulderLoad,
    get returningRim() { return !!rimReturn; },
    get pending() { return !!frame; },
    get value() { return value; },
    get verticalLift() { return verticalLift; },
    get releaseStrain() { return releaseStrain; },
    get edgeRate() { return edgeRate; },
    get plateLift() { return plateLift; },
    get deformation() { return deformation; },
    get sweep() { return sweep; },
    get strain() { return strain; },
    get compression() { return compression; },
    get tension() { return tension; },
    get flex() { return flex; },
    resist,
    switchAt(now,distance,width,tablet,change) {
      const curve = tablet ? spring.tabletOutline : spring.phoneOutline;
      if (!curve.wave.omega || !distance || !spring.lift) return;
      // Both 27.3 bars widen on a new press in either direction.
      // Travel between slot centers sets the impulse. Only the drag
      // term carries signed finger velocity.
      const slots = Math.abs(distance)/Math.max(1,width);
      const amount = Math.min(tablet ? 2 : 1,slots);
      const speed = amount*curve.wave.omega;
      const motion = tablet ? spring.tabletSwitch : spring.phoneSwitch;
      // Limit leverage across many destinations to two slot widths.
      // The additional trail cannot exceed 1/8 of that travel.
      const travel = Math.sign(distance)*Math.min(Math.abs(distance),2*width);
      const excess = spring.excess(motion);
      if (tablet && excess) {
        // Measure slot speed in grip radii per dock time constant.
        // The plate, hit targets and opaque fallback keep their widths.
        const drive = 2*Math.abs(distance)*motion.omega*Math.min(1,2*excess)/
          (Math.max(1,grip.width)*spring.response.omega);
        transit = {start:now,omega:motion.omega,drive,carry:projection.rate};
        if (spring.releaseDuration===undefined && spring.switchShapeDuration===undefined) {
          // The delayed bend draws on the remaining kinetic energy.
          // One slot at the same frequency stores a quarter as much.
          const span = Math.min(grip.width/8,grip.height/3)*Math.min(1,2*excess)*(amount/2)**2;
          rimReturn = {start:now,shoulder:true,inertia:0,span,reach:Math.sign(travel)};
        }
      }
      impulse = {start:now,from:outline,compression,slip,spread,curve,tablet,speed,excess,load:tablet ? 0 : amount,
        motion,change,travel:Math.abs(distance),distance:travel,leverage:Math.min(2,slots)/4};
    },
    press(box,pointerType,started = win.performance.now(),glideLift) {
      if (!spring.lift || !spring.duration) return;
      if (rimReturn) catchRim();
      held = true;
      heldSince = started;
      pull = 0;
      grip = box;
      // A re-grip during a throw may inherit two different velocities.
      // Only share the rising sample again when the launch states agree.
      if (split) {
        const x = response.motion(started), y = normal.motion(started);
        split = x.value!==y.value || x.velocity!==y.velocity;
      }
      response.press(started);
      normal.press(started);
      input = pointerType;
      direct = input==="touch" || input==="pen";
      const raised = face.hasAttribute("data-gl-direct");
      if (raised && slip && !impulse?.speed)
        impulse = {start:started,from:outline,compression,slip,spread,speed:0};
      // A quick tap can finish its pressure pulse mid-glide. Carry the
      // extra zoom on its own spring so neither the grip's padding nor
      // the bar jumps when a second touch catches and releases it.
      if (!raised) magnifier = impulse = coast = undefined;
      else if (glideLift>value) {
        magnifier ??= spring.makeLift();
        magnifier.press(started,glideLift);
        setPressure(glideLift);
      } else magnifier?.press(started);
      if (direct) spring.plate.press(started);
      schedule();
    },
    move(velocity,overrun,time,touch,distance) {
      if (!held) return;
      pull = overrun*overrun;
      // A coalesced move can include a long hold. Age the stretch from
      // the last displacement, even when the whole packet arrived late.
      const at = Math.min(time,win.performance.now());
      if (distance && spring.rimLoad && spring.switchShapeDuration===undefined && spring.velocityWindow)
        displace(at,distance);
      if (!rimReturn?.shoulder) relaxOutline(at);
      else if (rimReturn.dragAt===undefined) {
        const pickup = pickupAt(at);
        if (pickup) {
          rimReturn.dragAt = at;
          rimReturn.pickup = pickup;
          if (pickup<1) rimReturn.carry = {outline,slip:slip+rimShift,spread:spread+rimWidth};
        } else relaxOutline(at,true);
      }
      turnFrom = touch && (travel || turnFrom) ? stretchAt(at) : 0;
      smoothing = touch;
      const peak = input==="mouse" ? 650 : 560;
      travel = Math.min(1,Math.abs(velocity)/peak)*Math.min(1,spring.lift);
      if (touch && velocity<0) travel = -travel;
      lastMove = at;
      schedule();
    },
    release(cancelled,dragged,touch,edge,now,spacious) {
      if (!held) return;
      if (bend) {
        bend.lift = now;
        releasedBend = bend;
        bend = undefined;
      }
      // A release can arrive between two display callbacks. Carry the
      // moving rim at input time, independent of the last painted frame.
      if (touch && !dragged && !cancelled && impulse?.speed)
        updateOutline(now,Math.min(1,response.sample(now).lift));
      held = false;
      let liftAt = now;
      // A stationary finger can lift just before or just after the
      // press period. Use the same half-period handoff as a pickup,
      // preserving both quick switches and settled holds.
      const age = spring.pressPeriod ? (now-heldSince)/spring.pressPeriod : 1;
      const hold = dragged ? 1 : holdWeight(age);
      if (touch && !cancelled && !dragged && impulse?.speed && impulse.tablet &&
          impulse.excess && spring.releaseDuration===undefined && age<1) {
        // Only travel faster than pressure can carry a lens past lift.
        // A hold, a drag and a cancelled tap keep their own returns.
        const remaining = 1-age;
        const load = Math.min(1,2*impulse.excess)*ease(remaining*1.5);
        const {curve,speed,distance,leverage} = impulse;
        // Across one and two slots, the measured crest changes much less
        // than the squeeze. Scale growth with the square root of travel
        // and keep compression proportional to the bounded switch impulse.
        const slots = 4*leverage;
        // Up to two destination widths, the rim trails the grip for a
        // full press period. Longer switches transfer the load sooner.
        // Measure actual travel here, before the two-slot impulse cap.
        const inertia = ease(3-impulse.travel/Math.max(1,grip.width))*ease(4*remaining);
        rimReturn = {start:now,curve,speed:speed*load,reach:distance*load/(20+4*inertia),inertia,
          transfer:curve.delay+spring.pressPeriod*inertia,
          span:Math.min(grip.height/2,grip.width/3),opening:.3*Math.sqrt(2/Math.max(1,slots))};
        liftAt += curve.delay*2.5*Math.min(1,slots)*load;
      } else if (touch && !cancelled && !dragged && rimReturn?.shoulder && hold<1) {
        // Keep the exact bend at lift. Over the second half of the
        // handoff, allow progressively more of the bend to continue.
        rimReturn.bendAtLift = ease(1.5*(age-1));
        rimReturn.continuation = ease(4*(age-1));
      }
      relaxOutline(now,(cancelled || dragged) && !!rimReturn?.shoulder);
      resist(0,now);
      let curve = touch && hold
        ? spring.touchReturn : dragged ? spring.dragReturn : undefined;
      let verticalCurve;
      if (touch && !cancelled && curve?.omega) {
        const stretch = dragged ? stretchAt(now) : 0;
        // On the iPad rail a settled hold lands as the plate returns to
        // its native grid (~348 ms after lift). Fade that extra stretch
        // over the first sixth of the speed range, even after a drag.
        const load = Math.min(1,2*spring.excess(spacious ? spring.tabletSwitch : spring.phoneSwitch));
        const pace = Math.min(1,6*Math.abs(stretch)*(1-pull));
        const energy = stretch**2*(1-pull)*(1+edge);
        const extra = .8*load*(1-pace)+(1-load)*edge*energy/2;
        if (extra || hold<1) curve = spring.touchCurve(1+extra,hold);
        // At rest and at full recoil the transverse spring follows
        // its own period. Between them the two responses share load.
        // Blend toward the midpoint of the short and long returns
        // with zero slope at both ends of the energy interval.
        if (pace && spring.releaseDuration===undefined) {
          const transverse = extra+load*pace;
          const fraction = Math.min(1,2*energy);
          const coupling = (4*fraction*(1-fraction))**2;
          const period = transverse+coupling*(.5-transverse);
          if (period!==extra) verticalCurve = spring.touchCurve(1+period);
        }
        if (energy>.001 && (load || edge) && (!coast || (now-coast.start)*spring.touchReturn.omega>=1000*Math.PI)) {
          const reach = Math.sign(stretch)*pace*edge*spring.lift;
          coast = {energy,edge,load,reach,start:now};
        }
      }
      if (verticalCurve) split = true;
      response.release(liftAt,cancelled,curve,false);
      normal.release(liftAt,cancelled,verticalCurve ?? curve,false);
      magnifier?.release(now,cancelled,curve,false);
      if (direct) {
        spring.plate.release(liftAt,cancelled,spring.plateReturn);
        plateMoving = true;
      }
      schedule();
    },
    reset() {
      clock.cancel(frame);
      clock.reset();
      response.reset();
      normal.reset();
      split = false;
      transit = undefined;
      projection.rate = projection.offset = projection.outline = 0;
      verticalLift = releaseStrain = edgeRate = 0;
      magnifier = impulse = coast = rimReturn = bend = releasedBend = undefined;
      rimShift = rimWidth = 0;
      spring.plate.reset();
      direct = plateMoving = false;
      plateLift = 0;
      held = false;
      recoil = null;
      load = tension = flex = 0;
      value = travel = turnFrom = pull = deformation = sweep = strain = outline = compression = slip = spread = frame = 0;
      face.style.removeProperty("--gl-lens-lift");
      face.style.transform = "";
    },
  };
}

// Represent one critical spring by cubic Hermite segments. Linear x
// control points give each endpoint the analytical time derivative.
function glideTrack(response,launch,span,frame) {
  const interval = 250/response.omega;
  const sample = ms => response.sample(0,1,launch,ms);
  const keys = [];
  let previous, nextKey = 0;
  for (let i=0;i<=64;i++) {
    const state = sample(i*interval);
    const remaining = (1-state.value)*span;
    const done = remaining < .02 || i === 64;
    // Keep the original quarter-step endpoint and analytical velocities.
    if (!done && i < nextKey) continue;
    const progress = done ? 1 : state.value;
    if (previous) {
      const last = keys.at(-1);
      const factor = (i*interval-last.offset)/(3000*(progress-previous.value));
      const a = previous.velocity*factor, b = done ? 1 : 1-state.velocity*factor;
      last.easing = "cubic-bezier("+1/3+","+a+","+2/3+","+b+")";
    }
    keys.push({...frame(progress),offset:i*interval});
    if (done) break;
    // In units of 1/omega, |f''''| for this critical spring is at
    // most three times the remaining distance. Widen the slow tail
    // where the Hermite error bound remaining*h^4/128 is <= 1/64 px.
    nextKey = i + (remaining > 32 ? 1 : remaining > 2 ? 2 : 4);
    previous = state;
  }
  const duration = keys.at(-1).offset;
  return {keys,duration,sample:ms=>ms<duration ? sample(ms) : {value:1,velocity:0}};
}

function glide(marker,from,to,y,width,nextWidth,speed,response,reversalImpulse,carry) {
  const distance = to-from;
  const span = Math.max(Math.abs(distance),Math.abs(to+nextWidth-from-width));
  if (span < .02 || !response.omega) return;
  const {omega} = response;
  const travel = distance+(nextWidth-width)/2;
  const launch = !travel ? 0 : speed*travel < 0 ? omega*reversalImpulse : Math.min(omega,speed/travel);
  // A trailing lens still has two distances to cover at lift. Finish
  // following the finger with its own velocity, while the slot spring
  // snaps the remaining distance and resizes the shoulders. Reserve only
  // travel towards the destination so neither part overshoots its center.
  // A critical spring trails steady motion by 2v / omega. This bound
  // fades the contribution away continuously as the lens comes to rest.
  // The leading shoulder already moves by half the change in width.
  // Transfer only the remaining speed to the center. Growth slows that
  // center down, contraction frees it to catch up to the contact.
  const pace = carry && Math.max(0,Math.abs(carry.velocity)-carry.resize/2);
  const gap = carry && carry.velocity*travel>0 && carry.distance*travel>0
    ? Math.min(Math.abs(carry.distance),Math.abs(travel),2*pace/carry.wave.omega) : 0;
  const allowed = gap && Math.min(gap,carry.room);
  const lag = allowed>=.02 ? Math.sign(travel)*allowed : 0;
  const blocked = gap>=.02 ? Math.sign(travel)*gap-lag : 0;
  const rate = gap && Math.min(carry.wave.omega,pace/gap);
  const follow = lag && glideTrack(carry.wave,rate,allowed,p=>({translate:lag*(p-1)+"px"}));
  const slot = glideTrack(response,launch,span,p=>{
    const key = {transform:translate(from+lag+(distance-lag)*p,y)};
    if (width !== nextWidth) key.width = width+(nextWidth-width)*p+"px";
    return key;
  });
  // One compositor animation keeps interruptions, snapshots and reduced
  // motion atomic. Each property holds its endpoint on the longer clock.
  const duration = Math.max(slot.duration,follow ? follow.duration : 0);
  const keys = [];
  for (const track of follow ? [slot,follow] : [slot]) {
    if (track.duration<duration) track.keys.push({...track.keys.at(-1),offset:duration});
    for (const key of track.keys) {
      key.offset /= duration;
      keys.push(key);
    }
  }
  if (follow) keys.sort((a,b)=>a.offset-b.offset);
  const animation = marker.animate(keys,duration);
  const time = () => Math.max(0,animation.currentTime);
  return {
    animation,
    speed() {
      const t = time();
      return (travel-lag)*slot.sample(t).velocity+(follow ? lag*follow.sample(t).velocity : 0);
    },
    // As the slot closes, the part of the follower that cannot fit
    // in the rail loads the rim instead. Start with zero displacement
    // and velocity. The clocks meet again at rest.
    deflection:blocked ? () => {
      const t = time(), p = slot.sample(t).value;
      return blocked*p*(carry.wave.sample(0,1,rate,t).value-p);
    } : undefined,
    span:width===nextWidth ? undefined : () => width+(nextWidth-width)*slot.sample(time()).value,
  };
}

export {availableTab} from "./editor-space.mjs";

// The indicator has no semantics or hit target. A host can optionally include
// it after the dock in its surface stack for a second, refracting lens.
export function bindEditorDock(root, tabs, refresh, {container = root.ownerDocument.documentElement,
  showTogether = false, invalidate, fallbackFocus, breakpoints, spring, outsideRelease}, syncStop) {
  const events = new AbortController(), {signal} = events;
  const doc = root.ownerDocument, win = doc.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  // A dock picker has the same grip and spring as a tab bar. Its buttons
  // own values instead of panels, so read their native checked state.
  const picker = root.dataset.glDock==="picker";
  const selection = picker ? "aria-checked" : "aria-selected";
  const panels = picker ? [] : tabs.map(tab => root.getRootNode().getElementById(tab.getAttribute("aria-controls")));
  const marker = doc.createElement("i");
  marker.className = "gl-selection";
  const face = doc.createElement("span");
  face.className = "gl-selection-face";
  marker.append(face);
  const clock = motionClock(win);
  const lens = lensFeedback(face,win,spring,invalidate,advance,() => motion?.span?.() ?? last?.width,
    clock,() => motion?.deflection?.() ?? 0);
  marker.setAttribute("aria-hidden","true");
  marker.hidden = true;
  const original = root.hidden;
  const styled = root.classList.contains("gl-destinations");
  root.classList.add("gl-destinations");
  root.prepend(marker);
  let joined = false, drag, last, motion, frame = 0, landing;
  // When Search shares the plate, use its actual layout for both the
  // CSS type scale and the lift curve. A short window can still have a
  // wide rail, and a compact split pane can live in a desktop window.
  let hostSpace, wideSearch;
  function syncSpace() {
    if (signal.aborted) return;
    const spacious = hostSpace==="tablet" || hostSpace==="wide";
    const space = wideSearch==null || wideSearch===spacious ? hostSpace : wideSearch ? "tablet" : "phone";
    if (space && root.dataset.glSpace!==space) root.dataset.glSpace = space;
  }
  const slot = {resizeSource:invalidate ? root : undefined, setWide(value) {
    if (wideSearch===value) return;
    wideSearch = value;
    syncSpace();
  },cancel(stamp) {
    if (drag) cancel(stamp);
    // Keydown may already have sent the marker back to Search. If
    // keyup leaves Search, redirect that flight to the real selection.
    else if (accessoryGrip && !slot.current?.()) position();
  }};
  tabAccessory.set(marker,slot);
  const usable = tab => root.contains(tab) && availableTab(tab);
  const selected = () => tabs.find(tab => usable(tab) && tab.getAttribute(selection) === "true");
  const matches = (node,box) => {
    const now = node.getBoundingClientRect();
    return now.left === box.left && now.top === box.top && now.width === box.width && now.height === box.height;
  };
  function measureDock() {
    const client = root.getBoundingClientRect();
    const {sx,sy} = dockScale(client,win.getComputedStyle(root));
    const left = client.left/sx, top = client.top/sy;
    return {client,sx,sy,left,top,height:client.height/sy,originX:left+root.clientLeft,originY:top+root.clientTop};
  }
  // Keep hit testing and interruption checks in viewport coordinates.
  // The spring, its grip and the compositor all use the dock's CSS pixels.
  function local(box,{sx,sy}) {
    return sx===1 && sy===1 ? box : {left:box.left/sx,right:box.right/sx,top:box.top/sy,
      width:box.width/sx,height:box.height/sy};
  }
  function place(box,area,left = box.left,source,started) {
    const x = left-area.originX, y = box.top-area.originY;
    const tracking = source==="catch" || root.hasAttribute("data-gl-tracking");
    if (!marker.hidden && !(tracking && motion) && last?.x === x && last.y === y && last.width === box.width &&
        last.height === box.height && last.left === area.left && last.top === area.top) return false;
    // A finished tap belongs to its original slot. A direction change,
    // relayout or keyboard selection must not inherit the displaced rim.
    // No-op measurements above and direct re-grips retain their spring.
    if (!source && !landing && lens.returningRim) lens.reset();
    const animate = !marker.hidden && spring.duration > 0 && !reduced.matches && !tracking &&
      last.y === y && (last.x !== x || last.width !== box.width) && last.left === area.left && last.top === area.top;
    // Read the actual composited position only when interrupting a spring.
    const visible = animate && motion ? local(marker.getBoundingClientRect(),area) : null;
    const from = visible ? visible.left-area.originX : last?.x;
    const width = visible?.width ?? last?.width;
    const speed = visible ? motion.speed() : landing?.speed ?? 0;
    stop();
    if (marker.hidden) marker.hidden = false;
    if (last?.width !== box.width) marker.style.width = box.width+"px";
    if (last?.height !== box.height) marker.style.height = box.height+"px";
    last = {x,y,width:box.width,height:box.height,left:area.left,top:area.top};
    marker.style.transform = translate(x,y);
    if (animate) {
      const response = source==="touch" ?
        (spaciousDock(root) ? spring.tabletSwitch : spring.phoneSwitch) : spring.response;
      motion = glide(marker,from,x,y,width,box.width,speed,response,spring.reversalImpulse,
        visible ? undefined : landing?.carry);
      if (motion && source==="touch")
        lens.switchAt(started,x-from+(box.width-width)/2,(width+box.width)/2,spaciousDock(root),box.width-width);
      // The compositor starts at delivery. Give the travelling indicator
      // the same elapsed input time as the plate and pressure springs.
      const origin = started ?? landing?.started;
      if (motion && origin!=null) {
        motion.started = origin;
        motion.queuedUntil = win.performance.now();
        const elapsed = motion.queuedUntil-origin;
        if (elapsed>0) motion.animation.currentTime = Math.min(elapsed,motion.animation.effect.getTiming().duration);
      }
    }
    if (motion) {
      // Name this particular animation. A subsequent keyboard switch can
      // interrupt it before the last touch profile has been cleared.
      if (landing?.direct) motion.animation.id = "gl-tab-drag-return";
      motion.animation.onfinish = motion.animation.oncancel = settle;
      if (invalidate) frame = win.requestAnimationFrame(follow);
    }
    // The pressure frame notifies once, after both placement and scale.
    if (source!=="frame") invalidate?.();
    return true;
  }
  // A spring can start without changing placement until its first
  // sample. Queue the sleeping surface behind that sample on this tick.
  function wake(idle,inkChanged = false) {
    if (idle && (inkChanged || lens.pending)) invalidate?.();
  }
  let accessoryGrip = false;
  function position() {
    if (signal.aborted) return;
    // Cancellation returns the moving rim to the accessory. A committed
    // tab click has already restored the real selection at this point.
    const accessory = accessoryGrip && !drag && slot.current?.();
    const box = root.hidden ? null : (accessory || selected())?.getBoundingClientRect();
    if (box?.width && box.height) {
      const area = measureDock();
      place(local(box,area),area);
    }
    else if (!marker.hidden) {
      stop();
      lens.reset();
      marker.hidden = true;
      invalidate?.();
    }
    if (accessoryGrip && !drag && !motion) finishAccessory();
  }
  // Only a refracting host needs redraws during compositor travel.
  function follow() {
    frame = 0;
    invalidate?.();
    if (motion && !frame && motion.animation.playState === "running") {
      frame = win.requestAnimationFrame(follow);
    }
  }
  function stop() {
    if (!motion) return;
    win.cancelAnimationFrame(frame);
    frame = 0;
    motion.animation.onfinish = motion.animation.oncancel = null;
    motion.animation.cancel();
    motion = null;
  }
  function catchGlide(now) {
    // A down and the move that takes over its glide can both be queued
    // before the first paint. Sample that handoff at the move, without
    // rewinding past a frame the user has already seen.
    if (motion?.started!=null && now<motion.queuedUntil && motion.animation.currentTime>now-motion.started)
      motion.animation.currentTime = Math.max(0,now-motion.started);
  }
  function settle() {
    if (!motion) return;
    stop();
    if (accessoryGrip && !drag) finishAccessory();
    invalidate?.();
  }
  function showAccessoryGrip() {
    accessoryGrip = true;
    root.toggleAttribute("data-gl-accessory-grip",true);
  }
  function finishAccessory() {
    accessoryGrip = false;
    root.removeAttribute("data-gl-accessory-grip");
    const box = selected()?.getBoundingClientRect();
    if (box?.width && box.height) {
      const area = measureDock();
      place(local(box,area),area,undefined,"catch");
    }
  }
  reduced.addEventListener("change",() => {
    if (!reduced.matches) {
      if (drag && root.hasAttribute("data-gl-pressed")) {
        const idle = !lens.pending;
        lens.press(drag.grip ?? drag.start.box,drag.input);
        if (!root.hasAttribute("data-gl-tracking")) return wake(idle);
        // A reduced preview can be the selection even while the finger
        // pulls past a different slot. Restore the held shape and load
        // from the contact, with no velocity from the suppressed motion.
        travel(drag.dx,win.performance.now(),"restore");
        if (!placeGrip(true)) wake(idle);
      }
      return;
    }
    if (drag) {
      drag.speed = 0;
      drag.trail = null;
      drag.resize = null;
      drag.catching = false;
    }
    lens.reset();
    invalidate?.();
    settle();
    if (drag) placePreview();
  },{signal});
  // A stationary touch can already highlight a tab before it crosses
  // the drag threshold. Keep that preview if Reduce Motion changes.
  function placePreview() {
    const preview = drag.target ?? drag.items.find(item => item.node === drag.highlight);
    if (!preview) return position();
    // Mouse presses leave native clicks alone. Once horizontal travel
    // owns the gesture, move the solid wash with the ink texture too.
    const reveal = !accessoryGrip && slot.current?.();
    if (reveal) showAccessoryGrip();
    if (!place(preview.box,drag.area) && reveal) invalidate?.();
  }
  function highlight(tab) {
    if (drag.highlight === tab) return false;
    drag.highlight?.removeAttribute("data-gl-highlight");
    drag.highlight = tab;
    tab?.setAttribute("data-gl-highlight","");
    return true;
  }
  // The compositor may have presented a frame while the resting dock
  // had no pending draw. Input cannot change that frame. Age input
  // only through time the browser has not yet presented.
  function contactTime(stamp) {
    const frame = doc.timeline.currentTime;
    if (frame!=null && Number.isFinite(stamp) && stamp>=0)
      return clock.input(Math.max(stamp,frame));
    return clock.input(stamp);
  }
  function release(cancelled = false,stamp) {
    if (drag) highlight(null);
    // A moving finger at a stop has no space left to coast. Transfer
    // more of its motion into the rim within one spring time constant.
    let edge = 0;
    if (!cancelled && drag?.touch && drag.follow && drag.speed && landing?.direct) {
      const left = drag.grip.left+drag.offset;
      const room = drag.speed>0 ? drag.right-drag.grip.width-left : left-drag.left;
      edge = Math.max(0,1-Math.max(0,room)*drag.follow.omega/Math.abs(drag.speed));
    }
    const now = contactTime(stamp);
    if (landing && drag) {
      landing.started = now;
      if (!cancelled && drag.touch && landing.direct && drag.trail && spring.velocityWindow) {
        const point = sampleGrip(now);
        // A shrinking lens can already touch the rail while its center
        // still trails the finger. Even if follow finished immediately,
        // the leading edge must fit at the current width. The slot spring
        // can then interpolate both edges safely to the final rectangle.
        let room = Infinity;
        if (drag.slots) {
          const left = last.x+drag.area.originX;
          room = point.velocity>0 ? drag.slots.at(-1).box.right-left-last.width
            : left-drag.slots[0].box.left;
        }
        landing.carry = {wave:drag.follow,distance:drag.offset-point.value,velocity:point.velocity,
          resize:drag.resize ? sampleWidth(now).velocity : 0,room};
      }
    }
    const idle = !lens.pending;
    lens.release(cancelled,landing?.direct,drag?.touch,edge,now,drag?.spacious ?? spaciousDock(root));
    drag = null;
    root.removeAttribute("data-gl-tracking");
    root.removeAttribute("data-gl-pressed");
    wake(idle);
  }
  function reset(stamp) {
    if (drag && root.hasAttribute("data-gl-tracking")) landing = {speed:0,direct:drag.direct};
    release(true,stamp);
    try { position(); } finally { landing = undefined; }
  }
  // Sample from the last input, never the last paint. A batch of older
  // positions then follows the same path as individually delivered moves.
  const atGrip = (point,offset) => Math.abs(point.value-offset)<.01 && Math.abs(point.velocity)<.5;
  function sampleGrip(now) {
    const {trail,offset,time} = drag;
    return trail ? drag.follow.sample(trail.value,offset,trail.velocity,Math.max(0,now-time))
      : {value:offset,velocity:0};
  }
  // The outline responds to the divider under the contact. Its
  // width can keep changing after the finger slows or stops. Integrate
  // from input times so a reversal in a coalesced packet is not lost.
  function sampleWidth(now) {
    const {resize,span} = drag;
    if (!resize || now>=resize.end) return {value:span,velocity:0};
    return resize.wave.sample(resize.value,span,resize.velocity,Math.max(0,now-resize.start));
  }
  function slotWidth(center) {
    const {slots} = drag;
    let i = 0;
    while (i+1<slots.length && center>slots[i].center) i++;
    const a = slots[Math.max(0,i-1)], b = slots[i];
    const span = b.center-a.center;
    const change = b.box.width-a.box.width;
    // For very different labels, starting a full-width step at a single
    // pixel makes the trailing edge run backwards. Broaden the handoff
    // with the difference in widths, up to the full centre distance.
    const range = spring.widthTransition ?? (span ? Math.min(1,Math.max(.2,1.5*Math.abs(change)/span)) : .2);
    const t = span ? Math.max(0,Math.min(1,.5+((center-a.center)/span-.5)/range)) : 0;
    return a.box.width+change*t*t*(3-2*t);
  }
  function fitSlot(contact,time,restore) {
    // A sparse stroke can skip the entire last tab on an end pull.
    // Clamp only the outline. The release still uses the real hit test.
    const {slots} = drag;
    const slot = contact<slots[0].box.left ? slots[0] : contact>=slots.at(-1).box.right ? slots.at(-1)
      : slots.find(({box})=>contact>=box.left && contact<box.right);
    const width = slot?.box.width ?? drag.span;
    if (width===drag.span) return;
    if (restore) {
      drag.span = width;
      return;
    }
    const start = Math.max(drag.time,time);
    const {value,velocity} = sampleWidth(start);
    drag.span = width;
    const distance = value-drag.span;
    // For a fixed damping ratio, peak speed scales with distance / period.
    // Give changes larger than a tab height proportionally more time,
    // up to two periods. An explicit duration always wins.
    const ratio = Math.abs(distance)/Math.max(1,drag.grip.height);
    const wave = spring.resize(ratio);
    // Bound the carry on a reversal. firstZero measures a positive
    // displacement, so reflect the velocity as well on an expansion.
    const speed = Math.sign(velocity)*Math.min(Math.abs(velocity),Math.abs(distance)*wave.omega);
    drag.resize = wave.omega && distance ? {wave,value,velocity:speed,start,
      end:start+wave.firstZero(Math.abs(distance),Math.sign(distance)*speed)} : null;
  }
  function advance(now) {
    if (!drag?.trail && !drag?.resize) return false;
    placeGrip(false,now);
    return !!(drag.trail || drag.resize);
  }
  function placeGrip(moved,frameTime,stamp) {
    // Avoid settling the trail at delivery before the next queued move
    // has had a chance to inherit its position, velocity and width.
    const now = frameTime ?? stamp ?? win.performance.now();
    const {grip,slots} = drag;
    let offset = drag.offset;
    if (drag.trail) {
      const p = sampleGrip(now);
      if (atGrip(p,offset)) drag.trail = null;
      else offset = p.value;
    }
    const center = grip.left+grip.width/2+offset;
    let box = grip;
    if (drag.timed) {
      let width = drag.span;
      if (drag.resize) {
        const p = sampleWidth(now);
        if (Math.abs(p.value-width)<.01 && Math.abs(p.velocity)<.5) drag.resize = null;
        else width = p.value;
      }
      drag.face.width = width;
      box = drag.face;
    } else if (slots) {
      // Pen and explicit distance-based transitions follow the grip.
      drag.face.width = slotWidth(center);
      box = drag.face;
    }
    let x = center-box.width/2;
    if (slots) {
      // While the width catches up to a short outer label, keep the
      // outside edge on the rail. Only the resisted pull can pass it.
      const first = slots[0], last = slots.at(-1);
      x = Math.max(first.box.left+Math.min(0,center-first.center),
        Math.min(last.box.right-box.width+Math.max(0,center-last.center),x));
    }
    if (moved && !drag.touch) lens.move(drag.speed,drag.pull ?? 0,drag.time,false);
    return place(box,drag.area,x,frameTime===undefined ? "input" : "frame");
  }
  // Integrate the resisted path, including any reversal between two
  // paints. The contact bounds and the hit-tested tab stay fixed.
  function travel(dx,time,phase) {
    const {grip,left,right} = drag;
    const raw = grip.left+dx;
    const edge = Math.max(left,Math.min(right-grip.width,raw));
    // At an 80 pt pull the phone lens moves about twice as far as the
    // tablet lens. The spreading plate adds a little to the grip travel.
    const limit = spring.edgeTravel ?? (drag.direct
      ? (drag.spacious ? 2.75 : 5.5) : Math.min(16,grip.width*.14));
    let offsetBeyond = 0;
    if (limit && spring.duration) {
      const contact = Math.tanh((raw-edge)/limit);
      offsetBeyond = limit*contact;
      if (drag.direct) {
        // The phone gives about 4 pt early in the pull. The tablet
        // barely moves until the finger passes the end. Both keep
        // yielding on a long pull. Scale by the bar, never the label.
        const load = (raw-edge)/drag.area.height;
        offsetBeyond = limit*(drag.spacious ? Math.tanh((load/1.3)**3)
          : .72*contact+.28*Math.tanh((load/1.1)**5));
        if (spring.lift) lens.resist(Math.tanh(load),Math.max(drag.time,time));
      }
    }
    const at = edge+offsetBeyond;
    const offset = at-grip.left, delta = offset-drag.offset;
    if (delta || phase || drag.catching) {
      const restore = phase==="restore";
      if (drag.timed) fitSlot(drag.origin+dx,time,restore);
      if (drag.follow && !restore) {
        const point = sampleGrip(time);
        // One large input step must not strand the lens. During a
        // continuous sweep, allow the critical spring's steady lag
        // (2v / omega) plus one time constant of travel between inputs.
        // The lens can be momentarily still while the finger is already
        // travelling back. Keep room for both velocities until they decay.
        const omega = drag.follow.omega;
        const step = Math.min(12,grip.width*.15);
        // A burst at one timestamp has distance but no sustained travel.
        // Admit finger speed over the first spring time constant.
        // The next jump after a stationary hold starts a new stroke.
        // Test the spring itself, even if a skipped frame kept its trail.
        if (drag.firstTravel!==undefined && atGrip(point,drag.offset)) {
          drag.speed = 0;
          drag.firstTravel = time;
          point.value = drag.offset;
          point.velocity = 0;
        }
        drag.firstTravel ??= time;
        const elapsed = Math.max(0,time-drag.firstTravel);
        const speed = Math.max(Math.abs(drag.speed)*Math.min(1,elapsed*omega/1000),Math.abs(point.velocity));
        let gap = Math.max(step,Math.min(44,grip.width*.6,3*speed/omega));
        const shoulder = spring.followDuration===undefined && lens.shoulderLoad(time);
        if (shoulder) {
          // A slow pickup stays close to the moving finger. Allow a
          // longer trail when it can cross a whole slot in half a press.
          const velocity = time>drag.time ? Math.abs(delta)*1000/(time-drag.time) : 0;
          const pace = Math.max(velocity,speed)*spring.pressPeriod/(2000*grip.width);
          // A deceleration must not pull the lens forward farther than
          // the new displacement. Preserve any existing trail.
          const room = Math.max(Math.abs(point.value-drag.offset),step+pace**4*grip.width/(4*shoulder));
          gap = Math.min(gap,room);
        }
        if (drag.catching) {
          // Continue the approach to a newly pressed tab from the
          // displayed centre. Don't teleport it into the tracking band.
          if (Math.abs(offset-point.value)>gap) gap = Infinity;
          else drag.catching = false;
        }
        const low = Math.max(offset-gap,left-grip.left-limit);
        const high = Math.min(offset+gap,right-grip.width-grip.left+limit);
        const value = Math.max(low,Math.min(high,point.value));
        point.velocity = Math.max((low-value)*omega,Math.min((high-value)*omega,point.velocity));
        point.value = value;
        drag.trail = point;
      }
      drag.speed = restore ? 0 : dragSpeed(drag.speed,delta,time-drag.time,spring.velocityWindow);
      drag.time = Math.max(drag.time,time);
      drag.offset = offset;
      drag.pull = limit ? Math.abs(at-edge)/limit : 0;
      if (delta && drag.touch && !restore)
        lens.move(drag.speed,drag.pull,drag.time,true,drag.spacious && drag.timed ? delta : 0);
      if (delta) drag.moved = true;
    }
  }
  function displaced() {
    return drag.rtl !== root.matches(":dir(rtl)") || !matches(root,drag.area.client);
  }
  function checkPosition() {
    if (drag && displaced()) cancel();
  }
  const cancel = bindContact(root,{signal,capture:false,coalesced:true,onLayout:checkPosition,
    axisFor(dx,dy) {
      // Match the shared tab lens. A vertical departure must clear
      // the six-point allowance and dominate horizontal travel.
      if (dy>6 && dy>dx) return "y";
      return dx>=drag.threshold ? "x" : null;
    },
    begin(e,lifetime) {
      flushChanges();
      const tab = e.target.closest(picker ? 'button[role="radio"]' : 'button[role="tab"]');
      if (!tabs.includes(tab) || joined) return false;
      if (!usable(tab)) return "disabled";
      // A WebKit mousedown on the focused radio can blur it to the
      // document and cancel the grip. Keep the current keyboard stop
      // until click or drag commits, as in the segmented presentation.
      if (picker && e.pointerType==="mouse" && root.contains(root.getRootNode().activeElement))
        e.preventDefault();
      const started = contactTime(e.timeStamp);
      const idle = !lens.pending;
      const glideLift = motion && tabGlideLift.get(motion.animation);
      const area = measureDock();
      // A horizontal touch can pull the lens past the last label.
      // Cache physical ends, including disabled stops, before tracking.
      const extend = !picker && e.pointerType==="touch";
      let leftEnd = Infinity, rightEnd = -Infinity;
      const items = [];
      for (const node of tabs) {
        // A CSS-hidden slot can reappear at exactly the same bounds
        // before release. Only offer destinations visible at touch-down.
        const enabled = usable(node) && canShowFocus(node);
        if (!enabled && !extend) continue;
        const client = node.getBoundingClientRect();
        if (enabled) items.push({node,client,box:local(client,area)});
        if (extend && client.width && client.height) {
          leftEnd = Math.min(leftEnd,client.left);
          rightEnd = Math.max(rightEnd,client.right);
        }
      }
      const start = items.find(item => item.node === tab);
      if (!start) return "disabled";
      // A second device can catch a raised lens. Keep that silhouette
      // through landing. Swapping to the other overhang and plate inset
      // here would move both edges without a single tick of the spring.
      // Input ownership and tracking always follow the new pointer.
      if (!face.style.transform && !lens.plateLift) {
        face.toggleAttribute("data-gl-mouse",e.pointerType==="mouse");
        face.toggleAttribute("data-gl-direct",e.pointerType==="touch" || e.pointerType==="pen");
      }
      watchAncestorScroll(root,lifetime,checkPosition);
      // Keep the switch glide through small movements on a new tab.
      // A grip on the current tab can start dragging at three pixels.
      const current = tab === selected();
      drag = {area, items, start, extend, leftEnd, rightEnd,
        input:e.pointerType, threshold:current ? 3 : 6, rtl:root.matches(":dir(rtl)"),
        time:e.timeStamp, origin:e.clientX/area.sx, speed:0, offset:0,
        left:Math.min(...items.map(item => item.box.left)), right:Math.max(...items.map(item => item.box.right))};
      if (e.pointerType === "touch" || e.pointerType === "pen") {
        drag.touch = e.pointerType==="touch";
        const wave = spaciousDock(root) ? spring.follow : spring.phoneFollow;
        drag.follow = drag.touch && spring.duration && spring.lift && wave.omega && wave;
        // Stop a moving selection at contact, before the horizontal gesture
        // threshold. Otherwise a slow grab catches it several frames late.
        const visible = motion && marker.getBoundingClientRect();
        const accessory = slot.current?.();
        // Direct contact moves focus only on a successful lift. A host
        // can focus a different control during the hold even when the dock
        // never had focus, so focusout on the dock alone cannot catch it.
        // Suppress the compatibility mousedown after a cancelled tap too.
        e.preventDefault();
        // Direct taps already activate at pointerup. A later touch click
        // can steal a newer trackpad click before the browser dispatches it.
        claimTouch(e,lifetime);
        const options = {signal:lifetime,capture:true};
        doc.addEventListener("focusin",cancel,options);
        // Changes within one shadow tree can be invisible to the document.
        const scope = root.getRootNode();
        if (scope!==doc) scope.addEventListener("focusin",cancel,options);
        if (visible && contains(visible,e.clientX,e.clientY)) drag.grip = local(visible,area);
        if (!reduced.matches) lens.press(drag.grip ?? start.box,drag.input,started,glideLift);
        // The grip also exposes the stationary DOM marker on a solid
        // plate. place() skips the glide when Reduce Motion is active.
        if (accessory && !visible && (spring.duration || reduced.matches)) {
          const origin = accessory.getBoundingClientRect();
          if (origin.width && origin.height) {
            showAccessoryGrip();
            place(local(origin,area),area,undefined,"catch");
            if (signal.aborted) return false;
          }
        }
        if (drag.grip) {
          place(drag.grip,area,undefined,"catch");
        } else if (accessoryGrip || !current) {
          place(start.box,drag.area,start.box.left,drag.touch ? "touch" : undefined,started);
        }
        if (signal.aborted) return false;
        drag.direct = true;
        highlight(tab);
      }
      // Chromium can drop the native mouse click when a pen lifts
      // between press and release, even if it was on another control.
      if (e.pointerType==="mouse") win.addEventListener("pointerup",up=>{
        if (up.pointerType==="pen" && up.isPrimary && up.button===0) drag.penLift = true;
      },{signal:lifetime,capture:true});
      // Raise the selected tab immediately under a mouse too. An ordinary
      // mouse click on another tab still belongs to the browser.
      if (drag.direct || current) {
        root.toggleAttribute("data-gl-pressed",true);
        if (!drag.direct && !reduced.matches) lens.press(start.box,drag.input,started,glideLift);
      }
      // A stationary tab has no placement change to wake a resting
      // surface. Queue it behind pressure on the same tick. Complete
      // the grip first, since a host can unmount during invalidation.
      if (!motion) wake(idle);
    },
    move({axis,dx,x,y},e,history) {
      const up = e.type === "pointerup";
      if (up && flushChanges()) return;
      if (!drag || !axis) return;
      const {items,start,area} = drag;
      // Several contact samples can arrive between paints. Reuse the same
      // geometry for that frame, but always recheck the release synchronously.
      const time = doc.timeline.currentTime;
      const check = time == null || time !== drag.checked || e.type === "pointerup";
      if (axis !== "x" || !usable(start.node) || (check && displaced())) {
        cancel(e.timeStamp);
        return;
      }
      drag.checked = time;
      // Once a touch owns horizontal travel, SwiftUI tracks the column
      // even off the row and keeps the end label tinted on an overpull.
      // Preserve gaps and disabled stops even when projecting past an end.
      const preview = items.find(({node,client:b}) => (drag.extend
        ? (e.clientX>=b.left || b.left===drag.leftEnd) && (e.clientX<b.right || b.right===drag.rightEnd)
        : contains(b,e.clientX,e.clientY)) && usable(node));
      drag.target = preview && contains(preview.client,e.clientX,e.clientY) ? preview : undefined;
      // Only a finger that already acquired and previewed this column may
      // select it off the row. A jump on the last packet isn't a preview.
      if (up && !drag.target && drag.extend && outsideRelease === "select" &&
          preview && drag.highlight === preview.node && root.hasAttribute("data-gl-tracking"))
        drag.projected = preview;
      const idle = !lens.pending;
      if (!root.hasAttribute("data-gl-tracking")) {
        // Catch a returning lens where the finger met it. A press outside
        // the moving lens still follows the tab under the pointer.
        if (drag.direct) catchGlide(clock.input(history?.[0]?.timeStamp ?? e.timeStamp));
        const client = motion && marker.getBoundingClientRect();
        const visible = client && local(client,area);
        drag.grip ??= !drag.follow && visible && contains(client,x,y) ? visible : start.box;
        drag.spacious = spaciousDock(root);
        const catchUp = visible && drag.follow && !reduced.matches && drag.grip===start.box;
        if (catchUp) {
          drag.catching = true;
          drag.trail = {value:visible.left-start.box.left+(visible.width-start.box.width)/2,
            velocity:motion.speed()};
          drag.time = history?.[0]?.timeStamp ?? e.timeStamp;
        }
        if ((drag.direct && drag.spacious) || items.some(item=>Math.abs(item.box.width-drag.grip.width)>.01)) {
          // Sort measured centres once, in physical order even in RTL.
          for (const item of items) item.center = item.box.left+item.box.width/2;
          drag.slots = items.slice().sort((a,b)=>a.center-b.center);
          const half = drag.grip.width/2;
          drag.left = drag.slots[0].center-half;
          drag.right = drag.slots.at(-1).center+half;
          drag.face = {top:drag.grip.top,height:drag.grip.height};
          drag.timed = drag.follow && spring.widthTransition===undefined;
          drag.span = catchUp ? visible.width : drag.grip.width;
        }
        if (!reduced.matches && !root.hasAttribute("data-gl-pressed")) lens.press(drag.grip,drag.input,contactTime(e.timeStamp));
        root.toggleAttribute("data-gl-tracking",true);
        root.toggleAttribute("data-gl-pressed",true);
      }
      const changed = highlight(preview?.node ?? selected());
      // Retain the grip position across motion preference changes. Only
      // the live lens needs the intermediate path through a reversal.
      drag.dx = dx/area.sx;
      if (reduced.matches) {
        // Gaps and disabled tabs preview the
        // selection. Use the same grip geometry as an in-row preview.
        placePreview();
      } else {
        drag.moved = false;
        if (history)
          for (const point of history) travel((point.clientX-x)/area.sx,point.timeStamp);
        travel(drag.dx,e.timeStamp,up ? "up" : undefined);
        // A final movement on pointerup can release edge resistance.
        // A stationary up must leave the existing decay alone.
        const placed = placeGrip(drag.moved,undefined,drag.touch ? clock.input(e.timeStamp) : undefined);
        // Leaving a tablet row vertically can change its whole label
        // while the grip stays at the same x and the spring is asleep.
        // An up event hands painting to the release below.
        if (!placed) wake(idle,changed && !up && drag.direct && drag.spacious);
      }
    },
    end({axis},event) {
      // A browser can omit the compatibility click on a tap immediately
      // after a drag. Own direct taps at release and consume any later click.
      const direct = drag?.direct;
      const tap = (direct || drag?.penLift) && !axis;
      if (!tap && !axis) return release(false,event.timeStamp);
      // A synchronous relayout can beat both observers on the last sample.
      const projected = drag?.projected;
      const target = tap ? drag.start : drag?.target ?? projected;
      const next = target?.node;
      // A sheet or another floating control can cover the destination
      // without moving it. Capture still reports the original pointer
      // target. Check the exposed button at lift, never on the drag path.
      const commit = next && usable(next) && matches(next,target.client) &&
        (tap ? contains(target.client,event.clientX,event.clientY) && matches(root,drag.area.client)
             : axis === "x" && matches(drag.start.node,drag.start.client)) &&
        (projected
          ? !choiceAt(root,event.clientX,event.clientY) &&
            choiceAt(root,target.client.left+target.client.width/2,target.client.top+target.client.height/2)===next
          : choiceAt(root,event.clientX,event.clientY)===next);
      landing = {speed:commit ? drag.speed : 0,direct:direct && axis==="x"};
      release(!commit,event.timeStamp);
      try {
        if (commit) {
          // Keep keyboard focus without painting a ring on touch release.
          const before = selected();
          if (direct) next.focus({preventScroll:true,focusVisible:false});
          // A focus handler may have taken ownership of the selection.
          if (!signal.aborted && !flushChanges() && usable(next) && selected() === before &&
              (!direct || root.getRootNode().activeElement === next)) next.click();
        }
        position();
      } finally { landing = undefined; }
      return false;
    },
    cancel:reset,
  });
  function sync() {
    // Cancelling a contact already restores the indicator in reset().
    if (drag) cancel();
    else position();
  }
  // Firefox and WebKit can detach a focused tab without sending focusout.
  // Keep ownership through unrelated mutations, including changes in direction.
  const initialFocus = root.getRootNode().activeElement;
  let focusedTab = tabs.includes(initialFocus) ? initialFocus : null;
  root.addEventListener("focusin",e => {
    focusedTab = tabs.includes(e.target) ? e.target : null;
  },{signal});
  root.addEventListener("focusout",e => {
    if (e.relatedTarget) focusedTab = null;
    else if (focusedTab === e.target) {
      // Chromium blurs *before* detaching. Wait until remove() has
      // returned to distinguish that from a blur on a surviving tab.
      const tab = focusedTab;
      win.queueMicrotask(() => {
        if (focusedTab === tab && usable(tab) && root.getRootNode().activeElement !== tab) focusedTab = null;
      });
    }
    if (!root.contains(e.relatedTarget)) cancel();
  },{signal});
  // Resize, mirroring and availability changes are layout corrections.
  // Only moving between destinations should animate across the dock.
  const sizes = new win.ResizeObserver(() => {
    syncStop?.();
    if (drag && matches(root,drag.area.client) && drag.items.every(({node,client}) => matches(node,client))) return;
    sync();
    settle();
  });
  sizes.observe(root);
  const changes = new win.MutationObserver(reconcile);
  // A host can remove and restore a tab in the same task as release.
  // Flush before taking the grip too, so earlier changes don't revoke it.
  function flushChanges() {
    return reconcile(changes.takeRecords());
  }
  function reconcile(records) {
    // Declarative hosts may write the same attributes while a finger is
    // down. Keep that grip. A disable/restore within one task still has
    // an intermediate old value and must invalidate the original target.
    if (!records.some(r => r.type==="childList" || changedAttribute(r))) return false;
    const lostFocus = focusedTab && !usable(focusedTab);
    if (lostFocus) focusedTab = null;
    refresh({},joined);
    settle();
    // A host may already have moved focus outside the dock or its shadow root.
    if (lostFocus && !root.hidden && (!doc.activeElement || doc.activeElement === doc.body)) {
      selected()?.focus({preventScroll:true});
    }
    // An unavailable destination can change ink without moving the
    // marker. A sleeping surface must see that change on its next paint.
    if (!signal.aborted) invalidate?.();
    return true;
  }
  // Direction can change on the editor or document without resizing any
  // tab. Also reconcile removed and reinserted destinations at the source.
  for (let el = root; el; el = el.parentElement ?? el.getRootNode().host) {
    changes.observe(el,{childList:el===root,attributeOldValue:true,attributeFilter:["dir"]});
  }
  for (const section of root.querySelectorAll(":scope > [data-gl-section]")) {
    changes.observe(section,{childList:true,attributeOldValue:true,attributeFilter:["dir","inert","aria-disabled"]});
  }
  for (const tab of tabs) {
    sizes.observe(tab);
    changes.observe(tab,{attributeOldValue:true,attributeFilter:["hidden","disabled","aria-disabled","dir","inert"]});
  }
  function focusPane() {
    const move = node => {
      if (!node?.isConnected || root.contains(node)) return false;
      node.focus({preventScroll:true});
      return node.getRootNode().activeElement === node;
    };
    if (move(fallbackFocus)) return;
    const current = panels[tabs.indexOf(selected())];
    for (const panel of [current,...panels]) {
      if (!panel || panel.hidden) continue;
      if (move(panel)) return;
      for (const field of panel.querySelectorAll("input,textarea,select,button,a[href],[tabindex],[contenteditable]")) {
        if (move(field)) return;
      }
    }
  }
  watchEditorSpace(container,signal,breakpoints,space => {
    const focus = root.getRootNode().activeElement;
    // If both panels were visible, keep the one being edited when splitting.
    const current = joined ? panels.findIndex(panel => panel.contains(focus)) : -1;
    joined = showTogether && space === "wide";
    hostSpace = space;
    syncSpace();
    if (!joined && !original && root.hidden) root.hidden = false;
    // Reveal both panels before transferring focus. The configured field
    // can belong to the pane that was hidden a moment ago.
    refresh(current >= 0 ? {selection:tabs[current].id} : {},joined);
    if (joined && root.contains(focus)) focusPane();
    if (root.hidden !== (original || joined)) root.hidden = original || joined;
    if (joined) position();
  });
  // The initial layout callback runs before the dock is returned to its host.
  position();
  return {sync,cancel,marker,get pending() { return lens.pending; },get lift() { return lens.value; },get deformation() { return lens.deformation; },
    get verticalLift() { return lens.verticalLift; },
    get releaseStrain() { return lens.releaseStrain; },
    get edgeRate() { return lens.edgeRate; },
    get plateLift() { return lens.plateLift; },
    get sweep() { return lens.sweep; },
    get strain() { return lens.strain; },
    get compression() { return lens.compression; },
    get tension() { return lens.tension; },get flex() { return lens.flex; },destroy() {
    root.removeAttribute("data-gl-accessory-grip");
    tabAccessory.delete(marker);
    events.abort();
    sizes.disconnect();
    changes.disconnect();
    stop();
    lens.reset();
    marker.remove();
    root.hidden = original;
    if (!styled) root.classList.remove("gl-destinations");
    root.removeAttribute("data-gl-space");
    release();
    if (joined) {
      const current = selected();
      panels.forEach((panel,i) => panel.hidden = tabs[i] !== current);
    }
  }};
}
