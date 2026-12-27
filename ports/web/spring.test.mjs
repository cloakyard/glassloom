import assert from "node:assert/strict";
import {test} from "node:test";
import {buttonLift,createLift,createSpring,navigationLift} from "./spring.mjs";

test("a navigation button retains its lift and velocity through an early turn",()=>{
  const h = .001;
  for (const ms of [1,20,40,60,79,80,81]) {
    const held = navigationLift();
    held.press(0);
    const before = held.sample(ms-h).lift;
    const at = held.sample(ms).lift;
    const after = held.sample(ms+h).lift;
    for (const cancelled of [false,true]) {
      const plate = navigationLift();
      plate.press(0);
      plate.release(ms,cancelled,undefined,true);
      assert.equal(plate.sample(ms).lift,at);
      const next = plate.sample(ms+h).lift;
      const incoming = (after-before)*500/h;
      const outgoing = (next-at)*1000/h;
      assert(Math.abs(outgoing-incoming)<.001,"velocity at "+ms+" ms");
      if (ms===20) assert(Math.abs(24+8*plate.sample(60).lift-26.999014)<1e-6);
    }
  }
});

test("settling matches the full norm above, below and at the threshold",()=>{
  const limit = 1/32;
  const components = [0,-0,limit/2,.75*limit,limit-Number.EPSILON,limit,
    limit+Number.EPSILON,-limit,-2*limit,Number.MAX_VALUE,Infinity,NaN];
  for (const gap of components) for (const velocity of components) {
    const value = 1+gap;
    const curve = {omega:1,sample:()=>({value,velocity})};
    const lift = createLift(curve,72,curve,limit);
    lift.press(0);
    const moving = Math.hypot(velocity,value-1)>limit;
    assert.deepEqual(lift.sample(1),{lift:moving ? Math.max(0,value) : 1,moving});
  }
});

test("an outstanding minimum press wins even at zero speed and displacement",()=>{
  const lift = createLift(createSpring({duration:0}),72);
  lift.press(0);
  lift.release(1);
  assert.deepEqual(lift.sample(71),{lift:1,moving:true});
  assert.deepEqual(lift.sample(72),{lift:0,moving:false});
});

test("button turns preserve position and speed with either decay absent",()=>{
  // Supply an exact incoming state via a custom return, then observe
  // the next turn before the new return is sampled.
  for (const from of [0,-0,-.1,.01,.75,1]) for (const v of [0,-0,-5,5])
    for (const ms of [0,.001,10,25,90,275,2000]) {
      const button = buttonLift();
      button.press(0);
      button.release(0,false,{firstZero:()=>Infinity,sample:()=>({value:from,velocity:v})});
      button.press(0);
      let turn;
      button.release(ms,false,(value,velocity)=>{
        turn = {value,velocity};
        return createSpring();
      });
      button.sample(ms);
      // Independent reference keeps both exponentials, including when
      // their coefficients are zero. Strict equality checks signed zero.
      const gain = x=>2*Math.sqrt(Math.max(0,x));
      const load = (ms*(1+gain(from))/150)**6, remaining = Math.exp(-load);
      const age = ms/25, tail = Math.exp(-age);
      const grip = Math.min(1,gain(from-Math.abs(v)/50));
      const u = 2*age, decay = Math.exp(-u);
      const caught = grip*(1-(1+u)*decay), rate = grip*80*u*decay;
      assert.deepEqual(turn,ms===0 ? {value:from,velocity:v} : {
        value:from+(1-from)*(-Math.expm1(-load)+remaining*caught)+v*ms/1000*tail,
        velocity:(1-from)*remaining*(6*load*1000/ms*(1-caught)+rate)+v*(1-age)*tail,
      });
    }
});
