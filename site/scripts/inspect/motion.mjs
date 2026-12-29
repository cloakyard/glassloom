// Opt in to budgets for a particular interaction. A 50 px jump can be a
// normal drag, a delayed sample or an unexpected snap on re-grip.
export function validateMotion(targets,motion) {
  if (!motion || typeof motion!=="object" || Array.isArray(motion) ||
      Object.keys(motion).some(k=>!["hz","stepPx","relativeTo","direction","reversePx"].includes(k)) ||
      !Number.isInteger(motion.hz) || motion.hz<30 || motion.hz>240 ||
      !Number.isFinite(motion.stepPx) || motion.stepPx<0 ||
      (motion.direction!==undefined && !["left","right","up","down"].includes(motion.direction)) ||
      (motion.reversePx!==undefined && (!motion.direction || !Number.isFinite(motion.reversePx) || motion.reversePx<0)) ||
      (motion.relativeTo!==undefined && (targets.length<2 || !targets.includes(motion.relativeTo))))
    throw new TypeError("Provide a callback rate and a step limit. A reverse limit requires left, right, up or down");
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

function recordStep(track,a,b,sample,delayed,limit) {
  const x = b[0]-a[0], y = b[1]-a[1], w = b[2]-a[2], h = b[3]-a[3];
  // The most displaced pair of corresponding corners also catches
  // changes in width/height when the center doesn't move.
  const stepPx = round(Math.hypot(
    Math.max(Math.abs(x),Math.abs(x+w)),Math.max(Math.abs(y),Math.abs(y+h))));
  track.steps++;
  if (stepPx>limit) track.overLimit++;
  // Only the first crossing and largest step publish signed deltas.
  const first = stepPx>limit && !track.first;
  const largest = !track.max || stepPx>track.max.stepPx;
  if (!first && !largest) return;
  const delta = [round(x),round(y),round(w),round(h)];
  if (first) track.first = {...sample,delayed,delta,stepPx};
  if (largest) track.max = {...sample,delayed,delta,stepPx};
}

// Project the center onto the requested physical direction. A widening
// lens can move its leading edge backwards while the center keeps going.
function reverseTracker(track,direction,limit) {
  const axis = direction==="left" || direction==="right" ? 0 : 1;
  const sign = direction==="left" || direction==="up" ? -1 : 1;
  const position = box=>sign*(box[axis]+box[axis+2]/2);
  const reverse = track.reverse = {count:0,totalPx:0,first:null,max:null,excursion:null};
  let peak, fromRow, lastRow;
  return (a,b,sample,delayed)=>{
    const start = position(a), end = position(b);
    const reversePx = round(start-end);
    if (reversePx>limit) {
      reverse.count++;
      reverse.totalPx = round(reverse.totalPx+reversePx);
      reverse.first ??= {...sample,delayed,reversePx};
      if (!reverse.max || reversePx>reverse.max.reversePx)
        reverse.max = {...sample,delayed,reversePx};
    }
    // Slow drift can be significant even when each individual step is
    // below the limit. A missing box breaks the run of observed centers.
    if (lastRow!==sample.row-1 || start>=peak) {
      peak = start;
      fromRow = sample.row-1;
    }
    lastRow = sample.row;
    const distance = round(peak-end);
    if (distance>limit && (!reverse.excursion || distance>reverse.excursion.reversePx))
      reverse.excursion = {fromRow,row:sample.row,reversePx:distance};
  };
}

// Analyze on the host, after recording. Bound the diagnostics even for
// a busy control while retaining exact indices into the full trajectory.
export function motionReport({targets,rows,truncated=false},motion,events,eventsTruncated) {
  const ref = targets.indexOf(motion.relativeTo);
  const gaps = {intervals:0,delayed:0,first:null,max:null};
  const tracks = targets.map((target,i)=>i===ref ? null :
    {target,steps:0,overLimit:0,first:null,max:null});
  const reversePx = motion.reversePx ?? .5;
  const reverse = motion.direction && tracks.map(track=>track && reverseTracker(track,motion.direction,reversePx));
  const box = (row,i)=>{
    const bounds = row.bounds[i];
    if (!bounds || (!bounds[2] && !bounds[3])) return null;
    return ref<0 ? bounds : relative(bounds,row.bounds[ref],rows[0].bounds[ref]);
  };
  // Reuse the preceding normalized bounds, including missing samples.
  const previous = rows.length ? tracks.map((track,i)=>track && box(rows[0],i)) : [];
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
    for (let i=0;i<tracks.length;i++) {
      const track = tracks[i];
      if (!track) continue;
      const a = previous[i], b = box(after,i);
      previous[i] = b;
      if (!a || !b) continue;
      recordStep(track,a,b,sample,delayed,motion.stepPx);
      if (reverse) reverse[i](a,b,sample,delayed);
    }
  }
  return {...motion,...(reverse && {reversePx}),gaps,targets:tracks.filter(Boolean),events,eventsTruncated};
}
