import {checkTabClock} from "./test-tab-clock.mjs";
import {checkLayouts} from "./test-editor-layouts-consumer.mjs";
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
    await page.evaluate(async () => {
      const {root, undo, redo, save} = commands;
      const [a,b,c] = root.querySelectorAll("dialog button");
      // Synchronous dispatch beats the observer. A moved command may even
      // remain connected, but no longer belongs to this toolbar.
      undo.removeAttribute("aria-disabled");
      redo.disabled = false;
      await Promise.resolve();
      if (a.disabled || b.disabled || c.disabled) throw Error("Menu did not reflect enabled commands");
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
  await page.evaluate(() => commands.save.setAttribute("aria-pressed","false"));
  await more.click();
  const toggle = page.getByRole("menuitemcheckbox",{name:"Save"});
  await toggle.focus();
  for (const state of ["false","true","mixed","false",null]) {
    await page.evaluate(state => {
      if (state == null) commands.save.removeAttribute("aria-pressed");
      else commands.save.setAttribute("aria-pressed",state);
    },state);
    const row = state ? toggle : page.getByRole("menuitem",{name:"Save"});
    assert.deepEqual(await row.evaluate(el => [el === document.activeElement,el.getAttribute("aria-checked")]),
      [true,state]);
  }
  // A different command can reuse the same source element. Reject an old
  // row even before the observer runs or if returning focus changes it.
  assert.equal(await page.evaluate(() => {
    const row = document.activeElement;
    commands.save.firstChild.data = "Discard";
    row.click();
    return commands.root.querySelector("dialog").open;
  }),true);
  const activeName = () => page.evaluate(() => document.activeElement.textContent);
  assert.equal(await activeName(),"Discard");
  await page.keyboard.down("Space");
  await page.evaluate(() => commands.save.setAttribute("aria-label","Send"));
  await page.keyboard.up("Space");
  assert.equal(await activeName(),"Send");
  await page.evaluate(() => commands.more.addEventListener("focus",() => {
    commands.save.removeAttribute("aria-label");
    commands.save.textContent = "Save";
  },{once:true}));
  await page.keyboard.press("Enter");
  assert(await more.evaluate(el => el === document.activeElement));
  assert.deepEqual(await clicks(),["Undo","Undo","Undo"]);
  // An editor can hide a protected action in the same task as activation,
  // then remove the last item in its group while rearranging the toolbar.
  await more.click();
  assert.deepEqual(await page.evaluate(() => {
    const {root,save,clicks} = commands;
    const proxy = root.querySelector("dialog button:last-child");
    save.hidden = true;
    proxy.click();
    const result = [clicks.length,root.querySelector("dialog").open];
    save.hidden = false;
    return result;
  }),[3,true]);
  await page.evaluate(() => {
    const {root,bar,save,undo,redo} = commands;
    save.remove();
    undo.hidden = true;
    redo.disabled = false;
    bar.refresh();
    root.style.width = "640px";
    bar.refresh();
  });
  assert(await more.isHidden());
  assert(await page.evaluate(() => !commands.undo.getClientRects().length && document.activeElement === commands.redo));
  await page.evaluate(() => {
    const {root,bar,undo,save} = commands;
    undo.hidden = false;
    root.querySelectorAll(".gl-control-group")[2].append(save);
    root.style.width = "164px";
    bar.refresh();
  });
  await more.click();
  await page.getByRole("menuitem",{name:"Save"}).press("Enter");
  assert.deepEqual(await clicks(),["Undo","Undo","Undo","Save"]);
  // Inside an app's shadow tree, document.activeElement is the host.
  // If the group becomes unavailable, Back still needs a useful target.
  await page.evaluate(() => {
    const {root,undo,redo,bar} = commands;
    const host = document.body.appendChild(document.createElement("div"));
    host.attachShadow({mode:"open"}).append(root);
    undo.removeAttribute("aria-disabled");
    undo.parentElement.setAttribute("aria-label","History");
    undo.after(redo);
    bar.refresh();
  });
  const focused = () => page.evaluate(() => commands.root.getRootNode().activeElement?.textContent);
  await more.click();
  await page.evaluate(() => commands.undo.parentElement.setAttribute("aria-label","Edits"));
  assert.equal(await focused(),"Edits");
  await page.getByRole("menuitem",{name:"Edits"}).press("ArrowRight");
  await page.evaluate(() => commands.undo.parentElement.setAttribute("aria-label","History"));
  assert.equal(await page.getByRole("menu",{name:"History"}).count(),1);
  assert.equal(await focused(),"Undo");
  await page.evaluate(() => commands.undo.parentElement.inert = true);
  assert.equal(await focused(),"Back");
  await page.keyboard.press("Escape");
  assert.equal(await focused(),"Save");
  await page.evaluate(() => {
    commands.undo.parentElement.inert = false;
    commands.root.style.width = "640px";
    commands.bar.refresh();
  });
  assert.equal(await focused(),"Save");
  await page.evaluate(() => {
    commands.bar.destroy();
    commands.root.getRootNode().host.remove();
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
    host.innerHTML = '<input value="Local draft"><canvas></canvas><canvas hidden></canvas><div></div><div></div>';
    document.body.append(host);
    const [field, art, canvas, target, upper] = host.children;
    field.focus();
    field.setSelectionRange(2,5);
    art.style.cssText = canvas.style.cssText = "position:fixed;inset:0;width:100px;height:64px";
    target.style.cssText = "position:fixed;inset:10px auto auto 10px;width:50px;height:40px";
    upper.style.cssText = "position:fixed;inset:20px auto auto 40px;width:40px;height:28px";
    const read = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
    const ctx = art.getContext("2d",{willReadFrequently:true});
    const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
    const event = (target,name) => new Promise((resolve,reject) => {
      const timer = setTimeout(() => reject(Error("Missing "+name)),5000);
      target.addEventListener(name,() => {clearTimeout(timer); resolve();},{once:true});
    });
    let approved, stale = 0, revoked = 0, frames = 0, idle = 0, state;
    function source(id, beforeFill) {
      const check = () => { if (approved !== id) revoked++; };
      return {backdropKey() { check(); return 1; }, paintBackdrop() {
        check();
        beforeFill?.();
        ctx.fillStyle = id === "A" ? "#ff0000" : "#0000ff";
        ctx.fillRect(0,0,art.width,art.height);
      }};
    }
    let cycle;
    async function until(test, phase) {
      const start = performance.now();
      while (!test()) {
        if (performance.now()-start > 8000) throw Error(backend+" revocation "+cycle+" timed out during "+
          phase+" ("+(window.pendingSetup?.() || state?.detail || state?.mode)+")");
        await frame();
      }
    }
    for (let i=0;i<cycles;i++) {
      cycle = i+1;
      approved = "A";
      let ready, unblock, solid = false, hook;
      const waiting = new Promise(resolve => unblock = resolve);
      function visit(name) {
        if (!approved) revoked++;
        if (hook === name) protect();
      }
      const profile = {forAppearance() { visit("profile"); }};
      const lower = {target,
        paintBounds(box) { visit("bounds"); return box; },
        enabled() { visit("enabled"); return true; },
        material() { visit("material"); return {radius:12,profiles:profile}; },
        present({live,dark,contrast}) {
          if (!dark || !contrast) throw Error("Lost the editor appearance during fallback");
          if (live) visit("present");
        },
      };
      const api = mountSurface({art,canvas,...source("A"),
        appearance() { visit("appearance"); return "dark"; },
        increaseContrast() { visit("contrast"); return true; },
        active() { visit("active"); return true; },
        layers:[lower,{target:upper,material() { visit("upper"); return {radius:10,profiles:profile}; }}],
        adaptiveForeground() {
          visit("foreground");
          // Label enumeration can lazily enter a protected document.
          if (hook !== "labels") return false;
          return (function* () {
            visit("labels");
            yield target;
            visit("next label");
            yield upper;
          })();
        },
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
      async function show(id, phase) {
        const before = frames;
        approved = id;
        api.setBackdrop(source(id));
        await until(() => frames > before, phase);
      }
      // Revoke during setup and allow the old promise to settle late.
      await until(() => ready, "initial shader request");
      protect();
      unblock(code);
      await show("B","replacement during setup");
      await show("A","source change");
      art.style.width = (100+i%2)+"px";
      api.invalidate();
      protect();
      dispatchEvent(new Event("pagehide"));
      dispatchEvent(new Event("pageshow"));
      await frame();
      await show("B","page restore");
      await show("A","source change after page restore");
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
      await show("B","device recovery");
      // A callback can enter a protected tool mid-frame. Even a painter
      // that finishes its fill after revoking must leave a clear source.
      for (const phase of ["appearance","contrast","painter","edge","foreground","active",
                           "enabled","material","bounds","profile","labels","present"]) {
        hook = phase;
        const before = submissions;
        if (hook === "edge") lower.backdrop = () => {
          visit("edge");
          ctx.fillRect(0,0,1,1);
        };
        if (hook === "painter") api.setBackdrop(source("B", () => visit("painter")));
        else api.invalidate();
        await until(() => !approved, "revoke in " + hook);
        if (revoked || state.backend || !canvas.hidden || canvas.width !== 1 || canvas.height !== 1 ||
            ctx.getImageData(0,0,1,1).data[3] ||
            (hook !== "present" && submissions !== before)) throw Error(backend + " continued after revocation in " + hook);
        delete lower.backdrop;
        hook = undefined;
        await show("B","restore after " + phase);
      }
      solid = true;
      approved = "A";
      api.setBackdrop(source("A"));
      await until(() => art.width > 1 && canvas.hidden, "opaque redraw");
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

// The product owns icons, localized strings and the document model. Keep
// these catalog sizes and long labels representative of the three studies.
export const catalogs = [
  "Move|Tap to fix|Crop & rotate|Perspective|Adjust|Time of day|Relight|Filters|Levels|Selective color|Spot heal|Portrait blur|Remove BG|Redact|Text|Shapes|Draw|Emoji|Watermark|Pen|Place image|Color picker|Resize|ID photo sheet|Frame|Border",
  "Annotate|Signature|Fill form|Select text|Auto-fill|Organize|Redact|Find & Act|Scrub|Metadata|Crop|Trim headers & footers|Erase|OCR|N-up|Stamp|Page numbers|Header & footer|Bates|QR / barcode|Bookmarks|Attach",
  "Profile|Contact|Experience|Skills|Projects|Education|Certifications|Awards|Languages|Interests & tools|Quick stats|Custom|Job description",
];

export const checkEditorLayouts = (page,src) => checkLayouts(page,src,catalogs);

export async function checkRail(page, src) {
  await page.evaluate(async src => {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = new URL("editor.css", new URL(src,location.href));
    await new Promise((resolve,reject) => {
      css.onload = resolve;
      css.onerror = reject;
      document.head.append(css);
    });
  },src);
  const result = [];
  for (const [i,catalog] of catalogs.entries()) {
    await page.mouse.move(275,300);
    const names = catalog.split("|");
    const title = i === 2 ? "Sections" : "Tools";
    await page.evaluate(async ({src,names,title}) => {
      const {mountIconRail,editorLayer} = await import(src);
      const host = document.body.appendChild(document.createElement("div"));
      host.style.cssText = "position:fixed;inset:0 auto auto 0;width:740px;height:570px;z-index:100";
      const root = host.appendChild(document.createElement("div"));
      root.style.height = "210px";
      const chosen = [];
      const mount = () => mountIconRail(root, {container:host,
        items:names.map((label,i) => ({id:String(i), label, disabled:i === names.length-1, group:i < 4 ? "First" : "More",
          aliases:i === names.length-1 ? ["tail"] : []})),
        strings:{title,browse:"All "+title,search:"Find",close:"Close",count:(n,total) => n+" / "+total},
        icon:() => document.createElementNS("http://www.w3.org/2000/svg","svg"),
        selected:"0",section:title === "Sections",onChoose:id => {chosen.push(id);api.update(id);}});
      let api = mount();
      window.catalog = {host,api,chosen,layer:editorLayer(api.rail),remount() {
        this.layer.destroy();
        api.destroy();
        this.api = api = mount();
        this.layer = editorLayer(api.rail);
      }};
    },{src,names,title});
    const rail = page.getByRole("navigation",{name:title,exact:true});
    const first = rail.getByRole("button",{name:names[0],exact:true});
    const last = rail.getByRole("button",{name:names.at(-1),exact:true});
    const opener = rail.getByRole("button",{name:"All "+title});
    const hint = page.locator(".gl-name");
    assert.equal((await rail.boundingBox()).width,60);
    assert.equal((await first.boundingBox()).height,44);
    assert.equal((await first.locator("svg").boundingBox()).width,20);
    await page.evaluate(async key => {
      const {api} = catalog, list = api.rail.querySelector(".gl-icons");
      list.scrollTop = list.scrollHeight;
      const bottom = list.scrollTop;
      if (!bottom || !api.update("0") || list.scrollTop !== bottom)
        throw Error("Replaying the selected tool interrupted browsing");
      api.update(key);
      api.update("0");
      if (list.scrollTop > 1) throw Error("A new selection should reveal the first tool");
      await new Promise(done => requestAnimationFrame(done));
    }, String(names.length-1));
    await first.evaluate(el => {
      // The rail starts its delay during capture. Start measuring above
      // the rail so a busy main thread cannot shorten the measured wait.
      document.addEventListener("pointerenter", function entered(event) {
        if (event.target !== el) return;
        document.removeEventListener("pointerenter", entered, true);
        const start = performance.now();
        const observer = new MutationObserver(() => {
          if (document.querySelector(".gl-name").hidden) return;
          el.dataset.delay = performance.now()-start;
          observer.disconnect();
        });
        observer.observe(document.querySelector(".gl-name"), {attributes:true,attributeFilter:["hidden"]});
      }, true);
    });
    await first.hover();
    await hint.waitFor();
    const delay = Number(await first.getAttribute("data-delay"));
    assert(delay >= 290, names[0]+" hover label appeared after "+delay+" ms");
    assert.equal(await hint.textContent(),names[0]);
    await page.keyboard.press("Escape");
    assert(await hint.isHidden());
    const top = (await opener.boundingBox()).y;
    await first.press("End");
    assert(await last.evaluate(el => el === document.activeElement));
    // A scroll can synthesize pointerenter under the resting mouse.
    await first.evaluate(el => {
      const {x,y} = el.parentElement.getBoundingClientRect();
      document.elementFromPoint(x+25,y+22).closest("button").dispatchEvent(
        new PointerEvent("pointerenter",{pointerType:"mouse",clientX:x+25,clientY:y+22}));
    });
    assert(await hint.isVisible());
    assert.equal(await hint.textContent(),names.at(-1));
    assert(await last.isDisabled());
    await page.keyboard.press("Enter");
    assert.deepEqual(await page.evaluate(() => catalog.chosen),[]);
    assert.equal((await opener.boundingBox()).y,top);
    const selected = title === "Sections" ? "aria-current" : "aria-pressed";
    assert.equal(await first.getAttribute(selected),i === 2 ? "page" : "true");
    assert.equal(await last.getAttribute(i === 2 ? "aria-pressed" : "aria-current"),null);
    await page.evaluate(() => {
      catalog.layer.present({live:true});
      catalog.host.style.width = "340px";
    });
    await rail.locator(".gl-icons").waitFor({state:"hidden"});
    assert.equal((await rail.boundingBox()).width,56);
    assert(await opener.evaluate(el => el === document.activeElement));
    await opener.tap();
    const search = page.getByRole("searchbox",{name:"Find",exact:true});
    assert(await search.evaluate(el => el === document.activeElement));
    const rows = page.locator(".gl-result:visible");
    assert.equal(await rows.count(),names.length);
    assert(await rows.last().isDisabled());
    await search.fill("tail");
    await search.press("Enter");
    assert.deepEqual(await page.evaluate(() => catalog.chosen),[]);
    assert(await search.isVisible());
    await search.fill("");
    const key = String(names.length-1);
    // A host can revoke access as focus returns from the native dialog.
    await page.evaluate(key => {
      const {api} = catalog;
      api.setDisabled(key,false);
      api.launcher.addEventListener("focus",() => api.setDisabled(key,true),{once:true});
    },key);
    await rows.last().tap();
    assert.deepEqual(await page.evaluate(() => catalog.chosen),[]);
    await opener.tap();
    await page.evaluate(key => catalog.api.setDisabled(key,false),key);
    assert(await rows.last().isEnabled());
    await rows.last().tap();
    assert(await opener.evaluate(el => el === document.activeElement));
    await page.evaluate(() => catalog.layer.present({live:false}));
    await opener.tap();
    await search.fill("missing");
    assert.equal(await rows.count(),0);
    await search.fill("tail");
    assert.equal(await rows.count(),1);
    assert.equal(await rows.first().getAttribute(selected),i === 2 ? "page" : "true");
    await page.keyboard.press("Escape");
    assert(await opener.evaluate(el => el === document.activeElement));
    assert.deepEqual(await page.evaluate(() => catalog.chosen),[String(names.length-1)]);
    await opener.tap();
    if (!i) {
      await checkCatalogViewport(page,key);
      await checkChangingCatalog(page);
    }
    await page.evaluate(() => {
      catalog.layer.destroy();
      catalog.api.destroy();
      catalog.host.remove();
      delete window.catalog;
    });
    assert.equal(await page.locator(".gl-index,.gl-name").count(),0);
    result.push(names.length);
  }
  return result;
}

async function checkChangingCatalog(page) {
  const chosen = await page.evaluate(() => {
    const {api,chosen} = catalog;
    chosen.length = 0;
    const a = {id:"a",label:"Crop"}, b = {id:"b",label:"Hue"}, c = {id:"c",label:"Ink"};
    const list = api.rail.querySelector(".gl-icons");
    api.setItems([a,b,c]);
    api.update(b.id);
    const hue = list.children[1];
    hue.focus();
    api.setItems([b,c,a]);
    if (document.activeElement !== hue || list.firstElementChild !== hue || hue.tabIndex !== 0 ||
        hue.getAttribute("aria-pressed") !== "true") throw Error("Lost focused tool while reordering");
    api.setItems([a,c]);
    if (document.activeElement !== list.firstElementChild || list.querySelector('[aria-pressed=true]'))
      throw Error("Removed tool retained selection or dropped keyboard focus");
    api.update(a.id);
    list.children[1].focus();
    api.setItems([a,b]);
    if (document.activeElement !== list.children[1] || list.children[1].tabIndex !== 0 ||
        list.children[0].tabIndex !== -1 || list.children[0].getAttribute("aria-pressed") !== "true")
      throw Error("Keyboard position jumped to the selection after removal");
    api.setItems([a,c]);
    api.launcher.focus();
    api.open();
    const dialog = document.querySelector(".gl-index"), input = dialog.querySelector("input");
    input.value = "in";
    input.dispatchEvent(new Event("input"));
    const ink = dialog.querySelector('[data-key="c"]');
    ink.focus();
    api.setItems([{...c,label:"Ink color",group:"Drawing"},b,a]);
    if (document.activeElement !== ink || ink.hidden || ink.getAttribute("aria-label") !== "Ink color" ||
        ink.querySelector("small")?.textContent !== "Drawing") throw Error("Lost a matching result");
    api.setItems([a,b]);
    if (document.activeElement !== input || input.value !== "in" || ink.isConnected)
      throw Error("Missing search after removal of a result");
    input.value = "未";
    input.dispatchEvent(new InputEvent("input",{isComposing:true}));
    api.setItems([c,b,a]);
    if (dialog.querySelector(".gl-result:not([hidden])")?.dataset.key !== "c")
      throw Error("Catalog read uncommitted search text");
    input.dispatchEvent(new CompositionEvent("compositionend"));
    if (dialog.querySelector(".gl-result:not([hidden])")) throw Error("Ignored a committed query");
    input.value = "";
    input.dispatchEvent(new Event("input"));
    // Closing the dialog can synchronously remove the chosen ID. Never
    // direct the click to the new occupant of that position.
    api.launcher.addEventListener("focus",() => api.setItems([b,a]),{once:true});
    dialog.querySelector(".gl-result").click();
    if (dialog.open || list.children.length !== 2) throw Error("Missing focus handoff");
    api.open();
    dialog.querySelector(".gl-result").click();
    return chosen;
  });
  assert.deepEqual(chosen,["b"]);
}

// The phone launcher is below the keyboard. Keep a live query through
// both keyboard models and a switch back to the anchored tablet layout.
async function checkCatalogViewport(page,key) {
  await page.evaluate(async key => {
    const replace = (obj,name,value) => {
      const old = Object.getOwnPropertyDescriptor(obj,name);
      Object.defineProperty(obj,name,{value,configurable:true});
      return () => old ? Object.defineProperty(obj,name,old) : delete obj[name];
    };
    const view = Object.assign(new EventTarget(),{offsetTop:0,offsetLeft:0,width:innerWidth,height:innerHeight,scale:1});
    const keyboard = Object.assign(new EventTarget(),{boundingRect:new DOMRect()});
    const restoreView = replace(window,"visualViewport",view);
    const restoreKeys = replace(navigator,"virtualKeyboard",keyboard);
    const settle = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done))));
    const {host} = catalog;
    try {
      const old = catalog.api;
      Object.assign(host.style,{top:"620px",height:"72px"});
      catalog.remount();
      old.open();
      const {api} = catalog;
      api.setDisabled(key,false);
      api.open();
      const dialog = document.querySelector(".gl-index");
      const query = dialog.querySelector("input");
      const list = dialog.querySelector(".gl-results");
      const checkIdle = async () => {
        await settle();
        let reads = 0;
        for (const el of [api.launcher,dialog]) {
          const read = el.getBoundingClientRect.bind(el);
          el.getBoundingClientRect = () => { reads++; return read(); };
        }
        try { await settle(); }
        finally {
          delete api.launcher.getBoundingClientRect;
          delete dialog.getBoundingClientRect;
        }
        if (reads) throw Error("Idle tool catalog kept measuring layout");
      };
      view.height = 124;
      view.dispatchEvent(new Event("resize"));
      await settle();
      list.scrollTop = list.scrollHeight;
      const last = list.lastElementChild.getBoundingClientRect();
      if (last.top < list.getBoundingClientRect().top || last.bottom > view.height ||
          last.height < 44) throw Error("Cannot scroll to the final tool above the keyboard");
      query.value = "no such tool";
      query.dispatchEvent(new Event("input"));
      const empty = dialog.querySelector('[role="status"]').getBoundingClientRect();
      if (empty.height < 10 || empty.bottom > view.height) throw Error("Empty search feedback hidden");
      query.value = "tail";
      query.dispatchEvent(new Event("input"));
      query.setSelectionRange(1,3);
      const verify = async (top,bottom) => {
        await settle();
        const panel = dialog.getBoundingClientRect();
        const row = dialog.querySelector(".gl-result:not([hidden])").getBoundingClientRect();
        const field = query.getBoundingClientRect(), close = dialog.querySelector(".gl-close").getBoundingClientRect();
        if (!dialog.open || panel.top < top || panel.bottom > bottom || field.bottom > row.top ||
            row.bottom > list.getBoundingClientRect().bottom || row.bottom > panel.bottom ||
            row.height < 44 || close.height < 44 || close.bottom > panel.bottom ||
            query !== document.activeElement || query.value !== "tail" || query.selectionStart !== 1 ||
            query.selectionEnd !== 3) throw Error("Catalog clipped or lost focus at "+top+"–"+bottom);
      };
      await verify(0,124);
      view.height = 172;
      view.dispatchEvent(new Event("resize"));
      await verify(0,172);
      view.offsetTop = 57;
      view.dispatchEvent(new Event("scroll"));
      await verify(57,229);
      await checkIdle();
      Object.assign(view,{offsetTop:0,height:innerHeight});
      view.dispatchEvent(new Event("resize"));
      await settle();
      keyboard.boundingRect = new DOMRect(0,300,innerWidth,innerHeight-300);
      keyboard.dispatchEvent(new Event("geometrychange"));
      await verify(0,300);
      Object.assign(host.style,{top:"0",width:"740px",height:"570px"});
      await verify(0,300);
      if (dialog.dataset.side !== "right") throw Error("Catalog did not return to sidebar");
      await checkIdle();
      // Moving a split window doesn't necessarily change any element's size.
      // Keep following an opener even when part of its rail is clipped.
      const start = dialog.getBoundingClientRect().left;
      const root = api.rail.parentElement;
      Object.assign(root.style,{overflow:"hidden",width:"36px"});
      await checkIdle();
      host.style.transform = "translateX(56px)";
      await verify(0,300);
      if (Math.abs(dialog.getBoundingClientRect().left-start-56) > 1) throw Error("Lost the moving sidebar");
      await checkIdle();
      host.style.transform = root.style.overflow = root.style.width = "";
      // A floating keyboard can leave only a narrow horizontal strip
      // above or below it. Use the free column on either side instead.
      for (const left of [400,0]) {
        keyboard.boundingRect = new DOMRect(left,70,420,innerHeight-140);
        keyboard.dispatchEvent(new Event("geometrychange"));
        await verify(0,innerHeight);
        const box = dialog.getBoundingClientRect();
        if (box.height < 300 || (left ? box.right > left : box.left < 420))
          throw Error("Tool search overlaps the floating keyboard");
      }
      keyboard.boundingRect = new DOMRect();
      Object.assign(view,{offsetLeft:245,offsetTop:70,width:408,height:354,scale:2});
      view.dispatchEvent(new Event("resize"));
      await verify(70,424);
      const zoomed = dialog.getBoundingClientRect();
      if (zoomed.left < 245 || zoomed.right > 653 || dialog.dataset.side !== "center")
        throw Error("Search left the zoomed viewport");
      Object.assign(view,{offsetLeft:0,offsetTop:0,width:innerWidth,height:innerHeight,scale:1});
      view.dispatchEvent(new Event("resize"));
      await verify(0,innerHeight);
      if (dialog.dataset.side !== "right") throw Error("Search did not reattach after zoom");
      // The keyboard can arrive *after* focus has moved to the last row.
      query.value = "";
      query.dispatchEvent(new Event("input"));
      query.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowUp",bubbles:true}));
      keyboard.boundingRect = new DOMRect(0,180,innerWidth,innerHeight-180);
      keyboard.dispatchEvent(new Event("geometrychange"));
      await settle();
      const focused = list.lastElementChild.getBoundingClientRect(), visible = list.getBoundingClientRect();
      if (document.activeElement !== list.lastElementChild || focused.top < visible.top-1 ||
          focused.bottom > visible.bottom+1 || focused.bottom > 180) throw Error("Keyboard obscured focused tool");
      query.focus();
      query.value = "tail";
      query.dispatchEvent(new Event("input"));
      query.setSelectionRange(1,3);
      await verify(0,180);
      query.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",isComposing:true,bubbles:true}));
      if (!dialog.open) throw Error("Composition chose a tool");
      query.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true}));
    } finally { restoreKeys(); restoreView(); }
  },key);
  assert.deepEqual(await page.evaluate(() => catalog.chosen),[key,key]);
  assert.equal(await page.locator(".gl-index").count(),1);
  // The top-layer dialog can outlive an editor changing modes. Returning
  // focus can also revoke access synchronously, before an observer runs.
  assert.deepEqual(await page.evaluate(() => {
    const {api,host,chosen} = catalog, {launcher,rail} = api;
    const dialog = document.querySelector(".gl-index"), row = dialog.querySelector(".gl-result");
    const source = rail.querySelector(".gl-glyph"), list = source.parentNode;
    launcher.focus();
    api.open();
    host.append(source);
    row.click();
    if (!dialog.open) throw Error("Detached tool dismissed search");
    list.prepend(source);
    launcher.addEventListener("focus",() => host.inert = true,{once:true});
    row.click();
    if (!host.inert || dialog.open) throw Error("Missing editor handoff");
    host.inert = false;
    launcher.setAttribute("aria-disabled","true");
    api.open();
    if (dialog.open) throw Error("Disabled launcher opened a dialog");
    launcher.removeAttribute("aria-disabled");
    api.open();
    row.click();
    return chosen;
  }),[key,key,"0"]);
}

