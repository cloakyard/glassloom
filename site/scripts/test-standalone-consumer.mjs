import assert from "node:assert/strict";

// A new device or context per mount, one verified shader download. Time from mount
// through the first canvas readback, excluding pixel comparison and teardown.
export async function checkStandalone(browser, url, src, pairs = 0, webgl = false, measureControls = false) {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  try {
    await page.route("**/standalone.html", route => route.fulfill({contentType:"text/html",body:
      '<body style="margin:0"><canvas style="position:fixed;width:393px;height:157px"></canvas>' +
      '<div style="position:fixed;left:31.5px;top:37px;width:188px;height:58px"></div></body>'}));
    let fetches = 0;
    await page.route("**/*.wgsl",route => ++fetches === 1 ? route.continue() : route.abort());
    await page.goto(new URL("standalone.html", url).href);
    const result = await page.evaluate(async ({src,pairs,webgl,measureControls}) => {
      const {mountSurface,loadShader,GlassProfiles,lensParameters} = await import(src);
      let full = await loadShader();
      let adapterRequests = 0;
      if (webgl) {
        if (navigator.gpu) navigator.gpu.requestAdapter = async () => { adapterRequests++; return null; };
        const base = new URL(src,location.href);
        await import(new URL("webgl.mjs",base).href);
        full = (await import(new URL("glass-glsl.mjs",base).href)).glassFragment();
      }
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
      const programs = [], devices = new WeakSet(), live = new Set();
      let compact, controls, hold, lastDevice, deviceCount = 0;
      function record(device,standalone,code) {
        lastDevice = device;
        if (!devices.has(device)) { devices.add(device); deviceCount++; }
        if (standalone) {
          if (!code || code.length >= full.length || code.includes("@general-only") || code.includes("@button-only"))
            throw Error("Standalone startup still parses general-only glass");
          if (standalone === "controls") controls = code;
          else if (standalone === true) compact = code;
        } else if (code !== full) throw Error("Missing full shader after material switch");
        programs.push(standalone);
      }
      if (webgl) {
        const {glassFragment} = await import(new URL("glass-glsl.mjs", new URL(src,location.href)).href);
        const buttons = glassFragment("controls");
        const dock = !pairs && glassFragment("dock");
        if (dock && (dock.length >= buttons.length || dock === glassFragment(true)))
          throw Error("Dock needs a distinct, smaller WebGL shader");
        const proto = WebGL2RenderingContext.prototype;
        const {shaderSource,linkProgram,deleteProgram,getExtension,getProgramParameter} = proto;
        proto.shaderSource = function(shader,code) {
          if (code.includes("GlassParameters"))
            record(this,code === dock ? "dock" : code === buttons ? "controls" : code !== full,code);
          return shaderSource.call(this,shader,code);
        };
        proto.linkProgram = function(program) {
          live.add(program);
          return linkProgram.call(this,program);
        };
        proto.deleteProgram = function(program) {
          live.delete(program);
          return deleteProgram.call(this,program);
        };
        // Stop only the upgrade, after the real program has been submitted.
        const completion = 0x91b1;
        proto.getExtension = function(name) {
          if (hold && name === "KHR_parallel_shader_compile") return {COMPLETION_STATUS_KHR:completion};
          return getExtension.call(this,name);
        };
        proto.getProgramParameter = function(program,key) {
          if (hold && key === completion) { hold(); return false; }
          return getProgramParameter.call(this,program,key);
        };
      } else {
        const sources = new WeakMap(), create = GPUDevice.prototype.createShaderModule;
        GPUDevice.prototype.createShaderModule = function(desc) {
          const module = create.call(this,desc);
          sources.set(module,desc.code);
          return module;
        };
        const compile = GPUDevice.prototype.createRenderPipelineAsync;
        GPUDevice.prototype.createRenderPipelineAsync = function(desc) {
          const pipeline = compile.call(this,desc);
          if (desc.fragment.entryPoint !== "fragment") return pipeline;
          const code = sources.get(desc.fragment.module);
          const standalone = desc.fragment.constants?.ordinary_surface ? true : code !== full && "controls";
          record(this,standalone,code);
          if (hold && !standalone) return hold(pipeline,this);
          return pipeline;
        };
      }
      const active = [{continuous:true,strength:0},{strength:.5},{strength:1},
        {role:"slider",lift:.75},{standard:{thickness:"thin"}}];
      const general = [{role:"button",pressed:true},{active:false},{group:{spacing:24}}];
      const buttons = [];
      for (const dark of [false,true]) for (const pressed of [false,true])
        for (const strength of [0,.5,1]) buttons.push({role:"button",pressed,strength,dark});
      buttons.push({role:"button",contrast:true},{role:"switch",controlBevel:"tab",strength:0});
      const expected = new Map();
      function mount(preferStandalone, denyOnce = false, canvas = document.createElement("canvas")) {
        if (denyOnce) canvas.getContext = () => null;
        let finish = active[0], done, fail;
        const surface = mountSurface({art,canvas,target,...source,shader:loadShader,preferStandalone,webgpu:!webgl,
          material:() => ({radius:29,...finish}),appearance:() => (finish.dark ?? (finish.strength === 1)) ? "dark" : "light",
          increaseContrast:() => !!finish.contrast,
          onState({reason,detail,backend,webgpuReason,canRetry}) {
            if (webgl && (adapterRequests || webgpuReason !== "webgpu-disabled"))
              return fail(Error("WebGL selection probed WebGPU"));
            if (denyOnce && reason === "webgl-context" && canRetry) {
              delete canvas.getContext;
              denyOnce = false;
              if (surface.retry()) return;
            }
            if (reason) return fail(Error(detail));
            if (!backend || !done) return;
            if (backend !== (webgl ? "WebGL 2" : "WebGPU")) return fail(Error(backend));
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
        const mode = measureControls ? "controls" : true;
        const match = measureControls ? general[0] : active[0];
        for (let i=0;i<pairs;i++) {
          const run = {};
          for (const prefer of i%2 ? [mode,false] : [false,mode]) {
            const start = performance.now();
            const {surface,draw} = mount(prefer);
            const elapsed = await draw(match) - start;
            run[!prefer ? "generalMs" : measureControls ? "controlsMs" : "standaloneMs"] = Math.round(elapsed);
            if (programs.at(-1) !== prefer) throw Error("Wrong startup pipeline");
            surface.destroy();
          }
          runs.push(run);
        }
        if (deviceCount !== 2*pairs) throw Error("Expected independent devices");
        return runs;
      }

      if (webgl) {
        const canvas = document.createElement("canvas");
        let contexts = 0;
        canvas.getContext = () => { contexts++; return null; };
        const state = await new Promise(resolve => {
          const surface = mountSurface({art,canvas,target,...source,webgpu:false,webgl:false,
            onState(state) { surface.destroy(); resolve(state); }});
        });
        if (adapterRequests || contexts || state.backend || state.available || state.mode !== "Opaque")
          throw Error("Disabled graphics requested a context");
      }
      const reference = mount(false,webgl);
      for (const finish of [...active,...buttons,...general]) await reference.draw(finish);
      const matchedMaterials = expected.size;
      // Exercise the actual lifted tab branch. A default frosted switch
      // can accept controlBevel without ever requesting that bevel.
      const clear = new GlassProfiles(), tuned = new GlassProfiles();
      clear.set("frost.active.clear",0);
      tuned.set("button.dark.press",30);
      const lifted = {role:"switch",strength:0,profiles:clear,bend:-7,magnification:1.015,dispersion:.75};
      const tab = {...lifted,controlBevel:"tab",plateHeight:54,plateWidth:184,plateOffsetX:5};
      const press = {role:"button",pressed:true,strength:.5,dark:true,profiles:tuned};
      if (lensParameters({x:0,y:0,width:188,height:58,radius:29,...tab})[19] !== 16)
        throw Error("Missing tab bevel");
      const dockExtra = [active[0],active[4],{role:"pull-sheet",continuous:false},
        {...lifted,role:"slider",controlBevel:"track"},{...lifted,controlBevel:"selection"}];
      const dockGeneral = [...general.slice(1),{radius:undefined,ellipse:true},{radius:undefined,radii:[2,14,22,8]}];
      const dockActive = [tab,press,...buttons,...active.slice(1,4),{...tab,dark:true,contrast:true}];
      for (const finish of [...dockActive,...dockExtra,...dockGeneral]) await reference.draw(finish);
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
      // Active controls keep button optics. Losing focus or adding a joined
      // group still requires the full shader before drawing the new frame.
      for (const finish of general.slice(1)) {
        const start = programs.length, count = deviceCount;
        const {surface,draw} = mount("controls");
        for (const layer of [...buttons,...active,general[0]]) await draw(layer);
        if (programs.slice(start).join() !== "controls") throw Error("Control recompiled during a press");
        await draw(finish);
        await draw(buttons[1]);
        surface.destroy();
        if (deviceCount !== count+1 || programs.slice(start).join() !== "controls,false")
          throw Error("Expected a single upgrade on the same context");
      }
      // Revoke during an upgrade. A replacement must use a fresh program
      // even if the first compilation completes after the new frame.
      const {surface,canvas,draw,change} = mount(true);
      await draw(active[0]);
      let resume, lost;
      const waiting = new Promise((resolve,reject) => {
        const limit = setTimeout(() => reject(Error("Missing general pipeline")),15000);
        hold = async (pipeline,device) => {
          if (webgl) {
            clearTimeout(limit);
            resolve();
            return;
          }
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
      if (webgl) {
        hold = null;
        if (live.size) throw Error("Held WebGL programs survived revocation");
      } else await lost;
      if (!canvas.hidden || art.width !== 1 || canvas.width !== 1) throw Error("Exposed revoked artwork");
      surface.setBackdrop(source);
      await draw(general[0]);
      resume?.();
      await draw(active[1]);
      surface.destroy();
      if (live.size) throw Error("Undeleted WebGL glass program");
      const replacement = programs.slice(-3);
      // Reuse one canvas across the WebGL dock cases to stay within the
      // browser's context limit. Each mount must upgrade independently.
      const shared = webgl ? document.createElement("canvas") : undefined;
      const mode = webgl ? "dock" : "controls", controlSource = controls;
      if (webgl) dockGeneral.push(...dockExtra);
      else dockActive.push(...dockExtra);
      for (const [i,finish] of dockGeneral.entries()) {
        const start = programs.length;
        const {surface,draw} = mount("dock",false,shared);
        for (const layer of i ? [tab] : dockActive) await draw(layer);
        if (programs.slice(start).join() !== mode || controls !== controlSource)
          throw Error("Unexpected dock shader before " + JSON.stringify(finish));
        const device = lastDevice;
        await draw(finish);
        await draw(press);
        surface.destroy();
        if (lastDevice !== device || programs.slice(start).join() !== mode+",false" || live.size)
          throw Error("Expected one dock upgrade on the same context for " + JSON.stringify(finish));
      }
      const bytes = source => new TextEncoder().encode(source).length;
      return {matchedMaterials, switches:general.length+2, replacement,
        moduleBytes:{full:bytes(full),standalone:bytes(compact),controls:bytes(controls)}};
    },{src,pairs,webgl,measureControls});
    assert.deepEqual(errors,[]);
    assert.equal(fetches,1);
    if (!pairs) {
      const {moduleBytes,...checks} = result;
      assert(moduleBytes.standalone > 0 && moduleBytes.standalone < moduleBytes.controls && moduleBytes.controls < moduleBytes.full);
      assert.deepEqual(checks,{matchedMaterials:22,switches:5,replacement:[true,false,false]});
    }
    return result;
  } finally { await page.close(); }
}
