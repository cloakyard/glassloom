// Exercise the shipped dock and a plain Surface through their normal bootstraps.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {launch} from "./inspect/adapter.mjs";

// Link and draw real WebGL programs. Hold just the artwork completion
// signal, or the common startup fence when the extension is unavailable.
function delayArtwork(withoutKHR) {
  Object.defineProperty(navigator,"gpu",{value:undefined});
  const proto=WebGL2RenderingContext.prototype;
  const {shaderSource,attachShader,linkProgram,getExtension,getProgramParameter,getUniformLocation,
    fenceSync,clientWaitSync,deleteSync,deleteProgram}=proto;
  const artwork=new WeakSet(), backdrop=new WeakSet(), ready=new WeakSet(), deleted=new WeakSet();
  const trace=window.probe={links:0,ink:0,polls:0,checks:0,early:0,deleted:0,duplicates:0,hold:true,
    copies:0,fences:0,released:0};
  const programs=[];
  proto.shaderSource=function(shader,code) {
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
  let control;
  if (kind==="picker") {
    group.className="gl-segmented";
    group.innerHTML='<button role="radio">Track</button><button role="radio">Album</button>';
    control=mountPicker(group,i=>control.update(i));
    control.update(0);
  } else {
    const input=document.createElement("input");
    input.type=kind==="switch" ? "checkbox" : "range";
    group.append(input);
    control=kind==="switch" ? mountSwitch(input) : mountMediaSlider(input);
  }
  mountSurface({art,canvas,shader:loadShader,layers:control.layers,
    paintBackdrop(el){el.getContext("2d").fillRect(0,0,el.width,el.height);},
    onState({backend}){group.dataset.mode=backend;}});
}

test("packaged WebGL 2 startup",async t=>{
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
  for (const {name,kind,cancel=false,withoutKHR=false} of [
    {name:"Coastline waits for glass and artwork without linking a backdrop copy",kind:"dock"},
    {name:"leaving Coastline cancels the waiting artwork program",kind:"dock",cancel:true},
    {name:"Coastline waits for a single fence without KHR_parallel_shader_compile",kind:"dock",withoutKHR:true},
    {name:"Volume leaves unused artwork unlinked",kind:"plain"},
    ...["switch","slider","picker"].map(kind=>({kind,name:kind+" links artwork before the first press"}))
  ]) await t.test(name,async t=>{
    const dock=kind==="dock", plain=kind==="plain", idle=!dock && !plain;
    const page=await browser.newPage({viewport:{width:390,height:520}});
    t.after(()=>page.close());
    page.setDefaultTimeout(12000);
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.addInitScript(delayArtwork,withoutKHR);
    await page.route("**/*",route=>{
      const {origin,pathname}=new URL(route.request().url());
      const path=pathname.slice(1);
      if (idle && origin==="http://localhost" && path==="idle.html")
        return route.fulfill({contentType:"text/html",body:"<canvas></canvas><canvas hidden></canvas><section></section>"});
      if (origin!=="http://localhost" || !/^(?:glassloom-[a-f0-9]{16}\/)?[\w.-]+\.(?:html|mjs|css|wgsl)$/.test(path))
        return route.abort();
      return route.fulfill({path:join(folder,path)});
    });
    await page.goto("http://localhost/"+(dock ? "explore.html" : idle ? "idle.html" : "index.html"));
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
    }
    const final=await page.evaluate(async ()=>{
      window.probe.atHide=window.probe.polls;
      window.dispatchEvent(new PageTransitionEvent("pagehide"));
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return window.probe;
    });
    assert.equal(final.links,expected);
    assert.equal(final.early,0);
    assert.equal(final.polls,final.atHide);
    assert.equal(final.fences,Number(withoutKHR));
    assert.equal(final.released,final.fences);
    if (!cancel) assert.equal(final.checks,expected);
    assert.equal(final.deleted,expected);
    assert.equal(final.duplicates,0);
    assert.deepEqual(errors,[]);
  });
});
