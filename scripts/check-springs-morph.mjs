// Compare the shared shape response against three independent instances
// of the scalar spring, which is measured against SwiftUI in check-springs.
import assert from "node:assert/strict";
import {createGlassMorph,createSpring} from "../ports/web/spring.mjs";

const bar = {width:160,height:52,radius:26};
const tile = {width:70,height:70,radius:8};
const rest = target => ({...target,active:false});
const scalar = createSpring();
const events = [0,2,40,74,107];
for (const hz of [0,30,60,90,120,144]) {
  const {sample} = createGlassMorph();
  assert.deepEqual(sample({...bar,radius:100},0),rest(bar));
  assert.deepEqual(sample(tile,0),{...bar,active:true});
  // Retarget between frames, including one run with no intervening paints.
  for (let t=1;hz && t*1000/hz<83;t++) sample(tile,t*1000/hz);
  for (const ms of events) {
    const shape = sample(bar,83+ms);
    assert(shape.active && shape.radius>=0 && shape.radius<=Math.min(shape.width,shape.height)/2);
    for (const key of ["width","height","radius"]) {
      const atTurn = scalar.sample(bar[key],tile[key],0,83);
      const expected = scalar.sample(atTurn.value,bar[key],atTurn.velocity,ms);
      assert(Math.abs(shape[key]-expected.value)<1e-10,key+" at "+ms+" ms after reversal");
    }
    assert.deepEqual(sample(bar,82+ms),shape);
  }
  assert.deepEqual(sample(bar,1083),rest(bar));
}

const {sample} = createGlassMorph();
for (const invalid of [{width:NaN},{width:0},{height:-3},{height:Infinity},{radius:-Infinity}])
  assert.throws(()=>sample({...bar,...invalid},100),RangeError);
assert.deepEqual(sample({...bar,radius:-1},0),rest({...bar,radius:0}));
sample(tile,0);
assert.throws(()=>sample(tile,Infinity),RangeError);
assert(sample(tile,37).active);
assert.deepEqual(sample(tile,37,true),rest(tile));
assert.deepEqual(sample(bar,37),{...tile,active:true});
assert(Math.abs(sample(bar,137).width-scalar.sample(tile.width,bar.width,0,100).value)<1e-10);
assert.deepEqual(sample(tile,138,true),rest(tile));
assert.deepEqual(sample({...tile,width:70.005},140),rest({...tile,width:70.005}));

// A frame samples the exponential once, even when retargeting all three
// axes. A settled morph can sleep without evaluating the spring again.
const clock = createGlassMorph();
const far = {...bar,width:1e7};
const exp = Math.exp;
let calls = 0;
try {
  Math.exp = value => { calls++; return exp(value); };
  clock.sample(tile,0);
  clock.sample(far,10);
  assert.equal(calls,0);
  assert(clock.sample(bar,60).active);
  assert.equal(calls,1);
  assert(clock.sample(bar,1059).active);
  assert.equal(calls,2);
  assert.deepEqual(clock.sample(bar,1060),rest(bar));
  assert.deepEqual(clock.sample(bar,1200),rest(bar));
  assert.equal(calls,2);
} finally {
  Math.exp = exp;
}

// Replay the exact same nanosecond timestamps in the Rust engine. Include
// a clamped circle, a re-grab that freezes the outline and a late event.
if (process.argv.includes("--samples")) {
  const circle = {width:117,height:117,radius:150};
  for (const hz of [0,30,60,90,120,144]) {
    const {sample} = createGlassMorph();
    function emit(time,shape,reduce=false) {
      const ns = Math.round(time*1e6);
      const frame = sample(shape,ns/1e6,reduce);
      console.log(ns,shape.width,shape.height,shape.radius,+reduce,
        frame.width,frame.height,frame.radius,+frame.active);
      return frame;
    }
    function track(start,end,shape) {
      emit(start,shape);
      for (let i=1; hz && start+i*1000/hz<end;i++) emit(start+i*1000/hz,shape);
      return emit(end,shape);
    }
    emit(0,bar);
    track(1,87,tile);
    track(87,119,bar);
    emit(109,bar);
    const grip = track(119,200,circle);
    emit(203,grip,true);
    emit(600,grip);
    track(600,1550,circle);
    track(1550,2330,tile);
    emit(2400,bar,true);
  }
}
