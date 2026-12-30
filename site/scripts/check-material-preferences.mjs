// Browser media events must still reach a mounted solid material when the
// surface no longer has permission or a rendering opportunity to draw.
import assert from "node:assert/strict";

async function mount(backend) {
  const {materialLayer,mountSurface,loadShader} = await import("/index.mjs");
  const [art,canvas,panel] = document.querySelector("main").children;
  panel.className = "gl-material";
  panel.innerHTML = 'Day trip<span class="gl-material-secondary">Today</span>';
  panel.tabIndex = 0;
  panel.focus();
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
  const plate = materialLayer(panel,"regular",() => { calls++; return {}; });
  plate.protectText = true;
  const surface = mountSurface({
    art,canvas,...source,shader:loadShader,layers:[plate],adaptiveMaterial:true,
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
    if (canvas.hidden===live || live && !panel.dataset.glTone) throw Error("Lost active plate");
  }
  window.preference = {
    get changes() { return changes; },
    async stop(mode) {
      pinned = mode==="pinned";
      surface.invalidate();
      await draw();
      if (mode==="suspend") surface.setSuspended(true);
      else if (mode==="loss") art.dispatchEvent(new Event("contextlost"));
      else if (mode==="collapse") {
        art.style.width = "0px";
        surface.invalidateLayout();
        await next();
      } else surface.setBackdrop(null);
      before = calls;
    },
    async sample() {
      await next();
      await next();
      const css = getComputedStyle(panel);
      return {
        changes, dark:dark.matches, more:more.matches, callbacks:calls-before,
        hidden:canvas.hidden, focused:document.activeElement===panel, tone:panel.dataset.glTone??null,
        colors:[css.backgroundColor,css.color,getComputedStyle(panel.lastChild).color],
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
      return getComputedStyle(panel).backgroundColor;
    },
  };
}

export async function checkMaterialPreferences(page,backend) {
  await page.reload();
  await page.evaluate(mount,backend);
  let changes = 0;
  const rgb = n => `rgb(${n}, ${n}, ${n})`;
  for (const mode of ["revoke","suspend","loss","pinned","collapse"]) {
    await page.evaluate(mode=>preference.stop(mode),mode);
    for (const [dark,more] of [[true,false],[true,true],[false,true],[false,false]]) {
      await page.emulateMedia({colorScheme:dark?"dark":"light",contrast:more?"more":"no-preference"});
      // The protocol can return before the browser delivers its media event.
      await page.waitForFunction(count=>preference.changes>=count,++changes,{timeout:5000});
      const result = await page.evaluate(()=>preference.sample());
      const palette = mode==="pinned" || (more && dark) ? [20,255,184] :
        more ? [230,0,56] : dark ? [44,233,168] : [234,71,104];
      assert.deepEqual(result,{changes,dark,more,callbacks:0,hidden:true,focused:true,tone:null,
        colors:palette.map(rgb)},backend+" "+mode+" "+JSON.stringify(result));
    }
    await page.evaluate(mode=>preference.resume(mode),mode);
  }
  const retired = await page.evaluate(()=>preference.destroy());
  await page.emulateMedia({colorScheme:"dark",contrast:"more"});
  const detached = await page.evaluate(()=>preference.sample());
  assert.equal(detached.callbacks,0);
  assert.equal(detached.colors[0],retired);
  await page.emulateMedia({colorScheme:"light",contrast:"no-preference"});
  return changes;
}
