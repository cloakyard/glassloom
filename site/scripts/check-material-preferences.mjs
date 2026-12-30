// Browser media events must still reach a mounted solid material when the
// surface no longer has permission or a rendering opportunity to draw.
import assert from "node:assert/strict";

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
  const layers = thicknesses.map((name,index) => {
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
  const panel = layers[2].target;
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
  const colors = () => layers.map(({target}) => {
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
      if (mode==="collapse") {
        art.style.width = "0px";
        surface.invalidateLayout();
        await next();
        before = calls;
      } else stop(mode);
    },
    async arm({mode, query, pin}) {
      pinned = pin;
      surface.invalidate();
      await draw();
      this.stopped = null;
      // The app stops its surface in the same turn as a preference change.
      // Its listener was registered after the surface, before the next paint.
      matchMedia(query).addEventListener("change", () => {
        const start = calls;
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
function expectedColors(dark, high) {
  const rgb = n => `rgb(${n}, ${n}, ${n})`;
  const palette = high
    ? dark ? [[0,255,178],[10,255,181],[20,255,184],[30,255,187],[40,255,190]]
           : [[210,0,51],[220,0,54],[230,0,56],[240,0,58],[250,0,61]]
    : dark ? [[32,232,156],[38,233,162],[44,233,168],[50,234,174],[56,235,180]]
           : [[222,67,95],[228,69,101],[234,71,104],[240,72,108],[246,74,112]];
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
    await page.evaluate(mode=>preference.stop(mode),mode);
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
  const retired = await page.evaluate(()=>preference.destroy());
  await page.emulateMedia({colorScheme:"dark",contrast:"more"});
  const detached = await page.evaluate(()=>preference.sample());
  assert.equal(detached.callbacks,0);
  assert.deepEqual(detached.colors,retired);
  await page.emulateMedia({colorScheme:"light",contrast:"no-preference"});
  return {changes,interrupted};
}
