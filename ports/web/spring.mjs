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
