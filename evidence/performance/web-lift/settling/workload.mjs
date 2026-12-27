// A button paints its tint and optical face together while either moves.
// Other traces isolate the pressure response, as in ../replay.mjs.
function layers(api,kind) {
  const spring = (duration,bounce)=>api.createSpring({duration,bounce});
  if (kind==="button") return [
    {lift:api.controlLift({duration:450,bounce:.22,releaseDuration:380,releaseBounce:.48}),compress:true},
    {lift:api.buttonLift(),compress:true},
  ];
  if (kind==="plate") return [{lift:api.createLift(spring(350*.65,.25),72),
    recovery:spring(350,.35),cap:true,compress:true}];
  if (kind==="slider") return [{lift:api.controlLift({duration:235,bounce:.24}),
    recovery:spring(450,.30),compress:true}];
  return [{lift:api.controlLift({duration:245,bounce:.18,minimumLift:82}),cap:true,compress:false}];
}

// A pass includes constructing the controls and scheduling from the
// motion flags. Supply an output buffer for exact comparisons only.
export function run(api,kind,series,hz,readings) {
  let contacts = 0, frames = 0, values = 0, liftSum = 0, tickSum = 0;
  for (let sequence=0;sequence<series.length;sequence++) {
    const points = series[sequence], group = layers(api,kind);
    let tick = 1, pending = false;
    const origin = points[0][1];
    const time = ()=>origin+tick*1000/hz;
    function step() {
      if (pending) {
        pending = false;
        frames++;
        for (const {lift,cap} of group) {
          const {lift:value,moving} = lift.sample(time(),cap);
          if (readings) {
            if (tick>=hz*60 || !Number.isFinite(value) || typeof moving!=="boolean")
              throw new Error("Invalid pressure sample");
            readings.push(sequence,tick,value,moving);
          }
          values++;
          liftSum += value;
          tickSum += moving ? tick : -tick;
          pending ||= moving;
        }
      }
      tick++;
    }
    for (const [phase,ms] of points) {
      while (time()<ms) step();
      if (phase==="down") {
        contacts++;
        for (const {lift} of group) lift.press(ms);
      } else if (phase==="up") {
        for (const {lift,recovery,compress} of group) lift.release(ms,false,recovery,compress);
      }
      pending = true;
    }
    while (pending) step();
    if (readings) {
      for (let i=0;i<group.length;i++) {
        if (!Object.is(readings.at(-2-i*4),0)) throw new Error("Pressure did not settle");
      }
    }
  }
  return {contacts,frames,values,liftSum,tickSum};
}
