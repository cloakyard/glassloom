// Keep a byte-identical fast path. Decode only a mismatched pair, in the
// runner process, without sending captured pixels back into the application.
export async function compareRepaint(before,after) {
  if (before.equals(after)) return {changedPixels:0,maxChannelDelta:0};
  const {default:sharp} = await import("sharp");
  const decode = png => sharp(png,{limitInputPixels:10000000}).ensureAlpha().raw().toBuffer({resolveWithObject:true});
  const [a,b] = await Promise.all([decode(before),decode(after)]);
  if (a.info.width!==b.info.width || a.info.height!==b.info.height || a.info.channels!==4 || b.info.channels!==4)
    throw new Error("Incompatible viewport images");
  let changedPixels = 0, maxChannelDelta = 0;
  for (let i=0;i<a.data.length;i+=4) {
    let delta = 0;
    for (let c=i;c<i+4;c++) delta = Math.max(delta,Math.abs(a.data[c]-b.data[c]));
    if (delta) changedPixels++;
    maxChannelDelta = Math.max(maxChannelDelta,delta);
  }
  return {changedPixels,maxChannelDelta};
}
