// Exercise the real editor and the nested scroll fixture with browser-routed
// input. Keep the observed durations and displacements out of golden checks.
// For a focused matrix add --scenario touch-resize, optionally with --hardware.
import assert from "node:assert/strict";
import {cpus,release} from "node:os";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {catalog,launch,openScene,inspectScene} from "./inspect/browser.mjs";
import {build,sha256,sources} from "./inspect/package.mjs";

const {values:{hardware,scenario:filter}} = parseArgs({options:{hardware:{type:"boolean"},scenario:{type:"string"}}});
const scenes = ["editor/views","scroll/soundings"];
if (filter!==undefined && !scenes.some(scene=>catalog[scene].scenarios.includes(filter))) {
  console.error("Unknown contact scenario");
  process.exit(2);
}
const root = fileURLToPath(new URL("../../",import.meta.url));
const bundle = await build(await sources(root));
const report = {module:bundle.version,build:bundle.id,cpu:cpus()[0].model,os:process.platform+" "+release(),runs:[]};
if (filter!==undefined) report.scenario = filter;
const phone = {viewport:{width:402,height:874},scale:3};
const tablet = {viewport:{width:820,height:1180},scale:2};
const patterns = hardware ? [phone,tablet].flatMap(size=>
  ["light","dark"].flatMap(appearance=>[false,true].map(reducedMotion=>({...size,appearance,reducedMotion})))) :
  [{viewport:{width:390,height:520},scale:2,appearance:"light",reducedMotion:false},
    {...tablet,appearance:"dark",reducedMotion:true}];
const adapter = hardware ? "hardware" : "software";
const browser = await launch(adapter);
report.chromium = browser.version();
try {
  for (const renderer of hardware ? ["webgpu"] : ["webgpu","webgl","opaque"]) {
    for (const settings of patterns) {
      const run = {...settings,adapter,renderer,replays:0,frames:0,checks:0,exactRepaints:0,scroll:[]};
      for (const scene of scenes) {
        for (const scenario of catalog[scene].scenarios) {
          if (filter!==undefined && scenario!==filter) continue;
          const options = {...settings,adapter,scene,scenario,renderer,capture:"frames"};
          const host = await openScene(browser,options,bundle,bundle.id);
          try {
            const {observations,failures,images,checked,adapter:device} =
              await inspectScene(host,options,async()=>{});
            assert.deepEqual(failures,[]);
            assert.deepEqual([...images.keys()],observations.checkpoints.map(p=>p.phase));
            assert(new Set([...images.values()].map(sha256)).size>1,"No visible transition");
            if (hardware) {
              assert.equal(device.isFallbackAdapter,false);
              report.device ??= device;
              assert.deepEqual(device,report.device);
            }
            run.replays++;
            run.frames += images.size;
            run.checks += checked;
            const points = Object.fromEntries(observations.checkpoints.map(p=>[p.phase,p]));
            if (scene==="scroll/soundings") {
              assert.equal(observations.repaint.withoutShadow.changedPixels,0);
              if (observations.matchesFresh) run.exactRepaints++;
              const {scrollY,frames,input} = points.scrolled;
              const scroll = {scenario,scrollY,repaint:observations.repaint,updates:frames-points.initial.frames,
                firstMoveMs:input.firstMoveMs,firstMoveWidth:input.firstMoveWidth};
              if (scenario==="touch-resize") {
                const target = ({x,y,glassX,glassY,hit,pressure})=>({x,y,glassX,glassY,hit,pressure});
                scroll.resize = ["panning","resized","scrolled","reset","final"].map(phase=>{
                  const {viewport,art,lens,paintedSize,scrollY,paintedY,moving,fixed,input,actions} = points[phase];
                  return {phase,viewport,art,lens,paintedSize,scrollY,paintedY,actions,
                    pointerCancels:input.cancel,pointerUps:input.up,captured:input.captured,trusted:input.trusted,
                    touch:input.touch,fixed:target(fixed),moving:target(moving)};
                });
              }
              run.scroll.push(scroll);
            } else if (scenario==="drag-switch") {
              run.tabWidths = observations.checkpoints.map(p=>p.face.width);
            }
          } catch (error) {
            console.error("Failed",options);
            throw error;
          } finally { await host.context.close(); }
        }
      }
      console.error(adapter,renderer,settings.viewport.width,settings.appearance,settings.reducedMotion,run.checks);
      report.runs.push(run);
    }
  }
} finally { await browser.close(); }
console.log(JSON.stringify(report,null,2));
