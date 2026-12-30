// Exercise the shipped dock and a plain Surface through their normal bootstraps.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {withTouch} from "./inspect/contact.mjs";
import {launch} from "./inspect/adapter.mjs";

// Link and draw real WebGL programs. Hold just the artwork completion
// signal, or the common startup fence when the extension is unavailable.
function delayArtwork(withoutKHR) {
  Object.defineProperty(navigator,"gpu",{value:undefined});
  window.glassSources=[];
  const proto=WebGL2RenderingContext.prototype;
  const {shaderSource,compileShader,deleteShader,attachShader,linkProgram,getExtension,getProgramParameter,getUniformLocation,
    fenceSync,clientWaitSync,deleteSync,deleteProgram,useProgram,drawArrays}=proto;
  const artwork=new WeakSet(), backdrop=new WeakSet(), ready=new WeakSet(), deleted=new WeakSet();
  const trace=window.probe={vertices:0,fragments:0,freed:0,links:0,ink:0,polls:0,checks:0,early:0,deleted:0,duplicates:0,hold:true,
    copies:0,fences:0,released:0,inkDraws:0};
  const programs=[],vertices=new WeakSet(),freed=new WeakSet();
  proto.compileShader=function(shader) {
    if (vertices.has(shader)) trace.vertices++;
    else trace.fragments++;
    return compileShader.call(this,shader);
  };
  proto.deleteShader=function(shader) {
    if (freed.has(shader)) trace.duplicates++;
    freed.add(shader);
    trace.freed++;
    return deleteShader.call(this,shader);
  };
  proto.shaderSource=function(shader,code) {
    if (code.includes("GlassParameters")) window.glassSources.push(code);
    if (code.includes("gl_VertexID")) vertices.add(shader);
    if (/\bsampler2D\s+artwork\b/.test(code)) artwork.add(shader);
    if (/\bsampler2D\s+source\b/.test(code) && /\bivec2\s+origin\b/.test(code)) backdrop.add(shader);
    return shaderSource.call(this,shader,code);
  };
  proto.attachShader=function(program,shader) {
    if (artwork.has(shader)) artwork.add(program);
    if (backdrop.has(shader)) backdrop.add(program);
    return attachShader.call(this,program,shader);
  };
  proto.linkProgram=function(program) {
    trace.links++;
    programs.push(program);
    if (artwork.has(program)) trace.ink++;
    if (backdrop.has(program)) trace.copies++;
    return linkProgram.call(this,program);
  };
  let inkBound=false;
  proto.useProgram=function(program) {
    inkBound=artwork.has(program);
    return useProgram.call(this,program);
  };
  proto.drawArrays=function(...args) {
    if (inkBound) trace.inkDraws++;
    return drawArrays.apply(this,args);
  };
  const completion=0x91b1;
  let extension;
  proto.getExtension=function(name) {
    if (name!=="KHR_parallel_shader_compile") return getExtension.call(this,name);
    if (withoutKHR) return null;
    extension=getExtension.call(this,name);
    return extension ?? {COMPLETION_STATUS_KHR:completion};
  };
  if (withoutKHR) {
    proto.fenceSync=function(...args) {
      trace.fences++;
      trace.firstPoll ??= trace.links;
      return fenceSync.apply(this,args);
    };
    proto.clientWaitSync=function(...args) {
      if (trace.hold) { trace.polls++; return this.TIMEOUT_EXPIRED; }
      const status=clientWaitSync.apply(this,args);
      if (status===this.CONDITION_SATISFIED || status===this.ALREADY_SIGNALED)
        for (const program of programs) ready.add(program);
      return status;
    };
    proto.deleteSync=function(sync) {
      trace.released++;
      return deleteSync.call(this,sync);
    };
  }
  proto.getUniformLocation=function(program,name) {
    if (!ready.has(program)) trace.early++;
    return getUniformLocation.call(this,program,name);
  };
  proto.getProgramParameter=function(program,key) {
    if (key===completion) {
      trace.firstPoll ??= trace.links;
      if (artwork.has(program) && trace.hold) { trace.polls++; return false; }
      const done=!extension || getProgramParameter.call(this,program,key);
      if (done) ready.add(program);
      return done;
    }
    if (key===this.LINK_STATUS) {
      trace.checks++;
      if (!ready.has(program)) trace.early++;
    }
    return getProgramParameter.call(this,program,key);
  };
  proto.deleteProgram=function(program) {
    if (program) {
      if (deleted.has(program)) trace.duplicates++;
      deleted.add(program);
      trace.deleted++;
    }
    return deleteProgram.call(this,program);
  };
}

