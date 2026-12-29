// Opt in to budgets for a particular interaction. A 50 px jump can be a
// normal drag, a delayed sample or an unexpected snap on re-grip.
export function validateMotion(targets,motion) {
  if (!motion || typeof motion!=="object" || Array.isArray(motion) ||
      Object.keys(motion).some(k=>!["hz","stepPx","relativeTo"].includes(k)) ||
      !Number.isInteger(motion.hz) || motion.hz<30 || motion.hz>240 ||
      !Number.isFinite(motion.stepPx) || motion.stepPx<0 ||
      (motion.relativeTo!==undefined && (targets.length<2 || !targets.includes(motion.relativeTo))))
    throw new TypeError("Provide a callback rate, a step limit and optionally a traced reference box");
}

const round = value=>Math.round(value*1000)/1000;

// Express the observed edges in the reference box's initial CSS pixels.
// This removes shared translation and positive axis-aligned scale. Keep
// the raw viewport bounds in the trace for comparison.
function relative(box,frame,initial) {
  if (!box || !frame || !initial || !frame[2] || !frame[3] || !initial[2] || !initial[3]) return null;
  const sx = initial[2]/frame[2], sy = initial[3]/frame[3];
  return [(box[0]-frame[0])*sx,(box[1]-frame[1])*sy,box[2]*sx,box[3]*sy];
}

function step(a,b) {
  const delta = b.map((v,i)=>v-a[i]);
  const [x,y,w,h] = delta;
  // The most displaced pair of corresponding corners also catches
  // changes in width/height when the center doesn't move.
  return {delta:delta.map(round),stepPx:round(Math.hypot(
    Math.max(Math.abs(x),Math.abs(x+w)),Math.max(Math.abs(y),Math.abs(y+h))))};
}

// Analyze on the host, after recording. Bound the diagnostics even for
// a busy control while retaining exact indices into the full trajectory.
export function motionReport({targets,rows,truncated},motion,events,eventsTruncated) {
  const ref = targets.indexOf(motion.relativeTo);
  const gaps = {intervals:0,delayed:0,first:null,max:null};
  const tracks = targets.map((target,i)=>i===ref ? null :
    {target,steps:0,overLimit:0,first:null,max:null});
  const box = (row,i)=>{
    const bounds = row.bounds[i];
    if (!bounds || (!bounds[2] && !bounds[3])) return null;
    return ref<0 ? bounds : relative(bounds,row.bounds[ref],rows[0].bounds[ref]);
  };
  // The final explicit read after a capped recording can be seconds
  // later. Never treat the unobserved tail as one step.
  for (let row=1;row<rows.length-Number(truncated);row++) {
    const before = rows[row-1], after = rows[row];
    const gapMs = round(after.ms-before.ms);
    const sample = {row,ms:after.ms,gapMs};
    const callback = row>1 && row<rows.length-1;
    const delayed = callback ? gapMs>1500/motion.hz : null;
    if (callback) {
      gaps.intervals++;
      if (!gaps.max || gapMs>gaps.max.gapMs) gaps.max = sample;
      if (delayed) {
        gaps.delayed++;
        gaps.first ??= sample;
      }
    }
    for (const [i,track] of tracks.entries()) {
      if (!track) continue;
      const a = box(before,i), b = box(after,i);
      if (!a || !b) continue;
      const change = step(a,b);
      track.steps++;
      if (!track.max || change.stepPx>track.max.stepPx) track.max = {...sample,delayed,...change};
      if (change.stepPx>motion.stepPx) {
        track.overLimit++;
        track.first ??= {...sample,delayed,...change};
      }
    }
  }
  return {...motion,gaps,targets:tracks.filter(Boolean),events,eventsTruncated};
}
