import assert from "node:assert/strict";

// A new device per mount, one verified shader download. Time from mount
// through the first canvas readback, excluding pixel comparison and teardown.
export async function checkStandalone(browser, url, src, pairs = 0) {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  try {
    await page.route("**/standalone.html", route => route.fulfill({contentType:"text/html",body:
      '<body style="margin:0"><canvas style="position:fixed;width:393px;height:157px"></canvas>' +
      '<div style="position:fixed;left:31.5px;top:37px;width:188px;height:58px"></div></body>'}));
    await page.goto(new URL("standalone.html", url).href);
    const result = await page.evaluate(async ({src,pairs}) => {
      const {mountSurface,loadShader} = await import(src);
      const full = await loadShader();
      const art = document.querySelector("canvas"), target = document.querySelector("div");
      const read = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
      read.canvas.width = 393;
      read.canvas.height = 157;
      const source = {backdropKey:() => 1,paintBackdrop(el) {
        const ctx = el.getContext("2d");
        ctx.fillStyle = "#0a287e";
        ctx.fillRect(0,0,393,157);
        ctx.fillStyle = "#ffd175";
        for (let x=0;x<393;x+=11) ctx.fillRect(x,0,5,157);
      }};
      // Inspect the source actually bound to each real pipeline. Passing
      // an override to the full shader still makes the driver parse it.
      const sources = new WeakMap(), create = GPUDevice.prototype.createShaderModule;
      GPUDevice.prototype.createShaderModule = function(desc) {
        const module = create.call(this,desc);
        sources.set(module,desc.code);
        return module;
      };
      let compact;
      const compile = GPUDevice.prototype.createRenderPipelineAsync;
      const programs = [], devices = new WeakSet();
      let hold, deviceCount = 0;
      GPUDevice.prototype.createRenderPipelineAsync = function(desc) {
        const pipeline = compile.call(this,desc);
        if (desc.fragment.entryPoint !== "fragment") return pipeline;
        if (!devices.has(this)) { devices.add(this); deviceCount++; }
        const standalone = !!desc.fragment.constants?.ordinary_surface;
        const code = sources.get(desc.fragment.module);
        if (standalone) {
          if (!code || code.length >= full.length || code.includes("@general-only"))
            throw Error("Standalone startup still parses general-only glass");
          compact = code;
        } else if (code !== full) throw Error("Missing full shader after material switch");
        programs.push(standalone);
        if (hold && !standalone) return hold(pipeline,this);
        return pipeline;
      };
      const active = [{continuous:true,strength:0},{strength:.5},{strength:1},
        {role:"slider",lift:.75},{standard:{thickness:"thin"}}];
      const general = [{role:"button",pressed:true},{active:false},{group:{spacing:24}}];
      const expected = new Map();
      function mount(preferStandalone) {
        const canvas = document.createElement("canvas");
        let finish = active[0], done, fail;
        const surface = mountSurface({art,canvas,target,...source,shader:loadShader,preferStandalone,
          material:() => ({radius:29,...finish}),appearance:() => finish.strength === 1 ? "dark" : "light",
          onState({reason,detail,backend}) {
            if (reason) return fail(Error(detail));
            if (!backend || !done) return;
            if (backend !== "WebGPU") return fail(Error(backend));
            read.drawImage(canvas,0,0);
            done(read.getImageData(0,0,393,157).data);
            done = null;
          }});
        async function draw(next) {
          finish = next;
          const pixels = await new Promise((resolve,reject) => {
            done = resolve; fail = reject;
            surface.invalidate();
          });
          const end = performance.now();
          if (!expected.has(next)) expected.set(next,pixels);
          else {
            const reference = expected.get(next);
            const offset = pixels.findIndex((value,i) => value !== reference[i]);
            if (offset >= 0) throw Error("Pipeline difference at byte "+offset+" for "+JSON.stringify(next));
          }
          return end;
        }
        return {surface,canvas,draw,change(next) { finish = next; surface.invalidate(); }};
      }
      if (pairs) {
        const runs = [];
        for (let i=0;i<pairs;i++) {
          const run = {};
          for (const prefer of i%2 ? [true,false] : [false,true]) {
            const start = performance.now();
            const {surface,draw} = mount(prefer);
            const elapsed = await draw(active[0]) - start;
            run[prefer ? "standaloneMs" : "generalMs"] = Math.round(elapsed);
            if (programs.at(-1) !== prefer) throw Error("Wrong startup pipeline");
            surface.destroy();
          }
          runs.push(run);
        }
        if (deviceCount !== 2*pairs) throw Error("Expected independent devices");
        return runs;
      }

      const reference = mount(false);
      for (const finish of [...active,...general]) await reference.draw(finish);
      reference.surface.destroy();
      if (programs.join() !== "false") throw Error("Unexpected general pipeline");
      for (const finish of general) {
        const start = programs.length, count = deviceCount;
        const {surface,draw} = mount(true);
        for (const layer of active) await draw(layer);
        if (programs.slice(start).join() !== "true") throw Error("Unnecessary pipeline switch");
        await draw(finish);
        await draw(active[0]);
        surface.destroy();
        if (deviceCount !== count+1 || programs.slice(start).join() !== "true,false") {
          throw Error("Switch replaced the device or recompiled the original pipeline");
        }
      }
      // Revoke while a full pipeline is pending. Only a fresh device
      // may draw approved replacement pixels, even after the old job ends.
      const {surface,canvas,draw,change} = mount(true);
      await draw(active[0]);
      let resume, lost;
      const waiting = new Promise((resolve,reject) => {
        const limit = setTimeout(() => reject(Error("Missing general pipeline")),15000);
        hold = async (pipeline,device) => {
          hold = null;
          const compiled = await pipeline;
          lost = device.lost;
          clearTimeout(limit);
          resolve();
          return new Promise(done => { resume = () => done(compiled); });
        };
      });
      change(general[0]);
      await waiting;
      surface.setBackdrop(null);
      await lost;
      if (!canvas.hidden || art.width !== 1 || canvas.width !== 1) throw Error("Exposed revoked artwork");
      surface.setBackdrop(source);
      await draw(general[0]);
      resume();
      await draw(active[1]);
      surface.destroy();
      const bytes = source => new TextEncoder().encode(source).length;
      return {matchedMaterials:expected.size, switches:general.length, replacement:programs.slice(-3),
        moduleBytes:{full:bytes(full),standalone:bytes(compact)}};
    },{src,pairs});
    assert.deepEqual(errors,[]);
    if (!pairs) {
      const {moduleBytes,...checks} = result;
      assert(moduleBytes.standalone > 0 && moduleBytes.standalone < moduleBytes.full);
      assert.deepEqual(checks,{matchedMaterials:8,switches:3,replacement:[true,false,false]});
    }
    return result;
  } finally { await page.close(); }
}
