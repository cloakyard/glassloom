// The browser comparison checks natural gradients. Make every wrong
// ramp choice visible by alternating black and white on all 2,049 stops.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [before,after="ports/web"]=process.argv.slice(2);
assert(before,"Pass the previous Web module directory, then the candidate directory");
const steps=2048;
const stops=Array.from({length:steps+1},(_,i)=>[i/steps,i%2 ? 0xffffff : 0]);
const painters=await Promise.all([before,after].map(async dir=>{
  const mod=await import(pathToFileURL(resolve(dir,"drawing.mjs")));
  return mod.createGradient(stops);
}));

// Only the CPU rasterizer is used. No browser or GPU context is required.
globalThis.ImageData=class {
  constructor(width,height) {
    assert.equal(width*height,1);
    this.width=width;
    this.height=height;
    this.data=new Uint8ClampedArray(4);
  }
};

let checked=0;
for (const sx of [-1,1]) for (const sy of [-1,1]) for (const transpose of [false,true]) {
  // Midway between table samples. The ratio is near the largest curvature
  // of atan. Exercise the entire ramp, including both ends of the seam.
  const ratio=147.5/256;
  const center=[.5-sx*(transpose ? ratio : 1),.5-sy*(transpose ? 1 : ratio)];
  const direction=Math.atan2(.5-center[1],.5-center[0])*180/Math.PI;
  for (let i=0;i<steps;i++) for (const shift of [-.0015,-.00025,0,.00025,.0015]) {
    let start=direction-(i+.5+shift)*360/steps;
    if (start < -360) start+=360;
    const geometry={type:"angular",center,start,sweep:360};
    const [old,now]=painters.map(paint=>paint(.5,.5,2,geometry).data);
    assert.deepEqual(now,old);
    checked++;
  }
}
console.log(checked,"matching boundary pixels");
