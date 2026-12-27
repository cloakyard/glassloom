// The same archived contact clocks feed the paired and timed replays.
import assert from "node:assert/strict";
import {readFileSync,readdirSync} from "node:fs";

const root = new URL("../../../interaction/apple-27/",import.meta.url);
const read = name=>readFileSync(new URL(name,root),"utf8");
export const traces = new Map();
function add(kind,study,points) {
  const sequence = kind+","+study;
  if (!traces.has(sequence)) traces.set(sequence,[]);
  traces.get(sequence).push(points);
}
for (const study of ["return","flick","span","clearance","trajectory"]) {
  let points;
  for (const row of read("tabs/"+study+"/gpui/contacts.txt").trim().split("\n")) {
    const [tag,seconds] = row.split(" ");
    if (tag==="start") {
      points = [];
      add("plate",study,points);
    }
    else if (tag!=="check") points.push([tag,Number(seconds)*1000]);
  }
}
for (const run of ["","repeat/"]) for (const device of ["iPhone","iPad"])
  for (const mode of ["light","dark"]) {
    const dir = "sliders/"+run+device+"/"+mode+"/";
    for (const file of readdirSync(new URL(dir,root)).sort()) {
      const kind = file.split("-")[1];
      if (kind==="slider" || kind==="switch")
        add(kind,run ? "repeat" : "initial",JSON.parse(read(dir+file)).map(p=>[p.phase,p.seconds*1000]));
    }
  }
for (const study of ["retaps/initial","retaps","retaps/validation","retaps/brief","dwell","transitions"])
  for (const device of ["phone","tablet"]) for (const mode of ["light","dark"]) {
    const {groups} = JSON.parse(read("buttons/"+study+"/"+device+"-"+mode+".json"));
    for (const {taps} of groups)
      add("button",study,taps.flatMap(t=>[["down",t.down],["up",t.up]]));
  }

for (const [name,series] of traces) {
  assert(["plate","switch","button","slider"].includes(name.split(",")[0]));
  for (const points of series) {
    assert(points.length>0);
    let held = false, last = 0;
    for (const [phase,ms] of points) {
      assert(Number.isFinite(ms) && ms>=last);
      last = ms;
      if (phase==="down") {
        assert(!held);
        held = true;
      } else if (phase==="up") {
        assert(held);
        held = false;
      } else assert(held && phase==="move");
    }
    assert(!held);
  }
}
