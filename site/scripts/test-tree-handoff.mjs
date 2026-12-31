// Compare a packaged tree in ordinary DOM and nested shadow roots.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass an extracted Web package or Web build directory");
const versions = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(versions.length,1);
const root = join(folder,versions[0]);

async function setup({mode,dir,scale=1,zoom=false,scenario}) {
  const {mountTree} = await import("/collections.mjs");
  window.test?.destroy();
  const host = document.body.appendChild(document.createElement("section"));
  const scope = mode==="light" ? host : host.attachShadow({mode});
  scope.innerHTML = '<style></style><div><main></main></div><input aria-label="Rename">';
  scope.querySelector("style").textContent = window.css;
  const tree = scope.querySelector("main"), field = scope.querySelector("input");
  tree.dir = dir;
  tree.style.cssText = "height:160px;width:260px;box-sizing:content-box;border:4px solid;scrollbar-width:none";
  tree.parentElement.style.cssText = "transform-origin:top left;" +
    (zoom?"zoom:"+scale:"transform:scale(.85,"+scale+")");
  const items = Array.from({length:128},(_,i)=>({id:"r"+i,name:"Folder "+i}));
  const sections = items=>[{id:"notes",name:"Notes",items}];
  const changes = [];
  const active = ()=>tree.getRootNode().activeElement;
  const controller = mountTree(tree,{sections:sections(items),onChange({selection}) {
    changes.push(selection);
    if (scenario==="touch" || scenario==="click" || scenario==="keyboard") field.focus();
  }});
  const row = id=>tree.querySelector('[data-key="'+id+'"]');
  const key = key=>active().dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
  tree.focus({preventScroll:true});
  const second = row("r1");
  window.test = {
    destroy(){ controller.destroy(); host.remove(); },
    point() {
      const r = second.getBoundingClientRect();
      return [r.left+r.width/2,r.top+r.height/2];
    },
    state() {
      return {selection:controller.value.selection,changes,text:field.value,
        focused:active()===field?"editor":active()?.dataset.key,
        selected:[...tree.querySelectorAll('[aria-selected="true"]')].map(el=>el.dataset.key),
        stops:[...tree.querySelectorAll('[tabindex="0"]')].map(el=>el.dataset.key)};
    },
    measure() {
      const moves = [];
      let outside = 0, endGap, retained, reads = 0;
      const style = window.getComputedStyle;
      window.getComputedStyle = (...args)=>{ if (args[0]===tree) reads++; return style(...args); };
      try { for (let i=0;i<100;i++) key("z"); }
      finally { window.getComputedStyle = style; }
      function sample(id) {
        assertCursor(id);
        const area = tree.getBoundingClientRect(), box = active().getBoundingClientRect();
        const top = area.top + tree.clientTop*scale, bottom = top+tree.clientHeight*scale;
        outside = Math.max(outside, (top-box.top)/scale, (box.bottom-bottom)/scale);
        moves.push(tree.scrollTop);
        return (bottom-box.bottom)/scale;
      }
      function assertCursor(id) {
        if (active()!==row(id) || controller.value.selection!==id ||
            tree.querySelectorAll('[aria-selected="true"],[tabindex="0"]').length!==1)
          throw Error("Lost cursor at "+id);
      }
      key("End");
      endGap = sample("r127");
      key("Home");
      sample("r0");
      for (let i=1;i<=10;i++) { key("ArrowDown"); sample("r"+i); }
      const focused = active();
      controller.update(sections(items.toReversed()));
      retained = active()===focused;
      sample("r10");
      tree.scrollTop = 80;
      controller.update(sections(items.toReversed()));
      const manual = tree.scrollTop;
      controller.update(sections(items.filter(item=>item.id!=="r10")));
      sample("r0");
      controller.update(sections(items.slice(0,2)));
      return {outside:+outside.toFixed(3),endGap:+endGap.toFixed(3),retained,manual,reads,
        inset:tree.hasAttribute("data-gl-tree-inset"),page:scrollY,steps:moves.length,changes:changes.length};
    },
  };
  if (scenario==="vetoKey") tree.addEventListener("keydown",e=>e.preventDefault(),true);
  if (scenario==="transfer") tree.addEventListener("keydown",()=>field.focus(),{capture:true,once:true});
  if (scenario==="vetoClick") tree.addEventListener("click",e=>e.preventDefault(),true);
  if (scenario==="lockKey" || scenario==="lockClick") host.setAttribute("aria-disabled","true");
  if (scenario==="reinsert") {
    controller.update(sections(items.slice(2).concat(items[0])),{selection:"r0"});
    controller.update(sections(items));
    tree.append(second);
    second.click();
  }
  if (["click","lockClick","vetoClick"].includes(scenario)) second.click();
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
    function record(params,state,pass) {
      const row = {module:versions[0],engine:engine.name(),version:browser.version(),...params,...state,pass};
      console.log(JSON.stringify(row));
      if (!baseline) assert(pass,JSON.stringify(row));
    }
    for (const mode of ["light","open","closed"]) for (const dir of ["ltr","rtl"]) {
      for (const key of ["Enter","Space","ArrowDown"]) {
        const params = {mode,dir,scenario:"repeat",key};
        await page.evaluate(setup,params);
        for (let i=0;i<4;i++) await page.keyboard.down(key);
        await page.keyboard.up(key);
        await page.keyboard.press(key);
        const state = await page.evaluate(()=>test.state());
        const expected = key==="ArrowDown" ? ["r1","r2","r3","r4","r5"] : ["r0","r0"];
        record(params,state,state.changes.join()===expected.join() && state.focused===expected.at(-1));
      }
      for (const [scale,zoom=false] of [[1],[.75],[1.5],[2],[.75,true],[1.25,true],[2,true]]) {
        const params = {mode,dir,scale,zoom,scenario:"reveal"};
        await page.evaluate(setup,params);
        const state = await page.evaluate(()=>test.measure());
        const {outside,endGap,retained,manual,inset,page:scroll,steps,changes} = state;
        const tolerance = zoom?1.5:.1;
        record(params,state,outside<=tolerance && Math.abs(endGap-10)<=tolerance && retained &&
          Math.abs(manual-80)<=tolerance && !inset && !scroll && steps===14 && changes===12);
        if (!baseline) assert.equal(state.reads,0,"Unrelated keys should not read tree direction");
      }
      for (const scenario of ["touch","click","keyboard","transfer","vetoKey","vetoClick","lockKey","lockClick","reinsert"]) {
        const params = {mode,dir,scenario};
        await page.evaluate(setup,params);
        if (["keyboard","transfer","vetoKey","lockKey"].includes(scenario)) await page.keyboard.press("ArrowDown");
        if (scenario==="touch") await page.touchscreen.tap(...await page.evaluate(()=>test.point()));
        const choose = ["touch","click","keyboard"].includes(scenario), editor = choose || scenario==="transfer";
        if (editor) await page.keyboard.type("Q");
        const state = await page.evaluate(()=>test.state());
        const expected = choose?"r1":"r0";
        record(params,state,state.selection===expected && state.focused===(editor?"editor":"r0") &&
          state.text===(editor?"Q":"") && state.stops.join()===expected && state.selected.join()===expected &&
          state.changes.join()===(choose?"r1":""));
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
