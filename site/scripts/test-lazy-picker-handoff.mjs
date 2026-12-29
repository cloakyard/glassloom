// Keep selection and aria-activedescendant together during virtualized list updates.
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass a Web build or extracted package directory");
const modules = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
const root = join(folder,modules[0]);

async function setup({mode,dir,axis,scenario}) {
  const {mountLazyPicker} = await import("/index.mjs");
  window.test?.destroy();
  const host = document.body.appendChild(document.createElement("section"));
  const scope = mode==="light" ? host : host.attachShadow({mode});
  scope.innerHTML = '<style></style><div><main></main></div><input aria-label="Rename">';
  scope.querySelector("style").textContent = window.css;
  const box = scope.querySelector("main"), field = scope.querySelector("input");
  box.dir = dir;
  box.style.cssText = "width:160px;height:160px;scrollbar-width:none";
  box.parentElement.style.cssText = "transform-origin:top left;transform:scale(.75,1.25);height:212px";
  const items = Array.from({length:10000},(_,i)=>({id:"r"+i}));
  const changes = [], errors = [];
  let armed = false, result, destroyed = false, reads, prevented;
  const picker = mountLazyPicker(box,{items,axis,lanes:3,cellWidth:48,cellHeight:48,
    create(item) {
      const node = document.createElement("div");
      node.appendChild(document.createElement("span")).textContent = item.id;
      if (scenario==="lockedEnd" && item.id==="r9999") node.setAttribute("aria-disabled","true");
      return node;
    },
    onRangeChange() {
      if (!armed) return;
      armed = false;
      if (scenario==="truncate") picker.update(items.slice(0,8));
      if (scenario==="supersede") picker.select("r2");
      if (scenario==="unmount") { picker.destroy(); destroyed = true; }
    },
    onChange(id) {
      changes.push(id);
      if (scenario==="rename") field.focus();
    },
  });
  const cell = picker.reader.get("r1"), target = cell.firstElementChild;
  const active = ()=>box.getRootNode().activeElement;
  const error = event=>{ errors.push(event.message); event.preventDefault(); };
  window.addEventListener("error",error);
  if (scenario==="focusRedirect") box.addEventListener("focus",()=>field.focus(),{once:true});
  else box.focus({preventScroll:true});
  const key = (key,details={})=>box.dispatchEvent(new KeyboardEvent("keydown",
    {key,bubbles:true,cancelable:true,...details}));
  const rect = cell.getBoundingClientRect();
  const point = [rect.left+rect.width/2,rect.top+rect.height/2];
  function press(type) {
    target.dispatchEvent(new PointerEvent("pointer"+type,{bubbles:true,composed:true,cancelable:true,
      pointerType:"touch",pointerId:7,isPrimary:true,button:0,buttons:type==="up"?0:1,
      clientX:point[0],clientY:point[1]}));
  }
  if (["truncate","supersede","unmount"].includes(scenario)) {
    armed = true;
    result = picker.select("r9999");
  }
  if (scenario==="orphan") {
    picker.update(items.slice(0,1));
    box.firstElementChild.append(cell);
    target.click();
  }
  if (scenario==="redirect") box.addEventListener("keydown",()=>field.focus(),true);
  if (scenario==="vetoKey") box.addEventListener("keydown",e=>e.preventDefault(),true);
  if (scenario==="vetoClick") box.addEventListener("click",e=>e.preventDefault(),true);
  if (scenario==="locked") {
    host.setAttribute("aria-disabled","true");
    box.addEventListener("keydown",event=>{ prevented = event.defaultPrevented; },{once:true});
  }
  if (scenario==="unavailable") cell.setAttribute("aria-disabled","true");
  if (scenario==="composition") key("End",{isComposing:true});
  if (scenario==="composing") {
    box.dispatchEvent(new CompositionEvent("compositionstart"));
    key("End");
    box.dispatchEvent(new CompositionEvent("compositionend"));
  }
  if (scenario==="unfocused") { box.blur(); key("End"); }
  if (scenario==="process") key("End",{keyCode:229});
  if (["focusRedirect","vetoClick","unavailable"].includes(scenario)) target.click();
  if (scenario==="interrupt") {
    press("down");
    if (!cell.hasAttribute("data-gl-pressed")) throw Error("Missing held cell");
    field.focus();
    press("up");
    target.dispatchEvent(new MouseEvent("click",{bubbles:true,cancelable:true,detail:1}));
  }
  if (scenario==="page") {
    const matches = box.matches;
    reads = 0;
    box.matches = selector=>{
      if (selector===":dir(rtl)") reads++;
      return matches.call(box,selector);
    };
    try { for (let i=0;i<100;i++) key("z"); }
    finally { delete box.matches; }
    key(dir==="rtl"?"ArrowLeft":"ArrowRight");
    key("ArrowDown");
    key("End");
    key("Home");
    key("PageDown");
  }
  window.test = {
    destroy() { window.removeEventListener("error",error); picker.destroy(); host.remove(); },
    state() {
      const selected = picker.selection;
      const node = picker.reader.get(selected);
      const r = node?.getBoundingClientRect(), viewport = box.getBoundingClientRect();
      const visible = !!r && r.left>=viewport.left-.01 && r.top>=viewport.top-.01 &&
        r.right<=viewport.right+.01 && r.bottom<=viewport.bottom+.01;
      const options = [...box.querySelectorAll('[aria-selected="true"]')];
      return {selected,changes,result,errors,visible,destroyed,reads,prevented,
        offset:scenario==="locked" ? Math.abs(box.scrollLeft)+Math.abs(box.scrollTop) : undefined,
        active:active()===field?"editor":active()===box?"list":
          document.activeElement===document.body?"body":"other",text:field.value,
        pressed:!!box.querySelector("[data-gl-pressed]"),
        aria:destroyed ? !box.hasAttribute("aria-activedescendant") && !box.hasAttribute("role") &&
          !box.hasAttribute("tabindex") && !box.hasAttribute("aria-orientation") :
          !!node && options.length===1 && options[0]===node &&
          node.id===box.getAttribute("aria-activedescendant") && node.textContent===selected};
    },
  };
  return point;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({hasTouch:true,viewport:{width:600,height:820},deviceScaleFactor:2});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"}) :
        route.fulfill({path:join(root,path)});
    });
    await page.goto("http://localhost/");
    await page.evaluate(css=>{window.css=css;},await readFile(join(root,"layout.css"),"utf8"));
    for (const mode of ["light","open","closed"]) for (const dir of ["ltr","rtl"]) {
      for (const axis of ["vertical","horizontal"]) for (const scenario of [
        "truncate","supersede","unmount","orphan","redirect","focusRedirect","interrupt",
        "vetoKey","vetoClick","locked","unavailable","composition","process","rename","page",
        "lockedEnd","unfocused","composing"]) {
        const params = {mode,dir,axis,scenario};
        const point = await page.evaluate(setup,params);
        if (["redirect","vetoKey","locked","lockedEnd"].includes(scenario)) await page.keyboard.press("End");
        // Teardown must remove picker semantics synchronously. Browsers can
        // defer focus fixup after tabindex removal until the next paint.
        const unmount = scenario==="unmount";
        if (unmount && !baseline) {
          const immediate = await page.evaluate(()=>test.state());
          assert(immediate.destroyed && immediate.aria && !immediate.pressed, JSON.stringify(immediate));
        }
        // Native End scrolling can also follow the list's keydown handler.
        if (scenario==="locked" || unmount) await page.evaluate(()=>
          new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
        if (scenario==="rename") await page.touchscreen.tap(...point);
        const editor = ["redirect","focusRedirect","interrupt","rename"].includes(scenario);
        if (editor) await page.keyboard.type("Q");
        const state = await page.evaluate(()=>test.state());
        const changes = {page:[axis==="vertical"?"r1":"r3","r4","r9999","r0","r6"],
          rename:["r1"],supersede:["r2"]}[scenario] ?? [];
        const expectedFocus = editor ? "editor" : (unmount || scenario==="unfocused") ? "body" : "list";
        const pass = state.selected===(changes.at(-1)??"r0") && state.changes.join()===changes.join() &&
          !state.errors.length && !state.pressed && state.aria && (unmount || state.visible) &&
          (scenario!=="locked" || state.prevented && state.offset===0) &&
          (!["truncate","supersede","unmount"].includes(scenario) || state.result===false) &&
          state.active===expectedFocus &&
          state.text===(editor?"Q":"");
        const row = {module:modules[0],engine:engine.name(),version:browser.version(),...params,...state,pass};
        console.log(JSON.stringify(row));
        if (!baseline) assert(pass,JSON.stringify(row));
        if (!baseline && scenario==="page") assert.equal(state.reads,0,"Unexpected direction queries");
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
