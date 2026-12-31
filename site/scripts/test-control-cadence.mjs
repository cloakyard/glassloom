import assert from "node:assert/strict";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {motionClock,motionFrame} from "../../ports/web/spring.mjs";
import {launch,openScene} from "./inspect/browser.mjs";
import {verifyAdapter} from "./inspect/adapter.mjs";
import {build,sources} from "./inspect/package.mjs";

const hardware=process.argv.includes("--hardware");
const adapter=hardware ? "hardware" : "software";
const root = fileURLToPath(new URL("../../",import.meta.url));
const bundle = await build(await sources(root));
// Invalidate directly, including during a control callback. The inspector
// batches its surface requests at the end of each input and virtual tick.
bundle.files.set("player.html",Buffer.from(bundle.files.get("player.html").toString()
  .replace("<style>",`<link rel="stylesheet" href="./${bundle.version}/editor.css"><style>`)));
bundle.files.set("player.mjs",Buffer.from(`
import {editorLayer,loadShader,mountGlassButton,mountMediaSlider,mountPicker,mountSurface,mountSwitch,mountTabDock,tabDockLayers}
  from "./${bundle.version}/index.mjs";
// Deliver a preference change between two ticks of the virtual display.
const preference = new EventTarget(), media = window.matchMedia.bind(window);
preference.matches = false;
window.matchMedia = query=>query==="(prefers-reduced-motion: reduce)" ? preference : media(query);
window.reduceMotion = value=>{
  preference.matches = value;
  preference.dispatchEvent(new Event("change"));
};
const section = document.querySelector("section");
section.insertAdjacentHTML("beforeend",'<div class="gl-segmented" role="radiogroup">'+
  '<button role="radio">Track</button><button role="radio">Album</button></div>');
const group = section.lastElementChild;
section.insertAdjacentHTML("beforeend",'<button type="button" id="navigation"><span>Back</span></button>');
let surface;
const options = {invalidate:()=>surface?.invalidate()};
const picker = mountPicker(group,i=>picker.update(i),options);
picker.update(0);
section.insertAdjacentHTML("beforeend",'<nav><div data-gl-section="views" role="tablist" aria-label="Browse">'+
  '<button id="songs" role="tab" aria-controls="list">Songs</button>'+
  '<button id="albums" role="tab" aria-controls="library">Albums</button>'+
  '</div></nav><div id="list"></div><div id="library"></div>');
const dock = mountTabDock(section.querySelector("nav"),{selection:"songs",adaptive:options});
window.invalidateBackdrop = options.invalidate;
surface = mountSurface({
  // Only scheduling is measured. Keep software shader work small
  // without changing hit targets, CSS geometry or the live draw path.
  pixelRatio:${hardware ? "devicePixelRatio" : ".25"},
  art:document.querySelector("#art"),canvas:document.querySelector("#lens"),shader:loadShader,
  layers:[editorLayer(section,()=>({continuous:true})),
    ...mountMediaSlider(document.querySelector("#position"),{...options,width:37,height:24,touch:{momentum:true}}).layers,
    ...mountSwitch(document.querySelector("#repeat"),options).layers,
    mountGlassButton(document.querySelector("#play"),options).layer,...picker.layers,
    mountGlassButton(document.querySelector("#navigation"),{...options,navigation:true}).layer,
    ...tabDockLayers(dock)],
  paintBackdrop(canvas) {
    const ctx=canvas.getContext("2d");
    ctx.fillRect(0,0,canvas.width,canvas.height);
  },
  onState({backend}) { section.dataset.mode=backend; }
});
`));

async function device(page,renderer) {
  if (renderer==="webgpu") return verifyAdapter(page,adapter);
  const result=await page.evaluate(()=>{
    const gl=document.querySelector("#lens").getContext("webgl2");
    if (!gl || gl.isContextLost()) throw Error("Lost WebGL context");
    const info=gl.getExtension("WEBGL_debug_renderer_info");
    return info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
  });
  assert(result && !/swiftshader|llvmpipe|lavapipe|warp|software/i.test(result),"Unconfirmed WebGL hardware");
  return result;
}

test("two surfaces share one sample through cancellation and re-grip",()=>{
  const frames=new Set(), events=[];
  let now=10;
  const win={
    performance:{now:()=>now},
    requestAnimationFrame(fn) { frames.add(fn); return fn; },
    cancelAnimationFrame(fn) { frames.delete(fn); },
    reportError(error) { events.push(error.message); }
  };
  const a=motionClock(win), b=motionClock(win);
  const first=motionFrame(win);
  a.cancel(a.request(()=>events.push("discarded")));
  assert.equal(frames.size,0);
  a.request(time=>{
    events.push(time);
    b.cancel(old);
    b.request(next=>events.push(next));
  });
  const old=b.request(()=>events.push("revoked"));
  b.request(()=>{ throw Error("host"); });
  a.request(()=>events.push("survived"));
  const second=motionFrame(win);
  assert.equal(frames.size,1);
  first.sample(8);
  second.sample(8);
  assert.deepEqual(events,[8,"host","survived"]);
  assert.equal(frames.size,1);
  for (const run of [...frames]) run(16);
  assert.deepEqual(events,[8,"host","survived",16]);
  assert.equal(frames.size,0);

  // The next display callback can carry a timestamp from the start of
  // a long input task. Every control must see the same corrected sample,
  // even if the first callback itself takes time.
  now=200;
  a.request(time=>{events.push(time);now+=25;});
  b.request(time=>events.push(time));
  motionFrame(win).sample(30);
  assert.deepEqual(events.slice(-2),[200-1000/60,200-1000/60]);
  assert.equal(frames.size,0);
});

