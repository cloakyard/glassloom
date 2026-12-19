import assert from "node:assert/strict";

export async function checkOverflow(page, src) {
  await page.evaluate(async src => {
    const {mountToolbar} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    root.className = "gl-toolbar";
    root.style.cssText = "position:fixed;inset:0 auto auto 0;width:164px;z-index:500";
    root.innerHTML = '<span data-toolbar-title>Edit</span>' +
      '<div class="gl-control-group"><button aria-disabled="true">Undo</button></div>' +
      '<div class="gl-control-group"><button disabled>Redo</button></div>' +
      '<div class="gl-control-group"><button>Save</button></div><button data-more>Options</button>';
    const [undo, redo, save, more] = root.querySelectorAll("button"), clicks = [];
    for (const button of [undo, redo, save]) button.onclick = () => clicks.push(button.textContent);
    window.commands = {root, undo, redo, save, more, clicks, bar:mountToolbar(root)};
  }, src);
  const more = page.getByRole("button", {name:"Options", exact:true});
  const undo = page.getByRole("menuitem", {name:"Undo"});
  const clicks = () => page.evaluate(() => commands.clicks);
  for (const key of ["click", "Enter", "Space"]) {
    await more.click();
    assert(await undo.isDisabled());
    assert(await page.getByRole("menuitem", {name:"Redo"}).isDisabled());
    await page.evaluate(() => {
      const {root, undo, redo, save} = commands;
      const [a,b,c] = root.querySelectorAll("dialog button");
      // Synchronous dispatch beats the observer. A moved command may even
      // remain connected, but no longer belongs to this toolbar.
      undo.removeAttribute("aria-disabled");
      redo.disabled = false;
      a.disabled = b.disabled = false;
      undo.setAttribute("aria-disabled","true");
      redo.disabled = true;
      document.body.append(save);
      a.click(); b.click(); c.click();
      root.querySelectorAll(".gl-control-group")[2].append(save);
    });
    const n = ["click", "Enter", "Space"].indexOf(key);
    assert.deepEqual(await clicks(), Array(n).fill("Undo"));
    await page.evaluate(() => commands.undo.removeAttribute("aria-disabled"));
    assert(await undo.isEnabled());
    await undo.focus();
    await page.evaluate(() => commands.undo.setAttribute("aria-disabled","true"));
    assert(await undo.isDisabled());
    assert(await page.evaluate(() => document.activeElement.textContent === "Save"));
    await page.evaluate(() => commands.undo.removeAttribute("aria-disabled"));
    if (key === "click") await undo.click();
    else await undo.press(key);
    assert.deepEqual(await clicks(), Array(n+1).fill("Undo"));
    assert(await more.evaluate(el => el === document.activeElement));
    await page.evaluate(() => commands.undo.setAttribute("aria-disabled","true"));
  }
  await more.click();
  await page.keyboard.press("Escape");
  assert(await more.evaluate(el => el === document.activeElement));
  await page.evaluate(() => {
    commands.bar.destroy();
    commands.root.remove();
    delete window.commands;
  });
}

