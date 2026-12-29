// Replay the measured SwiftUI pan translations, independently of simulator
// contact delivery. The WKWebView test uses real routed touch throughout.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {tabKey} from "./tab-key.mjs";
import {chromium, firefox, webkit} from "playwright";

const root = process.argv[2] ? resolve(process.argv[2]) : fileURLToPath(new URL("../../ports/web", import.meta.url));
const baseline = process.argv[3] === "--baseline";
const rows = [];
for (const model of ["iPhone-17", "iPad-A16"]) {
  const file = new URL("../../evidence/verification/refresh-handoff/response/swiftui/"+model+".json", import.meta.url);
  const drags = JSON.parse(await readFile(file, "utf8")).slice(0, 10);
  assert.equal(drags.length, 10);
  for (const row of drags) rows.push(row);
}
const {outputFiles} = await build({entryPoints:[join(root, "refresh.mjs")],
  bundle:true, write:false, format:"iife", globalName:"controls"});
const results = [];
for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch();
  try {
    for (const scale of [1, 2]) {
      const page = await browser.newPage({viewport:{width:820, height:1180}, deviceScaleFactor:scale,
        colorScheme:scale === 1 ? "light" : "dark", reducedMotion:scale === 1 ? "no-preference" : "reduce"});
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      await page.setContent(`<style>
        body {margin:0; user-select:none} main {width:320px; height:360px; overflow:auto;
          transform:scale(${scale}); transform-origin:0 0}
        article {height:1500px} button {height:48px}
      </style><main><article>First row</article></main><button>Refresh</button>`);
      await page.addScriptTag({content:outputFiles[0].text});
      await page.evaluate(() => {
        const host = document.querySelector("main"), manual = document.querySelector("button");
        const rect = host.getBoundingClientRect.bind(host);
        let reads=0;
        host.getBoundingClientRect = () => { ++reads; return rect(); };
        let pull, state;
        manual.onclick=()=>state.count++;
        window.mount = (mode="normal") => {
          pull?.destroy();
          reads=0;
          state={count:0, progress:0, distance:0};
          const options = {
            // These traces use the original 10 px normalized pickup.
            // The separate return test covers defaults, live timing and interruptions.
            pickup:10, animateReturn:false,
            threshold:mode==="custom" ? 70 : undefined,
            response:mode==="direct" ? "release" : "elastic",
            progress(fraction, distance=fraction*64) {
              state.progress=fraction;
              state.distance=distance;
              if (mode==="interrupt" && fraction===1) pull.cancel();
            },
            refresh(){ ++state.count; }
          };
          pull=controls.mountRefreshable(host,options);
        };
        window.report = () => ({...state, reads});
        window.replay = (drags,scale) => {
          // Inject precise positions using touch events with one identifier.
          // Firefox desktop may not expose a Touch constructor.
          const dispatch = (name, dy) => {
            const e=new Event("touch"+name,{bubbles:true,cancelable:true});
            const contact={identifier:5,clientX:120,clientY:80+dy*scale};
            Object.assign(e,{changedTouches:[contact], touches:name==="end" ? [] : [contact]});
            host.firstChild.dispatchEvent(e);
          };
          let correct=0, pre=0, total=0, peak=0, worst=0, samples=0, before=0, layout=0;
          for (const row of drags) {
            mount();
            dispatch("start",0);
            for (const [i,[pan,offset]] of row.points.entries()) {
              dispatch("move",pan+10);
              const delta=Math.abs(state.distance-offset);
              if (row.activation===-1 || i<row.activation) {
                ++before;
                pre+=delta;
                peak=Math.max(peak,delta);
              }
              ++samples;
              total+=delta;
              worst=Math.max(worst,delta);
            }
            const held=state.count;
            dispatch("end",row.points.at(-1)[0]+10);
            if (state.count===row.count && state.count===held && !state.progress && !state.distance) ++correct;
            layout+=reads;
          }
          const avg=(n,count)=>+(n/count).toFixed(3);
          return {samples,before,correct,layout,mean:avg(total,samples),worst:+worst.toFixed(3),
            preMean:avg(pre,before),preMax:+peak.toFixed(3)};
        };
      });
      await page.evaluate(()=>{
        if (!("ontouchstart" in window)) Object.defineProperty(window, "ontouchstart", {value:null});
      });
      const result=await page.evaluate(([drags,scale])=>replay(drags,scale), [rows,scale]);
      if (!baseline) {
        assert.equal(result.correct,20,JSON.stringify(result));
        assert.equal(result.layout,20);
        assert(result.preMax<1 && result.preMean<0.25, JSON.stringify(result));
        assert(result.mean<1.7 && result.worst<20, JSON.stringify(result));
        // A low trigger may restore direct tracking, never overtake it.
        await page.evaluate(()=>mount("custom"));
        await page.mouse.move(120,80);
        await page.mouse.down();
        for (const travel of [60,72,100,120,140,100,72,60]) {
          await page.mouse.move(120,80+(travel+10)*scale);
          const held=await page.evaluate(()=>report());
          assert.equal(held.count,1);
          assert(held.distance<=travel, JSON.stringify(held));
        }
        await page.mouse.up();
      }
      const actions=[];
      for (const mode of ["direct","normal","interrupt","escape","short"]) {
        await page.evaluate(mode=>mount(mode), mode);
        await page.mouse.move(120,80);
        await page.mouse.down();
        const move=dy=>page.mouse.move(120,80+dy*scale);
        if (mode==="direct") {
          await move(40);
          await page.mouse.up();
        } else {
          await move(50);
          if (mode==="escape") await page.keyboard.press("Escape");
          await move(mode==="short" ? 90 : 120);
          await move(30);
          await move(mode==="short" ? 64 : 140);
          await page.mouse.up();
        }
        const data=await page.evaluate(()=>report());
        actions.push(data.count);
        assert.equal(data.progress,0);
        assert.equal(data.distance,0);
      }
      if (!baseline) assert.deepEqual(actions,[0,1,0,0,0]);
      await page.evaluate(()=>mount());
      const button=page.getByRole("button",{name:"Refresh"});
      await page.keyboard.press(await tabKey(page));
      if (!await button.evaluate(b=>b===document.activeElement)) await page.keyboard.press(await tabKey(page));
      assert(await button.evaluate(b=>b===document.activeElement));
      await page.keyboard.press("Enter");
      assert(await button.evaluate(b=>b===document.activeElement));
      assert.equal((await page.evaluate(()=>report())).count,1);
      assert.deepEqual(errors,[]);
      results.push({engine:engine.name(),version:browser.version(),scale,...result,actions,keyboard:true});
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(results,null,2));