// Each of these controls first draws its artwork when lifted. Start them
// separately so the tab dock or another control cannot mask a late link.
async function mountIdleControl({kind,version}) {
  const {mountSurface,loadShader,mountSwitch,mountMediaSlider,mountPicker} =
    await import("/"+version+"/index.mjs");
  const [art,canvas]=document.querySelectorAll("canvas");
  const group=document.querySelector("section");
  let control,surface;
  const options={invalidate:()=>surface?.invalidate()};
  if (kind==="picker") {
    group.className="gl-segmented";
    group.innerHTML='<button role="radio">Track</button><button role="radio">Album</button>';
    control=mountPicker(group,i=>control.update(i),options);
    control.update(0);
  } else {
    const input=document.createElement("input");
    input.type=kind==="switch" ? "checkbox" : "range";
    group.append(input);
    control=kind==="switch" ? mountSwitch(input,options) : mountMediaSlider(input,options);
  }
  surface=mountSurface({art,canvas,shader:loadShader,layers:control.layers,
    paintBackdrop(el){el.getContext("2d").fillRect(0,0,el.width,el.height);},
    onState({backend}){group.dataset.mode=backend;}});
}

test("packaged WebGPU and WebGL 2 startup",async t=>{
  const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
  const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-dock-"));
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (scratch) {
    t.after(()=>rm(scratch,{recursive:true,force:true}));
    execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  }
  const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(versions.length,1);
  const browser=await launch();
  t.after(()=>browser.close());
  t.diagnostic(versions[0]+" on Chromium "+browser.version());
  const serve=page=>page.route("**/*",route=>{
    const {origin,pathname}=new URL(route.request().url());
    const path=pathname.slice(1);
    if (origin!=="http://localhost" || !/^(?:glassloom-[a-f0-9]{16}\/)?[\w.-]+\.(?:html|mjs|css|wgsl)$/.test(path))
      return route.abort();
    return route.fulfill({path:join(folder,path)});
  });
  await t.test("early first paint respects the owner's same-turn changes",async t=>{
    const page=await browser.newPage();
    t.after(()=>page.close());
    await serve(page);
    await page.route("**/start.html",route=>route.fulfill({contentType:"text/html",body:"<!doctype html><body>"}));
    await page.goto("http://localhost/start.html");
    const cases=await page.evaluate(async version=>{
      const {mountSurface}=await import("/"+version+"/surface.mjs");
      const results={};
      for (const kind of ["default","eager","suspend","destroy","revoke","collapse","opaque","replace","hide"]) {
        const art=document.createElement("canvas"),overlay=document.createElement("canvas");
        art.style.cssText="width:80px;height:40px";
        overlay.hidden=true;
        document.body.append(art,overlay);
        const calls=results[kind]=[];
        // A refused context is sufficient to prove when setup begins.
        // Prevent network, driver timing and a second draw from affecting this check.
        overlay.getContext=type=>{calls.push(type); return null;};
        const view=mountSurface({art,canvas:overlay,target:art,webgpu:false,
          eager:kind!=="default",opaque:()=>kind==="opaque",paintBackdrop:()=>calls.push("paint")});
        if (calls.length) throw Error("Paint ran inside mount");
        if (kind==="suspend") view.setSuspended(true);
        if (kind==="destroy") view.destroy();
        if (kind==="revoke") view.setBackdrop(null);
        if (kind==="collapse") art.style.width="0";
        if (kind==="hide") window.dispatchEvent(new PageTransitionEvent("pagehide"));
        if (kind==="replace") view.setBackdrop({paintBackdrop:()=>calls.push("replacement")});
        await Promise.resolve();
        view.destroy();
        art.remove();
        overlay.remove();
      }
      return results;
    },versions[0]);
    assert.deepEqual(cases,{default:[],eager:["paint","webgl2"],suspend:[],destroy:[],revoke:[],
      collapse:[],opaque:["paint"],replace:[],hide:[]});
  });

  for (const backend of ["WebGPU","WebGL 2"]) await t.test(
    `only an uninterrupted eager ${backend} mount submits before the next frame`,async t=>{
    const page=await browser.newPage();
    t.after(()=>page.close());
    await serve(page);
    await page.route("**/ready.html",route=>route.fulfill({contentType:"text/html",body:"<!doctype html><body>"}));
    await page.goto("http://localhost/ready.html");
    const results=await page.evaluate(async ({version,webgl})=>{
      const {mountSurface,loadShader}=await import("/"+version+"/index.mjs");
      const code=await loadShader();
      const queued=new Map(),results={};
      let id=0;
      // Keep the real device, pipeline and queue. Advance the surface's
      // frame clock by hand and inject resize or input explicitly.
      window.ResizeObserver=class {observe(){} unobserve(){} disconnect(){}};
      window.requestAnimationFrame=fn=>{queued.set(++id,fn);return id;};
      window.cancelAnimationFrame=key=>queued.delete(key);
      const tick=()=>{
        const batch=[...queued.values()];
        queued.clear();
        for (const fn of batch) fn(performance.now());
      };
      const target=webgl?WebGL2RenderingContext.prototype:GPUCanvasContext.prototype;
      const writer=webgl?target:GPUQueue.prototype;
      const setup=webgl?"uniformBlockBinding":"configure",draw=webgl?"drawArrays":"submit";
      const configure=target[setup],submit=writer[draw];
      const microtask=window.queueMicrotask;
      const paintBackdrop=el=>el.getContext("2d").fillRect(0,0,el.width,el.height);
      for (const kind of ["eager","default","invalidate","geometry","replace","suspend","revoke","destroy",
        "late-input","late-revoke"]) {
        let draws=0,view,ready=false;
        const art=document.createElement("canvas"),canvas=document.createElement("canvas");
        art.style.cssText="width:80px;height:40px";
        canvas.hidden=true;
        document.body.append(art,canvas);
        writer[draw]=function(...args){draws++;return submit.apply(this,args);};
        const configured=Promise.withResolvers();
        target[setup]=function(...args) {
          configure.apply(this,args);
          ready=true;
          configured.resolve();
        };
        view=mountSurface({art,canvas,target:art,webgl,webgpu:!webgl,overlay:webgl,eager:kind!=="default",
          shader:code,paintBackdrop,material:()=>({radius:16}),
          onState({reason}){if (reason) configured.reject(Error(kind+" failed: "+reason));}});
        if (kind==="default") tick();
        // WebGL allows artwork a frame, then polls the real shader link.
        // Stop ticking at binding so that only setup can submit a frame.
        let timer;
        if (webgl) timer=setInterval(()=>{if (!ready) tick();},4);
        const timeout=setTimeout(()=>configured.reject(Error(kind+" setup timed out")),30000);
        try { await configured.promise; }
        finally { clearInterval(timer); clearTimeout(timeout); }
        if (kind.startsWith("late-")) {
          window.queueMicrotask=fn=>{
            window.queueMicrotask=microtask;
            microtask(()=>kind==="late-input" ? view.invalidate() : view.setBackdrop(null));
            microtask(fn);
          };
        }
        if (kind==="invalidate") view.invalidate();
        if (kind==="geometry") view.invalidateLayout();
        if (kind==="replace") view.setBackdrop({paintBackdrop});
        if (kind==="suspend") view.setSuspended(true);
        if (kind==="revoke") view.setBackdrop(null);
        if (kind==="destroy") view.destroy();
        await new Promise(resolve=>setTimeout(resolve,0));
        if (window.queueMicrotask!==microtask) throw Error("First submission was never queued");
        const sample=()=>[draws,queued.size,!canvas.hidden];
        const before=sample();
        tick();
        const after=sample();
        tick();
        results[kind]=[before,after,sample()];
        view.destroy();
        art.remove(); canvas.remove();
      }
      return results;
    },{version:versions[0],webgl:backend==="WebGL 2"});
    const live=[1,0,true],waiting=[0,1,false],stopped=[0,0,false];
    assert.deepEqual(results.eager,[live,live,live]);
    for (const kind of ["default","invalidate","geometry","replace","late-input"])
      assert.deepEqual(results[kind],[waiting,live,live],kind);
    for (const kind of ["suspend","revoke","destroy","late-revoke"])
      assert.deepEqual(results[kind],[stopped,stopped,stopped],kind);
  });

  await t.test("start downloads before the first frame and link after it",async t=>{
    const page=await browser.newPage();
    t.after(()=>page.close());
    await serve(page);
    await page.route("**/frame.html",route=>route.fulfill({contentType:"text/html",body:"<!doctype html><body>"}));
    await page.goto("http://localhost/frame.html");
    // Cache the imports so only the first rendering opportunity can
    // hold back linking. Exercise cancellation on either side of it.
    const traces=await page.evaluate(async version=>{
      const base="/"+version+"/";
      const {mountSurface}=await import(base+"surface.mjs");
      const code=await (await import(base+"shader.mjs")).loadShader();
      await import(base+"webgl.mjs");
      const raf=window.requestAnimationFrame,cancel=window.cancelAnimationFrame;
      const traces=[];
      for (const stop of ["before","during","never"]) {
        const art=document.createElement("canvas"),canvas=document.createElement("canvas");
        document.body.append(art,canvas);
        art.style.cssText="width:90px;height:40px";
        const trace=[],held=new Map();
        traces.push(trace);
        let id=0;
        window.requestAnimationFrame=cb=>{held.set(++id,cb);return id;};
        window.cancelAnimationFrame=key=>held.delete(key);
        const gl=canvas.getContext("webgl2");
        const link=gl.linkProgram;
        gl.linkProgram=function(program) {
          trace.push("link");
          return link.call(this,program);
        };
        const view=mountSurface({art,canvas,target:art,eager:true,webgpu:false,overlay:true,
          shader:()=>{trace.push("load");return code;},paintBackdrop:()=>{}});
        await new Promise(resolve=>setTimeout(resolve,50));
        if (stop==="before") view.destroy();
        window.requestAnimationFrame=raf;
        window.cancelAnimationFrame=cancel;
        await new Promise(resolve=>raf.call(window,stamp=>{
          trace.push("frame");
          for (const cb of held.values()) cb(stamp);
          if (stop==="during") view.destroy();
          // A microtask queued inside the rendering callback still
          // precedes the browser's next update of the display.
          queueMicrotask(()=>{trace.push("end");resolve();});
        }));
        if (stop==="never") {
          const deadline=performance.now()+3000;
          while (!trace.includes("link") && performance.now()<deadline)
            await new Promise(resolve=>setTimeout(resolve,10));
        } else await new Promise(resolve=>setTimeout(resolve,30));
        view.destroy();
        art.remove();
        canvas.remove();
      }
      return traces;
    },versions[0]);
    const first=["load","frame","end"];
    assert.deepEqual(traces,[first,first,[...first,"link"]]);
  });

  for (const {name,kind,cancel=false,withoutKHR=false,parallel=false,unavailable=false} of [
    {name:"Coastline requests both shaders while the WebGL module is in flight",kind:"dock",parallel:true},
    {name:"Coastline skips the WebGL module and shader when a context is unavailable",kind:"dock",unavailable:true},
    {name:"leaving Coastline cancels the waiting artwork program",kind:"dock",cancel:true},
    {name:"Coastline waits for a single fence without KHR_parallel_shader_compile",kind:"dock",withoutKHR:true},
    {name:"Volume leaves unused artwork unlinked",kind:"plain"},
    ...["switch","slider","picker"].map(kind=>({kind,name:kind+" links artwork before the first press"}))
  ]) await t.test(name,async t=>{
    const dock=kind==="dock", plain=kind==="plain", idle=!dock && !plain;
    const page=await browser.newPage({viewport:{width:390,height:520},hasTouch:idle});
    t.after(()=>page.close());
    page.setDefaultTimeout(12000);
    const errors=[],requests=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("request",request=>{
      const path=new URL(request.url()).pathname;
      if (path.endsWith(".wgsl") || /\/(webgl|glass-glsl)\.mjs$/.test(path)) requests.push(path);
    });
    await page.addInitScript(delayArtwork,withoutKHR);
    if (unavailable) await page.addInitScript(()=>{
      const proto=HTMLCanvasElement.prototype,get=proto.getContext;
      proto.getContext=function(type,...args) {
        if (type!=="webgl2") return get.call(this,type,...args);
        window.probe.refused=true;
        return null;
      };
    });
    await serve(page);
    if (idle) await page.route("**/idle.html",route=>route.fulfill({contentType:"text/html",
      body:'<!doctype html><link rel="stylesheet" href="/'+versions[0]+
        '/layout.css"><style>canvas{position:absolute;inset:0;width:300px;height:150px;pointer-events:none}'+
        'body{padding:32px;width:190px}</style><canvas></canvas><canvas hidden></canvas><section></section>'}));
    const url="http://localhost/"+(dock ? "explore.html" : idle ? "idle.html" : "index.html");
    if (parallel) {
      // Hold all responses until the three independent requests arrive.
      const assets=["**/webgl.mjs","**/glass-glsl.mjs","**/*.wgsl"];
      let release;
      const gate=new Promise(resolve=>{release=resolve;});
      for (const pattern of assets) await page.route(pattern,async route=>{await gate; return route.fallback();});
      try {
        await Promise.all([...assets.map(pattern=>page.waitForRequest(pattern)),page.goto(url,{waitUntil:"commit"})]);
      } finally { release(); }
    } else await page.goto(url);
    if (unavailable) {
      await page.waitForSelector('#coast[data-renderer^="Opaque"]',{state:"attached"});
      assert.equal(await page.evaluate(()=>window.probe.refused),true);
      assert.deepEqual(requests,[]);
      assert.deepEqual(errors,[]);
      return;
    }
    if (idle) await page.evaluate(mountIdleControl,{kind,version:versions[0]});
    await page.waitForFunction(()=>window.probe.firstPoll);
    // Coastline overlays the visible artwork. The other examples have to
    // copy their backdrop, but plain Volume has no foreground artwork.
    const expected=1 + Number(!dock) + Number(!plain);
    const live=dock ? '#coast[data-renderer="WebGL 2"]' :
      idle ? 'section[data-mode="WebGL 2"]' : "#lens:not([hidden])";
    const started=await page.evaluate(()=>window.probe);
    assert.equal(started.firstPoll,expected,"programs submitted before the first completion query");
    assert.equal(started.ink,Number(!plain));
    assert.equal(started.copies,Number(!dock));
    if (!plain) {
      await page.waitForFunction(()=>window.probe.polls>=2 || window.probe.early);
      assert.equal(await page.evaluate(()=>window.probe.early),0,"LINK_STATUS or uniform lookup before readiness");
      assert.equal(await page.locator(live).count(),0);
    }
    if (!cancel) {
      await page.evaluate(()=>{window.probe.hold=false;});
      await page.waitForSelector(live,{state:"attached"});
      if (idle) {
        // The initial visible copy has no raised lens. Check that the
        // linked ink program first runs on contact without relinking.
        assert.equal(await page.evaluate(()=>window.probe.inkDraws),0);
        const box=await page.locator("section input,section button").first().boundingBox();
        const session=await page.context().newCDPSession(page);
        const touch=(type,...touchPoints)=>session.send("Input.dispatchTouchEvent",{type,touchPoints});
        await touch("touchStart",{x:box.x+box.width/2,y:box.y+box.height/2});
        await page.waitForFunction(()=>window.probe.inkDraws>0);
        assert.equal(await page.locator(live).count(),1,"The first touch lost its glass");
        await touch("touchEnd");
        await session.detach();
      }
    }
    const final=await page.evaluate(async ()=>{
      window.probe.atHide=window.probe.polls;
      window.dispatchEvent(new PageTransitionEvent("pagehide"));
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return window.probe;
    });
    assert.equal(final.links,expected);
    if (dock) {
      const dockOnly=await page.evaluate(async version=>{
        const {glassFragment}=await import("/"+version+"/glass-glsl.mjs");
        return window.glassSources.length===1 && window.glassSources[0]===glassFragment("dock");
      },versions[0]);
      assert.ok(dockOnly,"Coastline must submit only the dock shader, including without parallel compilation");
    }
    assert.equal(final.vertices,1,"the passes share one vertex stage");
    assert.equal(final.fragments,expected);
    assert.equal(final.freed,expected+1,"release all shader handles even on cancellation");
    assert.equal(requests.filter(path=>path.endsWith(".wgsl")).length,1,"one stock shader fetch");
    assert.equal(final.early,0);
    assert.equal(final.polls,final.atHide);
    assert.equal(final.fences,Number(withoutKHR));
    assert.equal(final.released,final.fences);
    if (!cancel) assert.equal(final.checks,expected);
    assert.equal(final.deleted,expected);
    assert.equal(final.duplicates,0);
    assert.equal(requests.filter(path=>path.endsWith("/glass-glsl.mjs")).length,1);
    assert.equal(requests.filter(path=>path.endsWith("/webgl.mjs")).length,1);
    assert.deepEqual(errors,[]);
  });

  // ResizeObserver cannot see a field change position without changing
  // size. Compare each frame with the one after a window resize would
  // have realigned a stale GPU layer. The keyboard only moves the viewport.
  await t.test("glass follows the field through keyboard pan, resize and overlay",async t=>{
    const page=await browser.newPage({viewport:{width:874,height:402},deviceScaleFactor:2,
      isMobile:true,hasTouch:true,reducedMotion:"reduce"});
    t.after(()=>page.close());
    await page.addInitScript(()=>{
      Object.defineProperty(navigator,"gpu",{value:undefined});
      Object.defineProperty(navigator,"virtualKeyboard",{value:new EventTarget()});
      window.draws=0;
      const gl=WebGL2RenderingContext.prototype,draw=gl.drawArrays;
      gl.drawArrays=function(...args) {
        window.draws++;
        return draw.apply(this,args);
      };
    });
    await serve(page);
    await page.goto("http://localhost/explore.html");
    await page.waitForSelector('#coast[data-renderer="WebGL 2"]');
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    const field=page.getByRole("searchbox",{name:"Find places"});
    await field.tap();
    await field.fill("Lake");
    const next=async(type,top=0)=>page.evaluate(async({type,top})=>{
      const view=visualViewport,keys=navigator.virtualKeyboard;
      if (type==="window") window.dispatchEvent(new Event("resize"));
      else if (type==="geometrychange") {
        keys.boundingRect=new DOMRect(0,top,innerWidth,innerHeight-top);
        keys.dispatchEvent(new Event(type));
      } else {
        for (const [name,value] of Object.entries({height:110,offsetTop:top,pageTop:top}))
          Object.defineProperty(view,name,{configurable:true,value});
        view.dispatchEvent(new Event(type));
      }
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return {y:document.querySelector("#coast-query").getBoundingClientRect().top,draws:window.draws};
    },{type,top});
    // Exclude the caret and the text. The strip includes the left glass
    // rim and its previous position, even after a 95px pan.
    const crop=()=>page.screenshot({clip:{x:512,y:0,width:48,height:190}});
    await next("resize");
    const initial=await next("window");
    assert.equal(initial.y,33);
    assert(initial.draws>0);
    let previous=initial;
    for (const [type,top,y] of [["scroll",95,128],["resize",0,33],["geometrychange",86,21]]) {
      const moved=await next(type,top);
      assert.equal(moved.y,y);
      assert(moved.draws>previous.draws,type+" left the glass behind");
      const before=await crop();
      const aligned=await next("window");
      assert(before.equals(await crop()),type+" moved the glass only after a window resize");
      assert.deepEqual(aligned,moved,"unchanged geometry should reuse the frame");
      previous=aligned;
    }
    await page.getByRole("button",{name:"Lake Cove",exact:true}).tap();
    await page.getByRole("heading",{name:"Lake Cove"}).waitFor();
  });

  // DOM bounds cannot reveal the baseline chosen by the ink program.
  // Read the middle tab in screenshots of the two real presentation paths.
  for (const colorScheme of ["light","dark"]) await t.test("tablet label through first paint, "+colorScheme,async t=>{
    const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,
      isMobile:true,hasTouch:true,colorScheme});
    t.after(()=>page.close());
    await page.addInitScript(delayArtwork,false);
    await serve(page);
    await page.goto("http://localhost/explore.html");
    await page.waitForFunction(()=>window.probe.polls>=2);
    async function baseline() {
      const png=await page.locator("#route").screenshot();
      return page.evaluate(async base64=>{
        const image=new Image();
        image.src="data:image/png;base64,"+base64;
        await image.decode();
        const canvas=document.createElement("canvas");
        const w=canvas.width=image.width,h=canvas.height=image.height;
        const ctx=canvas.getContext("2d");
        ctx.drawImage(image,0,0);
        const data=ctx.getImageData(0,0,w,h).data;
        const dark=matchMedia("(prefers-color-scheme: dark)").matches;
        let count=0,sum=0;
        // Avoid the rim and shadow. The unselected Route label has no
        // badge or symbol in the tablet rail.
        for (let y=Math.floor(.2*h);y<.8*h;y++) for (let x=0;x<w;x++) {
          const k=(y*w+x)*4, luma=(data[k]+2*data[k+1]+data[k+2])/4;
          if (dark ? luma>160 : luma<75) { count++; sum+=y+.5; }
        }
        if (count<100) throw Error("Missing Route lettering");
        return sum/count/devicePixelRatio;
      },png.toString("base64"));
    }
    const before=await baseline();
    await page.evaluate(()=>{window.probe.hold=false;});
    await page.waitForSelector('#coast[data-renderer="WebGL 2"] [data-gl-tab-ink]');
    const after=await baseline();
    t.diagnostic(JSON.stringify({before,after,shift:after-before}));
    assert(Math.abs(after-before)<.75,"Tablet label moved as the ink program became live");
  });

  // Hold the actual pointer through the first live paint. A settled
  // drag isolates the renderer change from movement in the spring.
  for (const width of [402,820]) for (const reduced of [false,true]) for (const picker of [false,true]) {
    const kind=picker ? "dock picker" : "tab";
    await t.test("held "+kind+" across first WebGL frame, width "+width+(reduced?" reduced":""),async t=>{
      const page=await browser.newPage({viewport:{width,height:width===402?874:1180},deviceScaleFactor:2,
        isMobile:true,hasTouch:true,reducedMotion:reduced?"reduce":"no-preference"});
      t.after(()=>page.close());
      page.setDefaultTimeout(12000);
      await page.addInitScript(delayArtwork,false);
      await serve(page);
      if (picker) {
        // Keep one contact across a denied context, retry, delayed link
        // and live paint. Only explicit opaque mode should drop projection.
        await page.route("**/picker.html",route=>route.fulfill({contentType:"text/html",body:`<!doctype html>
          <meta name="viewport" content="width=device-width,initial-scale=1">
          <link rel="stylesheet" href="/${versions[0]}/layout.css"><link rel="stylesheet" href="/${versions[0]}/editor.css">
          <style>canvas{position:absolute;inset:0;width:360px;height:160px;pointer-events:none}section{margin:48px}</style>
          <canvas></canvas><canvas hidden></canvas><section><div role="radiogroup" data-gl-section="places">
          <button id="guide" role="radio">Guide</button><button id="route" role="radio">Route</button>
          <button id="saved" role="radio">Saved</button></div></section>`}));
        await page.goto("http://localhost/picker.html");
        await page.evaluate(async version=>{
          const {mountSurface,mountPicker,loadShader}=await import("/"+version+"/index.mjs");
          const [art,canvas]=document.querySelectorAll("canvas");
          canvas.getContext=()=>null;
          const control=mountPicker(document.querySelector("[role=radiogroup]"),i=>control.update(i),
            {dock:{invalidate:()=>window.surface?.invalidate()}});
          control.update(0);
          window.surface=mountSurface({art,canvas,shader:loadShader,layers:control.layers,
            paintBackdrop(){},opaque:()=>window.solid,onState:state=>window.statusInfo=state});
          window.retry=()=>{delete canvas.getContext;return window.surface.retry();};
        },versions[0]);
        await page.waitForFunction(()=>window.statusInfo?.reason==="webgl-context");
      } else {
        await page.goto("http://localhost/explore.html");
        await page.waitForFunction(()=>window.probe.polls>=2);
      }
      const points=await page.evaluate(()=>{
        const face=document.querySelector(".gl-selection-face");
        const dock=face.closest(".gl-destinations");
        const slot=id=>document.getElementById(id).getBoundingClientRect();
        const center=r=>[r.x+r.width/2,r.y+r.height/2];
        window.readGrip=()=>{
          const r=face.getBoundingClientRect(),button=slot("saved");
          return {bounds:[...center(r),r.width,r.height],slot:[...center(button),button.width,button.height],
            target:document.elementFromPoint(...center(button))?.closest("[role=tab],[role=radio]")?.id,
            active:dock.querySelector("[aria-selected=true],[aria-checked=true]").id,
            held:dock.hasAttribute("data-gl-pressed"),ink:dock.hasAttribute("data-gl-tab-ink")};
        };
        const observer=new MutationObserver(()=>{
          if (dock.hasAttribute("data-gl-tab-ink")) {
            window.firstGrip=window.readGrip();
            observer.disconnect();
          }
        });
        observer.observe(dock,{attributeFilter:["data-gl-tab-ink"]});
        return [center(slot("route")),center(slot("saved"))];
      });
      await withTouch(page,async touch=>{
        await touch.start(...points[0]);
        await touch.move(...points[1]);
        // A timer can fire while the browser is still on the first
        // drag sample. Require arrival and four stable animation frames
        // before opening the gate. Do not assume a particular lift size.
        await page.waitForFunction(()=>{
          const {bounds,slot}=window.readGrip();
          const last=window.lastGrip;
          window.lastGrip=bounds;
          const stable=document.querySelector("#saved[data-gl-highlight]") &&
            Math.abs(bounds[0]-slot[0])<8 && !document.querySelector(".gl-selection").getAnimations().length &&
            last && bounds.every((v,i)=>Math.abs(v-last[i])<.001);
          window.stableGrips=stable ? (window.stableGrips ?? 0)+1 : 0;
          return window.stableGrips>=4;
        });
        let unavailable;
        if (picker) {
          unavailable=await page.evaluate(()=>window.readGrip());
          assert(await page.evaluate(()=>window.retry()));
          await page.waitForFunction(()=>window.probe.polls>=2);
        }
        const before=await page.evaluate(()=>{
          const grip=window.readGrip();
          window.probe.hold=false;
          return grip;
        });
        await page.waitForFunction(()=>window.firstGrip);
        const after=await page.evaluate(()=>window.firstGrip);
        assert(after.ink && after.held && after.active==="guide" && after.target==="saved");
        assert(after.slot[2]>=44 && after.slot[3]>=44);
        assert.equal(after.bounds[2]>after.slot[2]+10,!reduced);
        t.diagnostic(JSON.stringify({unavailable:unavailable?.bounds,before:before.bounds,after:after.bounds,slot:after.slot}));
        for (const grip of [before,unavailable].filter(Boolean)) {
          assert.deepEqual(grip,{...after,bounds:grip.bounds,ink:false});
          for (const [index,value] of grip.bounds.entries())
            assert(Math.abs(value-after.bounds[index])<.05,"First live frame displaced the held "+kind);
        }
        if (picker) {
          await page.evaluate(()=>{window.solid=true;window.surface.invalidate();});
          await page.waitForFunction(()=>window.statusInfo.mode==="Opaque");
          assert(await page.evaluate(()=>{
            const {held,ink}=window.readGrip(),{scale,translate}=document.querySelector(".gl-selection-face").style;
            return held && !ink && !scale && !translate;
          }));
        }
        await touch.cancel();
        await page.waitForFunction(()=>!window.readGrip().held && !document.querySelector(".gl-selection-face").style.scale);
        assert.equal(await page.evaluate(()=>window.readGrip().active),"guide");
      });
    });
  }

  for (const failed of ["module","glsl","shader"]) await t.test("a rejected "+failed+" reports before the other load finishes",async t=>{
    const page=await browser.newPage();
    t.after(()=>page.close());
    await serve(page);
    await page.route("**/fault.html",route=>route.fulfill({contentType:"text/html",
      body:"<!doctype html><canvas></canvas><canvas hidden></canvas>"}));
    // Keep the other requests unresolved. A failure must retain its
    // diagnostic even if the renderer module never finishes loading.
    if (failed==="glsl") await page.route("**/glass-glsl.mjs",route=>route.abort());
    await page.route("**/webgl.mjs",route=>failed==="module" ? route.abort() :
      route.fulfill({contentType:"text/javascript",body:"await new Promise(()=>{});"}));
    await page.goto("http://localhost/fault.html");
    const outcome=await page.evaluate(async ({version,failed})=>{
      const {mountSurface}=await import("/"+version+"/surface.mjs");
      const [art,canvas]=document.querySelectorAll("canvas");
      let signal;
      return new Promise(resolve=>{
        const surface=mountSurface({art,canvas,target:art,webgpu:false,paintBackdrop(){},
          shader(request) {
            signal=request;
            if (failed==="shader") throw Error("Shader unavailable");
            return new Promise((_,reject)=>request.addEventListener("abort",()=>reject(request.reason),{once:true}));
          },
          onState({reason}) {
            if (!reason) return;
            resolve({reason,aborted:signal?.aborted,hidden:canvas.hidden});
            surface.destroy();
          }});
      });
    },{version:versions[0],failed});
    assert.deepEqual(outcome,{reason:failed==="shader" ? "shader-load" : "webgl-pipeline",aborted:true,hidden:true});
  });
});
