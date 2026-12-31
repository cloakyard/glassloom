// Pass an extracted Web archive or the output folder from ports/web/build.mjs.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Expected a Web package");
const versions = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(versions.length,1);

async function setup({mode,rtl}) {
  const {mountTabDock,mountTabSearch} = await import("/index.mjs");
  document.documentElement.dir = rtl ? "rtl" : "ltr";
  const host = document.querySelector("article");
  let tree = mode==="light" ? host : host.attachShadow({mode:mode==="nested"?"closed":mode});
  if (mode==="nested") {
    const sibling = tree.appendChild(document.createElement("div"));
    sibling.style.cssText = "position:fixed;top:100px;left:0;right:0;height:100px";
    tree = tree.appendChild(document.createElement("div")).attachShadow({mode:"open"});
  }
  tree.innerHTML = `<style>main{position:fixed;bottom:12px;inset-inline:0}</style>
    <section id="places">Places</section><section id="saved">Saved</section>
    <div style="position:fixed;top:300px;left:0;right:0;height:100px"></div>
    <main>
      <div data-gl-tab-rail><nav class="gl-destinations">
        <div data-gl-section="places" role="tablist" aria-label="Library">
          <button type="button" id="map" role="tab" aria-controls="places">Map</button>
          <button type="button" id="trips" role="tab" aria-controls="saved">Trips</button>
        </div>
      </nav></div>
      <div data-gl-search-field>
        <button type="button" id="find"><span>Search</span></button>
        <input id="term" type="search" aria-label="Search places" inert>
      </div>
      <button type="button" id="back" data-gl-search-back inert><span>Back</span></button>
      <button type="button" id="close" data-gl-search-close inert><span>Close</span></button>
    </main>`;
  await Promise.all(["layout","editor"].map(name=>new Promise((resolve,reject)=>{
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "/"+name+".css";
    link.onload = resolve;
    link.onerror = reject;
    tree.append(link);
  })));
  const get = selector=>tree.querySelector(selector);
  const root = get("main"), bar = get("nav"), term = get("#term");
  const changes = [], destinations = [];
  let losses = 0;
  term.addEventListener("blur",()=>losses++);
  const dock = mountTabDock(bar,{selection:"trips",adaptive:{container:root,breakpoints:{shortHeight:1}},
    onChange:key=>destinations.push(key)});
  const view = mountTabSearch(root,dock,{activation:"focus",wideClose:true,onChange:stage=>changes.push(stage)});
  window.test = {
    view, term, focus:selector=>get(selector).focus(),
    interruptPen(selector) {
      // The barrel press and its release arrived in one hardware packet.
      // An exposed Close button cannot dismiss the active draft on lift.
      const [clientX,clientY] = window.test.center(selector);
      const init = {clientX,clientY,pointerId:18,pointerType:"pen",isPrimary:true,
        bubbles:true,cancelable:true,composed:true};
      const button = get(selector);
      button.dispatchEvent(new PointerEvent("pointerdown",{...init,buttons:1}));
      const move = new PointerEvent("pointermove",{...init,buttons:1});
      Object.defineProperty(move,"getCoalescedEvents",{value:()=>[
        {...init,timeStamp:move.timeStamp,buttons:3},move]});
      button.dispatchEvent(move);
      button.dispatchEvent(new PointerEvent("pointerup",init));
      return button.dispatchEvent(new MouseEvent("click",{...init,detail:1}));
    },
    center:selector=>{
      const {x,y,width,height} = get(selector).getBoundingClientRect();
      return [x+width/2,y+height/2];
    },
    state:()=>({stage:view.stage,focused:root.getRootNode().activeElement?.id,
      hidden:bar.inert,losses,changes,destinations,query:term.value}),
  };
}

