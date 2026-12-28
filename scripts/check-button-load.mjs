// Feed the Rust plate the exact contact clocks and Web response. The
// SwiftUI widths are reference observations, not an expected spring.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {buttonLift} from "../ports/web/spring.mjs";

const studies = {"retaps/initial":995,retaps:988,"retaps/validation":1030,"retaps/brief":1028,
  "retaps/holdout":1074,"retaps/december-29":1029,dwell:2469,transitions:2305,exits:1290};
const singles = [];
for (const [study,count] of Object.entries(studies)) {
  let samples = 0, error = 0, sequences = 0, matches = 0;
  const regrips = [], third = [], brief = [];
  const exits = study==="exits";
  const devices = exits ? ["iPhone","iPad"] : ["phone","tablet"];
  for (const device of devices) for (const mode of ["light","dark"]) {
    const file = "evidence/interaction/apple-27/buttons/"+study+"/"+device+"-"+mode+".json";
    const data = JSON.parse(readFileSync(file,"utf8"));
    // A drag keeps one press clock through movement. Only the marked
    // frames carry a timestamp. Exclude the unstamped endpoint width.
    const groups = exits ? data.gestures.map(({rest,durationMs,press,release}) =>
      ({rest,taps:[{down:0,up:durationMs,press,release}]})) : data.groups;
    assert.equal(groups.length,exits ? 8 : study.startsWith("retaps") ? 9 : 18);
    assert.equal(groups.flatMap(g=>g.taps).length,exits ? 8 : 18);
    for (const {taps,rest} of groups) {
      const plate = buttonLift();
      let observed = false, predicted = false, clock = -1;
      function emit(event,time,value="") {
        assert(time>=clock,file+" out of order");
        clock = time;
        console.log(event,time,value);
      }
      function frames(start,stamps,press = 0) {
        for (const [ms,width] of stamps) {
          const time = start+ms;
          const {lift} = plate.sample(time);
          emit("frame",time,lift);
          observed ||= width>rest+1;
          predicted ||= 16*lift>1;
          const delta = Math.abs(width-rest-16*lift);
          error += delta;
          if (press>1) regrips.push(delta);
          if (press===3) third.push(delta);
          if (study.startsWith("retaps") && taps.length===1) {
            if (study==="retaps/brief") brief.push(delta);
            else if (["retaps/initial","retaps","retaps/validation"].includes(study)) singles.push(delta);
          }
          samples++;
        }
      }
      assert.equal(taps[0].down,0);
      for (const [i,tap] of taps.entries()) {
        emit("down",tap.down);
        plate.press(tap.down);
        frames(tap.down,tap.press,i+1);
        emit("up",tap.up);
        plate.release(tap.up,false,undefined,true);
        frames(tap.up,tap.release);
      }
      matches += Number(observed===predicted);
      sequences++;
    }
  }
  assert.equal(samples,count);
  if (study==="retaps/december-29") {
    // A faster rise improved the mean but enlarged the upper tail. Score
    // the third contact separately from the much longer settling phase.
    assert.equal(sequences,36);
    assert.equal(matches,36);
    assert.equal(regrips.length,85);
    assert.equal(third.length,37);
    const mean = third.reduce((sum,x)=>sum+x,0)/third.length;
    const p95 = third.sort((a,b)=>a-b)[Math.ceil(.95*third.length)-1];
    assert(mean<3.1 && p95<12, "Third tap error: mean "+mean+", p95 "+p95);
    assert(error/samples<.54);
  } else if (study==="retaps/holdout") {
    // Unseen 27.3 launches. Keep these separate from the older fits.
    assert.equal(sequences,36);
    assert(matches>=32);
    assert.equal(regrips.length,82);
    assert(regrips.reduce((sum,x)=>sum+x,0)/regrips.length<2.2);
    assert(error/samples<.66);
  } else if (study.startsWith("retaps")) assert(matches>=34);
  if (exits) {
    assert.equal(matches,32);
    assert(error/samples<1);
  }
  if (study==="retaps/brief") {
    assert.equal(brief.length,312);
    assert(brief.reduce((sum,x)=>sum+x,0)/brief.length<.17);
    assert.equal(regrips.length,77);
    assert(regrips.reduce((sum,x)=>sum+x,0)/regrips.length<3.3);
  }
  if (study==="retaps/validation") {
    // A long final return can hide a large miss during the next contact.
    assert.equal(regrips.length,82);
    assert(regrips.reduce((sum,x)=>sum+x,0)/regrips.length<1.9);
    assert(regrips.sort((a,b)=>a-b)[Math.ceil(.95*regrips.length)-1]<8.2);
  }
  console.error(study,samples,"native stamps, mean width error",(error/samples).toFixed(3),
    "pt, growth above 1 pt matched",matches+" of "+sequences);
}
// Score isolated short taps separately so a long return on a multi-tap
// sequence cannot hide an oversized pulse after a light press.
assert.equal(singles.length,930);
assert(singles.reduce((sum,x)=>sum+x,0)/singles.length<.15);
