import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {sliderPickup} from "./slider-pickup.mjs";

const root = new URL("../../evidence/interaction/apple-27/sliders/",import.meta.url);
const names = ["09-slider-forward","10-slider-return","11-slider-repeat-forward","12-slider-repeat-return"];
const read = path=>JSON.parse(readFileSync(new URL(path+".json",root),"utf8"));

// The phone's 10 pt origin falls between contacts. On tablet the same
// fast stroke had two different pickups under different packet timing.
for (const device of ["iPhone","iPad"]) for (const mode of ["light","dark"]) {
  for (const [i,name] of names.entries()) {
    const path = [device,mode,name].join("/");
    const points = read(path);
    const observed = sliderPickup(points);
    const expected = device==="iPhone" ? 10 : [12.5,13,mode==="light" ? 20.5 : 26.5,21][i];
    assert(Math.abs(observed?.distance-expected)<.0001,path);
    const moving = points.filter(p=>p.phase==="move" && p.bindings && p.bindings.slider!==points[0].bindings.slider);
    assert.equal(points[observed.first],moving[0]);
    assert.equal(observed.count,moving.length);
  }
}

const forward = read("iPhone/light/11-slider-repeat-forward");
const {first} = sliderPickup(forward);
for (const change of [
  p=>delete p[0].bindings,
  p=>delete p[first].delivered,
  p=>delete p[first].bindings,
  p=>delete p[first].bindings.slider,
  p=>p.splice(first+1,p.length-first-2),
  p=>p[first+1].bindings.slider+=.01,
  p=>p[first+1].x=p[first-1].x,
  p=>p.at(-2).bindings.slider=1,
  p=>p.pop(),
]) {
  const partial = structuredClone(forward);
  change(partial);
  assert.equal(sliderPickup(partial),undefined,String(change));
}