export async function checkInspector(page, src) {
  await page.evaluate(async src => {
    const {mountEditorLayout,mountPrecisionField} = await import(src);
    const host = document.createElement("main");
    host.style.cssText = "position:fixed;inset:0 auto auto 0;width:1050px;height:700px";
    host.innerHTML = '<aside class="gl-inspector"><h2>Settings</h2><div class="gl-body">' +
      '<textarea style="width:100%">Local draft</textarea><div id="values"></div></div><button>Apply</button></aside>';
    document.body.append(host);
    const previous = Object.getOwnPropertyDescriptor(window,"visualViewport");
    const view = Object.assign(new EventTarget(),{offsetTop:0,height:innerHeight,scale:1});
    Object.defineProperty(window,"visualViewport",{configurable:true,value:view});
    const previousKeyboard = Object.getOwnPropertyDescriptor(navigator,"virtualKeyboard");
    const keyboard = Object.assign(new EventTarget(),{boundingRect:new DOMRect()});
    Object.defineProperty(navigator,"virtualKeyboard",{configurable:true,value:keyboard});
    const layout = mountEditorLayout(host,{writing:true});
    const commits = [], cancelled = [], values = host.querySelector("#values");
    const exposure = mountPrecisionField(values,{label:"Exposure",unit:"EV",min:-3,max:3,step:.1,value:0,
      onCommit:n => commits.push(n),onCancel:n => cancelled.push(n)});
    const edits = [];
    const stroke = mountPrecisionField(values,{commitOnBlur:false,label:"Stroke",unit:"pt",min:.5,max:10,step:.5,value:1,
      onPreview:n => edits.push(["preview",n]),onCancel:n => edits.push(["cancel",n]),
      onCommit:n => edits.push(["commit",n])});
    stroke.text.value = "2.5";
    stroke.text.dispatchEvent(new Event("input"));
    stroke.reset.click();
    stroke.reset.click();
    stroke.update(3);
    stroke.reset.click();
    if (JSON.stringify(edits) !== JSON.stringify([["preview",2.5],["cancel",1],["commit",1]]))
      throw Error("Incorrect reset history "+JSON.stringify(edits));
    const field = host.querySelector("textarea");
    field.focus();
    field.setSelectionRange(2,7,"backward");
    const changes = [];
    for (const type of ["blur","compositionend"]) field.addEventListener(type,() => changes.push(type));
    field.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
    window.editor = {exposure,stroke,layout,field,host,commits,cancelled,changes,view,previous,keyboard,previousKeyboard};
  },src);
  for (const [width,height,space] of [[820,720,"tablet"],[350,580,"phone"],[568,320,"short"],[340,370,"phone"]]) {
    await page.evaluate(([w,h]) => {
      editor.host.style.width = w+"px";
      editor.host.style.height = h+"px";
    },[width,height]);
    await page.locator('[data-gl-editor="'+space+'"]').waitFor();
    assert.deepEqual(await page.evaluate(() => {
      const {field,host,changes} = editor;
      const panel = host.querySelector("aside"), action = panel.lastElementChild.getBoundingClientRect();
      return [field === document.activeElement, field.value, field.selectionStart,field.selectionEnd,changes,
        action.bottom <= host.clientHeight && action.height >= 44, panel.scrollWidth <= panel.clientWidth];
    }),[true,"Local draft",2,7,[],true,true]);
  }
  // At landscape keyboard heights the heading and actions cannot both be
  // pinned. The marked text must remain visible through a pan and rotation.
  const apply = await page.evaluate(async () => {
    const {field,host,changes,view,keyboard} = editor;
    const panel = host.querySelector("aside"), button = panel.lastElementChild;
    panel.firstElementChild.style.minHeight = "44px";
    host.style.padding = "14px";
    field.style.height = "132px";
    const verify = async (top,bottom) => {
      await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done))));
      const b = field.getBoundingClientRect();
      if (b.top < top || b.bottom > bottom || b.height < 44 ||
          ![b.top+3,b.bottom-3].every(y => document.elementFromPoint(b.x+b.width/2,y) === field) ||
          field !== document.activeElement || changes.length || field.value !== "Local draft" ||
          field.selectionStart !== 2 || field.selectionEnd !== 7 || field.selectionDirection !== "backward") {
        throw Error("Obscured or interrupted text at "+top+"–"+bottom);
      }
    };
    view.height = 172;
    view.dispatchEvent(new Event("resize"));
    await verify(0,172);
    view.offsetTop = 160;
    view.dispatchEvent(new Event("scroll"));
    await verify(160,332);
    Object.assign(view,{height:innerHeight,offsetTop:0});
    view.dispatchEvent(new Event("resize"));
    keyboard.boundingRect = new DOMRect(0,172,innerWidth,innerHeight-172);
    keyboard.dispatchEvent(new Event("geometrychange"));
    await verify(0,172);
    keyboard.boundingRect = new DOMRect(0,315,innerWidth,innerHeight-315);
    keyboard.dispatchEvent(new Event("geometrychange"));
    await verify(0,315);
    field.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
    editor.applied = 0;
    button.onclick = () => {
      editor.applied++;
      editor.heightAtClick = host.clientHeight;
    };
    const box = button.getBoundingClientRect();
    return {x:box.left+box.width/2,y:box.top+box.height/2};
  });
  await page.touchscreen.tap(apply.x,apply.y);
  assert.deepEqual(await page.evaluate(() => {
    const {host,keyboard,field,applied,heightAtClick} = editor;
    keyboard.boundingRect = new DOMRect();
    keyboard.dispatchEvent(new Event("geometrychange"));
    field.style.removeProperty("height");
    host.style.removeProperty("padding");
    host.querySelector("h2").style.removeProperty("min-height");
    return [applied,heightAtClick,host.clientHeight];
  }),[1,315,370],"The keyboard moved Apply during the tap");
  const text = page.locator(".gl-precision input[type=text]").first();
  await text.focus();
  assert.deepEqual(await page.evaluate(async () => {
    const {host,view,exposure} = editor;
    const resize = async (height,scale) => {
      Object.assign(view,{height,scale});
      view.dispatchEvent(new Event("resize"));
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    };
    // Pinch zoom stays under browser control. Only a normal-scale keyboard
    // should reduce the editor and reveal the active field.
    await resize(260,2);
    const zoom = host.clientHeight;
    await resize(300,1);
    const bounds = exposure.text.getBoundingClientRect();
    const body = host.querySelector(".gl-body").getBoundingClientRect();
    const action = host.querySelector("aside").lastElementChild.getBoundingClientRect();
    const visible = bounds.top >= body.top && bounds.bottom <= body.bottom && action.bottom <= 300;
    await resize(innerHeight,1);
    return [zoom,visible,host.clientHeight,exposure.text === document.activeElement];
  }),[370,true,370,true]);
  const stroke = page.getByRole("spinbutton",{name:/Stroke/});
  await stroke.fill("2,5");
  await text.focus();
  assert.equal(await page.evaluate(() => editor.stroke.value),1);
  await stroke.press("ArrowUp");
  assert.equal(await stroke.inputValue(),"3");
  assert.equal(await stroke.getAttribute("aria-valuetext"),"3 pt");
  await stroke.press("ArrowDown");
  assert.equal(await page.evaluate(() => editor.stroke.value),2.5);
  // A slider preview can interrupt an uncommitted local decimal or even
  // an incomplete edit. Escape must put both text and preview back.
  for (const draft of ["3,5","-"]) {
    await stroke.fill(draft);
    if (draft === "-") await stroke.press("Enter");
    const range = page.getByRole("slider",{name:/Stroke/});
    await range.scrollIntoViewIfNeeded();
    const box = await range.boundingBox();
    await page.mouse.move(box.x+box.width*.33,box.y+box.height/2);
    await page.mouse.down();
    await page.mouse.move(box.x+box.width*.8,box.y+box.height/2);
    assert(Number(await range.inputValue()) > 6);
    await page.keyboard.press("Escape");
    await page.mouse.up();
    const state = () => page.evaluate(() => {
      const {text,range,value} = editor.stroke;
      return [text.value,text.getAttribute("aria-invalid"),text.getAttribute("aria-valuenow"),
        range.valueAsNumber,range.getAttribute("aria-valuetext"),value];
    });
    const expected = [draft,String(draft === "-"),draft === "-" ? null : "3.5",3.5,"3.5 pt",2.5];
    assert.deepEqual(await state(),expected);
    // A round trip changes the preview but makes no edit. In particular,
    // an invalid draft must still block Apply until the user repairs it.
    await range.evaluate(field => {
      const box = field.getBoundingClientRect();
      const center = box.left+8+(box.width-16)*(field.valueAsNumber-field.min)/(field.max-field.min);
      const fire = (type,x) => field.dispatchEvent(new PointerEvent(type,{bubbles:true,
        pointerType:"pen",pointerId:12,isPrimary:true,clientX:x,clientY:box.top+10}));
      fire("pointerdown",center);
      fire("pointermove",box.right-8);
      if (field.valueAsNumber !== 10) throw Error("Missing pen preview");
      fire("pointerup",center);
    });
    assert.deepEqual(await state(),expected,"Return to the original thumb position");
  }
  await text.fill("-");
  await text.press("ArrowUp");
  assert.equal(await text.inputValue(),"-");
  await text.press("Enter");
  assert.equal(await text.inputValue(),"-");
  assert.equal(await text.getAttribute("aria-invalid"),"true");
  await text.press("Escape");
  assert.equal(await text.inputValue(),"0");
  await text.fill("-0.3");
  await text.press("Enter");
  assert.deepEqual(await page.evaluate(() => {
    const {stroke,exposure,commits} = editor;
    stroke.text.value = "1.25";
    const invalid = stroke.commit();
    stroke.text.value = "2,5";
    const valid = stroke.commit();
    stroke.reset.click();
    return [invalid,valid,stroke.value,exposure.value,commits];
  }),[false,true,1,-.3,[-.3]]);
  await page.evaluate(() => {
    editor.host.style.height = "640px";
    editor.exposure.update(0);
    editor.exposure.range.focus();
  });
  await page.locator(".gl-precision [type=range]").first().scrollIntoViewIfNeeded();
  const cancellations = await page.evaluate(async () => {
    const {exposure,commits,host} = editor, range = exposure.range;
    const fire = (type,x,id=4) => {
      const box = range.getBoundingClientRect();
      range.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,pointerId:id,
        pointerType:"touch",isPrimary:id===4,clientX:box.left+box.width*x,clientY:box.top+12,buttons:1}));
    };
    for (const abort of [
      () => range.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true})),
      () => fire("lostpointercapture",.8),
      () => range.blur(),
      () => {
        document.dispatchEvent(new Event("freeze"));
        document.dispatchEvent(new Event("resume"));
      },
      () => { host.style.width = "330px"; dispatchEvent(new Event("resize")); },
      () => fire("pointerdown",.5,7),
    ]) {
      fire("pointerdown",.5);
      fire("pointermove",.8);
      if (!range.valueAsNumber) throw Error("Missing range preview");
      abort();
      fire("pointerup",.8);
      if (range.valueAsNumber || commits.length !== 1) throw Error("Interrupted edit added history");
    }
    fire("pointerdown",.5); fire("pointermove",.85); fire("pointerup",.85);
    fire("pointerdown",.5); fire("pointermove",.3);
    window.finishRange = () => fire("pointerup",.3);
    editor.shiftTray = () => {
      exposure.update(0);
      fire("pointerdown",.5); fire("pointermove",.3);
      if (range.valueAsNumber >= 0) throw Error("Missing preview before tray move");
      host.style.top = "48px";
    };
    return commits.length;
  });
  assert.equal(cancellations,2);
  await page.keyboard.press("ArrowRight");
  await page.evaluate(() => finishRange());
  assert.equal(await page.evaluate(() => editor.commits.length),3);
  // A moved tray invalidates the preview before the browser steps the
  // thumb. ArrowRight should step from the saved value and commit once.
  await page.evaluate(() => editor.shiftTray());
  await page.keyboard.press("ArrowRight");
  assert.deepEqual(await page.evaluate(() => {
    finishRange();
    const {exposure,commits} = editor;
    return [commits.slice(3),exposure.value,exposure.text.value,exposure.range.valueAsNumber];
  }),[[.1],.1,"0.1",.1]);
  await page.evaluate(() => {
    const {host,exposure,stroke,layout} = editor;
    exposure.destroy(); stroke.destroy(); layout.destroy(); host.remove();
    if (editor.previous) Object.defineProperty(window,"visualViewport",editor.previous);
    else delete window.visualViewport;
    if (editor.previousKeyboard) Object.defineProperty(navigator,"virtualKeyboard",editor.previousKeyboard);
    else delete navigator.virtualKeyboard;
    delete window.editor; delete window.finishRange;
  });
}

