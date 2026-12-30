// Browser media events must still reach a mounted solid material when the
// surface no longer has permission or a rendering opportunity to draw.
import assert from "node:assert/strict";
import sharp from "sharp";
import {withTouch} from "./inspect/contact.mjs";

async function mount(backend) {
  const {materialLayer,mountSurface,loadShader,thicknesses} = await import("/index.mjs");
  const main = document.querySelector("main");
  const [art,canvas] = main.children;
  main.replaceChildren(art,canvas);
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const more = matchMedia("(prefers-contrast: more)");
  let changes = 0, calls = 0, before, state, frames = 0;
  let pinned = false;
  const observed = () => { changes++; };
  for (const query of [dark,more]) query.addEventListener("change",observed);
  const source = {
    backdropKey() { calls++; return frames; },
    paintBackdrop(el) {
      calls++;
      const ctx = el.getContext("2d");
      ctx.fillStyle = frames % 2 ? "white" : "black";
      ctx.fillRect(0,0,el.width,el.height);
    },
  };
  const plates = () => thicknesses.map((name,index) => {
    const panel = document.createElement("div");
    panel.style.left = (2+index*72)+"px";
    panel.style.width = "68px";
    panel.className = "gl-material";
    panel.innerHTML = 'Day trip<span class="gl-material-secondary">Today</span>';
    panel.tabIndex = 0;
    main.append(panel);
    const layer = materialLayer(panel,name,() => { calls++; return {}; });
    layer.protectText = true;
    return layer;
  });
  const layers = plates();
  let incoming, pointer, contact;
  const ends = [];
  const panel = layers[2].target;
  const held = () => pointer !== undefined && panel.hasPointerCapture(pointer) && document.activeElement===panel;
  panel.focus();
  const surface = mountSurface({
    art,canvas,...source,shader:loadShader,layers,adaptiveMaterial:true,
    webgpu:backend==="WebGPU", webgl:backend==="WebGL 2",
    appearance() { calls++; return pinned ? "dark" : undefined; },
    increaseContrast() { calls++; return pinned; },
    onState(value) { calls++; frames++; state = value; },
  });
  const live = backend!=="Opaque";
  const next = () => new Promise(requestAnimationFrame);
  async function draw() {
    const count = frames, start = performance.now();
    do {
      await next();
      if (state?.reason || performance.now()-start>10000) throw Error(JSON.stringify(state));
    } while (count===frames || live && state.backend!==backend);
    if (canvas.hidden===live || live && layers.some(layer=>!layer.target.dataset.glTone)) throw Error("Lost active plate");
  }
  const colors = (stack=layers) => stack.map(({target}) => {
    const css = getComputedStyle(target);
    return [css.backgroundColor,css.color,getComputedStyle(target.lastChild).color];
  });
  function stop(mode) {
    if (mode==="suspend") surface.setSuspended(true);
    else if (mode==="loss") art.dispatchEvent(new Event("contextlost"));
    else surface.setBackdrop(null);
    before = calls;
  }
  window.preference = {
    get changes() { return changes; },
    async stop(mode) {
      pinned = mode==="pinned";
      surface.invalidate();
      await draw();
      // Cancel a pending ink change, then restore protection while stopped.
      // Neither change gets a browser preference event to refresh the ink.
      for (const layer of layers) layer.protectText = false;
      surface.invalidate();
      if (mode==="collapse") {
        art.style.width = "0px";
        surface.invalidateLayout();
        await next();
        before = calls;
      } else stop(mode);
      const unprotected = colors();
      for (const layer of layers) layer.protectText = true;
      surface.invalidate();
      if (mode==="suspend") {
        // Two layers can share a panel during a handoff. Repaint only the
        // top plate, and leave its styles alone on a second invalidation.
        const top = materialLayer(panel,"thick");
        surface.setLayout({layers:[...layers,top]});
        top.protectText = true;
        surface.invalidate();
        if (colors()[2][2]!==colors()[3][2]) throw Error("Stale top plate");
        const observer = new MutationObserver(()=>{});
        observer.observe(panel,{attributes:true,attributeFilter:["style"]});
        surface.invalidate();
        const writes = observer.takeRecords().length;
        observer.disconnect();
        if (writes) throw Error("Repainted unchanged plates");
        surface.setLayout({layers});
      }
      return {unprotected, restored:await this.sample()};
    },
    prepareDrag() {
      incoming = plates();
      for (const [row,stack] of [layers,incoming].entries()) {
        for (const {target} of stack) {
          target.style.top = (2+row*48)+"px";
          target.style.height = "44px";
        }
      }
      panel.style.touchAction = "none";
      panel.style.userSelect = "none";
      panel.addEventListener("pointerdown", event => {
        contact = event.pointerType;
        pointer = event.pointerId;
        panel.setPointerCapture(pointer);
      });
      for (const type of ["pointerup","pointercancel"]) panel.addEventListener(type, event => {
        if (event.pointerId===pointer) ends.push([contact,type]);
      });
    },
    get ends() { return ends; },
    async replaced() {
      await next();
      await next();
      return {retiring:colors(),held:held(),hidden:canvas.hidden,
        tones:incoming.filter(({target})=>target.dataset.glTone).length};
    },
    async restore() {
      surface.setLayout({layers});
      await draw();
    },
    async arm({mode, query, pin}) {
      pinned = pin;
      surface.invalidate();
      await draw();
      this.stopped = null;
      // The app interrupts the scheduled paint during a preference change.
      // Its listener was registered after the surface, before the next paint.
      matchMedia(query).addEventListener("change", () => {
        const start = calls;
        if (mode==="replace") {
          surface.setLayout({layers:incoming});
          this.stopped = {retiring:colors(),incoming:colors(incoming),calls:calls-start,held:held(),hidden:canvas.hidden};
          return;
        }
        stop(mode);
        this.stopped = {colors:colors(), calls:calls-start};
      }, {once:true});
    },
    async sample() {
      await next();
      await next();
      return {
        changes, dark:dark.matches, more:more.matches, callbacks:calls-before,
        hidden:canvas.hidden, focused:document.activeElement===panel, tones:layers.some(({target})=>target.hasAttribute("data-gl-tone")),
        colors:colors(),
      };
    },
    async resume(mode) {
      if (mode==="suspend") surface.setSuspended(false);
      else if (mode==="loss") art.dispatchEvent(new Event("contextrestored"));
      else if (mode==="collapse") art.style.width = "";
      else surface.setBackdrop(source);
      // Resume must request its own first draw after permission returns.
      await draw();
    },
    destroy() {
      surface.destroy();
      before = calls;
      return colors();
    },
  };
}

