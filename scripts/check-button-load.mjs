// Feed the Rust plate the exact contact clocks and Web response. The
// SwiftUI widths are reference observations, not an expected spring.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {buttonLift} from "../ports/web/spring.mjs";

for (const study of ["retaps/initial","retaps","dwell","transitions"]) {
  let samples = 0, error = 0, sequences = 0, matches = 0;
  for (const device of ["phone","tablet"]) for (const mode of ["light","dark"]) {
    const file = "evidence/interaction/apple-27/buttons/"+study+"/"+device+"-"+mode+".json";
    const {groups} = JSON.parse(readFileSync(file,"utf8"));
    assert.equal(groups.length,study.startsWith("retaps") ? 9 : 18);
    assert.equal(groups.flatMap(g=>g.taps).length,18);
    for (const {taps,rest} of groups) {
      const plate = buttonLift();
      let observed = false, predicted = false, clock = -1;
      function emit(event,time,value="") {
        assert(time>=clock,file+" out of order");
        clock = time;
        console.log(event,time,value);
      }
      function frames(start,stamps) {
        for (const [ms,width] of stamps) {
          const time = start+ms;
          const {lift} = plate.sample(time);
          emit("frame",time,lift);
          observed ||= width>rest+1;
          predicted ||= 16*lift>1;
          error += Math.abs(width-rest-16*lift);
          samples++;
        }
      }
      assert.equal(taps[0].down,0);
      for (const tap of taps) {
        emit("down",tap.down);
        plate.press(tap.down);
        frames(tap.down,tap.press);
        emit("up",tap.up);
        plate.release(tap.up,false,undefined,true);
        frames(tap.up,tap.release);
      }
      matches += Number(observed===predicted);
      sequences++;
    }
  }
  assert.equal(samples,{"retaps/initial":995,retaps:988,dwell:2469,transitions:2305}[study]);
  console.error(study,samples,"native stamps, mean width error",(error/samples).toFixed(3),
    "pt, growth above 1 pt matched",matches+" of "+sequences);
}