async function checkDockMotion(page, first, second, a, b) {
  // The final sample may arrive in the same task as a layout or
  // availability change, before either observer can cancel the drag.
  await page.evaluate(() => {
    const [start,target] = views.root.querySelectorAll("button");
    const a = start.getBoundingClientRect(), b = target.getBoundingClientRect();
    for (const pointerType of ["touch","pen"]) {
      const send = (type,box) => start.dispatchEvent(new PointerEvent(type,{bubbles:true,
        pointerId:17,isPrimary:true,pointerType,buttons:type === "pointerup" ? 0 : 1,
        clientX:box.left+20,clientY:box.top+20}));
      send("pointerdown",a);
      send("pointermove",b);
      if (views.layer.target.style.transform) throw Error("Reduced motion lifted the tab face");
      views.dock.update({selection:"t0"});
      if (Math.abs(views.marker.getBoundingClientRect().left-b.left) > 1 || views.dock.value !== "t0")
        throw Error("Reduced motion should step to the target without switching panels");
      if (pointerType === "touch") target.setAttribute("aria-disabled","true");
      else target.style.order = "-1";
      send("pointerup",b);
      target.removeAttribute("aria-disabled");
      target.style.order = "";
      send("pointerdown",a);
      send("pointermove",b);
      views.dock.update({selection:"t1"});
      send("pointerup",a);
      if (views.dock.value !== "t1" || !views.aligned()) throw Error("A late release overrode app navigation");
      views.dock.update({selection:"t0"});
    }
  });
  assert.deepEqual(await page.evaluate(() => views.changes),["t1","t0"]);
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  // Exercise the actual layer sent to the shader. The label may follow the
  // contact but neither focus nor the active panel may change on preview.
  await page.evaluate(() => {
    const [a,b] = views.root.querySelectorAll("button");
    const highlight = getComputedStyle(b).webkitTapHighlightColor;
    if (highlight && highlight !== "rgba(0, 0, 0, 0)" && highlight !== "transparent")
      throw Error("Browser tap rectangle is enabled");
    views.contact = (type,button) => {
      const box = button.getBoundingClientRect();
      a.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:77,pointerType:"touch",
        isPrimary:true,buttons:1,clientX:box.left+box.width/2,clientY:box.top+20}));
    };
    views.contact("pointerdown",a);
    views.contact("pointermove",b);
    if (!b.hasAttribute("data-gl-highlight") || getComputedStyle(a).color === getComputedStyle(b).color ||
        a.getAttribute("aria-selected") !== "true" || document.querySelector("#p0").hidden)
      throw Error("Touch preview leaked into selection or lost the destination tint");
  });
  await page.waitForFunction(() => views.layer.target.getBoundingClientRect().height >
    views.marker.getBoundingClientRect().height+3);
  await page.evaluate(() => {
    const {layer,marker,root,contact} = views;
    const face = layer.target.getBoundingClientRect(), box = marker.getBoundingClientRect();
    if (face.width > box.width+8.1 || Math.abs(face.x+face.width/2-box.x-box.width/2) > .1)
      throw Error("Lifting shifted the grip or escaped the inset");
    contact("pointercancel",root.firstElementChild);
    if (root.querySelector("[data-gl-highlight]")) throw Error("Cancelled preview stayed highlighted");
    delete views.contact;
  });
  await page.waitForFunction(() => views.aligned() && !views.layer.target.style.transform &&
    !views.marker.getAnimations().length);
  assert.deepEqual(await page.evaluate(() => views.changes),["t1","t0"]);
  // Seek the actual composited transform. Keep these checks independent of
  // display cadence and event delivery on a busy software renderer.
  await page.evaluate(() => {
    const {dock,marker,root} = views;
    const [first,second] = root.querySelectorAll("button");
    const left = el => el.getBoundingClientRect().left;
    const distance = left(second)-left(first);
    function seek(ms) {
      const [animation,extra] = marker.getAnimations();
      if (!animation || extra) throw Error("Expected one selection spring");
      animation.pause();
      animation.currentTime = ms;
      return (left(marker)-left(first))/distance;
    }
    dock.update({selection:"t1"});
    const turn = seek(140);
    if (Math.abs(turn-.7154) > .005) throw Error("Unexpected approach at 140 ms: "+turn);
    dock.update({selection:"t0"});
    if (Math.abs(seek(0)-turn) > .005 || Math.abs(seek(40)/turn-.782) > .005)
      throw Error("Reversal lost the presented position or return impulse");

    const box = first.getBoundingClientRect();
    for (const type of ["pointerdown","pointermove","pointercancel"]) {
      first.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:19,isPrimary:true,
        pointerType:"pen",buttons:1,clientX:box.left+20+(type === "pointermove" ? 24 : 0),clientY:box.top+20}));
      if (type === "pointermove" && (marker.getAnimations().length || Math.abs(left(marker)-box.left-24) > 1))
        throw Error("The contact did not take over the moving lens");
    }
    if (dock.value !== "t0" || seek(40) <= 0) throw Error("Cancelled drag should spring home");
    // A burst at one timestamp and a sweep lasting a display frame have
    // different spring lag. Use event time, independent of test runner load.
    let stamp = performance.now();
    for (const [duration,travel] of [[0,18],[8,15.30],[16,9.53]]) {
      const origin = left(marker);
      function send(type,dx) {
        const event = new PointerEvent(type,{bubbles:true,pointerId:23,isPrimary:true,
          pointerType:"touch",buttons:1,clientX:origin+10+dx,clientY:box.top+20});
        Object.defineProperty(event,"timeStamp",{value:stamp+duration*Math.max(0,dx-8)/22});
        first.dispatchEvent(event);
      }
      send("pointerdown",0);
      if (Math.abs(left(marker)-origin)>.1) throw Error("Returning lens jumped at contact");
      const measure = root.getBoundingClientRect;
      let reads = 0;
      root.getBoundingClientRect = function() { reads++; return measure.call(this); };
      try {
        for (let dx=8;dx<=30;dx+=2) send("pointermove",dx);
      } finally { delete root.getBoundingClientRect; }
      if (reads > 1) throw Error("Repeated dock measurements in one frame: "+reads);
      const caught = left(marker)-origin;
      if (marker.getAnimations().length || Math.abs(caught-travel)>.1)
        throw Error("Unexpected returning lens travel over "+duration+" ms: "+caught);
      send("pointercancel",30);
      if (dock.value !== "t0" || seek(40) <= 0) throw Error("Caught lens did not spring back");
      stamp += duration+40;
    }
  });
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.waitForFunction(() => views.aligned() && !views.marker.getAnimations().length);
  await page.emulateMedia({reducedMotion:"no-preference"});
  const x = a.x+a.width/2, y = a.y+a.height/2, dx = (b.x-a.x)/3;
  for (const escape of [true,false]) {
    await page.mouse.move(x,y);
    await page.mouse.down();
    // A mouse used to move only the marker. The ink stayed painted
    // under the selected tab, leaving two selections during a drag.
    await page.waitForFunction(() => views.dock.lift>.95 &&
      views.layer.target.getBoundingClientRect().width > views.marker.getBoundingClientRect().width+5);
    await page.mouse.move(x+dx,y);
    const offset = await page.evaluate(() => {
      const {marker,root,dock} = views;
      if (!root.hasAttribute("data-gl-tracking") || dock.value !== "t0" || document.querySelector("#p0").hidden) return NaN;
      return marker.getBoundingClientRect().left - root.querySelector("[aria-selected=true]").getBoundingClientRect().left;
    });
    assert(Math.abs(offset-dx) < 2, "Selection should follow the contact between destinations");
    if (escape) await page.keyboard.press("Escape");
    else await page.mouse.move(b.x+20,b.y-20);
    await page.mouse.up();
    await page.waitForFunction(() => views.aligned() && !views.root.hasAttribute("data-gl-pressed") &&
      !views.layer.target.style.transform && views.dock.lift===0);
  }
  await page.evaluate(() => views.host.dir = "rtl");
  assert(await page.evaluate(() => views.aligned()));
  await first.press("ArrowLeft");
  await page.waitForFunction(() => views.aligned() && views.dock.value === "t1");
  await second.evaluate(el => { views.removed = el; el.remove(); });
  assert(await page.evaluate(() => views.dock.value === "t0" && views.aligned() &&
    document.activeElement.id === "t0"),"Focus must follow a removed tab");
  await page.evaluate(() => {
    views.dock.update({order:["t1","t0"]});
    if (views.removed.isConnected) throw Error("Reordering revived a removed destination");
    views.root.querySelector("[role=tablist]").append(views.removed);
    views.host.dir = "ltr";
  });
  assert(await page.evaluate(() => views.dock.value === "t1" && views.aligned()));
  assert.deepEqual(await page.evaluate(() => views.changes),["t1","t0","t1"]);
  await page.emulateMedia({reducedMotion:"reduce"});
}