// The solid palette follows the SwiftUI reference, with protected
// secondary ink on the five normal light plates.
function expectedColors(dark, high, protect = true) {
  const rgb = n => `rgb(${n}, ${n}, ${n})`;
  const palette = high
    ? dark ? [[0,255,178],[10,255,181],[20,255,184],[30,255,187],[40,255,190]]
           : [[210,0,51],[220,0,54],[230,0,56],[240,0,58],[250,0,61]]
    : dark ? [[32,232,156],[38,233,162],[44,233,168],[50,234,174],[56,235,180]]
           : [[222,67,95],[228,69,101],[234,71,protect?104:107],[240,72,protect?108:113],[246,74,protect?112:119]];
  return palette.map(row=>row.map(rgb));
}

export async function checkMaterialPreferences(page,backend) {
  await page.reload();
  await page.evaluate(mount,backend);
  let changes = 0, interrupted = 0;
  const scheme = "(prefers-color-scheme: dark)", contrast = "(prefers-contrast: more)";
  const cycle = [[true,false,scheme],[true,true,contrast],[false,true,scheme],[false,false,contrast]];
  async function switchTo(mode,pin,dark,more) {
    await page.emulateMedia({colorScheme:dark?"dark":"light",contrast:more?"more":"no-preference"});
    // The protocol can return before the browser delivers its media event.
    await page.waitForFunction(count=>preference.changes>=count,++changes,{timeout:5000});
    const colors = expectedColors(pin || dark,pin || more);
    const result = await page.evaluate(()=>preference.sample());
    assert.deepEqual(result,{changes,dark,more,callbacks:0,hidden:true,focused:true,tones:false,colors},
      backend+" "+mode+" "+JSON.stringify(result));
    return colors;
  }
  for (const mode of ["revoke","suspend","loss","pinned","collapse"]) {
    const pin = mode==="pinned";
    const {unprotected, restored} = await page.evaluate(mode=>preference.stop(mode),mode);
    assert.deepEqual(unprotected,expectedColors(pin,pin,false),backend+" "+mode+" interrupted protection");
    assert.deepEqual(restored.colors,expectedColors(pin,pin),backend+" "+mode+" restored protection");
    assert.equal(restored.callbacks,0);
    for (const [dark,more] of cycle) await switchTo(mode,mode==="pinned",dark,more);
    await page.evaluate(mode=>preference.resume(mode),mode);
  }
  // Now change preferences while drawing, then interrupt the scheduled
  // paint in another listener. Check both synchronous and settled styles.
  for (const mode of ["suspend","revoke","loss"]) {
    for (const pin of [false,true]) {
      for (const [dark,more,query] of cycle) {
        await page.evaluate(config=>preference.arm(config),{mode,query,pin});
        const colors = await switchTo(mode,pin,dark,more);
        const stopped = await page.evaluate(()=>preference.stopped);
        // Source loss and revocation each report the new state once.
        assert.deepEqual(stopped,{colors,calls:mode==="suspend"?0:1},backend+" "+mode);
        await page.evaluate(mode=>preference.resume(mode),mode);
        interrupted++;
      }
    }
  }
  // Hold the original panel even after the pointer moves onto the incoming
  // row. A retiring element stays in the DOM for its exit transition.
  await page.evaluate(()=>preference.prepareDrag());
  const box = await page.locator("main > div").nth(2).boundingBox();
  const clip = await page.locator("main").boundingBox();
  let replacements = 0;
  async function replace() {
    for (const pin of [false,true]) {
      for (const [dark,more,query] of cycle) {
        await page.evaluate(config=>preference.arm(config),{mode:"replace",query,pin});
        await page.emulateMedia({colorScheme:dark?"dark":"light",contrast:more?"more":"no-preference"});
        await page.waitForFunction(()=>!!preference.stopped,null,{timeout:5000});
        const expected = expectedColors(pin || dark,pin || more);
        const first = await page.evaluate(()=>preference.stopped);
        const settled = await page.evaluate(()=>preference.replaced());
        assert.deepEqual(first,{retiring:expected,incoming:expected,calls:0,held:true,hidden:true},backend+" replacement");
        const solid = backend==="Opaque";
        assert.deepEqual(settled,{retiring:expected,held:true,hidden:solid,tones:solid?0:5},backend+" retirement");
        // Check visible pixels too. The retiring row is still mounted but
        // receives no more frames. Sample the empty left margin of each plate.
        const image = await sharp(await page.screenshot({clip,scale:"css"})).removeAlpha().raw().toBuffer();
        for (const [index,[face]] of expected.entries()) {
          const offset = (24*clip.width+7+index*72)*3;
          assert.equal("rgb("+image.subarray(offset,offset+3).join(", ")+")",face,backend+" visible face "+index);
        }
        await page.evaluate(()=>preference.restore());
        replacements++;
      }
    }
  }
  await page.mouse.move(box.x+20,box.y+18);
  await page.mouse.down();
  await page.mouse.move(box.x+24,box.y+66);
  await replace();
  await page.mouse.up();
  const ends = [["mouse","pointerup"]];
  if (page.context().browser().browserType().name()==="chromium") {
    await withTouch(page,async touch => {
      await touch.start(box.x+20,box.y+18);
      await touch.move(box.x+24,box.y+66);
      await replace();
      await touch.cancel();
    });
    ends.push(["touch","pointercancel"]);
  }
  assert.deepEqual(await page.evaluate(()=>preference.ends),ends);
  const retired = await page.evaluate(()=>preference.destroy());
  await page.emulateMedia({colorScheme:"dark",contrast:"more"});
  const detached = await page.evaluate(()=>preference.sample());
  assert.equal(detached.callbacks,0);
  assert.deepEqual(detached.colors,retired);
  await page.emulateMedia({colorScheme:"light",contrast:"no-preference"});
  return {changes,interrupted,replacements};
}
