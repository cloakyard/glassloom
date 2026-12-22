// Run against the exact single-file download. No server and no network.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const file = pathToFileURL(process.argv[2]).href;
const flags = ["--use-angle=swiftshader","--enable-unsafe-swiftshader","--enable-unsafe-webgpu",
  "--enable-features=Vulkan","--use-vulkan=swiftshader"];
async function check(engine,backend) {
  const browser = await engine.launch(engine===chromium ? {args:flags} : {});
  const live = backend!=="Solid";
  try {
    const page = await browser.newPage({offline:true,viewport:{width:390,height:844},hasTouch:true,
      isMobile:engine!==firefox,reducedMotion:live ? "no-preference" : "reduce"});
    const errors = [], external = [];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{ if (r.url()!==file && !r.url().startsWith("data:")) external.push(r.url().slice(0,90)); });
    await page.addInitScript(mode=>{
      if (mode!=="WebGPU") Object.defineProperty(navigator,"gpu",{value:{requestAdapter:async()=>null}});
      if (mode==="Solid") {
        const get = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function(kind,...args) {
          return kind==="2d" ? get.call(this,kind,...args) : null;
        };
      }
      window.submits = 0;
      const proto = mode==="WebGPU" ? window.GPUQueue?.prototype : window.WebGL2RenderingContext?.prototype;
      const method = mode==="WebGPU" ? "submit" : "drawArrays";
      if (proto) {
        const send = proto[method];
        proto[method] = function(...args) { window.submits++; return send.apply(this,args); };
      }
    },backend);
    // The file includes the complete soundtrack. Test interaction from
    // DOM readiness without waiting for the browser's audio preload.
    await page.goto(file,{waitUntil:"domcontentloaded",timeout:60000});
    const el = s=>page.locator(s);
    const tap = s=>el(s).tap();
    const waitForGlass = async () => page.waitForFunction(name=>
      document.querySelector("#renderer").textContent.includes(name) &&
      document.querySelector("#glass").hidden === (name==="Solid"),backend);
    await waitForGlass();
    console.log(engine.name(),backend,"ready");
    assert.equal(await el("#song").innerText(),"First Light");
    assert.equal(await el("#player").evaluate(e=>e.hasAttribute("data-gl-live")),live);
    await el("#settings").evaluate(menu=>{
      window.menuMotion = [];
      menu.addEventListener("transitionrun",e=>{
        if (e.target===menu && e.propertyName==="transform") window.menuMotion.push(menu.matches(":popover-open"));
      });
    });
    await tap("#finish");
    await el("#settings").waitFor();
    // transitionrun can fire before the first painted frame. Closing then
    // cancels the opening transition and leaves no distance to animate back.
    if (live) await page.waitForFunction(()=>window.menuMotion.includes(true) &&
      !document.querySelector("#settings").getAnimations().length);
    await page.keyboard.press("Escape");
    await el("#settings").waitFor({state:"hidden"});
    if (live) assert(await page.evaluate(()=>window.menuMotion.includes(false)),"Finish menu disappeared mid-transition");
    else assert.deepEqual(await page.evaluate(()=>window.menuMotion),[]);
    await tap("#heart");
    await tap("#saved");
    assert.equal(await el("#savedPanel li:visible").count(),1);
    await page.keyboard.press("ArrowLeft");
    assert(await el("#queue").evaluate(e=>e.matches(':focus-visible[aria-selected="true"]')));
    assert.equal(await el("#queuePanel li").count(),3);
    await tap("#listen");
    await page.waitForFunction(()=>!document.querySelector(".gl-selection-face").style.transform &&
      !document.querySelector(".gl-selection").getAnimations().length &&
      !document.querySelector("#player").getAnimations().length);

    if (live) {
      const gesture = await page.context().newCDPSession(page);
      const point = async selector=>{
        const b = await el(selector).boundingBox();
        return [b.x+b.width/2,b.y+b.height/2];
      };
      const touch = (type,[x,y]=[])=>gesture.send("Input.dispatchTouchEvent",{type,
        touchPoints:x===undefined?[]:[{x,y}]});
      // Hide only the DOM paint, leaving geometry and the shader untouched.
      // A CSS keyline or straight progress stroke on top of the lens would
      // change these interior pixels, even if every hit target is correct.
      const assertBehind = async (selector,clip) => {
        // The DOM can already be at the held position while the GPU is
        // still presenting the preceding frame. Compare stationary frames.
        await page.waitForFunction(async () => {
          const last = window.submits;
          await new Promise(resolve=>requestAnimationFrame(resolve));
          return last === window.submits;
        });
        const submits = await page.evaluate(()=>window.submits);
        const shown = await page.screenshot({clip,timeout:90000});
        await el(selector).evaluate(e=>e.style.visibility="hidden");
        const hidden = await page.screenshot({clip,timeout:90000});
        await el(selector).evaluate(e=>e.style.visibility="");
        assert.equal(await page.evaluate(()=>window.submits),submits,"Glass moved during "+selector+" paint check");
        assert(shown.equals(hidden),selector+" painted over the foreground glass");
      };
      const tab = await point("#listen");
      await touch("touchStart",tab);
      await page.waitForFunction(()=>{
        const face = document.querySelector(".gl-selection-face").getBoundingClientRect();
        return face.height > document.querySelector("#listen").offsetHeight+3;
      });
      assert(await el("#playing").isVisible(),"Pressing the active tab changed panels");
      const queue = await point("#queue");
      await touch("touchMove",[(tab[0]+queue[0])/2,tab[1]]);
      await page.waitForFunction(()=>document.querySelector("#dock").hasAttribute("data-gl-tracking"));
      const lens = await el(".gl-selection-face").boundingBox();
      assert(Math.abs(lens.x + lens.width/2 - (tab[0]+queue[0])/2)<2);
      await touch("touchMove",queue);
      await page.waitForSelector("#queue[data-gl-highlight]");
      assert(await el("#playing").isVisible());
      await touch("touchCancel");
      // The lift and the return across the dock are independent springs.
      await page.waitForFunction(()=>!document.querySelector("[data-gl-highlight]") &&
        !document.querySelector(".gl-selection-face").style.transform &&
        !document.querySelector(".gl-selection").getAnimations().length);
      assert.equal(await el("#listen").getAttribute("aria-selected"),"true");

      const [x,y] = await point("#sleeve");
      const origin = await el("#player").boundingBox();
      await touch("touchStart",[x,y]);
      await touch("touchMove",[x+12,y+240]);
      const dock = await el("#dock").boundingBox();
      await page.waitForFunction(top=>{
        const panel = document.querySelector("#player");
        return panel.getBoundingClientRect().bottom>top+18 && panel.style.clipPath;
      },dock.y);
      await assertBehind("#player",{x:Math.round(dock.x)+36,y:Math.round(dock.y)+3,
        width:Math.floor(dock.width)-72,height:32});
      await touch("touchEnd");
      await page.waitForFunction(()=>!document.querySelector("#player").style.transform);
      assert.equal((await el("#player").boundingBox()).y,origin.y);

      // Re-grip in the elastic margin before the first spring frame.
      // Keep the sequence in a single task so even slow GPUs catch it.
      const [stretched,caught] = await el("#sleeve").evaluate(handle=>{
        const panel = document.querySelector("#player");
        const left = () => panel.getBoundingClientRect().left;
        const home = left();
        function send(type,clientX) {
          handle.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:81,pointerType:"touch",
            isPrimary:true,clientX,clientY:260,buttons:type==="pointerup"?0:1}));
        }
        send("pointerdown",110);
        send("pointermove",200);
        send("pointerup",200);
        const stretched = left()-home;
        send("pointerdown",200);
        send("pointermove",201);
        const caught = left()-home;
        send("pointercancel",201);
        return [stretched,caught];
      });
      assert(stretched>15 && caught>=stretched && caught<=stretched+1,"Sleeve jumped on re-grip");
      await page.waitForFunction(()=>!document.querySelector("#player").style.transform);

      const rail = await point("#seek");
      await touch("touchStart",rail);
      // A hold on the bare track previews the touched time before any
      // horizontal movement. The decoder must stay at its original position.
      await page.waitForFunction(()=>document.querySelector("#seek").valueAsNumber===22);
      assert(Math.abs((await point("#thumb"))[0]-rail[0])<1,"Lens stayed at the old time");
      assert.equal(await el("#audio").evaluate(a=>a.currentTime),0);
      await touch("touchMove",[rail[0]+70,rail[1]]);
      await page.waitForFunction(()=>{
        const thumb = document.querySelector("#thumb").getBoundingClientRect();
        return thumb.height===32 && thumb.width===56;
      });
      assert(await el("#seek").evaluate(e=>!e.matches(":focus-visible") &&
        getComputedStyle(e).webkitTapHighlightColor==="rgba(0, 0, 0, 0)"),"Scrub showed a touch rectangle");
      assert(Number(await el("#seek").inputValue())>22);
      const [cx,cy] = await point("#thumb");
      assert(Math.abs(cx-rail[0]-70)<1,"Scrub lost contact with the finger");
      await assertBehind("#rail",{x:Math.round(cx)-8,y:Math.round(cy)-5,width:16,height:10});
      await touch("touchCancel");
      await page.waitForFunction(()=>!document.querySelector("#thumb").style.transform);
      assert.equal(await el("#seek").inputValue(),"0");
      assert.equal(await el("#audio").evaluate(a=>a.currentTime),0);
      await el("#seek").tap({position:{x:155,y:20}});
      await page.waitForFunction(()=>document.querySelector("audio").currentTime>15);

      // Compare just a strip inside the panel, clear of text and buttons.
      const strip = {x:Math.round(origin.x)+3,y:Math.round(origin.y)+80,width:14,height:188};
      const choose = async name=>{
        await tap("#finish");
        await tap('input[value="'+name+'"]');
        await page.keyboard.press("Escape");
        await page.waitForFunction(name=>document.querySelector("#finishName").textContent===name,name);
      };
      await choose("Clear");
      const clear = await page.screenshot({clip:strip,timeout:90000});
      await choose("Frosted");
      assert(!clear.equals(await page.screenshot({clip:strip,timeout:90000})),"Glass finish did not change panel pixels");
      await choose("Solid");
      assert(await el("#glass").isHidden());
      await choose("Regular");
      await waitForGlass();
      await tap("#playing .play");
      await page.waitForFunction(()=>document.body.hasAttribute("data-playing"));
      const state = () => page.evaluate(()=>[window.submits,document.querySelector("audio").currentTime]);
      const [before,start] = await state();
      assert(before>0);
      await page.waitForFunction(t=>document.querySelector("audio").currentTime>t+.65,start);
      assert.equal((await state())[0],before,"Playback repainted stationary glass");
      await tap("#playing .play");
      await tap("#queue");
      await el("#queuePanel .row").nth(1).tap();
      await page.waitForFunction(()=>document.querySelector("audio").currentTime>0);
      assert.equal(await el("#song").innerText(),"Blue Hour");
      await tap("#next");
      assert.equal(await el("#song").innerText(),"Canopy");
      await tap("#previous");
      assert.equal(await el("#song").innerText(),"Blue Hour");
      await tap("#playing .play");
      await waitForGlass();
    }
    await tap("#theme");
    assert.equal(await el("html").getAttribute("data-theme"),"light");
    for (const [width,height] of [[320,568],[844,390],[820,1180],[1280,800]]) {
      await page.setViewportSize({width,height});
      await page.waitForFunction(w=>innerWidth===w,width);
      assert(await page.evaluate(()=>{
        const p = document.querySelector("#player"), dock = document.querySelector("#dock");
        return p.scrollWidth<=p.clientWidth && p.scrollHeight<=p.clientHeight+1 &&
          p.getBoundingClientRect().bottom<dock.getBoundingClientRect().top &&
          [...dock.querySelectorAll("button")].every(b=>b.offsetHeight>=44 && b.offsetWidth>=44);
      }),"Clipped controls at "+width+" × "+height);
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(external,[]);
    console.log(engine.name(),browser.version(),backend,"passed");
  } finally { await browser.close(); }
}

const matrix = [[chromium,"WebGL 2"],[chromium,"WebGPU"],[webkit,"Solid"],[firefox,"Solid"]];
const modes = matrix.filter(([,backend])=>!process.argv[3] || process.argv[3]===backend);
assert(modes.length,"Choose WebGL 2, WebGPU or Solid");
for (const [engine,backend] of modes) await check(engine,backend);
