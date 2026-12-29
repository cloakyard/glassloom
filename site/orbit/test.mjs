// Run against the exact single-file download. No server and no network.
import assert from "node:assert/strict";
import {mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const file = pathToFileURL(process.argv[2]).href;
const flags = ["--use-angle=swiftshader","--enable-unsafe-swiftshader","--enable-unsafe-webgpu",
  "--enable-features=Vulkan","--use-vulkan=swiftshader"];
async function checkDesktop(browser) {
  const page = await browser.newPage({offline:true,viewport:{width:390,height:724},reducedMotion:"no-preference"});
  await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:{requestAdapter:async()=>null}}));
  await page.goto(file,{waitUntil:"domcontentloaded"});
  await page.waitForFunction(()=>document.querySelector("#dock").hasAttribute("data-gl-tab-ink"));
  assert.equal(await page.locator("html").getAttribute("data-finish"),"Regular");
  const menu = await page.evaluate(()=>{
    const button = document.querySelector("#finish"), panel = document.querySelector("#settings");
    button.click();
    const source = button.getBoundingClientRect(), box = panel.getBoundingClientRect();
    const animations = panel.getAnimations({subtree:true});
    for (const a of animations) { a.pause(); a.currentTime = 90; }
    const plate = getComputedStyle(panel,"::before");
    const ink = getComputedStyle(document.querySelector("#menu-ink"));
    return {gap:box.top-source.bottom,size:[box.width,box.height],
      pivot:box.left+parseFloat(plate.transformOrigin)-source.left-source.width/2,
      scale:new DOMMatrix(plate.transform).a, labels:new DOMMatrix(ink.transform).a};
  });
  assert.deepEqual(menu.size,[224,228]);
  assert(Math.abs(menu.gap-7)<.1 && Math.abs(menu.pivot)<1,"Menu moved away from the button");
  assert(menu.scale>.45 && menu.scale<1 && Math.abs(menu.scale-menu.labels)<.001,
    "Desktop menu and labels must expand together");
  await page.evaluate(()=>document.querySelector("#settings").getAnimations({subtree:true}).forEach(a=>a.finish()));
  await page.keyboard.press("Escape");
  await page.locator("#settings").waitFor({state:"hidden"});
  const track = await page.locator("#rail").boundingBox();
  const start = await page.locator("#thumb").boundingBox();
  assert.equal(track.width,(await page.locator("#seek").boundingBox()).width);
  assert.equal(start.x,track.x);
  const at = start.x+start.width/2, mid = start.y+start.height/2;
  await page.mouse.move(at,mid);
  await page.mouse.down();
  await page.mouse.move(at+72,mid);
  await page.waitForFunction(()=>{
    const thumb = document.querySelector("#thumb").getBoundingClientRect();
    return Math.abs(thumb.width-30)<.1 && Math.abs(thumb.height-24)<.1;
  });
  assert.equal(await page.locator("#elapsed").innerText(),"0:10");
  assert.equal(await page.locator("#remaining").innerText(),"−0:33");
  await page.mouse.up();
  await page.waitForFunction(()=>Math.abs(document.querySelector("#audio").currentTime-10.8)<.15);
  const [tab,queue] = await Promise.all(["#listen","#queue"].map(s=>page.locator(s).boundingBox()));
  const y = tab.y+tab.height/2;
  await page.mouse.move(tab.x+tab.width/2,y);
  await page.mouse.down();
  await page.waitForFunction(()=>document.querySelector(".gl-selection-face").getBoundingClientRect().height>=54);
  await page.mouse.move(queue.x,y);
  await page.waitForFunction(()=>document.querySelector("#dock").hasAttribute("data-gl-tracking"));
  const lens = await page.locator(".gl-selection-face").boundingBox();
  assert(Math.abs(lens.x+lens.width/2-queue.x)<2 && lens.width<=tab.width+9,
    "Mouse drag lost the compact lens");
  await page.mouse.move(queue.x+queue.width/2,y);
  await page.mouse.up();
  await page.waitForFunction(()=>document.querySelector("#queue").getAttribute("aria-selected")==="true" &&
    !document.querySelector(".gl-selection-face").style.transform);
  await page.close();
}
async function checkAllocationFailure(browser,mode) {
  // Both Apple simulator families have rejected the first draw without
  // dispatching contextlost. Fail after real GL submissions on a dense display.
  const page = await browser.newPage({offline:true,viewport:{width:390,height:844},
    isMobile:true,hasTouch:true,deviceScaleFactor:2});
  try {
    await page.addInitScript(mode=>{
      Object.defineProperty(navigator,"gpu",{value:{requestAdapter:async()=>null}});
      const proto = WebGL2RenderingContext.prototype;
      const {drawArrays,getError,clientWaitSync} = proto;
      window.drawWidths = [];
      let failures = 0;
      proto.drawArrays = function(...args) {
        if (this.canvas.id==="glass" && drawWidths.at(-1)!==this.canvas.width)
          drawWidths.push(this.canvas.width);
        return drawArrays.apply(this,args);
      };
      // Submission succeeded but the GPU lost this frame before the
      // confirmation fence signalled. Restoration must still use 1x.
      if (mode==="lost") proto.clientWaitSync = function(...args) {
        if (this.canvas.id!=="glass" || !drawWidths.length) return clientWaitSync.apply(this,args);
        proto.clientWaitSync = clientWaitSync;
        const loss = this.getExtension("WEBGL_lose_context");
        this.canvas.addEventListener("webglcontextlost",()=>setTimeout(()=>loss.restoreContext(),50),{once:true});
        loss.loseContext();
        return this.WAIT_FAILED;
      };
      else proto.getError = function() {
        const code = getError.call(this);
        if (code || this.canvas.id!=="glass" || drawWidths.length<=failures) return code;
        if (++failures===(mode==="twice" ? 2 : 1)) proto.getError = getError;
        return this.OUT_OF_MEMORY;
      };
    },mode);
    await page.goto(file,{waitUntil:"domcontentloaded"});
    if (mode==="twice") {
      // Exhaust the recovery allowance. Keep editing through a real
      // opaque control, then explicitly restart at the safer density.
      await page.waitForFunction(()=>drawWidths.length===2 &&
        document.querySelector("#renderer").textContent==="Solid" && !document.querySelector("#retry").hidden);
      assert.equal(await page.locator("#glass").evaluate(el=>el.width),1);
      assert.match(await page.locator("#detail").textContent(),/out of graphics memory/);
      await page.locator("#next").tap();
      assert.equal(await page.locator("#song").innerText(),"Blue Hour");
      await page.locator("#finish").tap();
      await page.locator("#graphics summary").tap();
      await page.locator("#retry").tap();
      await page.keyboard.press("Escape");
    }
    await page.waitForFunction(()=>drawWidths.length>1 && document.querySelector("#player[data-gl-live]"));
    if (mode==="twice") {
      assert.equal(await page.locator("#song").innerText(),"Blue Hour");
      assert.equal(await page.locator("#glass").evaluate(el=>el.width),390);
    }
    assert.deepEqual(await page.evaluate(()=>drawWidths),[780,390]);
    await page.setViewportSize({width:844,height:390});
    await page.waitForFunction(()=>document.querySelector("#glass").width===844 &&
      document.querySelector("#player").hasAttribute("data-gl-live"));
    assert.deepEqual(await page.evaluate(()=>drawWidths),[780,390,844]);
  } finally { await page.close(); }
}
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
        proto[method] = function(...args) {
          window.submits++;
          window.lastSubmitter = this;
          return send.apply(this,args);
        };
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
    const menu = el("#settings");
    const dismissed = () => menu.waitFor({state:"hidden"});
    await tap("#finish");
    await menu.waitFor();
    assert.equal(await el("#graphics").evaluate(e=>e.open),false,"Opening tap also expanded the first row");
    if (!live) assert.equal(await menu.evaluate(m=>m.getAnimations({subtree:true}).length),0);
    await tap("#renderer");
    assert(await el("#graphics").evaluate(e=>e.open));
    await page.keyboard.press("Escape");
    await dismissed();

    // Sample actual presentation frames rather than relying on event
    // delivery, which can skip a whole transition under software rendering.
    if (live) {
      const frames = await menu.evaluate(m=>{
        const button = document.querySelector("#finish");
        const rows = [...m.querySelectorAll("label")];
        button.click();
        const box = m.getBoundingClientRect(), source = button.getBoundingClientRect();
        const animations = m.getAnimations({subtree:true});
        for (const a of animations) a.pause();
        function sample(t) {
          for (const a of animations) a.currentTime = t;
          const style = getComputedStyle(m,"::before");
          const dy = parseFloat(style.translate.split(" ")[1]) || 0;
          const rotation = new DOMMatrix(style.transform);
          const tilt = parseFloat(style.rotate) + Math.atan2(rotation.b,rotation.a)*180/Math.PI;
          const contents = getComputedStyle(document.querySelector("#menu-ink"));
          return {
            left:box.left+parseFloat(style.left),top:box.top+parseFloat(style.top)+dy,
            right:box.right-parseFloat(style.right),bottom:box.bottom-parseFloat(style.bottom)+dy,
            radius:parseFloat(style.borderTopLeftRadius),tip:parseFloat(style.borderTopRightRadius),blur:contents.filter,
            rows:rows.map(r=>r.getBoundingClientRect().height),
            visible:Number(contents.opacity),tilt,
          };
        }
        // A partially exposed summary can spell only the last few letters.
        // Check the text bounds against the animated clip at 120 Hz.
        const heading = m.querySelector("summary"), word = document.createRange();
        const checked = m.querySelector("input:checked").closest("label");
        word.selectNodeContents(heading.firstChild);
        let visibleHeading = false;
        for (let t = 0; t <= 250; t += 1000/120) {
          for (const a of animations) a.currentTime = t;
          if (Number(getComputedStyle(checked,"::before").opacity) > 0) {
            const rect = checked.getBoundingClientRect();
            if (!checked.contains(document.elementFromPoint(rect.left+10,rect.top+rect.height/2)))
              throw Error("Menu checkmark clipped at "+Math.round(t)+" ms");
          }
          const opacity = Number(getComputedStyle(heading.parentElement).opacity);
          if (opacity === 0) continue;
          const bounds = word.getBoundingClientRect();
          if (!heading.contains(document.elementFromPoint(bounds.left+1,bounds.top+2)))
            throw Error("Menu heading clipped at "+Math.round(t)+" ms");
          visibleHeading ||= opacity === 1;
        }
        if (!visibleHeading || getComputedStyle(checked,"::before").opacity!=="1")
          throw Error("No menu heading or checkmark after the reveal");
        const start = sample(0), seed = sample(80), middle = sample(140), end = sample(400);
        for (const a of animations) a.finish();
        const settled = m.getBoundingClientRect();
        m.hidePopover();
        const closing = m.getAnimations({subtree:true});
        for (const a of closing) { a.pause(); a.currentTime = 85; }
        const inset = () => parseFloat(getComputedStyle(m,"::before").bottom);
        const returning = inset(), interactive = getComputedStyle(m).pointerEvents;
        button.click();
        return {source:source.toJSON(),start,seed,middle,end,settled:settled.toJSON(),interactive,
          returning,resumed:inset(),expanded:document.querySelector("#graphics").open};
      });
      for (const edge of ["left","top","right","bottom"])
        assert(Math.abs(frames.start[edge]-frames.source[edge])<1,"Menu lost its origin on "+edge);
      assert.deepEqual([frames.settled.width,frames.settled.height],[224,228]);
      const theme = await el("#theme").boundingBox();
      assert(frames.settled.top<theme.y && frames.settled.right>theme.x+theme.width,
        "The theme button rim should sit inside the menu");
      assert.equal(frames.expanded,false);
      assert.deepEqual(frames.middle.rows,[44,44,44,44]);
      assert(frames.seed.visible===0 && frames.seed.top>frames.middle.top);
      assert(Math.abs(frames.start.tilt)<.1 && frames.seed.tilt>8 && Math.abs(frames.end.tilt)<.1,
        "Touch glass should lean out of the button, then settle upright");
      assert(frames.seed.bottom-frames.seed.top>frames.seed.right-frames.seed.left,
        "The opening glass spread before the drop");
      assert(frames.seed.radius>frames.seed.tip+16 && frames.end.radius===frames.end.tip,
        "The opener corner should release before the rest of the rim");
      assert(frames.middle.visible>0 && frames.middle.visible<1 && frames.middle.blur!=="none");
      assert(frames.middle.radius>frames.end.radius && frames.end.blur==="none" && frames.end.visible===1);
      assert(frames.middle.bottom>frames.source.bottom && frames.middle.bottom<frames.settled.bottom);
      assert.equal(frames.interactive,"none");
      assert(frames.returning>0 && Math.abs(frames.resumed-frames.returning)<1,"Reopen snapped");
      await page.keyboard.press("Escape");
      await dismissed();
    }
    await el("#finish").press("ArrowDown");
    assert(await el("#settings input:checked").evaluate(e=>e===document.activeElement));
    await page.keyboard.press("Enter");
    await dismissed();
    assert(await el("#finish").evaluate(e=>e===document.activeElement));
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
      // Exercise a real captured touch, including the compatibility
      // click after a hold. Changing the finish requires release inside.
      const originButton = await point("#finish");
      await touch("touchStart",originButton);
      await menu.waitFor();
      await touch("touchEnd");
      assert(await menu.evaluate(m=>m.matches(":popover-open")));
      const frosted = await point('#settings input[value="Frosted"]');
      await page.keyboard.press("Escape");
      await dismissed();
      for (const release of ["touchCancel","touchEnd"]) {
        await touch("touchStart",originButton);
        await touch("touchMove",frosted);
        await el("#settings [data-tracking]").waitFor();
        assert.equal(await el("#settings [data-tracking]").innerText(),"Frosted");
        assert.equal(await el("#settings input:checked").inputValue(),"Regular");
        await touch(release);
        await dismissed();
        assert.equal(await el("#settings [data-tracking]").count(),0);
        assert.equal(await el("#settings input:checked").inputValue(),release==="touchEnd"?"Frosted":"Regular");
      }
      // A rapid second tap may deliver only pointer events. A delayed
      // compatibility click must not toggle the menu back to closed.
      await el("#finish").evaluate(button=>{
        const b = button.getBoundingClientRect();
        const contact = {bubbles:true,cancelable:true,pointerId:91,isPrimary:true,pointerType:"touch",
          clientX:b.x+b.width/2,clientY:b.y+b.height/2};
        for (const name of ["pointerdown","pointerup"])
          button.dispatchEvent(new PointerEvent(name,contact));
        const menu = document.querySelector("#settings");
        if (!menu.matches(":popover-open")) throw Error("Touch release required a click");
        button.dispatchEvent(new PointerEvent("click",{...contact,detail:1}));
        if (!menu.matches(":popover-open")) throw Error("Compatibility click closed the menu");
        menu.hidePopover();
      });
      await dismissed();
      await tap("#finish");
      await el("#settings [data-slide]").waitFor();
      await page.waitForFunction(()=>!document.querySelector("#settings").getAnimations({subtree:true}).length);
      const resting = await menu.boundingBox();
      await touch("touchStart",await point('#settings input[value="Clear"]'));
      await touch("touchMove",await point('#settings input[value="Regular"]'));
      const travel = (await menu.boundingBox()).y-resting.y;
      assert(travel>0 && travel<14,"Menu should follow a drag with bounded travel");
      assert.equal(await el("#settings input:checked").inputValue(),"Frosted");
      assert.equal(await el("#settings [data-tracking]").innerText(),"Regular");
      await touch("touchEnd");
      await dismissed();
      assert.equal(await menu.evaluate(m=>m.style.translate),"");
      await page.waitForFunction(()=>document.querySelector("#finishName").textContent==="Regular");

      // Hide only the DOM paint, leaving geometry and the shader untouched.
      // A CSS keyline or straight progress stroke on top of the lens would
      // change these interior pixels, even if every hit target is correct.
      const assertBehind = async (selector,clip,phase="touch") => {
        // A quiet submission counter does not mean the last draw finished.
        // Drain it in the test only, then allow a full compositor frame.
        await page.waitForFunction(()=>!!window.lastSubmitter);
        const submits = await page.evaluate(async () => {
          // Poll the resolved frame count. An async predicate can return
          // a truthy promise even when its eventual result is false.
          for (let i=0;i<120;i++) {
            const last = window.submits;
            const target = window.lastSubmitter;
            if (target.onSubmittedWorkDone) await target.onSubmittedWorkDone();
            else target.finish();
            await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
            if (last === window.submits) return last;
          }
          throw Error("Glass did not settle for paint comparison");
        });
        // The same submission can still reach two compositor frames.
        // Require a stable crop on both sides of the visibility change.
        // Keep byte equality, including the antialiased selection rim.
        async function settledCrop() {
          let previous;
          for (let i=0;i<6;i++) {
            const image = await page.screenshot({clip,timeout:90000});
            if (previous?.equals(image)) return image;
            previous = image;
            await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
          }
          throw Error("Unstable compositor crop for "+selector);
        }
        const shown = await settledCrop();
        await el(selector).evaluate(e=>e.style.visibility="hidden");
        let hidden;
        try { hidden = await settledCrop(); }
        finally { await el(selector).evaluate(e=>e.style.visibility=""); }
        const dir = process.env.ORBIT_PAINT_SAMPLES || process.env.ORBIT_PAINT_FAILURES;
        if (dir && (process.env.ORBIT_PAINT_SAMPLES || !shown.equals(hidden))) {
          await mkdir(dir,{recursive:true});
          const stem = join(dir,backend.replaceAll(" ","")+"-"+selector.slice(1)+"-"+phase);
          await writeFile(stem+"-shown.png",shown);
          await writeFile(stem+"-hidden.png",hidden);
        }
        assert.equal(await page.evaluate(()=>window.submits),submits,"Glass moved during "+selector+" paint check");
        assert(shown.equals(hidden),selector+" painted over the foreground glass");
        if (selector==="#player") {
          // A comparison entirely outside the overlap would pass even
          // with a broken mask. Prove it catches the unmasked player.
          const path = await el(selector).evaluate(e=>{
            const path = e.style.clipPath;
            e.style.clipPath = "none";
            return path;
          });
          try {
            assert(!shown.equals(await settledCrop()),"Unmasked player did not reach the dock");
          } finally {
            await el(selector).evaluate((e,path)=>e.style.clipPath=path,path);
          }
          assert(shown.equals(await settledCrop()),"Mask did not restore the dock");
          assert.equal(await page.evaluate(()=>window.submits),submits,"Glass moved during mask check");
        }
      };
      const tab = await point("#listen");
      const compact = await el("#dock").boundingBox();
      assert.deepEqual([compact.width,compact.height],[274,62]);
      await touch("touchStart",tab);
      await page.waitForFunction(()=>{
        const face = document.querySelector(".gl-selection-face").getBoundingClientRect();
        return face.height > document.querySelector("#listen").offsetHeight+3;
      });
      assert(await el("#playing").isVisible(),"Pressing the active tab changed panels");
      const queue = await point("#queue");
      await touch("touchMove",[(tab[0]+queue[0])/2,tab[1]]);
      // The press can reach full height before the grip has caught up
      // to the finger. Require all three bounds on the same frame.
      await page.waitForFunction(x=>{
        const bar = document.querySelector("#dock");
        const face = bar.querySelector(".gl-selection-face").getBoundingClientRect();
        return bar.hasAttribute("data-gl-tracking") && face.height>bar.offsetHeight+4 &&
          face.width>bar.querySelector("#listen").offsetWidth*1.12 &&
          Math.abs(face.x+face.width/2-x)<2;
      },(tab[0]+queue[0])/2);
      await touch("touchMove",queue);
      await page.waitForSelector("#queue[data-gl-highlight]");
      assert(await el("#playing").isVisible());
      await touch("touchCancel");
      // The lift and the return across the dock are independent springs.
      await page.waitForFunction(()=>!document.querySelector("[data-gl-highlight]") &&
        !document.querySelector(".gl-selection-face").style.transform &&
        !document.querySelector(".gl-selection-face").style.scale &&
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
      const crop = {x:Math.round(dock.x)+36,y:Math.round(dock.y)+3,
        width:Math.floor(dock.width)-72,height:32};
      await assertBehind("#player",crop);
      // A keyboard ring changes how the browser composites the tab over
      // the masked player. Exercise it explicitly even on touch-first hosts.
      await page.keyboard.press("Shift");
      await el("#listen").focus();
      const hasRing = () => el("#listen").evaluate(e=>e.matches(":focus-visible") &&
        getComputedStyle(e).outlineStyle!=="none" && parseFloat(getComputedStyle(e).outlineWidth)>=2);
      assert(await hasRing(),"Missing keyboard focus on Listen");
      await assertBehind("#player",crop,"keyboard");
      assert(await hasRing(),"Lost keyboard focus during overlap check");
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
      const restThumb = await el("#thumb").boundingBox();
      assert.deepEqual([restThumb.width,restThumb.height],[37,24]);
      assert.equal((await el("#rail").boundingBox()).height,6);
      assert(Math.abs(restThumb.x-(await el("#rail").boundingBox()).x)<1,"Resting grip overhangs the track");
      await touch("touchStart",rail);
      // A hold on the bare track previews the touched time before any
      // horizontal movement. The decoder must stay at its original position.
      await page.waitForFunction(()=>document.querySelector("#seek").valueAsNumber===22);
      assert(Math.abs((await point("#thumb"))[0]-rail[0])<1,"Lens stayed at the old time");
      assert.equal(await el("#audio").evaluate(a=>a.currentTime),0);
      await touch("touchMove",[rail[0]+70,rail[1]]);
      // Let the velocity stretch decay while the finger stays down.
      // Match the touch cap in the media slider's endpoint checks.
      await page.waitForFunction(()=>{
        const thumb = document.querySelector("#thumb").getBoundingClientRect();
        return Math.abs(thumb.width-57)<.1 && Math.abs(thumb.height-37)<.1;
      });
      assert(await el("#seek").evaluate(e=>!e.matches(":focus-visible") &&
        getComputedStyle(e).webkitTapHighlightColor==="rgba(0, 0, 0, 0)"),"Scrub showed a touch rectangle");
      assert(Number(await el("#seek").inputValue())>22);
      const [cx,cy] = await point("#thumb");
      assert(Math.abs(cx-rail[0]-70)<1,"Scrub lost contact with the finger");
      await assertBehind("#rail",{x:Math.round(cx)-8,y:Math.round(cy)-5,width:16,height:10});
      await touch("touchCancel");
      await page.waitForFunction(()=>!document.querySelector("#thumb").style.transform);
      assert.deepEqual(await el("#thumb").boundingBox(),restThumb,"Cancelled drag moved the resting grip");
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
      // The touch menu owns the trigger's material until its last closing
      // frame. Measure idle playback only once that layer has been restored.
      await dismissed();
      await page.waitForFunction(()=>document.querySelector("#finish").hasAttribute("data-gl-live"));
      await tap("#playing .play");
      await page.waitForFunction(()=>document.body.hasAttribute("data-playing"));
      const state = () => page.evaluate(()=>[window.submits,document.querySelector("audio").currentTime]);
      const [before,start] = await state();
      assert(before>0);
      await page.waitForFunction(t=>document.querySelector("audio").currentTime>t+.65,start);
      assert.equal((await state())[0],before,"Playback repainted stationary glass");
      await tap("#playing .play");
      await tap("#queue");
      // The player animates height separately from the entering queue.
      // Wait for both targets before aiming at a specific row. A paused
      // track may already have a positive position from the seek above.
      const panelReady = tab=>page.waitForFunction(id=>{
        const button = document.getElementById(id);
        const panel = document.getElementById(button.getAttribute("aria-controls"));
        return button.getAttribute("aria-selected")==="true" &&
          !panel.hidden && [panel,document.getElementById("player")].every(node=>
            node.getAnimations().every(a=>a.playState==="finished"));
      },tab);
      await panelReady("queue");
      await el("#queuePanel .row").nth(1).tap();
      await panelReady("listen");
      assert.equal(await el("#song").innerText(),"Blue Hour");
      await page.waitForFunction(()=>{
        const audio = document.querySelector("audio");
        return !audio.paused && audio.currentTime>0;
      });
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
      if (width===320) {
        await tap("#finish");
        await menu.waitFor();
        assert(await menu.evaluate(m=>{
          const title = document.querySelector("h1").getBoundingClientRect(), box = m.getBoundingClientRect();
          const choices = m.querySelector("#choices");
          return (box.top>=title.bottom || box.left>=title.right+8) && box.right<=innerWidth &&
            choices.scrollWidth<=choices.clientWidth;
        }),"Finish menu overlapped the title or clipped a row");
        await page.keyboard.press("Escape");
        await dismissed();
      }
      if (height===390 && !live) {
        await tap("#finish");
        await tap("#renderer");
        await page.waitForFunction(()=>{
          const list = document.querySelector("#choices");
          return list.scrollHeight>list.clientHeight && !list.querySelector("[data-slide]");
        });
        await tap('#settings input[value="Solid"]');
        await dismissed();
        assert.equal(await el("#settings input:checked").inputValue(),"Solid");
      }
      assert(await page.evaluate(()=>{
        const p = document.querySelector("#player"), dock = document.querySelector("#dock");
        const tabs = dock.getBoundingClientRect(), header = document.querySelector("header").getBoundingClientRect();
        const tablet = matchMedia("(any-pointer:coarse)").matches && innerWidth>=744 && innerHeight>=680;
        const placed = tablet ? tabs.bottom<=header.top && header.bottom<p.getBoundingClientRect().top &&
          !dock.querySelector("svg").getBoundingClientRect().width : p.getBoundingClientRect().bottom<tabs.top;
        return p.scrollWidth<=p.clientWidth && p.scrollHeight<=p.clientHeight+1 &&
          placed &&
          [...dock.querySelectorAll("button")].every(b=>b.offsetHeight>=44 && b.offsetWidth>=44);
      }),"Clipped controls at "+width+" × "+height);
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(external,[]);
    if (backend==="WebGL 2") {
      await page.close();
      await checkDesktop(browser);
      for (const mode of ["memory","lost","twice"]) await checkAllocationFailure(browser,mode);
    }
    console.log(engine.name(),browser.version(),backend,"passed");
  } finally { await browser.close(); }
}

const matrix = [[chromium,"WebGL 2"],[chromium,"WebGPU"],[webkit,"Solid"],[firefox,"Solid"]];
const modes = matrix.filter(([,backend])=>!process.argv[3] || process.argv[3]===backend);
assert(modes.length,"Choose WebGL 2, WebGPU or Solid");
for (const [engine,backend] of modes) await check(engine,backend);