async function checkEditorOptions(page,src) {
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.evaluate(async src => {
    const {mountEditorLayout,mountTabDock,mountIconRail,editorDefaults} = await import(src);
    const host = document.body.appendChild(document.createElement("main"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0;width:790px;height:640px;" +
      "--gl-editor-rail-width:72px;--gl-editor-dock-width:300px;--gl-editor-icon-size:24px;" +
      "--gl-editor-inspector-width:380px;--gl-editor-selected:rgb(20, 48, 70)";
    host.innerHTML = '<nav><div role="tablist" data-gl-section="views">' +
      '<button role="tab" id="a" aria-controls="left">Edit</button>' +
      '<button role="tab" id="b" aria-controls="right">Preview</button></div></nav>' +
      '<aside class="gl-inspector" id="left"><input disabled></aside>' +
      '<section id="right" tabindex="0" class="gl-stage">Preview</section>';
    const [bar,inspector,stage] = host.children;
    const options = {container:host,breakpoints:{tablet:800,wide:910},
      spring:{duration:editorDefaults.spring.duration*2,reversalImpulse:0}};
    for (const bad of [{breakpoints:{tablet:900,wide:800}},{spring:{duration:-1}},
      {spring:{reversalImpulse:2}},{spring:{velocityWindow:-1}},{spring:{bounce:1}},{spring:{lift:5}},
      {spring:{widthDuration:-1}},{spring:{plateDuration:-1}},{spring:{plateBounce:1}},
      {spring:{phoneSwitchDuration:-1}},{spring:{tabletSwitchDuration:-1}},
      {spring:{switchShapeDuration:-1}}]) {
      const before = host.innerHTML;
      try { mountTabDock(bar,{adaptive:bad}); throw Error("Invalid configuration accepted"); }
      catch (error) { if (!(error instanceof RangeError) || host.innerHTML !== before) throw error; }
    }
    const layout = mountEditorLayout(host,{...options,writing:true});
    const tools = mountIconRail(host,{...options,items:[{id:"crop",label:"Crop",icon:"crop"}],
      icon:() => document.createElementNS("http://www.w3.org/2000/svg","svg"),onChoose() {},
      strings:{title:"Tools",browse:"Browse",search:"Search",close:"Close",count:String}});
    const dock = mountTabDock(bar,{adaptive:{...options,showTogether:true,fallbackFocus:inspector.firstChild}});
    const [first,last] = bar.querySelectorAll("button"), marker = dock.indicator;
    const width = node => node.getBoundingClientRect().width;
    function check(space) {
      if (layout.space !== space || tools.rail.dataset.glSpace !== space || bar.dataset.glSpace !== space)
        throw Error("Inconsistent custom layout at "+space);
    }
    const frame = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
    await frame();
    check("phone");
    host.style.width = "820px";
    await frame();
    check("tablet");
    if (width(tools.rail) !== 72 || width(bar) !== 300 || width(tools.rail.querySelector("svg")) !== 24 ||
        getComputedStyle(marker.querySelector(".gl-selection-face")).backgroundColor !== "rgb(20, 48, 70)")
      throw Error("Editor overrides lost");
    function seek(tab,ms) {
      dock.update({selection:tab.id});
      const [animation] = marker.getAnimations();
      animation.pause();
      animation.currentTime = ms;
      return (marker.getBoundingClientRect().left-first.getBoundingClientRect().left) / width(first);
    }
    const turn = seek(last,280);
    if (Math.abs(turn-.7154) > .005 || Math.abs(seek(first,80)/turn-.838) > .005)
      throw Error("Custom duration or reversal impulse ignored");
    last.click();
    host.style.width = "960px";
    await frame();
    check("wide");
    if (document.activeElement !== stage || !bar.hidden || width(inspector) !== 380 || marker.getAnimations().length)
      throw Error("A disabled focus fallback stranded focus or motion");
    dock.destroy();
    host.style.width = "820px";
    await frame();
    const instant = mountTabDock(bar,{selection:"a",adaptive:{...options,spring:{duration:0}}});
    instant.update({selection:"b"});
    if (instant.indicator.getAnimations().length ||
        Math.abs(instant.indicator.getBoundingClientRect().left-last.getBoundingClientRect().left)>1)
      throw Error("Zero duration must place the selection immediately");
    instant.destroy();
    // Deliver the same 96 pt drag at two input rates. A stationary hold
    // must dissipate launch speed without changing the selected panel.
    function release(samples,wait,velocityWindow,dwell=0,duration=100,batch=false) {
      const changes = [];
      const dock = mountTabDock(bar,{selection:"a",onChange:key => changes.push(key),
        adaptive:{container:host,spring:{velocityWindow,followDuration:0}}});
      const box = first.getBoundingClientRect();
      // This replay inspects the first 40 ms of landing. Anchor lift to
      // this dispatch, independent of how long the suite has been open.
      const origin = Math.max(0,performance.now()-dwell-duration-wait);
      function point(type,dx,time) {
        const event = new PointerEvent(type,{bubbles:true,pointerId:29,isPrimary:true,
          pointerType:"touch",buttons:type === "pointerup" ? 0 : 1,
          clientX:box.left+box.width/2+dx,clientY:box.top+18});
        Object.defineProperty(event,"timeStamp",{value:origin+time});
        return event;
      }
      first.dispatchEvent(point("pointerdown",0,0));
      const moves = Array.isArray(samples) ? samples : Array.from({length:samples},(_,i)=>
        [96*(i+1)/samples,dwell+duration*(i+1)/samples]);
      const points = moves.map(([x,t])=>point("pointermove",x,t));
      if (batch) {
        const event = point("pointermove",...moves.at(-1));
        Object.defineProperty(event,"getCoalescedEvents",{value:()=>points});
        first.dispatchEvent(event);
      } else for (const event of points) first.dispatchEvent(event);
      first.dispatchEvent(point("pointerup",96,dwell+duration+wait));
      if (changes.join() !== "b") throw Error("Release did not commit once");
      const indicator = dock.indicator;
      const [animation] = indicator.getAnimations();
      animation.pause();
      animation.currentTime = 40;
      const result = indicator.getBoundingClientRect().left-box.left;
      if (result > last.getBoundingClientRect().left-box.left) throw Error("Release overshot the last tab");
      dock.destroy();
      return result;
    }
    const fast = release(6,0,40), dense = release(12,0,40);
    const held = release(12,400,40), idle = release(12,0,0);
    if (Math.abs(fast-dense) > .1 || Math.abs(held-idle) > .1 || fast-held < 5)
      throw Error("Unexpected release speeds "+[fast,dense,held,idle]);
    // One sparse flick after a long quiet hold still carries momentum.
    // Repeated time stamps are common when input clocks are rounded.
    const afterHold = release(1,0,40,800,16), batched = release(3,0,40,0,0);
    if (afterHold-held < 5 || batched-held < 5 || Math.abs(release(3,400,40,0,0)-idle) > .1)
      throw Error("Lost the last flick or kept its momentum after a pause "+[afterHold,batched,held]);
    const reverse = [[136,50],[96,100]];
    const separate = release(reverse,0,40), together = release(reverse,0,40,0,100,true);
    if (Math.abs(separate-together)>.1 || Math.abs(fast-separate)<1)
      throw Error("Batched reversal launched in the wrong direction "+[separate,together,fast]);
    // Unequal tab widths must not jump at launch or during a reversal.
    first.style.flex = "0 0 100px";
    const unequal = mountTabDock(bar,{selection:"a",adaptive:{container:host}});
    const bounds = ms => {
      const [animation] = unequal.indicator.getAnimations();
      animation.pause();
      animation.currentTime = ms;
      return unequal.indicator.getBoundingClientRect();
    };
    unequal.update({selection:"b"});
    const start = bounds(0), moving = bounds(100);
    unequal.update({selection:"a"});
    const turnBox = bounds(0);
    if (Math.abs(start.width-width(first)) > .1 || moving.width <= start.width ||
        moving.width >= width(last) || Math.abs(turnBox.left-moving.left) > .1 ||
        Math.abs(turnBox.right-moving.right) > .1) throw Error("Lens edge jumped during a turn");
    unequal.destroy(); tools.destroy(); layout.destroy(); host.remove();
  },src);
}

// Drive input and display time separately. A backlogged browser can hand
// over a moving sample and the entire subsequent hold in the same event.
export async function checkPressMotion(page,src) {
  await page.evaluate(async src => {
    const {mountTabDock,mountGlassButton,tabDockLayers} = await import(src);
    const host = document.body.appendChild(document.createElement("main"));
    host.style.cssText = "position:fixed;left:0;top:0;width:340px;height:250px";
    host.innerHTML = '<nav><div data-gl-section="tabs" role="tablist">' +
      '<button role="tab" id="edit-tab" aria-controls="edit-panel">Edit</button>' +
      '<button role="tab" id="view-tab" aria-controls="view-panel">View</button></div></nav>' +
      '<section id="edit-panel"></section><section id="view-panel"></section><button><span>Save</span></button>';
    const bar = host.firstChild, button = host.lastChild;
    const [edit,view] = bar.querySelectorAll("button");
    const {requestAnimationFrame:request,cancelAnimationFrame:cancel,matchMedia:media} = window;
    const preference = new EventTarget(), frames = new Map(), changes = [];
    let time = performance.now(), id = 0, dock, save;
    function tick(ms) {
      time += ms;
      const callbacks = [...frames.values()];
      frames.clear();
      for (const fn of callbacks) fn(time);
    }
    function reduce(matches) {
      preference.matches = matches;
      preference.dispatchEvent(new Event("change"));
    }
    try {
      window.requestAnimationFrame = fn => { frames.set(++id,fn); return id; };
      window.cancelAnimationFrame = key => frames.delete(key);
      window.matchMedia = query => query.includes("prefers-reduced-motion") ? preference : media(query);
      Object.defineProperty(performance,"now",{configurable:true,value:()=>time});
      save = mountGlassButton(button);
      button.dispatchEvent(new KeyboardEvent("keydown",{key:" "}));
      tick(160);
      if (frames.size || +button.firstChild.style.getPropertyValue("--gl-pressure")!==1)
        throw Error("Stationary button kept rendering a saturated tint");
      button.dispatchEvent(new KeyboardEvent("keyup",{key:" ",bubbles:true}));
      tick(30);
      if (!frames.size) throw Error("Sleeping button skipped its release");
      tick(500);
      bar.style.setProperty("--gl-tab-height","54px");
      dock = mountTabDock(bar,{adaptive:{container:host},onChange:key=>changes.push(key)});
      const a = edit.getBoundingClientRect(), b = view.getBoundingClientRect();
      const step = b.left-a.left+(b.width-a.width)/2;
      function point(type,dx,stamp=time) {
        const event = new PointerEvent("pointer"+type,{bubbles:true,isPrimary:true,pointerType:"touch",
          pointerId:17,clientX:a.left+a.width/2+dx,clientY:a.top+a.height/2});
        Object.defineProperty(event,"timeStamp",{value:stamp});
        return event;
      }
      edit.dispatchEvent(point("down",0));
      tick(600);
      const packet = point("move",40);
      Object.defineProperty(packet,"getCoalescedEvents",{value:()=>[point("move",40,time-450)]});
      edit.dispatchEvent(packet);
      tick(16);
      if (dock.deformation || frames.size || dock.lift!==1) throw Error("Delayed tab motion replayed after a hold");
      // At about 85 pt/s the recorded touch lens trailed the spreading
      // plate's contact by roughly 6 pt. Compare the same inputs delivered
      // separately and in one packet, then let it settle without input.
      const grip = () => dock.indicator.getBoundingClientRect().left-a.left;
      function stroke(batch) {
        const samples = [];
        for (let i=1;i<=16;i++) {
          tick(24);
          const event = point("move",40-2*i);
          if (batch) samples.push(event);
          else edit.dispatchEvent(event);
        }
        if (batch) {
          const event = samples.pop();
          Object.defineProperty(event,"getCoalescedEvents",{value:()=>samples});
          edit.dispatchEvent(event);
        }
        const trail = grip()-8;
        tick(600);
        if (Math.abs(grip()-8)>.1 || frames.size || dock.value!==edit.id)
          throw Error("Touch lens failed to settle over the hold");
        return trail;
      }
      const trail = stroke(false);
      edit.dispatchEvent(point("move",40));
      tick(600);
      const batched = stroke(true);
      if (Math.abs(trail-6)>1 || Math.abs(trail-batched)>.1)
        throw Error("Touch lens lost its tracking spring "+[trail,batched]);
      edit.dispatchEvent(point("move",80));
      if (Math.abs(grip()-80)>12.1) throw Error("Lens fell behind a fast flick");
      tick(16);
      if (dock.deformation<.5) throw Error("Fresh flick lost its stretch");
      reduce(true);
      edit.dispatchEvent(point("move",20));
      if (dock.lift || dock.deformation || frames.size) throw Error("Reduced motion retained the moving lens");
      reduce(false);
      tick(600);
      if (dock.lift!==1 || dock.deformation || Math.abs(dock.indicator.getBoundingClientRect().left-a.left-20)>1)
        throw Error("Motion resumed with stale grip or velocity");
      edit.dispatchEvent(point("move",-90));
      tick(16);
      if (dock.deformation>-.9) throw Error("Missing edge resistance");
      edit.dispatchEvent(point("up",0));
      tick(16);
      if (dock.deformation<0) throw Error("Final displacement retained edge compression");
      tick(600);
      for (const revoke of [()=>{ view.inert = true; view.inert = false; },
          ()=>view.parentElement.append(view),()=>view.addEventListener("focus",()=>edit.focus(),{once:true})]) {
        edit.dispatchEvent(point("down",0));
        edit.dispatchEvent(point("move",step));
        revoke();
        edit.dispatchEvent(point("up",step));
        if (changes.length || dock.value!==edit.id || bar.hasAttribute("data-gl-tracking"))
          throw Error("Revoked destination accepted a stale release");
      }
      view.dispatchEvent(point("down",step));
      view.dispatchEvent(point("up",step));
      if (changes.join()!==view.id) throw Error("Next tap failed after revocation");
      // The manual RAF clock does not seek a compositor landing. Finish
      // it before taking a fresh grip, or the press can catch it midair.
      for (const animation of dock.indicator.getAnimations()) animation.finish();
      // The same direct text used by the layout examples must sit below
      // its symbol when the renderer takes over from the DOM.
      const symbol = document.createElementNS("http://www.w3.org/2000/svg","svg");
      view.prepend(symbol);
      bar.style.setProperty("--gl-editor-tint","#ff0000");
      let iconPaints = 0;
      const layers = tabDockLayers(dock,{paintIcon(ctx) {
        iconPaints++;
        ctx.fillStyle = "#0000ff";
        ctx.fillRect(0,0,24,24);
      }});
      try {
        tick(600);
        const {foreground} = layers[0].material(bar.getBoundingClientRect(),2,false);
        const {width,height} = foreground;
        const pixels = foreground.getContext("2d").getImageData(0,0,width,height).data;
        let bottom = -1, top = height;
        for (let i=0;i<pixels.length;i+=4) {
          const y = Math.floor(i/(4*width));
          if (pixels[i+2]-pixels[i]>120) bottom = y;
          if (pixels[i]-pixels[i+2]>120) top = Math.min(top,y);
        }
        if (bottom<0 || top===height || top<=bottom)
          throw Error("Phone label missing or overlapping its icon "+[bottom,top]);
        // On the flat face the shader scales the ink around the finger.
        // Project the blue square through that scale. Its visible centre
        // must stay on its own tab, including when the drag reverses.
        function projectedIcon(type,dx) {
          view.dispatchEvent(point(type,step+dx));
          tick(600);
          const box = bar.getBoundingClientRect();
          const {foreground:c} = layers[0].material(box,2,false);
          const bounds = layers[0].paintBounds(box);
          const lens = dock.indicator.firstChild.getBoundingClientRect();
          const {magnification,bend} = layers[1].material(lens,2,false);
          if (bend!==-10 || Math.abs(lens.height-74)>.1)
            throw Error("Phone lift lost its shoulder depth or clearance "+[bend,lens.height,a.height]);
          const data = c.getContext("2d").getImageData(0,0,c.width,c.height).data;
          let sum = 0, count = 0;
          for (let i=0;i<data.length;i+=4) {
            if (data[i+2]-data[i]<=120) continue;
            sum += i/4%c.width+.5;
            count++;
          }
          if (!count || magnification<=1) throw Error("Missing magnified phone symbol");
          const source = bounds.x+sum/count*bounds.width/c.width;
          const pivot = lens.x+lens.width/2;
          // The phone plate widens under a stationary finger. Its optical
          // centre follows the spread, but the tab's hit box stays put.
          const target = view.getBoundingClientRect();
          const x = target.x+target.width/2;
          const expected = bounds.x+(x+Math.min(dx,5.5)-box.x)*bounds.width/box.width;
          if (Math.abs(x-b.x-b.width/2)>.5 || Math.abs(pivot-expected)>.6)
            throw Error("Phone lens left its spread position "+[x,pivot,expected]);
          return pivot+(source-pivot)*magnification;
        }
        const held = projectedIcon("down",0), paints = iconPaints;
        const phone = dock.indicator.firstChild.getBoundingClientRect();
        for (const dx of [-12,-3,80]) {
          const moved = projectedIcon("move",dx);
          if (Math.abs(moved-held)>.6 || iconPaints!==paints)
            throw Error("Dragging displaced or repainted the symbol "+[held,moved,paints,iconPaints]);
        }
        // The iOS 26.5 Simulator moved the lens about 6 pt on an 80 pt
        // pull, preserving the outline in both appearances.
        const pulled = dock.indicator.firstChild.getBoundingClientRect();
        if (Math.abs(pulled.x-phone.x-6)>.6 || Math.abs(pulled.width-phone.width)>.5 ||
            Math.abs(pulled.height-phone.height)>.5)
          throw Error("Phone end pull changed the held outline");
        // A reversal must start at the displayed outline. Replaying the
        // same displacements in a single packet must reach the same shape.
        function reverse(batch) {
          const bounds = () => {
            layers[0].material(bar.getBoundingClientRect(),2,false);
            return dock.indicator.firstChild.getBoundingClientRect();
          };
          view.dispatchEvent(point("move",step));
          tick(600);
          const out = point("move",step-55);
          if (!batch) view.dispatchEvent(out);
          tick(32);
          const before = bounds();
          const back = point("move",step-5);
          if (batch) Object.defineProperty(back,"getCoalescedEvents",{value:()=>[out]});
          view.dispatchEvent(back);
          tick(0);
          const turn = bounds();
          const reverseSweep = dock.sweep;
          if (!batch && (Math.abs(turn.width-before.width)>.1 || Math.abs(turn.height-before.height)>.1))
            throw Error("Changing direction snapped the lens");
          tick(32);
          const after = bounds();
          if (!(reverseSweep<0 && dock.sweep>0 && turn.width>phone.width && turn.height<phone.height &&
              after.width>phone.width && after.height<phone.height))
            throw Error("Reversal lost direction or stretch "+[reverseSweep,dock.sweep,turn.width,after.width]);
          return [turn.width,turn.height,after.width,after.height];
        }
        const separate = reverse(false);
        if (reverse(true).some((value,i)=>Math.abs(value-separate[i])>.1))
          throw Error("Coalescing changed reversal geometry");
        // On the 27.3 sweeps the pill trails the finger further as
        // velocity grows. Both directions widen the optical face.
        function flick(from,direction,delta=6) {
          view.dispatchEvent(point("move",from));
          tick(600);
          for (let i=1;i<=12;i++) {
            tick(1000/60);
            view.dispatchEvent(point("move",from+direction*i*delta));
          }
          layers[0].material(bar.getBoundingClientRect(),2,false);
          const lag = direction*(from+direction*12*delta-grip());
          if (lag<4*delta || lag>5*delta || direction*dock.sweep<=0 || dock.value!==view.id)
            throw Error("Continuous flick lost its lag or direction "+[lag,direction,dock.sweep]);
          return dock.indicator.firstChild.getBoundingClientRect();
        }
        const back = flick(step,-1), out = flick(step-72,1);
        const fastBack = flick(step,-1,9), fastOut = flick(step-108,1,9);
        if (back.width<=phone.width || back.height>=phone.height ||
            out.width<=phone.width || out.height>=phone.height ||
            Math.abs(out.width-back.width)>.1 || Math.abs(fastOut.width-fastBack.width)>.1 ||
            fastOut.width<=out.width)
          throw Error("Opposite flicks lost their matched stretch "+[back.width,out.width,fastBack.width,fastOut.width]);
        view.dispatchEvent(point("cancel",step));
        tick(600);
        if (dock.sweep || dock.deformation || dock.lift) throw Error("Cancelled sweep left the lens distorted");
        // Hit the same end at the same velocity, with and without a
        // pause before lifting. Only a live flick should keep stretching.
        function land(pause, frames) {
          for (const animation of dock.indicator.getAnimations()) animation.finish();
          view.dispatchEvent(point("down",step));
          tick(600);
          flick(step-108,1,9);
          tick(pause);
          view.dispatchEvent(point("up",step));
          for (let i=0;i<frames;i++) tick(80/frames);
          const strain = dock.strain;
          if (dock.value!==view.id || dock.lift<=0 || dock.lift>=1)
            throw Error("Release lost selection or pressure");
          for (const a of dock.indicator.getAnimations()) a.finish();
          tick(700);
          if (dock.lift || dock.strain) throw Error("Flick did not settle");
          return strain;
        }
        const coast = land(0,1), smooth = land(0,8), quiet = land(400,1);
        if (coast<.5 || coast>1 || Math.abs(coast-smooth)>.01 || quiet>.01)
          throw Error("Tab retained stale motion or depended on paint cadence "+[coast,smooth,quiet]);
      } finally {
        layers.forEach(layer=>layer.destroy());
        symbol.remove();
      }
      dock.destroy();

      // iPadOS 26.5 Simulator. A stationary 80 pt end pull moved the
      // outline about 3 pt without changing its width or height.
      host.style.width = "820px";
      host.style.height = "700px";
      bar.style.cssText = "left:100px;width:154px;--gl-tab-height:44px;--gl-editor-tint:#ff0000";
      edit.style.flex = "0 0 66px";
      view.style.flex = "0 0 80px";
      for (const dir of ["ltr","rtl"]) {
        bar.dir = dir;
        let paints = 0;
        dock = mountTabDock(bar,{selection:view.id,adaptive:{container:host,invalidate:()=>paints++}});
        const [plate,glass] = tabDockLayers(dock);
        const center = rect=>rect.x+rect.width/2;
        const left = center(edit.getBoundingClientRect()), right = center(view.getBoundingClientRect());
        const direction = Math.sign(right-left);
        let ink;
        function sample(type,x) {
          view.dispatchEvent(point(type,x-center(a)));
          tick(600);
          ink = plate.material(bar.getBoundingClientRect(),2,false);
          return dock.indicator.firstChild.getBoundingClientRect();
        }
        // A crossing can cover part of both words. Only the destination
        // should carry the accent, even if the finger hasn't lifted.
        function checkAccent(side) {
          const c = ink.foreground;
          const data = c.getContext("2d").getImageData(0,0,c.width,c.height).data;
          let red = 0;
          for (let i=0;i<data.length;i+=4) {
            if (data[i]-data[i+1]<80) continue;
            if ((i/4%c.width-c.width/2)*side<=0) throw Error("Tablet tinted both labels");
            red++;
          }
          if (!red) throw Error("Tablet lost the accent");
        }
        try {
          const rest = sample("down",right), key = ink.foregroundKey;
          const optics = glass.material(rest,2,false);
          if (plate.paintBounds(bar.getBoundingClientRect()).height!==47 ||
              optics.controlBevel!=="tab" || optics.magnification!==1.015 || optics.bend!==-7)
            throw Error("Tablet lens lost its inset plate or magnification");
          const first = sample("move",right-3*direction);
          if (Math.abs(direction*(center(rest)-center(first))-3)>.6)
            throw Error("Held lens ignored the first few pixels");
          sample("move",right+(left-right)*.4);
          if (ink.foregroundKey!==key) throw Error("Held tablet lens repainted unchanged lettering");
          checkAccent(direction);
          sample("move",right+(left-right)*.65);
          checkAccent(-direction);
          if (dock.value!==view.id) throw Error("Preview committed before release");
          const edge = sample("move",right+80*direction);
          const travel = direction*(center(edge)-center(rest));
          if (Math.abs(rest.width-102)>1 || Math.abs(rest.height-55)>1 || Math.abs(travel-3)>.6 ||
              Math.abs(edge.width-rest.width)>.5 || Math.abs(edge.height-rest.height)>.5)
            throw Error("Tablet end pull changed shape "+[dir,rest.width,rest.height,travel,edge.width,edge.height]);
          const middle = sample("move",(left+right)/2), far = sample("move",left);
          // The midpoint of unequal centres is already inside the wider tab.
          if (Math.abs(far.width-87)>1 || Math.abs(middle.width-rest.width)>.5 ||
              center(view.getBoundingClientRect())!==right || dock.value!==view.id)
            throw Error("Unequal tabs missed the divider or moved a target");
          // Move two points into View, then keep the finger still. Sample
          // the unscaled marker to isolate width from lift and velocity.
          const width = ()=>dock.indicator.getBoundingClientRect().width;
          const enter = left+direction*35-center(a), back = left+direction*30-center(a);
          view.dispatchEvent(point("move",enter));
          const initial = width();
          paints = 0;
          tick(33);
          const early = width();
          if (paints!==1) throw Error("Width and lift did not share a paint "+paints);
          tick(67);
          const late = width();
          tick(500);
          if (Math.abs(initial-66)>.1 || early<67 || early>70 || late<74 || late>78 ||
              Math.abs(width()-80)>.1 || frames.size || dock.value!==view.id)
            throw Error("Tablet divider response "+[dir,initial,early,late,width()]);
          // A short excursion can begin and end in a single input packet.
          // Its turning width must match the unbatched stroke without a jump.
          function turn(batch) {
            sample("move",left);
            if (!batch) view.dispatchEvent(point("move",enter));
            tick(65);
            const before = width(), event = point("move",back);
            if (batch) Object.defineProperty(event,"getCoalescedEvents",
              {value:()=>[point("move",enter,time-65)]});
            view.dispatchEvent(event);
            const result = width();
            tick(600);
            if ((!batch && Math.abs(before-result)>.05) || result<70 || Math.abs(width()-66)>.1 ||
                frames.size || dock.value!==view.id) throw Error("Tablet reversal "+[dir,batch,before,result,width()]);
            return result;
          }
          if (Math.abs(turn(false)-turn(true))>.05) throw Error("Batching changed the tablet width");
          // The iPad holds still fit their own label at 40% and 60%.
          // Return through the same coordinates from the opposite side.
          for (const fraction of [.4,.6,1,.6,.4]) {
            const hold = sample("move",left+(right-left)*fraction);
            const x = center(far)+(center(rest)-center(far))*fraction;
            const width = fraction<.5 ? far.width : rest.width;
            if (Math.abs(hold.width-width)>.5 || Math.abs(center(hold)-x)>.6)
              throw Error("Tablet lost the held width or grip "+[dir,fraction,hold.width,center(hold)]);
          }
          // Land on the selected centre before lifting so the real
          // compositor clock isn't running alongside this mock clock.
          sample("move",left);
          sample("up",left);
          if (dock.value!==edit.id || frames.size) throw Error("Tablet release failed to settle");
        } finally {
          plate.destroy();
          glass.destroy();
          dock.destroy();
        }
        for (const [spring,expected] of [[{widthTransition:.2},73],[{widthDuration:0},80]]) {
          dock = mountTabDock(bar,{selection:view.id,adaptive:{container:host,spring}});
          view.dispatchEvent(point("down",right-center(a)));
          view.dispatchEvent(point("move",left-center(a)));
          tick(600);
          view.dispatchEvent(point("move",(left+right)/2-center(a)));
          if (spring.widthTransition) tick(600);
          if (Math.abs(dock.indicator.getBoundingClientRect().width-expected)>.1)
            throw Error("Tablet width setting ignored "+[dir,JSON.stringify(spring),dock.indicator.style.width]);
          view.dispatchEvent(point("cancel",0));
          dock.destroy();
        }
      }
      // A two-slot press strains the travelling rim more than twice
      // as far as a one-slot press. The grip clock and pressure stay
      // the same. Mirror the trip without changing label geometry.
      edit.style.flexBasis = view.style.flexBasis = "80px";
      for (const size of [340,820]) for (const dir of ["ltr","rtl"]) {
        host.style.width = size+"px";
        bar.dir = dir;
        const center = b=>b.left+b.width/2;
        function opening(gap,frames = 0) {
          bar.style.width = 168+gap+"px";
          view.style.marginInlineStart = gap+"px";
          // Give both layouts the same rapid switch. The delay belongs
          // to the relative spring rates, independent of the breakpoint.
          const spring = frames ? {phoneSwitchDuration:157.5,tabletSwitchDuration:157.5} : {};
          dock = mountTabDock(bar,{selection:view.id,adaptive:{container:host,spring}});
          const start = center(view.getBoundingClientRect()), end = center(edit.getBoundingClientRect());
          edit.dispatchEvent(point("down",end-center(a)));
          const motion = dock.indicator.getAnimations()[0];
          motion.pause();
          const ms = frames ? 60 : size===340 ? 64 : 32;
          const count = frames || 1;
          for (let i=1;i<=count;i++) {
            motion.currentTime = ms*i/count;
            tick(ms/count);
          }
          const grip = center(dock.indicator.getBoundingClientRect());
          const rim = center(dock.indicator.firstChild.getBoundingClientRect());
          const trail = Math.sign(end-start)*(grip-rim);
          const progress = (grip-start)/(end-start), lift = dock.lift;
          const travelled = frames ? progress>.68 && progress<.70 : progress>.3 && progress<.4;
          if (dock.value!==view.id || !travelled || !(trail>0 && trail<.5*Math.abs(grip-start)))
            throw Error("Touch switch stalled or committed early "+[size,dir,gap,progress,trail]);
          edit.dispatchEvent(point("cancel",end-center(a)));
          dock.destroy();
          return {trail,progress,lift};
        }
        const one = opening(0), two = opening(80);
        if (two.trail<2*one.trail+2 || Math.abs(one.progress-two.progress)>.001 || Math.abs(one.lift-two.lift)>.001)
          throw Error("Long switch lost its optical trail "+JSON.stringify({size,dir,one,two}));
        const rapid = opening(0,1), stepped = opening(0,6);
        if (rapid.trail<7 || rapid.trail>11 || Math.abs(rapid.trail-stepped.trail)>.05)
          throw Error("Fast rim missed the loaded portion of travel "+JSON.stringify({size,dir,rapid,stepped}));
      }
      view.style.marginInlineStart = "";
      // An app's short and long labels can differ by several times.
      // Check both physical ends, including a hold past the last centre.
      bar.style.width = "218px";
      edit.style.flexBasis = "52px";
      view.style.flexBasis = "158px";
      for (const size of [340,820]) for (const dir of ["ltr","rtl"]) {
        host.style.width = size+"px";
        // Put the short destination four pixels from a viewport edge.
        // A held press must leave space for the subsequent pull.
        bar.style.left = (dir==="ltr" ? 4 : innerWidth-218-4)+"px";
        bar.dir = dir;
        dock = mountTabDock(bar,{selection:view.id,adaptive:{container:host}});
        const layers = tabDockLayers(dock), plate = layers[0];
        const rect = () => dock.indicator.getBoundingClientRect();
        const center = b=>(b.left+b.right)/2;
        const face = dock.indicator.firstChild;
        function checkFill(opacity = 1) {
          const {foreground} = plate.material(box,2,false);
          const {width:w,height:h} = foreground;
          const pixels = foreground.getContext("2d").getImageData(0,Math.floor(h/2),w,1).data;
          let startPixel = w, endPixel = -1;
          // The light plate already has a 10-level green cast. Scale
          // only the expected green marker above that baseline as it fades.
          const threshold = 10+90*opacity;
          for (let x=0;x<w;x++) if (pixels[4*x+1]-pixels[4*x]>threshold) {
            startPixel = Math.min(startPixel,x);
            endPixel = x;
          }
          const outline = face.getBoundingClientRect();
          const bounds = plate.paintBounds(box);
          const edge = x => bounds.x+x*bounds.width/w;
          if (Math.abs(edge(startPixel)-outline.left)>1 || Math.abs(edge(endPixel+1)-outline.right)>1)
            throw Error("Selection split from its lens "+[size,dir,edge(startPixel),edge(endPixel+1),outline.left,outline.right]);
        }
        const short = edit.getBoundingClientRect(), long = view.getBoundingClientRect();
        const from = center(long), to = center(short), side = Math.sign(to-from);
        const send = (type,x,node=view)=>node.dispatchEvent(point(type,x-center(a)));
        const box = bar.getBoundingClientRect();
        function sample(dt) {
          tick(dt);
          const {foreground} = plate.material(box,2,false);
          return {...plate.paintBounds(box),pixels:foreground.width};
        }
        try {
          // The outline follows a different clock from center travel.
          // A fresh press widens both bars even when the controls
          // are mirrored. Signed sweeps belong to continuous drags.
          send("down",to,edit);
          const switchMotion = dock.indicator.getAnimations()[0];
          switchMotion.pause();
          const seek = (ms,dt) => {
            switchMotion.currentTime = Math.min(ms,switchMotion.effect.getTiming().duration);
            sample(dt);
            const rim = face.getBoundingClientRect();
            // Remove the plate's spread so we measure just the rim
            // against the grip, positive toward the new destination.
            const slip = side*(center(rim)-center(rect())-(parseFloat(face.style.translate)||0));
            return {sweep:dock.sweep,height:rim.height,slip};
          };
          const opening = seek(40,40);
          // Compare the early compression at identical slot width.
          seek(100,60);
          const middle = face.getBoundingClientRect();
          const control = tabDockLayers(dock,{switchCompression:0});
          try {
            control[0].material(box,2,false);
            const baseline = face.getBoundingClientRect();
            const ratios = [middle.width/baseline.width,middle.height/baseline.height];
            if (ratios.some(r=>size===340 ? !(r>.98 && r<.995) : Math.abs(1-r)>.001))
              throw Error("Unexpected switch compression "+[size,dir,...ratios]);
          } finally { for (const layer of control) layer.destroy(); }
          const crest = seek(166,66);
          const rimRebound = seek(390,224);
          const comingBack = size===340 ? seek(510,120) : rimRebound;
          const rest = seek(800,size===340 ? 290 : 410);
          if (opening.slip>=-.25 || rimRebound.slip<2 || rimRebound.slip>5 || Math.abs(rest.slip)>.05)
            throw Error("Rim did not trail, pass and return to the grip "+
              JSON.stringify({size,dir,opening,rimRebound,rest}));
          if (opening.sweep<0 || opening.sweep>=crest.sweep || crest.sweep<.35 ||
              comingBack.sweep>=0 || -comingBack.sweep>=crest.sweep || rest.sweep!==0 ||
              dock.compression!==0 || rest.height-crest.height<1 || comingBack.height<=rest.height ||
              dock.value!==view.id || center(edit.getBoundingClientRect())!==to)
            throw Error("Touch switch lost its lift, rebound or fixed target "+
              JSON.stringify({size,dir,opening,crest,comingBack,rest}));
          send("cancel",to,edit);
          for (const animation of dock.indicator.getAnimations()) animation.finish();
          sample(800);
          send("down",from);
          sample(600);
          // Halfway between centres is still on the long label. It must
          // retain its width even after the finger stops. Cross the actual
          // divider by just two pixels and let the outline keep moving.
          send("move",(from+to)/2);
          sample(600);
          if (rect().width!==long.width) throw Error("Long label shrank before the divider");
          send("move",to-side*(short.width/2-2));
          const start = rect().width;
          sample(60);
          const part = rect().width;
          sample(100);
          const half = rect().width;
          if (start!==long.width || !(start>part && part>half && half>short.width) ||
              part<long.width-(long.width-short.width)/4 || dock.value!==view.id)
            throw Error("Unequal drag skipped its intermediate width "+[size,dir,start,part,half]);
          send("move",to);
          if (Math.abs(rect().width-half)>.1) throw Error("Width snapped at the end");
          for (let i=0;i<12;i++) {
            sample(16);
            const r = rect();
            if (side<0 ? r.left<short.left-.1 : r.right>short.right+.1)
              throw Error("A shrinking lens escaped past the end");
          }
          const base = sample(600);
          if (rect().width!==short.width || frames.size) throw Error("Short label did not settle");
          send("move",to+80*side);
          const first = sample(16), stretched = sample(64), held = sample(520);
          if (!(first.width>base.width && stretched.width>first.width && stretched.height<base.height &&
                held.width<stretched.width && side*dock.tension>.8) || frames.size ||
              stretched.x<.99 || stretched.x+stretched.width>innerWidth-.99 ||
              base.pixels!==stretched.pixels || center(edit.getBoundingClientRect())!==to ||
              center(view.getBoundingClientRect())!==from || dock.value!==view.id)
            throw Error("Plate did not yield independently of layout "+[size,dir,first.width,stretched.width,held.width]);
          send("move",to);
          const rebound = sample(60);
          if (rebound.width>=base.width || rebound.height<=base.height)
            throw Error("Unloading did not compress the plate");
          sample(600);
          if (dock.flex || dock.tension || frames.size) throw Error("Unloaded bar kept moving");
          // On the phone the rim gives early. On the tablet most of
          // the displacement comes after the finger clears the tab.
          send("move",to+20*side);
          sample(600);
          const early = side*(center(rect())-to);
          send("move",to+80*side);
          sample(600);
          const late = side*(center(rect())-to);
          if (late-early<1 || (size===340 ? early<3 || early>4.5 : early>.4))
            throw Error("End resistance saturated early "+[size,dir,early,late]);
          send("move",to+20*side);
          sample(600);
          send("up",to+20*side);
          sample(60);
          if (dock.flex>=0) throw Error("Lifting a loaded bar skipped the rebound");
          for (const animation of dock.indicator.getAnimations()) animation.finish();
          sample(600);
          if (dock.value!==edit.id || dock.flex || dock.tension) throw Error("Missed the short tab on release");
          bar.style.setProperty("--gl-tab-selection","#00ff00");
          // Keep letter stems from hiding an edge under test.
          bar.style.color = edit.style.color = view.style.color = "transparent";
          // Begin tracking before the compositor has reached the long tab.
          send("down",from);
          const flight = dock.indicator.getAnimations()[0];
          flight.pause();
          // Invalidation can paint before the first pressure callback.
          // The selection must start on the short tab in that frame.
          flight.currentTime = 0;
          checkFill();
          if (dock.value!==edit.id || Math.abs(center(rect())-to)>.1)
            throw Error("Press skipped the original tab");
          // At 100 ms the tablet lens has almost arrived while the phone
          // lens is still crossing the bar. Neither should have snapped.
          flight.currentTime = 100;
          const progress = (center(rect())-to)/(from-to);
          if (Math.abs(progress-(size===340 ? .593 : .908))>.01)
            throw Error("Unexpected touch switch travel "+[size,dir,progress]);
          flight.currentTime = 18;
          checkFill();
          const visible = rect();
          send("move",from-9*side);
          if (Math.abs(visible.width-rect().width)>.1 || Math.abs(visible.left-rect().left)>.1)
            throw Error("First move dropped the visible lens");
          sample(80);
          if (side*dock.tension>=0) throw Error("Opposite pull kept the old direction");
          reduce(true);
          if (dock.tension || dock.flex || frames.size || face.style.scale || face.style.translate || layers[1].enabled())
            throw Error("Reduced motion retained tension or a stretched face");
          send("cancel",from);
          reduce(false);
          // Release just across the divider. The lens still has most of
          // the long label to cross, but the bar can already contract.
          const landing = to-36*side;
          send("down",to,edit);
          sample(600);
          send("move",landing,edit);
          const expanded = sample(600);
          const zoom = () => layers[1].material(face.getBoundingClientRect(),2,false).magnification-1;
          const raised = zoom();
          const darkRim = () => {
            plate.material(box,2,true);
            return layers[1].material(face.getBoundingClientRect(),2,true).highlight;
          };
          const heldRim = darkRim();
          send("up",landing,edit);
          const glide = dock.indicator.getAnimations()[0];
          glide.pause();
          glide.currentTime = 0;
          // The dark phone loses the contact reflection before the
          // outline contracts. A held lens and the tablet keep it.
          const releasedRim = darkRim();
          if (heldRim!==1 || releasedRim!==(size===340 ? .2 : 1) || Math.abs(zoom()-raised)>.001)
            throw Error("Contact reflection changed magnification "+[size,dir,heldRim,releasedRim]);
          glide.currentTime = 100;
          const returning = sample(100);
          if (dock.value!==view.id || Math.abs(center(rect())-from)<12 ||
              !(returning.width>box.width && returning.width<expanded.width-2) ||
              returning.pixels!==expanded.pixels || center(edit.getBoundingClientRect())!==to)
            throw Error("Backing waited for the travelling lens "+[size,dir,expanded.width,returning.width]);
          // The distance to the destination must never pin the lens at
          // full pressure. The fill taking over from the shader should
          // have the same two edges, even on the inset tablet plate.
          // Sample the 598.5 ms and 332.5 ms springs at 100 ms, then 200 ms.
          const remaining = size===820 ? .67985 : .33725;
          if (!(raised>0 && Math.abs(dock.lift-remaining)<.001 && Math.abs(zoom()/raised-dock.lift)<.01))
            throw Error("Magnification did not follow the release "+[size,dir,zoom(),raised,dock.lift]);
          checkFill(1-remaining**2*(3-2*remaining));
          glide.currentTime = 200;
          const compressed = sample(100);
          if (compressed.width>=box.width || dock.plateLift>=0)
            throw Error("Released bar missed compression");
          const height = long.height-(size===820 ? 8 : 0);
          // The backing can compress while the slower hold is still
          // unloading. Only the optical face may change height.
          if (view.getBoundingClientRect().height!==long.height)
            throw Error("Landing changed the touch target");
          if (size===820) {
            if (!layers[1].enabled() || Math.abs(dock.lift-.26839)>.001 ||
                Math.abs(zoom()/raised-dock.lift)>.01 || face.getBoundingClientRect().height<=height)
              throw Error("Backing compression cut off the held lens");
            checkFill();
          } else if (layers[1].enabled() || Math.abs(face.getBoundingClientRect().height-height)>.1)
            throw Error("Phone landing kept the optical inset raised");
          // Catch the first negative lobe. Neither the backing nor the
          // outline should restart at the nearest resting position.
          const caught = rect();
          send("down",center(caught));
          if (Math.abs(sample(0).width-compressed.width)>.05 || Math.abs(rect().left-caught.left)>.1)
            throw Error("Catching the landing reset the bar");
          const heldAgain = sample(600);
          if (heldAgain.width!==expanded.width || frames.size) throw Error("Second hold did not settle");
          send("up",center(caught));
          for (const animation of dock.indicator.getAnimations()) animation.finish();
          sample(600);
          // At rest the plate draws the inset selection. The inactive
          // DOM face is back at the full size of the hit target.
          const {foreground} = plate.material(box,2,false);
          const column = foreground.getContext("2d").getImageData(Math.floor(foreground.width/2),0,1,foreground.height).data;
          let rows = 0;
          for (let i=0;i<column.length;i+=4) if (column[i+1]-column[i]>100) rows++;
          const inkHeight = rows*plate.paintBounds(box).height/foreground.height;
          if (dock.plateLift || frames.size || dock.value!==view.id || layers[1].enabled() ||
              Math.abs(face.getBoundingClientRect().height-long.height)>.1 || Math.abs(inkHeight-height)>1)
            throw Error("Plate or lens did not settle after release "+[size,dir,inkHeight,height]);
          // Tap, catch the moving lens after most of the tap pressure
          // has gone, then drag and lift within the next two frames.
          send("down",to,edit);
          const tap = dock.indicator.getAnimations()[0];
          tap.pause();
          tap.currentTime = 0;
          sample(0);
          tap.currentTime = 67;
          sample(67);
          send("up",to,edit);
          sample(0);
          tap.currentTime = 141;
          sample(74);
          const grab = center(rect()), before = zoom(), flying = face.getBoundingClientRect();
          const touched = grab>=short.left && grab<short.right ? edit : view;
          send("down",grab,touched);
          sample(0);
          const grabbed = face.getBoundingClientRect();
          if (before<=0 || Math.abs(zoom()-before)>.001 || Math.abs(grabbed.width-flying.width)>.1 ||
              Math.abs(center(grabbed)-center(flying))>.1)
            throw Error("Re-grip lost the travelling lens "+[size,dir,flying.width,grabbed.width]);
          send("move",grab-10*side,touched);
          sample(25);
          const heldFace = face.getBoundingClientRect(), heldZoom = zoom();
          send("up",grab-10*side,touched);
          const second = dock.indicator.getAnimations()[0];
          if (second) { second.pause(); second.currentTime = 0; }
          sample(0);
          const released = face.getBoundingClientRect();
          if (Math.abs(released.width-heldFace.width)>.1 || Math.abs(released.height-heldFace.height)>.1 ||
              Math.abs(zoom()-heldZoom)>.001)
            throw Error("Lens jumped on second release "+[size,dir,heldFace.width,released.width,heldZoom,zoom()]);
          second?.finish();
          sample(800);
          if (dock.lift || dock.compression || layers[1].enabled() || frames.size)
            throw Error("Caught lens kept animating");
        } finally {
          bar.style.removeProperty("--gl-tab-selection");
          bar.style.color = edit.style.color = view.style.color = "";
          for (const layer of layers) layer.destroy();
          dock.destroy();
        }
      }
      dock = null;
    } finally {
      dock?.destroy();
      save?.destroy();
      host.remove();
      delete performance.now;
      window.requestAnimationFrame = request;
      window.cancelAnimationFrame = cancel;
      window.matchMedia = media;
    }
  },src);
}

export async function checkDestinations(page, src) {
  await checkEditorOptions(page,src);
  await checkPressMotion(page,src);
  await checkTabClock(page,src);
  await page.emulateMedia({reducedMotion:"reduce"});
  for (const labels of [["Photo","Batch"],["Page","Grid"],["Edit","Preview"]]) {
    await page.evaluate(async ({src,labels}) => {
      const {mountEditorLayout,mountTabDock,editorLayer} = await import(src);
      const host = document.body.appendChild(document.createElement("div"));
      host.style.cssText = "position:fixed;inset:0 auto auto 0;width:360px;height:580px";
      host.innerHTML = '<nav><div data-gl-section="views" role="tablist" aria-label="Views">' +
        labels.map((name,i) => '<button role="tab" id="t'+i+'" aria-controls="p'+i+'">'+name+'</button>').join("") +
        '</div></nav><section id="p0" class="gl-inspector"><input value="Draft"></section>' +
        '<section id="p1" class="gl-stage">Preview</section>';
      const writing = labels[0] === "Edit", changes = [];
      const layout = mountEditorLayout(host,{writing});
      const root = host.firstChild;
      const dock = mountTabDock(root,{adaptive:{container:host,showTogether:writing},onChange:id => changes.push(id)});
      const marker = dock.indicator, layer = editorLayer(marker);
      const aligned = () => {
        const box = root.querySelector('[aria-selected=true]').getBoundingClientRect();
        const r = marker.getBoundingClientRect();
        return Math.abs(box.left-r.left) < 1 && Math.abs(box.width-r.width) < 1 && r.width >= 44 &&
          box.height >= 44 && root.querySelectorAll('[role=tab][tabindex="0"]').length === 1;
      };
      window.views = {host,root,dock,marker,layer,layout,aligned,changes};
    },{src,labels});
    const first = page.locator("#t0"), second = page.locator("#t1");
    assert(await page.evaluate(() => views.aligned()));
    await first.press("End");
    assert(await page.evaluate(() => views.dock.value === "t1" && views.aligned()));
    await second.evaluate(el => el.hidden = true);
    assert(await second.isHidden());
    assert(await page.evaluate(() => views.dock.value === "t0" && views.aligned() &&
      document.activeElement.id === "t0"),"Focus must follow a hidden tab");
    await second.evaluate(el => el.hidden = false);
    assert(await page.evaluate(() => views.dock.value === "t1" && views.aligned()));
    await page.evaluate(() => {
      const other = document.body.appendChild(document.createElement("button"));
      other.focus();
      document.getElementById("t1").hidden = true;
      views.other = other;
    });
    assert(await page.evaluate(() => views.dock.value === "t0" && document.activeElement === views.other));
    await second.evaluate(el => el.hidden = false);
    await second.evaluate(el => { views.removed = el; el.remove(); });
    assert(await page.evaluate(() => views.dock.value === "t0" && views.aligned() &&
      document.activeElement === views.other),"Removing a selected tab stole focus from another control");
    await page.evaluate(() => {
      views.root.querySelector("[role=tablist]").append(views.removed);
      views.other.remove();
    });
    await first.evaluate(el => el.setAttribute("aria-disabled","true"));
    await second.press("Home");
    await first.evaluate(el => el.click());
    assert.deepEqual(await page.evaluate(() => views.changes),["t1"]);
    await first.evaluate(el => el.removeAttribute("aria-disabled"));
    await page.evaluate(() => views.layer.present({live:true}));
    const a = await first.boundingBox(), b = await second.boundingBox();
    assert(await page.evaluate(() => {
      const {root,marker} = views;
      const radius = node => parseFloat(getComputedStyle(node).borderTopLeftRadius);
      const bar = root.getBoundingClientRect(), pill = marker.getBoundingClientRect();
      return radius(root) === bar.height/2 && radius(marker) === pill.height/2 &&
        radius(root)-radius(marker) === pill.top-bar.top;
    }),"Selection and dock must have concentric corners");
    for (const interrupt of [true,false]) {
      await page.mouse.move(b.x+25,b.y+22);
      await page.mouse.down();
      await page.mouse.move(a.x+25,a.y+22,{steps:3});
      await page.evaluate(() => {
        const {host,root,dock} = views;
        const observer = new MutationObserver(() => {});
        observer.observe(host,{attributes:true,childList:true,subtree:true});
        dock.update({selection:"t1",hiddenSections:[],order:["t0","t1"],minimized:false});
        const writes = observer.takeRecords();
        observer.disconnect();
        if (writes.length || !root.hasAttribute("data-gl-tracking"))
          throw Error("Replaying a dock snapshot interrupted the drag or rewrote the editor");
      });
      if (interrupt) await page.keyboard.press("Escape");
      await page.mouse.up();
      assert.deepEqual(await page.evaluate(() => views.changes),interrupt ? ["t1"] : ["t1","t0"]);
      assert(await page.evaluate(() => views.aligned()));
    }
    if (labels[0] === "Photo") await checkDockMotion(page,first,second,a,b);
    await page.evaluate(() => {
      views.layer.present({live:false});
      views.host.style.width = "700px";
      views.host.style.height = "620px";
    });
    await page.locator(".gl-destinations[data-gl-space=tablet]").waitFor();
    assert(await page.evaluate(() => views.aligned() && views.root.getBoundingClientRect().top === 0));
    await page.evaluate(() => views.host.style.width = "1024px");
    await page.waitForFunction(() => views.root.dataset.glSpace === "wide");
    if (labels[0] === "Edit") {
      assert(await page.locator("nav").isHidden());
      assert(await page.locator("#p0").isVisible() && await page.locator("#p1").isVisible());
      await page.evaluate(() => {
        const field = views.host.querySelector("input");
        field.focus();
        field.setSelectionRange(1,3);
        const observer = new MutationObserver(() => {});
        observer.observe(views.host,{subtree:true,attributeFilter:["hidden"]});
        views.dock.update({selection:"t1"});
        const hidden = observer.takeRecords();
        observer.disconnect();
        if (hidden.length || document.activeElement !== field || views.dock.value !== "t1")
          throw Error("Remembering a destination should leave both writing panels mounted and visible");
      });
      await second.evaluate(el => el.disabled = true);
      assert(await page.locator("#p1").isHidden() && await page.locator("#p0").isVisible());
      await second.evaluate(el => el.disabled = false);
      assert(await page.locator("#p1").isVisible() && await page.locator("#p0").isVisible());
      await page.evaluate(() => {
        views.host.style.width = "360px";
      });
      await page.locator(".gl-destinations[data-gl-space=phone]").waitFor();
      assert.deepEqual(await page.evaluate(() => [views.dock.value,document.activeElement.value,
        document.activeElement.selectionStart,views.aligned()]),["t0","Draft",1,true]);
    }
    await page.evaluate(() => {
      const {host,layer,dock,layout} = views;
      layer.destroy(); dock.destroy(); layout.destroy(); host.remove(); delete window.views;
    });
  }
}

// Let Chromium hold a marked range across both layouts. Ending the
// composition during reflow would append the next syllable as a new edit.
async function checkNoteComposition(page) {
  const session = await page.context().newCDPSession(page);
  const original = page.viewportSize(), note = page.locator("#note");
  const mark = text => session.send("Input.imeSetComposition",{
    text, selectionStart:text.length, selectionEnd:text.length,
  });
  try {
    await page.setViewportSize({width:1024,height:630});
    await page.locator('[data-gl-editor="wide"]').waitFor();
    const initial = await note.inputValue();
    await note.focus();
    await note.evaluate(el => el.setSelectionRange(0,0));
    await mark("shan");
    await page.setViewportSize({width:844,height:172});
    await page.locator('[data-gl-editor="short"]').waitFor();
    await page.waitForFunction(() => {
      const field = document.querySelector("#note"), b = field.getBoundingClientRect();
      return field === document.activeElement && b.height >= 44 &&
        [b.top+3,b.bottom-3].every(y => document.elementFromPoint(b.x+b.width/2,y) === field);
    });
    await mark("shanding");
    assert.equal(await note.inputValue(),"shanding"+initial);
    await page.setViewportSize(original);
    await page.locator('[data-gl-editor="phone"]').waitFor();
    await session.send("Input.insertText",{text:"山顶"});
    assert.equal(await note.inputValue(),"山顶"+initial);
    await note.press("ControlOrMeta+z");
    assert.equal(await note.inputValue(),initial,"One Undo should remove the entire composition");
  } finally {
    await session.detach();
    await page.setViewportSize(original);
  }
}

// Exercise the actual standalone and React examples. A valid decimal
// in the text field is a draft until the paired slider commits.
export async function checkDraftReturn(page, draft, initial, undo) {
  const field = page.getByRole("spinbutton"), range = page.getByRole("slider");
  const original = page.viewportSize();
  await page.setViewportSize({width:1080,height:820});
  await page.locator('[data-gl-editor="wide"]').waitFor();
  await field.fill(draft);
  const checkDraft = async action => {
    assert.deepEqual(await field.evaluate(el=>[el.value,el.selectionStart,el.selectionEnd,el.selectionDirection]),
      [draft,0,2,"backward"],action);
    assert.equal(await range.inputValue(),String(Number(draft)));
    assert(await undo.isDisabled(),action);
  };
  // The editor owns only the unmodified Control or Command shortcut.
  // Simulate IME metadata and a previously handled key independently of
  // the browser's shortcuts. Use normal key presses for both real opens.
  await field.evaluate(el => {
    el.setSelectionRange(0,2,"backward");
    for (const flags of [{isComposing:true}, {keyCode:229}, {repeat:true}, {shiftKey:true},
                         {altKey:true}, {metaKey:true}, {handled:true}]) {
      const key = new KeyboardEvent("keydown",{key:"k",ctrlKey:true,bubbles:true,cancelable:true,...flags});
      if (flags.handled) key.preventDefault();
      el.dispatchEvent(key);
      if (key.defaultPrevented !== !!flags.handled || document.querySelector("dialog[open]"))
        throw Error("Search intercepted another command "+JSON.stringify(flags));
    }
  });
  await checkDraft("ignored shortcuts");
  for (const shortcut of ["Control+k","Meta+k"]) {
    await page.keyboard.press(shortcut);
    await page.getByRole("searchbox").press("Escape");
    assert(await field.evaluate(el => el === document.activeElement),shortcut);
    await checkDraft(shortcut);
  }
  // A hover hint belongs to the pointer. Escape must still reach the
  // focused editor even if the user rests the mouse over a different tool.
  const launch = page.locator(".gl-rail .gl-find"), hint = page.locator(".gl-name");
  await launch.hover();
  await hint.waitFor();
  await page.keyboard.press("Escape");
  assert(await hint.isHidden());
  assert.equal(await field.inputValue(),initial);
  assert.equal(await range.inputValue(),initial);
  assert(await undo.isDisabled());
  // Opening the tool index by mouse or touch must preserve a pending
  // edit just like the shortcut. Dismiss and type without refocusing.
  for (const action of ["click","tap"]) {
    await field.fill(draft);
    await field.evaluate(el => el.setSelectionRange(0,2,"backward"));
    await launch[action]();
    const search = page.getByRole("searchbox");
    assert(await search.evaluate(el => el === document.activeElement),action);
    await search.fill("unmatched");
    await page.keyboard.press("Escape");
    assert(await field.evaluate(el => el === document.activeElement),action);
    await checkDraft(action);
    await page.keyboard.press("2");
    assert.equal(await field.inputValue(),"2"+draft.slice(2));
    await page.keyboard.press("Escape");
    assert.equal(await field.inputValue(),initial);
    assert(await undo.isDisabled());
  }
  await field.fill(draft);
  // A disabled input or inert inspector can blur synchronously. Neither
  // that blur nor keyboard commands inside a disabled group may commit.
  for (const action of ["disabled","inert","aria-disabled"]) {
    await field.focus();
    await field.evaluate(el => el.setSelectionRange(0,2,"backward"));
    if (action==="aria-disabled") {
      await field.evaluate(el=>el.closest(".gl-precision").setAttribute("aria-disabled","true"));
      for (const key of ["ArrowUp","Enter","6"]) await page.keyboard.press(key);
      await field.evaluate(el=>{
        const group = el.closest(".gl-precision");
        group.querySelector("button").click();
        group.removeAttribute("aria-disabled");
      });
    } else {
      await field.evaluate((el,action)=>{
        const owner = action==="disabled" ? el : el.closest(".gl-precision");
        owner[action] = true;
        el.blur();
        owner[action] = false;
      },action);
    }
    await checkDraft(action);
  }
  for (const action of ["escape","disable-grip","resize","commit"]) {
    await field.focus();
    await field.evaluate(el => el.setSelectionRange(0,2,"backward"));
    await range.scrollIntoViewIfNeeded();
    const box = await range.boundingBox();
    await page.mouse.move(box.x+box.width*.65,box.y+box.height/2);
    await page.mouse.down();
    await page.mouse.move(box.x+box.width*.95,box.y+box.height/2);
    const preview = await range.inputValue();
    assert(Number(preview)>Number(draft), "First drag after typing did not preview");
    assert.equal(await field.inputValue(),preview);
    assert(await undo.isDisabled(), "Press committed the draft before release");
    if (action==="escape") await page.keyboard.press("Escape");
    if (action==="disable-grip") await range.evaluate(el=>{ el.disabled = true; el.disabled = false; });
    if (action==="resize") {
      await page.setViewportSize({width:390,height:844});
      await page.locator('[data-gl-editor="phone"]').waitFor();
    }
    await page.mouse.up();
    if (action==="commit") {
      assert.equal(await field.inputValue(),preview);
      await undo.click();
      assert.equal(await field.inputValue(),initial);
      assert(await undo.isDisabled(), "A single drag added two history entries");
    } else {
      await checkDraft(action);
      if (action==="escape") assert(await range.evaluate(el=>document.activeElement===el));
    }
  }
  await page.setViewportSize(original);
}

export async function checkEditorIntegrity(page) {
  await page.emulateMedia({reducedMotion:"reduce"});
  const number = page.getByRole("spinbutton"), reset = page.locator("#type button");
  const undo = page.locator("#undo"), preview = page.locator("#preview"), edit = page.locator("#edit");
  await checkDraftReturn(page,"45.","36",undo);
  // Natural focus can expose the number but leave its error under the footer.
  // With too little space for both, the active field must stay reachable.
  for (const height of [520,322]) {
    await page.setViewportSize({width:390,height});
    await page.locator("#title").focus();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    assert(await number.evaluate(el => document.activeElement === el));
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.type("61");
    await page.keyboard.press("Enter");
    const state = await number.evaluate(async el => {
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const body = el.closest(".gl-body").getBoundingClientRect();
      const visible = node => {
        const box = node.getBoundingClientRect();
        return box.top >= body.top && box.bottom <= body.bottom &&
          document.elementFromPoint(box.x+box.width/2,box.y+box.height/2) === node;
      };
      return {field:visible(el),message:visible(document.querySelector("#type small")),
        focused:document.activeElement === el,invalid:el.getAttribute("aria-invalid"),page:scrollY};
    });
    assert(state.field && state.focused && state.invalid === "true" && !state.page,JSON.stringify(state));
    if (height === 520) assert(state.message,"Title size validation is hidden by the editor footer");
    await page.keyboard.press("Escape");
    assert.equal(await number.inputValue(),"36");
    assert(await undo.isDisabled());
  }
  await page.setViewportSize({width:390,height:844});
  await number.fill("45");
  await reset.click();
  assert.equal(await number.inputValue(),"36");
  assert.equal(await page.getByRole("slider").inputValue(),"36");
  await preview.click();
  assert.equal(await page.locator("article h1").evaluate(el => getComputedStyle(el).fontSize),"36px");
  await edit.click();
  assert(await undo.isDisabled());
  await number.fill("45.");
  await number.evaluate(el => el.setSelectionRange(0,2,"backward"));
  await number.press("Control+k");
  await page.getByRole("searchbox").press("Escape");
  assert.deepEqual(await number.evaluate(el => [el === document.activeElement,el.value,
    el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"45.",0,2,"backward"]);
  assert(await undo.isDisabled());
  await page.locator("#title").focus();
  assert(await undo.isEnabled(),"Leaving the field normally must still commit");
  await reset.click();
  await undo.click();
  assert.equal(await number.inputValue(),"45");
  await undo.click();
  assert(await undo.isDisabled());
  await edit.press("ArrowRight");
  assert(await preview.evaluate(el => document.activeElement === el));
  await page.setViewportSize({width:1280,height:800});
  await edit.waitFor({state:"hidden"});
  assert(await page.locator("#title").evaluate(el => document.activeElement === el),
    "Joining Preview and Edit must restore focus after revealing Title");
  await page.setViewportSize({width:390,height:844});
  await edit.waitFor();
}

// Hold a real decode after the browser finishes reading the file. Replacing
// the photo or cancelling during this gap must keep the previous file out.
export async function checkPhoto(page, switchRenderer) {
  if (page.context().browser().browserType().name() === "chromium") await checkNoteComposition(page);
  const picker = page.locator("#photo"), remove = page.locator("#remove");
  const title = page.locator("#title");
  await title.fill("Private draft");
  await title.evaluate(el => el.setSelectionRange(2,7,"backward"));
  await title.press("Control+k");
  await page.getByRole("searchbox").press("Escape");
  assert.deepEqual(await title.evaluate(el => [el === document.activeElement,el.value,
    el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"Private draft",2,7,"backward"]);
  await title.press("Control+k");
  const search = page.getByRole("searchbox");
  await search.fill("background");
  await search.press("Enter");
  assert(await page.locator("#background").evaluate(el => el === document.activeElement));
  const color = () => page.evaluate(() => {
    const art = document.querySelector("#art");
    return [...art.getContext("2d").getImageData(0,0,1,1).data];
  });
  // A new canvas is already 300 × 150 before the first frame. The landscape
  // and approved photos both paint an opaque backdrop, even in solid mode.
  const painted = () => page.waitForFunction(() => {
    const art = document.querySelector("#art");
    return art.width > 1 && art.getContext("2d").getImageData(0,0,1,1).data[3] === 255;
  });
  await painted();
  const original = await color();
  const png = async fill => {
    const data = await page.evaluate(fill => {
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = 2;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = fill;
      ctx.fillRect(0,0,2,2);
      return canvas.toDataURL().split(",")[1];
    },fill);
    return {name:"photo.png",mimeType:"image/png",buffer:Buffer.from(data,"base64")};
  };
  const red = await png("red"), blue = await png("blue");
  await picker.setInputFiles(red);
  await painted();
  if (switchRenderer) await switchRenderer("WebGL 2");
  assert.deepEqual(await color(),[255,0,0,255]);
  await page.evaluate(() => {
    const decode = HTMLImageElement.prototype.decode;
    HTMLImageElement.prototype.decode = async function() {
      HTMLImageElement.prototype.decode = decode;
      await decode.call(this);
      await new Promise(resolve => window.finishDecode = resolve);
    };
  });
  await picker.setInputFiles(red);
  await page.waitForFunction(() => !!window.finishDecode);
  assert.deepEqual(await color(),[0,0,0,0]);
  assert(await page.locator("#glass").isHidden());
  await picker.setInputFiles(blue);
  await painted();
  await page.evaluate(async () => {
    finishDecode();
    delete window.finishDecode;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  assert.deepEqual(await color(),[0,0,255,255]);
  await remove.click();
  await painted();
  if (switchRenderer) await switchRenderer("Auto");
  assert.deepEqual(await color(),original);
  await picker.setInputFiles({...blue,buffer:Buffer.from("invalid")});
  await page.getByText(/Could not open/).waitFor();
  await painted();
  assert.deepEqual(await color(),original);
  assert.equal(await title.inputValue(),"Private draft");
  assert(await remove.isHidden());
}

// Cache policy belongs to the application. Install a test-only worker in
// an isolated browser context. A waiting upgrade must not take over a draft.
export async function checkEditorPackage(browser, url, assets) {
  const worker = "/demo/editor-worker.mjs", editor = new URL("editor.html",url).href;
  const paths = [...assets.keys()].filter(path => path.includes("/glassloom-") || path.includes("/editor."));
  const install = version => assets.set(worker,Buffer.from(`
    const name = "editor-${version}";
    self.addEventListener("install", e => e.waitUntil(caches.open(name).then(c => c.addAll(${JSON.stringify(paths)}))));
    self.addEventListener("fetch", e => e.respondWith(caches.open(name).then(c => c.match(e.request))));
  `));
  const page = await browser.newPage({viewport:{width:390,height:740}});
  const errors = [];
  page.on("pageerror",e => errors.push(e.message));
  const title = page.locator("#title");
  const draft = "Work in progress";
  const live = () => page.waitForFunction(() => document.querySelector("output").value === "WebGPU" &&
    !document.querySelector("#glass").hidden);
  try {
    await page.addInitScript(() => {
      const request = GPUAdapter.prototype.requestDevice;
      window.devices = [];
      GPUAdapter.prototype.requestDevice = async function(...args) {
        const device = await request.apply(this,args);
        devices.push(device);
        return device;
      };
    });
    await page.goto(editor);
    await live();
    install(1);
    await page.evaluate(async () => {
      await navigator.serviceWorker.register("./editor-worker.mjs");
      await navigator.serviceWorker.ready;
    });
    await page.context().setOffline(true);
    await page.reload();
    await live();
    assert(await page.evaluate(() => !!navigator.serviceWorker.controller));
    const range = page.getByRole("slider"), text = page.locator(".gl-precision input[type=text]");
    for (const interrupted of [true,false]) {
      if (!interrupted) {
        // Start the next drag flush with the top of the scrolling body.
        // A delayed reveal on focus would move the track under the pointer.
        await page.setViewportSize({width:390,height:368});
        await range.evaluate(el => {
          el.blur();
          const body = el.closest(".gl-body");
          body.scrollTop += el.getBoundingClientRect().top - body.getBoundingClientRect().top;
          if (Math.abs(el.getBoundingClientRect().top-body.getBoundingClientRect().top)>1)
            throw Error("Slider did not reach the scroll edge");
        });
      }
      const {x,y,width} = await range.boundingBox();
      await page.mouse.move(x+width*.4,y+20);
      await page.mouse.down();
      if (!interrupted) {
        await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
        assert.equal((await range.boundingBox()).y,y);
      }
      await page.mouse.move(x+width*.8,y+20,{steps:4});
      assert.notEqual(await text.inputValue(),"36");
      if (interrupted) await page.keyboard.press("Escape");
      await page.mouse.up();
      if (!interrupted) await page.locator("#undo").click();
      assert.equal(await text.inputValue(),"36");
      assert(await page.locator("#undo").isDisabled());
    }
    await page.setViewportSize({width:390,height:740});
    await checkPhoto(page);
    await page.locator("#lens").check();
    await title.fill(draft);
    await page.locator("#preview").click();
    assert.equal(await page.locator("article h1").innerText(),draft);
    await page.locator("#edit").click();
    await title.focus();
    await title.evaluate(el => el.setSelectionRange(2,6));
    await page.context().setOffline(false);
    install(2);
    const registration = await page.evaluateHandle(async () => {
      const owner = navigator.serviceWorker.controller;
      const app = await navigator.serviceWorker.ready;
      await app.update();
      return {app,owner};
    });
    // Poll the actual worker state. update() can finish while the new
    // worker is still filling its cache and needs the network.
    await page.waitForFunction(({app}) => app.waiting?.state === "installed",registration);
    // A freeze without navigation must release the device, even when a
    // waiting update and an offline draft share the current application.
    await page.context().setOffline(true);
    await page.evaluate(() => {
      document.dispatchEvent(new Event("freeze"));
      if (document.querySelector("[data-gl-live]") ||
          [...document.querySelectorAll("#art,#glass")].some(el => el.width !== 1 || el.height !== 1))
        throw Error("Frozen editor retained a live layer or full-sized canvas");
      devices[0].lost.then(() => window.released = true);
    });
    await page.waitForFunction(() => window.released);
    await page.evaluate(() => document.dispatchEvent(new Event("resume")));
    await live();
    assert.deepEqual(await title.evaluate(el => [el.value,el.selectionStart,el.selectionEnd,el === document.activeElement]),
      [draft,2,6,true]);
    assert(await page.locator("#lens").isChecked());
    assert(await registration.evaluate(({app,owner}) => app.waiting?.state === "installed" &&
      app.active === owner && navigator.serviceWorker.controller === owner));
    // A normal suspension must not consume the one device-loss recovery.
    await page.evaluate(() => devices[1].destroy());
    await page.waitForFunction(() => devices.length === 3);
    await live();
    await page.evaluate(() => devices[2].destroy());
    await page.waitForFunction(() => document.querySelector("output").value === "Solid");
    assert.deepEqual(await title.evaluate(el => [el.value,el.selectionStart,el.selectionEnd,el === document.activeElement]),
      [draft,2,6,true]);
    await page.locator("#preview").click();
    assert.equal(await page.locator("article h1").innerText(),draft);
    assert.deepEqual(errors,[]);
  } finally {
    assets.delete(worker);
    await page.close();
  }
  const bad = await browser.newPage({viewport:{width:390,height:740}});
  try {
    let fail;
    const held = new Promise(resolve => fail = resolve);
    await bad.route("**/*.wgsl",async route => {
      await held;
      await route.fulfill({contentType:"text/plain",body:"stale shader"});
    },{times:1});
    await bad.goto(editor);
    await bad.locator("#title").fill(draft);
    fail();
    await bad.waitForFunction(() => document.querySelector("output").title.includes("shader"));
    await bad.locator("#preview").click();
    assert.equal(await bad.locator("article h1").innerText(),draft);
    assert(await bad.locator("#glass").isHidden());
    await bad.locator("#edit").click();
    await bad.getByRole("button",{name:"Retry glass"}).press("Enter");
    await bad.locator("#glass").waitFor({state:"visible"});
    assert.equal(await bad.locator("#title").inputValue(),draft);
    assert(await bad.locator("#solid").evaluate(el => el === document.activeElement));
  } finally { await bad.close(); }
}
