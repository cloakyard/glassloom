import assert from "node:assert/strict";
import {test} from "node:test";
import {readFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {launch} from "./inspect/browser.mjs";
import {runMotionMatrix} from "./inspect/matrix.mjs";
import {build,sha256,sources} from "./inspect/package.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const input = await sources(root);
const bundle = await build(input);
const settings = {scene:"player/position",scenario:"stretch-return",hz:60,renderer:"webgl",
  appearance:"light",viewport:{width:320,height:360},scale:1,capture:"never"};

test("per-frame motion against three procedural backgrounds",async t=>{
  const browser = await launch();
  t.after(()=>browser.close());
  let baseline;
  for (const options of [
    {capture:"always"},
    {hz:120},
    {scenario:"regrip",capture:"failure"},
    {scene:"player/repeat",scenario:"drag-on",renderer:"webgpu"},
    {scene:"player/repeat",scenario:"drag-cancel",renderer:"opaque",reducedMotion:true},
    {scene:"player/play",scenario:"press-exit",appearance:"dark"},
    {scene:"player/play",scenario:"triple-tap",renderer:"webgpu",hz:120},
  ]) {
    const config = {...settings,...options};
    const {scenario,hz,renderer} = config;
    await t.test(scenario+" "+hz+" Hz "+renderer,async ()=>{
      const {observations:o,images,failures} = await runMotionMatrix(browser,config,bundle);
      assert.deepEqual(failures,[]);
      assert.equal(browser.contexts().length,0);
      assert.equal(o.clock,"virtual");
      assert.equal(o.hz,hz);
      assert.deepEqual(o.backgrounds.map(b=>b.background),["light","dark","detail"]);
      if (scenario==="triple-tap") {
        const path=new URL("../../evidence/interaction/apple-27/buttons/retaps/phone-light.json",import.meta.url);
        const {taps}=JSON.parse(await readFile(path,"utf8")).groups[5];
        assert.deepEqual(o.input,taps.flatMap(({down,up})=>[{type:"down",ms:down},{type:"up",ms:up}]));
        for (const [a,b] of [[0,1],[1,2]])
          assert(!o.trajectory.some(([ms])=>ms>taps[a].up && ms<=taps[b].down));
      }
      assert.equal(o.trajectory.length,o.backgrounds[0].checkpoints.at(-1).ms*hz/1000);
      assert.ok(o.trajectory.every((r,i)=>r.length===o.columns.length && Math.abs(r[0]-(i+1)*1000/hz)<.001));
      if (scenario==="stretch-return") {
        // Extra 120 Hz samples can reveal a peak between 60 Hz ticks.
        // Compare the shape at every shared instant instead of maxima.
        if (hz===60) baseline=o.trajectory;
        else for (const [i,row] of baseline.entries()) {
          const fast=o.trajectory[i*2+1];
          assert.equal(fast[0],row[0]);
          for (const key of ["center","centerY","width","height","lift"]) {
            const j=o.columns.indexOf(key);
            assert.ok(Math.abs(row[j]-fast[j])<.05,key+" at "+row[0]+" ms");
          }
        }
      }
      if (config.capture==="always") {
        assert.deepEqual([...images.keys()],["light-final","dark-final","detail-final"]);
        assert.equal(new Set([...images.values()].map(sha256)).size,3);
      } else assert.equal(images.size,0);
      for (const profile of o.backgrounds) {
        const {intervals,p50Ms,p95Ms,maxMs} = profile.measuredCadence;
        assert.equal(profile.frames,o.trajectory.length);
        assert.ok(intervals>0 && intervals<profile.frames);
        assert.ok(p50Ms>0 && p95Ms>=p50Ms && maxMs>=p95Ms);
        assert.ok(profile.maxLensErrorPx<=.05);
        if (config.reducedMotion) {
          assert.equal(profile.stretchPx,0);
          assert.equal(profile.lensFrames,0);
          assert.equal(profile.events.cancel,1);
        } else {
          assert.ok(profile.lensFrames>0);
          assert.ok(profile.stretchPx>0 && profile.pickupMs>0);
          assert.ok(profile.settleMs>0 && profile.settleMs<1000);
        }
        if (scenario==="stretch-return") {
          assert.ok(profile.compressionPx>0 && profile.overshootPx>0 && profile.overtravelPx>0);
        }
        if (scenario==="regrip") {
          assert.equal(profile.release,"cancel");
          assert.equal(profile.events.grips,2);
          assert.equal(profile.events.releases,2);
          assert.equal(profile.events.change,1);
        }
      }
    });
  }
  await t.test("detects transient lens drift missed by the named checkpoints",async ()=>{
    const files = new Map(bundle.files);
    const source = files.get("player.mjs").toString();
    // Disturb only the reported optical box early in pickup, between
    // the initial and 100 ms checkpoints, in a disposable fixture.
    const patched = source.replace("center:box.x+box.width/2",
      'center:box.x+box.width/2+(backdrop==="detail" && name==="repeat" && result.lift>.21 && result.lift<.26 ? 3 : 0)');
    assert.notEqual(patched,source);
    files.set("player.mjs",Buffer.from(patched));
    const config = {...settings,scene:"player/repeat",scenario:"drag-on",capture:"failure"};
    const {failures,images} = await runMotionMatrix(browser,config,{...bundle,files});
    assert.deepEqual(failures.map(f=>f.name),["detail.lensGeometry","detail.trajectory"]);
    assert.ok(failures[0].actual.firstMs<100);
    assert.deepEqual(failures[1].actual.first.fields,["lensX"]);
    assert.equal(images.size,3);
  });
  await t.test("detects one bad paint between checkpoints with identical face and lens geometry",async ()=>{
    const files = new Map(bundle.files);
    const source = files.get("player.mjs").toString();
    const signature = "const result = layer.material(box,...args);";
    const patched = source.replace(signature,signature+`
      if (name==="repeat" && result.lift>.21 && result.lift<.26) {
        if (backdrop==="detail") result.lensOpacity=0;
        if (backdrop==="dark") result.magnification=1.37;
      }`);
    assert.notEqual(patched,source);
    files.set("player.mjs",Buffer.from(patched));
    const config = {...settings,scene:"player/repeat",scenario:"drag-on"};
    const {failures} = await runMotionMatrix(browser,config,{...bundle,files});
    assert.deepEqual(failures.map(f=>f.name),["dark.magnification","detail.opacity"]);
    for (const {actual} of failures) {
      assert.equal(actual.count,1);
      assert.equal(actual.firstMs,33.333);
    }
    assert.equal(failures[0].actual.observed,1.37);
    assert.equal(failures[0].actual.expected,1);
    assert.equal(failures[1].actual.observed,0);
    assert.ok(failures[1].actual.expected>0);
  });
  await t.test("speed describes the delivered face when layout changes during flush",async ()=>{
    const files = new Map(bundle.files);
    // Move only the button's face for a single delivery, after the
    // virtual callbacks and before the recorded browser frame.
    files.set("player.mjs",Buffer.from(files.get("player.mjs")+`
      const flush = player.flush.bind(player);
      let calls = 0;
      player.flush = () => {
        flush();
        calls++;
        if (calls===3) play.firstElementChild.style.translate="4px";
        if (calls===4) play.firstElementChild.style.translate="";
      };
    `));
    const config = {...settings,scene:"player/play",scenario:"triple-tap",renderer:"opaque"};
    const {observations:o,failures} = await runMotionMatrix(browser,config,{...bundle,files});
    assert.deepEqual(failures,[]);
    const center = o.columns.indexOf("center"), speed = o.columns.indexOf("centerSpeed");
    const [first,moved,back] = o.trajectory;
    assert.equal(moved[center]-first[center],4);
    assert.equal(back[center],first[center]);
    assert.equal(moved[speed],4*config.hz);
    assert.equal(back[speed],-4*config.hz);
  });
  await t.test("rejects unregistered routes and closes interrupted and protected scenes",async ()=>{
    await assert.rejects(runMotionMatrix(browser,{...settings,scene:"audio/volume"},bundle),{status:"unsupported"});
    const controller = new AbortController();
    const cancel = ()=>{ if (browser.contexts().length) controller.abort(); };
    await assert.rejects(runMotionMatrix(browser,settings,bundle,cancel,controller.signal));
    assert.equal(browser.contexts().length,0);
    const files = new Map(bundle.files);
    files.set("player.html",Buffer.from(files.get("player.html")+'<input type="password">'));
    await assert.rejects(runMotionMatrix(browser,settings,{...bundle,files}),{status:"blocked",message:"protected-content"});
    assert.equal(browser.contexts().length,0);
  });
});
