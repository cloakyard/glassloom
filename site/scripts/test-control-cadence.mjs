import assert from "node:assert/strict";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {launch,openScene} from "./inspect/browser.mjs";
import {build,sources} from "./inspect/package.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const bundle = await build(await sources(root));
// Reuse the player layout with direct surface invalidation. The inspector's
// normal flush between checkpoints deliberately decouples these two clocks.
bundle.files.set("player.mjs",Buffer.from(`
import {editorLayer,loadShader,mountGlassButton,mountMediaSlider,mountPicker,mountSurface,mountSwitch}
  from "./${bundle.version}/index.mjs";
const section = document.querySelector("section");
section.insertAdjacentHTML("beforeend",'<div class="gl-segmented" role="radiogroup">'+
  '<button role="radio">Track</button><button role="radio">Album</button></div>');
const group = section.lastElementChild;
const options = {invalidate:()=>surface.invalidate()};
const picker = mountPicker(group,i=>picker.update(i),options);
picker.update(0);
const surface = mountSurface({
  // Only scheduling is measured. Keep software shader work small
  // without changing hit targets, CSS geometry or the live draw path.
  pixelRatio:.25,
  art:document.querySelector("#art"),canvas:document.querySelector("#lens"),shader:loadShader,
  layers:[editorLayer(section,()=>({continuous:true})),
    ...mountMediaSlider(document.querySelector("#position"),{...options,width:37,height:24}).layers,
    ...mountSwitch(document.querySelector("#repeat"),options).layers,
    mountGlassButton(document.querySelector("#play"),options).layer,...picker.layers],
  paintBackdrop(canvas) {
    const ctx=canvas.getContext("2d");
    ctx.fillRect(0,0,canvas.width,canvas.height);
  },
  onState({backend}) { section.dataset.mode=backend; }
});
`));

test("direct contact updates the visible glass in the same frame",async t=>{
  const browser=await launch();
  t.after(()=>browser.close());
  t.diagnostic(bundle.version+" on Chromium "+browser.version());
  for (const renderer of ["webgpu","webgl"]) for (const hz of [60,120]) {
    const config={scene:"player/position",renderer,viewport:{width:390,height:520},scale:1,appearance:"light"};
    const host=await openScene(browser,config,bundle,bundle.id);
    try {
      const backend=renderer==="webgpu" ? "WebGPU" : "WebGL 2";
      await host.page.waitForSelector('section[data-mode="'+backend+'"]');
      const result=await host.page.evaluate(async ({renderer,hz})=>{
        await document.fonts.ready;
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        const frames=new Map();
        let now=performance.now(), id=0, count=0, snapshot, submitted;
        performance.now=()=>now;
        window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id;};
        window.cancelAnimationFrame=n=>frames.delete(n);
        const [api,method]=renderer==="webgpu" ? [GPUQueue.prototype,"submit"] :
          [WebGL2RenderingContext.prototype,"drawArrays"];
        const draw=api[method];
        // A full-rate queue can still run one sample late. Compare the
        // first draw's shape and position with the end of the same tick.
        api[method]=function(...args) {
          if (++count===1) submitted=snapshot();
          return draw.apply(this,args);
        };
        function tick(step=1000/hz) {
          count=0;
          now+=step;
          for (const key of [...frames.keys()]) {
            const fn=frames.get(key);
            frames.delete(key);
            fn?.(now);
          }
          if (count && submitted!==snapshot()) return "stale";
          // One WebGL frame issues multiple draw calls.
          return renderer==="webgl" && count ? 1 : count;
        }
        const trace={};
        for (const [name,selector,face] of [
          ["button","#play","#play span"],["slider","#position",".gl-media-thumb"],
          ["switch","#repeat",".gl-switch-thumb"],["picker","[role=radio]","[role=radio]"]
        ]) {
          const input=document.querySelector(selector);
          const target=document.querySelector(face);
          const box=target.getBoundingClientRect();
          snapshot=()=>target.style.cssText+"|"+target.parentElement.style.cssText;
          function touch(type,dx=0) {
            const event=new PointerEvent("pointer"+type,{pointerType:"touch",pointerId:4,isPrimary:true,
              bubbles:true,cancelable:true,clientX:box.x+box.width/2+dx,clientY:box.y+box.height/2,
              buttons:type==="up" ? 0 : 1});
            Object.defineProperty(event,"timeStamp",{value:now});
            input.dispatchEvent(event);
          }
          touch("down");
          // A delivered timestamp can match the initial frame clock.
          // The still-hidden thumb must follow the first positive sample.
          tick(0);
          const press=Array.from({length:8},()=>tick());
          tick(1500);
          const held=tick();
          const drag=[];
          if (name!=="button") {
            for (let i=0;i<5;i++) {
              touch("move",24+3*i);
              drag.push(tick());
            }
            tick(1500);
            drag.push(tick());
          }
          touch("up",name==="button" ? 0 : 36);
          const release=Array.from({length:6},()=>tick());
          tick(1500);
          const idle=tick();
          trace[name]={press,held,drag,release,idle,pending:frames.size};
        }
        return trace;
      },{renderer,hz});
      assert.equal(host.errors,0);
      for (const [control,trace] of Object.entries(result))
        assert.deepEqual(trace,{
          press:Array(8).fill(1),held:0,drag:control==="button" ? [] : [1,1,1,1,1,0],
          release:Array(6).fill(1),idle:0,pending:0
        },control+" "+backend+" "+hz+" Hz");
    } finally { await host.context.close(); }
  }
});