test("direct contact updates the visible glass in the same frame",async t=>{
  const browser=await launch(adapter);
  t.after(()=>browser.close());
  t.diagnostic(bundle.version+" on Chromium "+browser.version());
  const sizes=hardware ? [[402,874,3],[820,1180,2]] : [[390,520,1]];
  const appearances=hardware ? ["light","dark"] : ["light"];
  for (const [width,height,scale] of sizes) for (const appearance of appearances)
  for (const renderer of ["webgpu","webgl"]) for (const hz of [60,120]) {
    const config={scene:"player/position",renderer,adapter,viewport:{width,height},scale,appearance};
    const host=await openScene(browser,config,bundle,bundle.id);
    try {
      const backend=renderer==="webgpu" ? "WebGPU" : "WebGL 2";
      await host.page.waitForSelector('section[data-mode="'+backend+'"]');
      const gpu=hardware && await device(host.page,renderer);
      if (hardware) {
        const actual=await host.page.locator("#lens").evaluate(el=>[el.width,el.height]);
        assert.deepEqual(actual,[width*scale,height*scale],"Unexpected render scale");
      }
      const result=await host.page.evaluate(async ({renderer,hz})=>{
        await document.fonts.ready;
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        const frames=new Map();
        let last;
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
          const previous=last;
          last=snapshot();
          if (count && submitted!==last) return "stale";
          if (!count && previous && previous!==last) return "missed";
          // One WebGL frame issues multiple draw calls.
          return renderer==="webgl" && count ? 1 : count;
        }
        const trace={};
        for (const [name,selector,face] of [
          ["button","#play","#play span"],["navigation","#navigation","#navigation span"],
          ["slider","#position",".gl-media-thumb"],
          ["switch","#repeat",".gl-switch-thumb"],["picker","[role=radio]","[role=radio]"],
          ["dock","#songs","nav .gl-selection-face"]
        ]) {
          const input=document.querySelector(selector);
          const target=document.querySelector(face);
          const box=target.getBoundingClientRect();
          snapshot=()=>target.style.cssText+"|"+target.parentElement.style.cssText;
          last=snapshot();
          const canDrag=name!=="button" && name!=="navigation";
          const initial=last;
          function contact(type,dx=0,receiver=input,pointerType="touch") {
            const event=new PointerEvent("pointer"+type,{pointerType,pointerId:4,isPrimary:true,
              bubbles:true,cancelable:true,clientX:box.x+box.width/2+dx,clientY:box.y+box.height/2,
              buttons:type==="up" || type==="cancel" ? 0 : 1});
            Object.defineProperty(event,"timeStamp",{value:now});
            receiver.dispatchEvent(event);
          }
          // A moving backdrop may already have booked the first paint.
          // Start from rest so a returning lens can't mask the ordering.
          window.invalidateBackdrop();
          contact("down");
          const queued=Array.from({length:5},()=>tick());
          if (name==="dock") {
            // Check both the lift and the grip after a 300 ms hold.
            tick(300-queued.length*1000/hz);
            const origin=target.parentElement.style.transform;
            const drag=Array.from({length:5},(_,i)=>{
              contact("move",8+i*400/hz);
              return tick();
            });
            if (origin===target.parentElement.style.transform) throw Error("No dock travel");
            contact("cancel");
            trace.dock={queued,drag};
            continue;
          }
          contact("cancel");
          tick(1500);
          tick();
          if (frames.size || snapshot()!==initial) throw Error("Stale queued pickup "+name);
          if (name==="slider") {
            input.step="any";
            // A moving background booked the release frame ahead of
            // the throw. The rail, binding and glass must move together.
            contact("down");
            tick(300);
            contact("move",20);
            tick(20);
            contact("move",30);
            tick(10);
            window.invalidateBackdrop();
            contact("up",34);
            const lift=input.valueAsNumber;
            const flight=Array.from({length:6},()=>tick());
            if (input.valueAsNumber<=lift || flight.some(frame=>frame!==1))
              throw Error("Slider flight "+hz+" Hz "+lift+" → "+input.value+" "+flight);
            input.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",cancelable:true}));
            tick(1500);
            if (frames.size || snapshot()!==initial) throw Error("Stale slider rollback");
            input.removeAttribute("step");
          }
          // Interrupt native activation while the queued frame is only
          // advancing CSS. The first optical submission must already
          // contain the current lift and follow the control thereafter.
          const handoff=[];
          if (name==="switch" || name==="picker") {
            const next=name==="switch" ? input : input.nextElementSibling;
            next.click();
            tick();
            tick();
            const grip=(name==="switch" ? target : next).getBoundingClientRect();
            const dx=grip.x+grip.width/2-(box.x+box.width/2);
            contact("down",dx,next);
            handoff.push(tick(),tick(),tick());
            contact("cancel",dx,next);
            tick(1500);
            tick();
            input.click();
            tick(1500);
            tick();
            if (frames.size || snapshot()!==initial) throw Error("Stale handoff "+name);
          }
          if (!canDrag) {
            // A mouse should not tear down the still-returning touch plate.
            // Catch it again before the next displayed frame.
            contact("down");
            tick(220);
            contact("up");
            tick(48);
            const width=target.getBoundingClientRect().width;
            contact("down",0,input,"mouse");
            if (["stale","missed"].includes(tick(0))) throw Error("Stale mouse takeover "+name);
            if (width<=box.width+1 || Math.abs(target.getBoundingClientRect().width-width)>.01)
              throw Error("Dropped returning touch lift on "+name);
            handoff.push(tick(),tick(),tick());
            contact("up",0,input,"mouse");
            contact("down");
            handoff.push(tick(),tick(),tick());
            contact("cancel");
            tick(1500);
            tick();
            if (frames.size || snapshot()!==initial) throw Error("Stale handoff "+name);
          }
          contact("down");
          // A delivered timestamp can match the initial frame clock.
          // The still-hidden thumb must follow the first positive sample.
          if (["stale","missed"].includes(tick(0))) throw Error("Stale contact frame "+name);
          const press=Array.from({length:8},()=>tick());
          if (last===initial) throw Error("No visible press response "+name);
          if (["stale","missed"].includes(tick(1500))) throw Error("Stale settling frame "+name);
          const held=tick();
          const drag=[];
          if (canDrag) {
            // A held cap can return to solid while motion is disabled.
            // Its first visible lift after resuming needs a matching draw.
            window.reduceMotion(true);
            tick(500);
            window.reduceMotion(false);
            if (tick()!==1) throw Error("Missed first lift after Reduce Motion "+name);
            tick(1500);
            if (tick()!==0) throw Error("Unsettled lift after Reduce Motion "+name);
            for (let i=0;i<5;i++) {
              contact("move",24+3*i);
              drag.push(tick());
            }
            if (["stale","missed"].includes(tick(1500))) throw Error("Stale settling frame "+name);
            drag.push(tick());
          }
          contact("up",canDrag ? 36 : 0);
          const release=Array.from({length:6},()=>tick());
          // Catch the returning lens before it comes to rest, miss a
          // paint during the press and then cancel a second contact.
          const caught=target.getBoundingClientRect();
          const center=caught.x+caught.width/2-(box.x+box.width/2);
          window.invalidateBackdrop();
          contact("down",center);
          const interrupted=[tick(),tick(1000*2/hz),tick()];
          contact("cancel",center);
          interrupted.push(tick(),tick(1000*3/hz));
          if (["stale","missed"].includes(tick(1500))) throw Error("Stale settling frame "+name);
          const idle=tick();
          trace[name]={queued,press,held,drag,release,interrupted,idle,pending:frames.size,handoff};
        }
        return trace;
      },{renderer,hz});
      if (hardware) {
        assert.deepEqual(await device(host.page,renderer),gpu);
        t.diagnostic(JSON.stringify({renderer,gpu,width,height,scale,appearance,hz}));
      }
      assert.equal(host.errors,0);
      const {dock,...controls}=result;
      assert.deepEqual(dock,{queued:Array(5).fill(1),drag:Array(5).fill(1)},"Queued dock "+backend+" "+hz+" Hz");
      t.diagnostic(JSON.stringify({renderer,hz,button:result.button.handoff,navigation:result.navigation.handoff,switch:result.switch.handoff,picker:result.picker.handoff}));
      const handoffs={button:6,navigation:6,slider:0,switch:3,picker:3};
      for (const [control,trace] of Object.entries(controls))
        assert.deepEqual(trace,{
          queued:Array(5).fill(1),
          handoff:Array(handoffs[control]).fill(1),
          press:Array(8).fill(1),held:0,drag:control==="button" || control==="navigation" ? [] : [1,1,1,1,1,0],
          release:Array(6).fill(1),
          // Slider cancellation restores the resting thumb immediately.
          interrupted:control==="slider" ? [1,1,1,1,0] : Array(5).fill(1),idle:0,pending:0
        },control+" "+backend+" "+hz+" Hz");
    } finally { await host.context.close(); }
  }
});