async function run(engine) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:1180},hasTouch:true});
    const client = engine===chromium && await page.context().newCDPSession(page);
    async function focusedAX() {
      if (!client) return;
      const {nodes} = await client.send("Accessibility.getFullAXTree");
      const focused = nodes.find(node=>!node.ignored && node.role.value!=="RootWebArea" &&
        node.properties?.some(p=>p.name==="focused" && p.value.value));
      if (!focused) return null;
      return [focused.role.value,focused.name.value,
        focused.properties.find(p=>p.name==="selected")?.value.value ?? focused.value?.value];
    }
    page.setDefaultTimeout(5000);
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:
        '<!doctype html><article></article><input id="outside" style="position:fixed;top:510px;left:100px">'})
        : route.fulfill({path:join(folder,versions[0],path)});
    });
    const key = name=>page.keyboard.press(name);
    const read = ()=>page.evaluate(()=>test.state());
    const focus = selector=>page.evaluate(s=>test.focus(s),selector);
    const center = selector=>page.evaluate(s=>test.center(s),selector);
    async function interruptPen(selector) {
      if (baseline) return;
      const before = await read();
      assert.equal(await page.evaluate(s=>test.interruptPen(s),selector),false);
      assert.deepEqual(await read(),before);
    }
    const settle = ()=>page.waitForFunction(()=>test.view.progress===Number(test.view.stage!=="tabs") &&
      test.view.editing===Number(test.view.stage==="editing"));
    for (const reduced of [true,false]) for (const mode of ["light","open","closed","nested"]) {
      await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
      await page.goto("http://localhost/");
      await page.evaluate(setup,{mode,rtl:reduced});
      await focus("#find");
      await interruptPen("#find");
      await key("Enter");
      await settle();
      await page.keyboard.type("Lake");
      const start = await read();
      assert.deepEqual(start,{stage:"editing",focused:"term",hidden:true,losses:0,changes:["editing"],
        destinations:[],query:"Lake"});
      await page.touchscreen.tap(...await center("#term"));
      const touch = await read();
      await page.mouse.click(...await center("#term"));
      const mouse = await read();
      await settle();
      const fieldAX = await focusedAX();
      await interruptPen("#close");
      await page.touchscreen.tap(...await center("#close"));
      const close = await read();
      const result = {module:versions[0],engine:engine.name(),version:browser.version(),reduced,mode,
        touch:touch.changes,mouse:mouse.changes,blurs:mouse.losses,close:close.changes,fieldAX};
      if (baseline) {
        console.log(JSON.stringify(result));
        continue;
      }
      if (client) assert.deepEqual(fieldAX,["searchbox","Search places","Lake"]);
      assert.deepEqual(touch,start);
      assert.deepEqual(mouse,start);
      assert.deepEqual(close.changes,["editing","tabs"]);
      assert.equal(close.query,"Lake");
      await settle();
      for (const y of [350,...(mode==="nested"?[150]:[])]) {
        await page.evaluate(()=>test.view.focus());
        await settle();
        await page.touchscreen.tap(120,y);
        await settle();
        const exit = await read();
        assert.deepEqual([exit.stage,exit.hidden,exit.query],["selected",false,"Lake"]);
      }
      // A host can dismiss Search after focus has moved to a visible tab.
      await focus("#trips");
      await page.evaluate(()=>test.view.close());
      await settle();
      const retained = await read();
      assert.deepEqual([retained.stage,retained.focused,retained.query],["tabs","trips","Lake"]);
      await page.evaluate(()=>test.view.focus());
      await page.locator("#outside").click();
      await settle();
      assert.equal((await read()).stage,"selected");
      await page.evaluate(()=>test.view.close());
      await settle();
      assert.equal(await page.evaluate(()=>document.activeElement.id),"outside");
      // A window or script can blur the field before another element
      // takes focus. Keep the query active until a new owner is known.
      await page.evaluate(()=>{ test.view.focus(); test.term.blur(); });
      await settle();
      assert.equal((await read()).stage,"editing");
      await focus("#term");
      assert.equal((await read()).focused,"term");
      // A controller dismissal after plain blur has no outside owner.
      // Return keyboard focus to Search, including inside a shadow tree.
      await page.evaluate(()=>{ test.term.blur(); test.view.close(); });
      await settle();
      const closed = await read();
      assert.deepEqual([closed.stage,closed.focused,closed.query],["tabs","find","Lake"]);
      await page.evaluate(()=>test.view.focus());
      await settle();
      await page.evaluate(()=>test.term.blur());
      await page.locator("#outside").focus();
      await settle();
      const moved = await read();
      assert.deepEqual([moved.stage,moved.hidden,moved.changes.slice(-2),moved.query],
        ["selected",false,["editing","selected"],"Lake"]);
      assert.equal(await page.evaluate(()=>document.activeElement.id),"outside");
      await focus("#trips");
      await key(reduced?"ArrowRight":"ArrowLeft");
      const done = await read();
      assert.deepEqual([done.stage,done.focused,done.destinations,done.query],["tabs","map",["map"],"Lake"]);
      const tabAX = await focusedAX();
      if (client) assert.deepEqual(tabAX,["tab","Map",true]);
      // The next arrow can arrive while Escape is still folding Search.
      await page.evaluate(()=>test.view.focus());
      await page.locator("#outside").focus();
      await settle();
      await focus("#map");
      assert.equal((await read()).focused,"map");
      await key("Escape");
      await key(reduced?"ArrowLeft":"ArrowRight");
      const escaped = await read();
      assert.deepEqual([escaped.stage,escaped.focused,escaped.destinations,escaped.query],
        ["tabs","trips",["map","trips"],"Lake"]);
      // The host owns visibility outside the field's shadow tree. A
      // shortcut cannot reopen a hidden editor. Interrupting a Space
      // hold on Close must restore the row without activating Close.
      const hide = hidden=>page.evaluate(hidden=>document.querySelector("article").hidden=hidden,hidden);
      await hide(true);
      await page.evaluate(()=>test.view.focus());
      assert.equal((await read()).stage,"tabs");
      await hide(false);
      for (const owner of ["term","close"]) {
        await page.evaluate(()=>test.view.focus());
        if (owner==="close") {
          await focus("#close");
          await page.keyboard.down("Space");
        }
        assert.equal((await read()).focused,owner);
        await hide(true);
        await page.waitForFunction(()=>!test.state().focused);
        if (owner==="close") await page.keyboard.up("Space");
        await hide(false);
        await settle();
        const restored = await read();
        assert.deepEqual([restored.stage,restored.hidden,restored.query],["selected",false,"Lake"]);
      }
      // No further focusout is guaranteed when the host revokes a
      // blurred field or swaps the active input out of the document.
      for (const attr of ["hidden","inert","aria-disabled"]) {
        await page.evaluate(()=>{ test.view.focus(); test.term.blur(); });
        if (attr==="hidden") await settle();
        await page.evaluate(attr=>document.querySelector("article").setAttribute(attr,"true"),attr);
        assert.equal((await read()).stage,"selected",engine.name()+" "+mode+" "+attr);
        await page.evaluate(attr=>document.querySelector("article").removeAttribute(attr),attr);
        await settle();
        const restored = await read();
        assert.deepEqual([restored.hidden,restored.query,restored.changes.slice(-2)],
          [false,"Lake",["editing","selected"]]);
      }
      await page.evaluate(()=>{ test.view.focus(); test.term.blur(); });
      assert.equal((await read()).stage,"editing");
      await page.evaluate(()=>test.term.disabled=true);
      assert.equal((await read()).stage,"selected");
      await page.evaluate(()=>{
        test.term.disabled=false;
        test.view.focus();
        test.term.replaceWith(test.term.cloneNode());
        document.querySelector("#outside").focus();
      });
      await page.evaluate(()=>test.view.focus());
      await settle();
      const replaced = await read();
      assert.deepEqual([replaced.stage,replaced.hidden,replaced.destinations],["selected",false,["map","trips"]]);
      assert.equal(await page.evaluate(()=>document.activeElement.id),"outside");
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(JSON.stringify({...result,tabAX,returned:done.focused,destinations:done.destinations}));
    }
  } finally { await browser.close(); }
}
for (const engine of [chromium,firefox,webkit]) await run(engine);