// Exercise real shader startup and loss on the packaged module. Sample the
// presented canvas inside onState, before its drawing buffer is discarded.
export async function checkRevocation(page, src, backend = "WebGPU", cycles = 3) {
  const result = await page.evaluate(async ({src, backend, cycles}) => {
    const {mountSurface, loadShader} = await import(src);
    const code = await loadShader();
    const gl = backend === "WebGL 2";
    let device, submissions = 0;
    if (gl) Object.defineProperty(navigator,"gpu",{value:undefined});
    else {
      const request = GPUAdapter.prototype.requestDevice;
      GPUAdapter.prototype.requestDevice = async function(...args) {
        return device = await request.apply(this,args);
      };
    }
    const proto = gl ? WebGL2RenderingContext.prototype : GPUQueue.prototype;
    const method = gl ? "drawArrays" : "submit", submit = proto[method];
    proto[method] = function(...args) { submissions++; return submit.apply(this,args); };
    const host = document.createElement("div");
    host.innerHTML = '<input value="Local draft"><canvas></canvas><canvas hidden></canvas><div></div>';
    document.body.append(host);
    const [field, art, canvas, target] = host.children;
    field.focus();
    field.setSelectionRange(2,5);
    art.style.cssText = canvas.style.cssText = "position:fixed;inset:0;width:100px;height:64px";
    target.style.cssText = "position:fixed;inset:10px auto auto 10px;width:50px;height:40px";
    const read = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
    const ctx = art.getContext("2d",{willReadFrequently:true});
    const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
    const event = (target,name) => new Promise((resolve,reject) => {
      const timer = setTimeout(() => reject(Error("Missing "+name)),5000);
      target.addEventListener(name,() => {clearTimeout(timer); resolve();},{once:true});
    });
    let approved, stale = 0, revoked = 0, frames = 0, idle = 0, state;
    function source(id) {
      const check = () => { if (approved !== id) revoked++; };
      return {backdropKey() { check(); return 1; }, paintBackdrop() {
        check();
        ctx.fillStyle = id === "A" ? "#ff0000" : "#0000ff";
        ctx.fillRect(0,0,art.width,art.height);
      }};
    }
    async function until(test) {
      const start = performance.now();
      while (!test()) {
        if (performance.now()-start > 8000) throw Error(backend+" timed out in "+state?.mode+" "+state?.detail);
        await frame();
      }
    }
    for (let i=0;i<cycles;i++) {
      approved = "A";
      let ready, unblock, solid = false;
      const waiting = new Promise(resolve => unblock = resolve);
      const api = mountSurface({art,canvas,target,material:()=>({radius:12}),...source("A"),
        opaque:()=>solid, shader() { ready = true; return waiting; },
        onState(s) {
          state = s;
          if (!s.backend) return;
          if (s.backend !== backend) throw Error(s.mode);
          frames++;
          read.drawImage(canvas,0,0);
          const [r,,b] = read.getImageData(2,2,1,1).data;
          if (!approved || (approved === "A" ? r < 245 || b > 10 : b < 245 || r > 10)) stale++;
        }});
      function protect() {
        approved = null;
        api.setBackdrop(null);
        api.invalidate();
        if (!canvas.hidden || art.width !== 1 || ctx.getImageData(0,0,1,1).data[3]) stale++;
      }
      async function show(id) {
        const before = frames;
        approved = id;
        api.setBackdrop(source(id));
        await until(() => frames > before);
      }
      // Revoke during setup and allow the old promise to settle late.
      await until(() => ready);
      protect();
      unblock(code);
      await show("B");
      await show("A");
      art.style.width = (100+i%2)+"px";
      api.invalidate();
      protect();
      dispatchEvent(new Event("pagehide"));
      dispatchEvent(new Event("pageshow"));
      await frame();
      await show("B");
      await show("A");
      if (gl) {
        const loss = canvas.getContext("webgl2").getExtension("WEBGL_lose_context");
        const lost = event(canvas,"webglcontextlost");
        loss.loseContext();
        protect();
        await lost;
        // Let preventDefault on contextlost take effect before restoration.
        await frame();
        const restored = event(canvas,"webglcontextrestored");
        loss.restoreContext();
        await restored;
      } else {
        device.destroy();
        protect();
        await device.lost;
      }
      await show("B");
      solid = true;
      approved = "A";
      api.setBackdrop(source("A"));
      await until(() => art.width > 1 && canvas.hidden);
      if (ctx.getImageData(0,0,1,1).data[0] !== 255) throw Error("Opaque backdrop skipped");
      protect();
      const before = submissions;
      await frame(); await frame();
      idle += submissions - before;
      api.destroy();
      api.invalidate();
      if (document.activeElement !== field || field.value !== "Local draft" ||
          field.selectionStart !== 2 || field.selectionEnd !== 5) throw Error("Lost draft");
    }
    host.remove();
    return {cycles,stale,revoked,idle};
  }, {src,backend,cycles});
  assert.deepEqual(result,{cycles,stale:0,revoked:0,idle:0});
  return result;
}
