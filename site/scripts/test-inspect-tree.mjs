import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,rm,symlink,writeFile} from "node:fs/promises";
import {basename,join,relative} from "node:path";
import {after,before,test} from "node:test";
import {fileURLToPath,pathToFileURL} from "node:url";
import {chromium} from "playwright";
import {checkState,diagnoseHit,inspectTree,preflightInput,targetHandle,traceBounds,verifyTargets} from "./inspect/tree.mjs";
import {motionReport} from "./inspect/motion.mjs";
import {renderInspection} from "./view-inspection.mjs";

let browser;
before(async ()=>{ browser = await chromium.launch(); });
after(async ()=>{ await browser?.close(); });

async function fixture(t,body) {
  const page = await browser.newPage({viewport:{width:390,height:520},deviceScaleFactor:2});
  t.after(()=>page.close());
  await page.setContent('<!doctype html><style>body{margin:0}</style><body>'+body);
  return page;
}

test("fixture tree includes hidden descendants, native and ARIA states without host content",async t=>{
  const page = await fixture(t,`
    <main aria-label="private-title">
      <section id="private-panel" class="private-class">
        <input type="search" id="coast-query" value="private-value" placeholder="private-placeholder">
        <input type="range" id="volume" value="74">
        <input type="checkbox" role="switch" checked id="repeat" style="opacity:0">
        <button id="edit" role="tab" aria-selected="true" aria-expanded="false">private-label</button>
        <fieldset disabled><button id="undo">private-disabled</button></fieldset>
        <div aria-disabled="true"><button id="swap"></button></div>
        <div inert><button id="copy"></button></div>
        <div hidden><input type="checkbox" id="solid"></div>
        <button id="retry" style="visibility:hidden"></button>
        <private-tag role="private-role" style="--secret:private-css">private-body</private-tag>
        <a href="https://private-domain.example/">private-link</a>
      </section>
    </main>`);
  await page.focus("#coast-query");
  const tree = await inspectTree(page);
  assert.deepEqual(tree,await inspectTree(page));
  assert.deepEqual(tree.viewport,{width:390,height:520});
  assert.equal(tree.nodes.length,1+await page.locator("body *").count());
  const byId = new Map(tree.nodes.map(node=>[node.id,node]));
  assert.equal(byId.size,tree.nodes.length);
  assert.equal(byId.get("n0").parent,null);
  assert.equal(byId.get(byId.get("repeat").parent).tag,"section");
  assert.equal(byId.get("coast-query").role,"searchbox");
  assert(byId.get("coast-query").focused && byId.get("coast-query").actions.includes("fill"));
  assert.equal(byId.get("volume").role,"slider");
  assert(byId.get("volume").actions.includes("drag"));
  assert(byId.get("edit").selected && byId.get("edit").expanded===false);
  assert(byId.get("repeat").checked && !byId.get("repeat").visible);
  assert.equal((await diagnoseHit(page,"repeat")).reason,"hit","Invisible native switches can receive taps");
  for (const [id,reason] of [["undo","disabled"],["swap","disabled"],["copy","inert"],["solid","hidden"],["retry","hidden"]]) {
    assert(byId.get(id)[reason]);
    assert.deepEqual(byId.get(id).actions,[]);
    assert.equal((await diagnoseHit(page,id)).reason,reason);
  }
  assert.doesNotMatch(JSON.stringify(tree),/private-|\.example|placeholder|value|innerHTML|style/);
});

test("focused checks preserve complete ancestor paths and skip unrelated geometry",async t=>{
  const page = await fixture(t,`
    <style>button{width:68px;height:44px}section{overflow:hidden;width:60px;opacity:.6}</style>
    <main data-gl-inspect="panel">
      <aside aria-label="private-label">private-data</aside>
      <section data-gl-live>
        <button id="edit" aria-pressed="mixed" data-gl-live>private-label</button>
        <input type="checkbox" id="repeat" disabled checked>
      </section>
      <button data-gl-inspect="save" hidden></button>
    </main>`);
  await page.focus("#edit");
  const tree = await inspectTree(page);
  await page.evaluate(()=>{
    const measure = Element.prototype.getBoundingClientRect;
    window.reads = [];
    Element.prototype.getBoundingClientRect = function() {
      window.reads.push(this.localName);
      return measure.call(this);
    };
  });
  let calls = 0;
  const observedPage = {evaluate:(...args)=>{ calls++; return page.evaluate(...args); }};
  const {observed,failures,passed} = await checkState(observedPage,{
    save:{hidden:true},repeat:{checked:true,disabled:true},gone:{present:false},
    edit:{focused:true,pressed:"mixed",selected:null,visible:true,clipped:true,
      minHeight:44,maxHeight:44,minWidth:68,maxWidth:68}
  });
  assert(passed);
  assert.deepEqual(failures,[]);
  assert.equal(calls,1);
  assert.equal(observed.composition,undefined);
  assert.deepEqual(observed.viewport,tree.viewport);
  assert.deepEqual(observed.nodes,tree.nodes.filter(n=>!["style","aside"].includes(n.tag)));
  assert.deepEqual(await page.evaluate(()=>window.reads),observed.nodes.map(n=>n.tag));
  assert.doesNotMatch(JSON.stringify(observed),/private-/);
  assert.deepEqual((await checkState(page,{edit:{minHeight:45,maxWidth:67,clipped:false}})).failures,[
    {target:"edit",field:"minHeight",expected:45,actual:44},
    {target:"edit",field:"maxWidth",expected:67,actual:68},
    {target:"edit",field:"clipped",expected:false,actual:true}
  ]);
});

test("state queries resolve new names on each read and never accept duplicates as absent",async t=>{
  const page = await fixture(t,`<button data-gl-inspect="play" aria-pressed="true"></button>
    <button id="play"></button>`);
  for (const present of [false,true]) {
    const reply = await checkState(page,{play:{present}});
    assert(!reply.passed);
    assert.deepEqual(reply.failures,[{target:"play",field:"present",expected:present,actual:"ambiguous"}]);
    assert.deepEqual(reply.observed.nodes,[]);
  }
  await page.locator("#play").evaluate(el=>el.remove());
  assert((await checkState(page,{play:{pressed:true}})).passed);
  await page.locator("button").evaluate(el=>{
    const replacement = el.cloneNode();
    replacement.setAttribute("aria-pressed","false");
    el.replaceWith(replacement);
  });
  assert((await checkState(page,{play:{pressed:false}})).passed);
  await page.locator("button").evaluate(el=>el.remove());
  for (const conditions of [{},{pressed:null},{visible:false}]) {
    assert.deepEqual((await checkState(page,{play:conditions})).failures,
      [{target:"play",field:"present",expected:true,actual:false}]);
  }
  assert((await checkState(page,{play:{present:false}})).passed);
});

// Full reports, probes and standalone trees must see the same current
// modal even when its wrapper isn't included in the targeted lookup.
async function modalReport(page,expected) {
  const {tree,hits} = await verifyTargets(page,Object.keys(expected));
  assert.deepEqual(tree,await inspectTree(page));
  const nodes = new Map(tree.nodes.map(node=>[node.id,node]));
  for (const hit of hits) {
    const node = nodes.get(hit.target), reason = expected[hit.target];
    assert.equal(hit.reason,reason,hit.target);
    assert.deepEqual(await diagnoseHit(page,hit.target),hit);
    assert.deepEqual(await preflightInput(page,hit.target),hit.reachable ?
      {passed:true,hits:[hit]} : {passed:false,hits:[hit],tree});
    assert.equal(hit.reachable,reason==="hit");
    if (reason==="inert") {
      assert(node.inert);
      assert.deepEqual(node.actions,[]);
    } else if (reason==="hit") {
      assert(!node.inert && node.actions.includes("click"));
    }
  }
  return {nodes,composition:tree.composition};
}

test("batched tree transfers preserve geometry, redaction and exceptional numeric values",async t=>{
  const page = await fixture(t,`
    <button data-gl-inspect="buy" style="width:74.5px;height:40px">private-label</button>
    <input id="private-id" value="private-value">
    <div hidden>${"<p>private-text</p>".repeat(256)}</div>`);
  const transfers = [];
  const observed = {evaluate:async (...args)=>{
    const raw = await page.evaluate(...args);
    transfers.push(typeof raw);
    if (typeof raw==="string") assert.doesNotMatch(raw,/private-/);
    return raw;
  }};
  const tree = await inspectTree(observed);
  const check = await verifyTargets(observed,["buy"],undefined,{edges:true});
  assert.deepEqual(check.tree,tree);
  assert.equal(tree.nodes.length,260);
  assert.equal(tree.nodes[1].rect.width,74.5);
  assert.equal(check.hits.length,5);
  assert.deepEqual(transfers,["string","string"]);

  // JSON would turn an explicit -0 into 0. The original transport
  // preserves the exact point, including its sign.
  const hit = await verifyTargets(observed,["buy"],{x:-0,y:10});
  assert.equal(hit.hits[0].point.x,-0);
  assert.deepEqual(hit.tree,tree);
  assert.equal(transfers.at(-1),"object");
  // A synthetic measuring adapter can produce a non-finite rectangle.
  await page.evaluate(()=>{
    const button = document.querySelector("button");
    button.getBoundingClientRect = ()=>({x:NaN,y:0,width:100,height:40});
  });
  const invalid = await inspectTree(observed);
  assert(Number.isNaN(invalid.nodes[1].rect.x));
  assert.equal(transfers.at(-1),"object");
  await page.locator("button").evaluate(el=>{ delete el.getBoundingClientRect; });
  assert.deepEqual(await inspectTree(observed),tree);
  assert.equal(transfers.at(-1),"string");
});

test("a fresh hover blocker returns the complete diagnostic in one page call",async t=>{
  const page = await fixture(t,`
    <style>button,aside{position:absolute;left:10px;top:10px;width:90px;height:52px}</style>
    <button data-gl-inspect="buy">Buy</button>`);
  await page.locator("button").evaluate(el=>el.addEventListener("pointerenter",()=>{
    document.body.append(document.createElement("aside"));
  },{once:true}));
  const first = await preflightInput(page,"buy");
  assert(first.passed && !first.tree);
  const point = first.hits[0].point;
  await page.mouse.move(point.x,point.y);
  await page.evaluate(()=>{
    window.hitTests = 0;
    const original = document.elementsFromPoint.bind(document);
    document.elementsFromPoint = (...args)=>{ window.hitTests++; return original(...args); };
  });
  let calls = 0;
  const observed = {evaluate:(...args)=>{ calls++; return page.evaluate(...args); }};
  const blocked = await preflightInput(observed,"buy",point);
  assert.equal(calls,1);
  assert.equal(await page.evaluate(()=>window.hitTests),1);
  assert.deepEqual(blocked,await verifyTargets(page,["buy"],point));
  assert.equal(blocked.hits[0].reason,"intercepted");
  assert.equal(blocked.tree.nodes.find(n=>n.id===blocked.hits[0].actual).tag,"aside");
  assert.deepEqual(await preflightInput(page,"missing"),await verifyTargets(page,["missing"]));
});

test("a native modal escapes the wrapper but keeps its own clipping, inertness and glass",async t=>{
  const page = await fixture(t,`
    <style>
      main {width:390px;height:520px}
      section {position:relative;width:40px;height:24px;overflow:hidden;opacity:.25}
      dialog {width:200px;height:160px;opacity:.8;padding:0;border:0;overflow:hidden}
      button {width:80px;height:44px}
    </style>
    <main data-gl-inspect="page" data-gl-live>
      <button id="play">Open</button>
      <section data-gl-inspect="wrapper" inert>
        <dialog data-gl-inspect="sheet" data-gl-live aria-modal="true">
          <button id="edit" data-gl-live>Apply</button><button id="undo" inert>Undo</button>
          <div inert><button id="copy">Copy</button></div>
          <button id="swap" style="position:absolute;top:180px">Outside</button>
        </dialog>
      </section>
    </main>`);
  const dialog = page.locator("dialog");
  await page.focus("#play");
  await dialog.evaluate(el=>el.showModal());
  const {nodes,composition} = await modalReport(page,{
    play:"inert",edit:"hit",undo:"inert",copy:"inert",swap:"clipped"
  });
  const sheet = nodes.get("sheet");
  assert.equal(sheet.parent,"wrapper");
  assert.equal(sheet.opacity,.8);
  assert(sheet.visible && !sheet.clipped && nodes.get("edit").visible);
  assert.deepEqual(sheet.rect,sheet.clipRect);
  assert.deepEqual(composition.surfaces,["page","sheet","edit"]);
  assert.deepEqual(composition.nested,[{outer:"sheet",inner:"edit"}]);
  assert(nodes.get("swap").clipped && !nodes.get("swap").visible);
  const paths = await checkState(page,{play:{inert:true},edit:{visible:true,inert:false},swap:{clipped:true}});
  assert(paths.passed);
  assert.deepEqual(paths.observed.nodes,[...nodes.values()].filter(n=>["body","main","dialog","section"].includes(n.tag)
    || ["play","edit","swap"].includes(n.id)));
  // Browsers can defer blurring the focused control until the next
  // frame on becoming inert. Settle focus before comparing snapshots.
  await dialog.evaluate(el=>{el.inert=true;document.activeElement.blur();});
  await modalReport(page,{play:"inert",edit:"inert"});
  await dialog.evaluate(el=>{el.inert=false;el.close();});
  const closed = await modalReport(page,{play:"hit",edit:"hidden"});
  assert(closed.nodes.get("play").focused);
  assert.deepEqual(closed.composition.surfaces,["page"]);
  // Neither [open] nor aria-modal promotes a non-modal dialog.
  await dialog.evaluate(el=>el.show());
  const ordinary = await modalReport(page,{play:"hit",edit:"inert"});
  assert.equal(ordinary.nodes.get("sheet").opacity,.2);
  assert(ordinary.nodes.get("sheet").clipped);
});

test("an open popover escapes clipping and glass but keeps its DOM parent and inert rules",async t=>{
  const page = await fixture(t,`
    <style>
      main {width:390px;height:520px}
      section {overflow:hidden;width:40px;height:24px;opacity:0}
      [popover] {width:200px;height:124px;opacity:.75;overflow:hidden;padding:0;border:0}
      button {width:80px;height:44px}
    </style>
    <main data-gl-inspect="page" data-gl-live>
      <button id="play" popovertarget="tray">Open</button>
      <section data-gl-inspect="wrapper">
        <div popover="manual" id="tray" data-gl-inspect="tray" data-gl-live>
          <button id="edit" data-gl-live>Apply</button>
          <button id="swap" style="position:absolute;top:140px">Outside</button>
        </div>
      </section>
    </main>`);
  await page.click("#play");
  const {nodes,composition} = await modalReport(page,{play:"hit",edit:"hit",swap:"clipped"});
  const tray = nodes.get("tray");
  assert.equal(tray.parent,"wrapper");
  assert.equal(tray.opacity,.75);
  assert.deepEqual(tray.clipRect,tray.rect);
  assert.deepEqual(composition.surfaces,["page","tray","edit"]);
  assert.deepEqual(composition.nested,[{outer:"tray",inner:"edit"}]);
  const paths = await checkState(page,{edit:{visible:true,clipped:false},swap:{visible:false,clipped:true}});
  assert(paths.passed);
  assert.deepEqual(paths.observed.nodes.find(n=>n.id==="edit"),nodes.get("edit"));
  // The page stays interactive. Unlike showModal(), a popover still
  // inherits explicit inertness from its DOM wrapper.
  await page.locator("section").evaluate(el=>el.inert=true);
  await modalReport(page,{play:"hit",edit:"inert"});
  await page.click("#play");
  const closed = await modalReport(page,{play:"hit",edit:"hidden"});
  assert.deepEqual(closed.composition.surfaces,["page"]);
});

test("stacked modals follow browser order through focus loss and close",async t=>{
  const page = await fixture(t,`
    <style>button {width:80px;height:44px} dialog {opacity:.5}</style>
    <button id="play">Open</button>
    <dialog id="first"><button id="copy">Copy</button></dialog>
    <dialog id="second"><button id="edit">Edit</button>
      <dialog id="third"><button id="undo">Undo</button></dialog>
    </dialog>`);
  const show = id=>page.locator("#"+id).evaluate(el=>el.showModal());
  const close = id=>page.locator("#"+id).evaluate(el=>el.close());
  await page.focus("#play");
  await show("second");
  await show("third");
  const nested = await modalReport(page,{play:"inert",edit:"inert",undo:"hit"});
  assert.equal(nested.nodes.get("undo").opacity,.5);
  await show("first");
  await page.evaluate(()=>document.activeElement.blur());
  await modalReport(page,{play:"inert",edit:"inert",undo:"inert",copy:"hit"});
  await close("first");
  await modalReport(page,{play:"inert",edit:"inert",undo:"hit"});
  await close("third");
  await modalReport(page,{play:"inert",edit:"hit",undo:"hidden"});
  await close("second");
  await modalReport(page,{play:"hit",edit:"hidden",undo:"hidden"});
});

test("stacked modal inspection does not invent a target without hit or focus evidence",async t=>{
  const page = await fixture(t,`
    <style>dialog,dialog::backdrop {pointer-events:none}</style>
    <button id="play">Open</button>
    <dialog><button id="edit">Edit</button></dialog>
    <dialog><button id="copy">Copy</button></dialog>`);
  await page.evaluate(()=>{
    for (const dialog of document.querySelectorAll("dialog")) dialog.showModal();
  });
  // With no hit the focused control still identifies its own layer.
  const focused = (await inspectTree(page)).nodes.find(node=>node.id==="copy");
  assert(focused.focused && !focused.inert && focused.actions.includes("focus"));
  await page.evaluate(()=>document.activeElement.blur());
  await modalReport(page,{play:"inert",edit:"inert",copy:"inert"});
});

test("without modal selector support an open dialog keeps ordinary DOM estimates",async t=>{
  const page = await fixture(t,`
    <button id="play">Open</button>
    <div style="opacity:.5" inert><dialog open><button id="edit">Edit</button></dialog></div>`);
  await page.evaluate(()=>{ CSS.supports=()=>false; });
  const {nodes} = await modalReport(page,{play:"hit",edit:"inert"});
  assert.equal(nodes.get("edit").opacity,.5);
});

test("transparent interception matches actual pointer dispatch, then passes through to a descendant",async t=>{
  const page = await fixture(t,`
    <style>button,aside{position:absolute;left:32px;top:24px;width:160px;height:64px;padding:0;border:0}
      span{display:block;width:100%;height:100%} aside{background:transparent;z-index:40}</style>
    <button data-gl-inspect="checkout.submit"><span>Send</span></button>
    <aside data-gl-inspect="sheet" aria-hidden="true"></aside>`);
  await page.evaluate(()=>{
    window.received = [];
    for (const el of document.querySelectorAll("[data-gl-inspect]"))
      el.addEventListener("click",()=>window.received.push(el.dataset.glInspect));
  });
  const {nodes} = await inspectTree(page);
  const sheet = nodes.find(n=>n.id==="sheet"), child = nodes.find(n=>n.tag==="span");
  assert.equal(sheet.zIndex,40);
  assert(sheet.ariaHidden && sheet.transparentBackground);
  assert.deepEqual(sheet.rect,{x:32,y:24,width:160,height:64});
  const blocked = await diagnoseHit(page,"checkout.submit");
  assert.deepEqual(blocked.point,{x:112,y:56});
  assert.equal(blocked.reason,"intercepted");
  assert(!blocked.reachable);
  assert.equal(blocked.interceptedBy,"sheet");
  assert.equal(blocked.actual,"sheet");
  assert.deepEqual(blocked.stack.slice(0,3),["sheet",child.id,"checkout.submit"]);
  await page.mouse.click(blocked.point.x,blocked.point.y);
  await page.locator("aside").evaluate(el=>el.style.opacity="0");
  assert.equal((await diagnoseHit(page,"checkout.submit")).interceptedBy,"sheet");
  await page.locator("aside").evaluate(el=>el.style.pointerEvents="none");
  const fixed = await diagnoseHit(page,"checkout.submit");
  assert.equal(fixed.reason,"hit");
  assert(fixed.reachable && fixed.interceptedBy===null && !fixed.stack.includes("sheet"));
  assert.equal(fixed.actual,child.id);
  assert.equal((await diagnoseHit(page,"sheet")).reason,"pointer-events-none");
  await page.mouse.click(fixed.point.x,fixed.point.y);
  assert.deepEqual(await page.evaluate(()=>window.received),["sheet","checkout.submit"]);
});

test("a display:contents wrapper preserves its parent's clip, opacity and glass group",async t=>{
  const page = await fixture(t,`
    <style>
      main {width:100px;height:120px;overflow:hidden;opacity:.6}
      section {display:contents;overflow:hidden;opacity:0}
      button {width:80px;height:44px;display:block}
    </style>
    <main data-gl-inspect="page" data-gl-live>
      <section data-gl-inspect="wrapper" data-gl-live>
        <button id="edit" data-gl-live>Apply</button>
        <button id="swap" style="margin-left:120px">Outside</button>
      </section>
    </main>`);
  const {tree,hits} = await verifyTargets(page,["edit","swap"]);
  assert.deepEqual(hits.map(h=>h.reason),["hit","clipped"]);
  const edit = tree.nodes.find(n=>n.id==="edit");
  assert.equal(edit.parent,"wrapper");
  assert.equal(edit.opacity,.6);
  assert.deepEqual(edit.clipRect,edit.rect);
  assert.deepEqual(tree.composition.surfaces,["page","edit"]);
  assert.deepEqual(tree.composition.nested,[{outer:"page",inner:"edit"}]);
  assert((await checkState(page,{wrapper:{hidden:true},edit:{visible:true},swap:{visible:false,clipped:true}})).passed);
  await page.locator("section").evaluate(el=>el.style.display="block");
  assert((await checkState(page,{edit:{visible:false}})).passed);
});

test("point diagnosis respects ancestor clipping, viewport bounds and the original control center",async t=>{
  const page = await fixture(t,`
    <div style="margin:12px;overflow:hidden;width:36px;height:60px;border:2px solid">
      <button id="play" style="display:block;width:130px;height:48px"></button>
    </div><div id="panel" style="position:absolute;top:600px;width:60px;height:45px"></div>`);
  const {nodes} = await inspectTree(page);
  const play = nodes.find(n=>n.id==="play");
  assert(play.clipped && play.visible);
  assert.deepEqual(play.clipRect,{x:14,y:14,width:36,height:48});
  const clipped = await diagnoseHit(page,"play");
  assert.equal(clipped.reason,"clipped");
  assert.equal(clipped.interceptedBy,null);
  assert.equal(clipped.point.x,79);
  assert.equal((await diagnoseHit(page,"play",{x:20,y:24})).reason,"hit");
  assert.equal((await diagnoseHit(page,"play",{x:150,y:24})).reason,"outside-target");
  assert.equal((await diagnoseHit(page,"panel")).reason,"outside-viewport");
  assert.equal((await diagnoseHit(page,"play",{x:390,y:24})).reason,"outside-viewport");
  assert.equal(await page.evaluate(()=>scrollY),0);
  await assert.rejects(diagnoseHit(page,"play",{x:Infinity,y:0}),TypeError);
  await assert.rejects(diagnoseHit(page,"play",{x:2}),TypeError);
});

test("edge checks catch a covered rim and partial clipping even when every center passes",async t=>{
  const page = await fixture(t,`
    <style>
      button {display:block;width:120px;height:44px;padding:0;border:0;border-radius:999px}
      #play {transform:scale(1.5);transform-origin:0 0}
      aside {position:absolute;left:172px;top:0;width:8px;height:66px;opacity:0}
      section {margin-top:44px;width:112px;overflow:hidden}
      #retry {position:absolute;right:-4px;bottom:0}
    </style>
    <button id="play"></button><aside data-gl-inspect="overlay"></aside>
    <section><button id="edit"></button></section>
    <button id="retry"></button><button hidden id="swap" style="display:none"></button>`);
  await page.evaluate(()=>{
    window.events = [];
    document.addEventListener("click",event=>events.push(event.target.dataset.glInspect ?? event.target.id));
  });
  const targets = ["play","edit","retry","play"];
  const centers = await verifyTargets(page,targets);
  assert(centers.passed);
  const check = () => verifyTargets(page,targets,undefined,{edges:true});
  const {tree,hits,passed} = await check();
  assert(!passed);
  assert.deepEqual(tree,centers.tree);
  assert.equal(hits.length,15);
  assert.deepEqual(hits.slice(0,5).map(h=>[h.sample,h.point.x,h.point.y]),[
    ["center",90,33],["top",90,2],["right",178,33],["bottom",90,64],["left",2,33]
  ]);
  assert.deepEqual(hits.filter(h=>!h.reachable).map(h=>[h.target,h.sample,h.reason,h.interceptedBy]),[
    ["play","right","intercepted","overlay"],["edit","right","clipped",null],
    ["retry","right","outside-viewport",null]
  ]);
  assert.deepEqual(await page.evaluate(()=>events),[]);
  await page.mouse.click(hits[2].point.x,hits[2].point.y);
  await page.evaluate(()=>{
    document.querySelector("aside").style.pointerEvents = "none";
    document.querySelector("section").style.width = "120px";
    document.querySelector("#retry").style.right = "0";
  });
  assert((await check()).passed);
  await page.mouse.click(hits[2].point.x,hits[2].point.y);
  assert.deepEqual(await page.evaluate(()=>events),["overlay","play"]);
  const absent = await verifyTargets(page,["missing","swap"],undefined,{edges:true});
  assert.deepEqual(absent.hits.map(h=>h.reason),["unknown-target","hidden"]);
  await assert.rejects(verifyTargets(page,["play"],{x:90,y:33},{edges:true}),TypeError);
  await assert.rejects(verifyTargets(page,["play"],undefined,{edges:"false"}),TypeError);
});

test("only unique explicit aliases and trusted controls resolve, including after a rerender",async t=>{
  const page = await fixture(t,`
    <button data-gl-inspect="checkout.submit">First</button>
    <button data-gl-inspect="repeat"></button><input id="repeat">
    <span data-gl-inspect="bad token"></span><button data-gl-inspect="n991"></button>
    <div data-gl-search-field><button id="private-id"></button></div>
    <button data-gl-search-back></button><button data-gl-search-close></button>
    <button data-gl-inspect="a${"b".repeat(64)}"></button>`);
  const tree = await inspectTree(page);
  assert.equal(new Set(tree.nodes.map(n=>n.id)).size,tree.nodes.length);
  for (const id of ["repeat","bad token","private-id","n991","button:first-child","a"+"b".repeat(64)]) {
    assert(await targetHandle(page,id)===null,id);
    const hit = await diagnoseHit(page,id);
    assert(!hit.reachable && hit.reason==="unknown-target" && hit.target===null);
  }
  for (const id of ["search-open","search-back","search-close","checkout.submit"]) {
    const handle = await targetHandle(page,id);
    assert.equal(await handle.evaluate(el=>el.localName),"button");
    await handle.dispose();
  }
  await page.evaluate(()=>{
    const button = document.querySelector("button");
    button.replaceWith(button.cloneNode());
    document.body.prepend(document.createElement("hr"));
  });
  const fresh = await targetHandle(page,"checkout.submit");
  assert(await fresh.evaluate(el=>el.isConnected && !el.hasChildNodes()));
  await fresh.dispose();
  const anonymous = (await inspectTree(page)).nodes.find(n=>n.tag==="hr");
  const hr = await targetHandle(page,anonymous.id);
  assert.equal(await hr.evaluate(el=>el.localName),"hr");
  await hr.dispose();
});

test("named handles skip unrelated rows without losing duplicate detection",async t=>{
  const page = await fixture(t,`
    <main>${Array.from({length:256},(_,i)=>`<button data-gl-inspect="row.${i}"></button>`).join("")}</main>
    <div data-gl-search-field><button></button></div>
    <button data-gl-inspect="search-open"></button>
    <button id="edit"></button><button data-gl-inspect="edit"></button>`);
  await page.evaluate(()=>{
    const get = Element.prototype.getAttribute;
    window.reads = [];
    Element.prototype.getAttribute = function(name) {
      const value = get.call(this,name);
      if (name==="data-gl-inspect" && value?.startsWith("row.")) reads.push(value);
      return value;
    };
  });
  for (const id of ["search-open","edit","row.256"]) assert.equal(await targetHandle(page,id),null);
  const handle = await targetHandle(page,"row.255");
  assert(await handle.evaluate(el=>el===document.querySelector("main").lastElementChild));
  await handle.dispose();
  assert.deepEqual(await page.evaluate(()=>reads),["row.255"]);
  await page.evaluate(()=>document.body.dataset.glInspect="row.255");
  assert.equal(await targetHandle(page,"row.255"),null);
  assert.equal(await targetHandle(page,'row.255"],[id="edit'),null);
});

test("indexed IDs still detect duplicates and follow replacement on a named document",async t=>{
  const page = await fixture(t,`
    <form name="getElementById"></form>
    <article id="private-row"><button id="play"></button></article>
    <button id="play"></button><input id="volume" data-gl-inspect="level">`);
  assert.equal(await targetHandle(page,"play"),null);
  assert.equal(await targetHandle(page,"volume"),null);
  assert.equal((await diagnoseHit(page,"play")).reason,"unknown-target");
  await page.locator("article").evaluate(el=>el.remove());
  for (const id of ["play","level"]) {
    const handle = await targetHandle(page,id);
    assert.ok(handle);
    await handle.dispose();
    const {hits} = await verifyTargets(page,[id]);
    assert.deepEqual(await diagnoseHit(page,id),hits[0]);
  }
  await page.locator("button").evaluate(el=>el.id="loop");
  assert.equal(await targetHandle(page,"play"),null);
  assert.equal((await diagnoseHit(page,"loop")).reachable,true);
});

test("targeted probes retain tree IDs across anonymous overlays, duplicate names and edits",async t=>{
  const page = await fixture(t,`
    <style>section,aside{position:absolute;left:4px;top:4px;width:136px;height:64px}
      button,span{display:block;width:100%;height:100%}</style>
    <section><button data-gl-inspect="buy"><span></span></button></section>
    <aside></aside><b data-gl-inspect="edit"></b><em id="edit"></em>
    <button data-gl-inspect="n05"></button><hr id="Infinity">`);
  await page.evaluate(()=>document.body.dataset.glInspect="root");
  for (const id of ["n0","n3","n05","edit","n"+"9".repeat(512)]) {
    assert(await targetHandle(page,id)===null,id);
    assert.equal((await diagnoseHit(page,id)).reason,"unknown-target");
  }
  for (const reason of ["intercepted","hit"]) {
    const {tree,hits} = await verifyTargets(page,["buy","root"]);
    assert.equal(hits[0].reason,reason);
    assert.deepEqual(await diagnoseHit(page,"buy"),hits[0]);
    assert.deepEqual(await diagnoseHit(page,"root"),hits[1]);
    for (const [index,node] of tree.nodes.entries()) {
      const handle = await targetHandle(page,node.id);
      assert(await handle.evaluate((el,i)=>el===[document.body,...document.body.querySelectorAll("*")][i],index));
      await handle.dispose();
      const check = await verifyTargets(page,[node.id]);
      assert.deepEqual(await diagnoseHit(page,node.id),check.hits[0]);
      assert.deepEqual(await preflightInput(page,node.id),check.passed ?
        {passed:true,hits:check.hits} : check);
    }
    await page.evaluate(()=>{
      document.querySelector("aside")?.remove();
      document.querySelector("b")?.remove();
      document.body.prepend(document.createElement("div"));
    });
  }
});

test("offline report verifies frame integrity and keeps the interactive tree local",async t=>{
  const root = fileURLToPath(new URL("../../",import.meta.url));
  const base = join(root,"target","inspect");
  await mkdir(base,{recursive:true});
  const dir = await mkdtemp(join(base,"session-"));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const page = await fixture(t,`
    <button id="play" style="width:120px;height:44px">Play</button>
    <aside data-gl-inspect="overlay" style="position:fixed;inset:0;z-index:40"></aside>`);
  await mkdir(join(dir,"4"));
  const input = join(dir,"report.json"), output = join(dir,"view.html"), frame = join(dir,"4","frame.png");
  const png = await page.screenshot({path:frame});
  const artifact = {stage:"frame",path:relative(root,frame),width:780,height:1040,
    sha256:createHash("sha256").update(png).digest("hex")};
  const scene = "</script><img src=x onerror=alert(1)>";
  const report = {schema:1,session:basename(dir),generation:2,status:"failed",scene,
    tree:await inspectTree(page),hits:[await diagnoseHit(page,"play")]};
  async function render(patch={},receipt={},destination=output) {
    await writeFile(input,JSON.stringify({...report,...receipt,artifacts:[{...artifact,...patch}]}));
    await renderInspection(input,destination);
  }
  await assert.rejects(render({sha256:"0".repeat(64)}));
  await assert.rejects(render({height:50}));
  await assert.rejects(render({path:"target/inspect/../../frame.png"}));
  // The same PNG and valid digest must not be accepted for another
  // session, mismatched aspect ratio or unsupported capture scale.
  await assert.rejects(render({},{session:"session-elsewhere"}));
  for (const viewport of [{width:390,height:1040},{width:195,height:260}])
    await assert.rejects(render({},{tree:{...report.tree,viewport}}));
  await assert.rejects(render({},{status:"passed"}));
  await assert.rejects(render({},{passed:true}));
  await assert.rejects(render({},{hits:[{...report.hits[0],actual:"play"}]}));
  await assert.rejects(render({},{hits:[{...report.hits[0],sample:"unknown"}]}));
  await assert.rejects(render({},{status:"passed",
    hits:[{...report.hits[0],reason:"hit",reachable:true,interceptedBy:null}]}));
  await mkdir(join(dir,"5"));
  const alias = join(dir,"5","frame.png");
  await symlink(frame,alias);
  await assert.rejects(render({path:relative(root,alias)}));
  const snapshot = join(dir,"snapshot.html");
  await render({},{status:"passed",hits:undefined},snapshot);
  const mixed = join(dir,"mixed.html");
  await render({},{hits:[...report.hits,await diagnoseHit(page,"missing")]},mixed);
  const edges = join(dir,"edges.html");
  await render({},await verifyTargets(page,["play"],undefined,{edges:true}),edges);
  await render();
  await assert.rejects(render(),{code:"EEXIST"});
  const content = await readFile(output,"utf8");
  assert(!content.includes(scene) && !content.includes(artifact.path));
  const view = await browser.newPage({offline:true,viewport:{width:1240,height:820}});
  t.after(()=>view.close());
  await view.goto(pathToFileURL(output).href);
  assert.equal(await view.locator("#scene").innerText(),scene);
  assert.equal(await view.locator("img").evaluate(el=>el.naturalWidth),780);
  assert.equal(await view.locator("#result").innerText(),"Blocked by overlay");
  assert.equal(await view.locator("#selected").innerText(),"play");
  await view.locator("#stack button").first().click();
  assert.equal(await view.locator("#selected").innerText(),"overlay");
  assert.match(await view.locator("#properties").innerText(),/40/);
  await view.locator("#filter").fill("play");
  await view.locator("#tree button:visible").click();
  assert.equal(await view.locator("#selected").innerText(),"play");
  await view.locator("#bounds").uncheck();
  assert(!await view.locator("#outline").isVisible());
  await view.setViewportSize({width:390,height:730});
  assert(await view.evaluate(()=>document.documentElement.scrollWidth===innerWidth));
  await view.goto(pathToFileURL(mixed).href);
  await view.locator("#checks").selectOption("1");
  assert(!await view.locator("#outline").isVisible());
  assert.equal(await view.locator("#tree [aria-current]").count(),0);
  assert.equal(await view.locator("#properties").innerText(),"");
  await view.goto(pathToFileURL(edges).href);
  await view.locator("#checks").selectOption("2");
  assert.equal(await view.locator("#checks option:checked").textContent(),"play · right · failed");
  assert.equal(await view.locator("#point").innerText(),"At 118, 22");
  assert.equal(await view.locator("#result").innerText(),"Blocked by overlay");
  await view.goto(pathToFileURL(snapshot).href);
  assert.equal(await view.locator("#status").innerText(),"Passed");
  assert(!await view.locator("#diagnosis").isVisible());
  assert.deepEqual(await view.pageErrors(),[]);
});

test("live traces measure a changed box and preserve identity through removal",async t=>{
  const page = await fixture(t,'<button id="play" style="width:64px">private-title</button><span id="loop"></span>');
  const {trace,result} = await traceBounds(page,["play","loop"],async ()=>{
    await page.evaluate(()=>{
      document.querySelector("button").style.width = "80px";
      const loop = document.querySelector("span");
      loop.replaceWith(loop.cloneNode());
    });
    return "done";
  },160);
  assert.equal(result,"done");
  assert.equal(trace.summary[0].stretchPx,16);
  assert.equal(trace.summary[0].maxTravelPx,8);
  assert.equal(trace.summary[0].detachedAtMs,null);
  assert(trace.summary[1].detachedAtMs!==null);
  assert.equal(trace.rows.at(-1).bounds[1],null);
  assert.doesNotMatch(JSON.stringify(trace),/private-title/);
  assert.equal(trace.frames+2,trace.rows.length);
  assert(!("motion" in trace));
  let called = false;
  for (const ids of [[],["play","play"],["missing"]])
    await assert.rejects(traceBounds(page,ids,()=>{ called=true; }));
  assert(!called);
});

test("motion locates the first jump on a real re-grip inside a moving and scaling panel",async t=>{
  const page = await fixture(t,`
    <div id="panel" style="position:absolute;left:0;top:0;width:100px;height:80px;transform-origin:0 0">
      <button id="play" style="position:absolute;left:10px;top:10px;width:40px;height:20px">private-title</button>
    </div>`);
  await page.evaluate(()=>{
    const play = document.querySelector("button");
    let presses = 0;
    play.onpointerdown = ()=>{
      if (++presses===1) play.parentElement.style.transform = "translate(20px,20px) scale(1.5,1.25)";
      else Object.assign(play.style,{left:"22px",width:"48px"});
    };
  });
  const {trace} = await traceBounds(page,["panel","play"],async ()=>{
    await page.mouse.click(30,20);
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    await page.mouse.click(65,45);
    // Exclude scripted input. Force one genuinely late callback with a
    // bounded long task, independent of the browser's usual refresh rate.
    await page.evaluate(()=>new Promise(resolve=>{
      window.dispatchEvent(new PointerEvent("pointerup"));
      requestAnimationFrame(()=>{
        const start = performance.now();
        while (performance.now()-start<65) {}
        requestAnimationFrame(resolve);
      });
    }));
  },50,{hz:60,stepPx:5,relativeTo:"panel"});
  const {events,eventsTruncated,gaps,targets:[play]} = trace.motion;
  assert.deepEqual(events.map(e=>e.type),["pointerdown","pointerup","pointerdown","pointerup"]);
  assert(events.every(e=>e.pointer==="mouse" && e.primary));
  assert(!eventsTruncated);
  assert(trace.summary[1].maxTravelPx>50,"viewport movement includes the panel");
  assert.equal(play.overLimit,1);
  assert.equal(play.first.row,events[2].nextRow);
  assert.deepEqual(play.first.delta,[12,0,8,0]);
  assert.equal(play.max.stepPx,20);
  assert(!("reverse" in play));
  assert(!("reversePx" in trace.motion));
  assert.equal(play.steps,trace.rows.length-1);
  assert.equal(gaps.intervals,trace.frames-1);
  assert(gaps.delayed>=1 && gaps.max.gapMs>=60);
  assert.equal(gaps.first.ms,trace.rows[gaps.first.row].ms);
  assert.doesNotMatch(JSON.stringify(trace),/private-title/);
});

test("motion never joins across missing boxes or grades endpoint waits as callback gaps",()=>{
  const panel = [0,0,160,80], box = [10,10,40,20];
  const rows = [
    [0,panel,box],[70,panel,box],[87,panel,[5,10,50,20]],[104,panel,null],
    [135,panel,[70,10,40,20]],[151,[0,0,0,0],box],[167,panel,box],[400,panel,[90,10,40,20]]
  ].map(([ms,ref,rect])=>({ms,bounds:[ref,rect]}));
  const inspect = truncated=>motionReport({rows,targets:["panel","play"],truncated},
    {hz:60,stepPx:4,relativeTo:"panel"},[],false);
  const {targets:[play],gaps} = inspect(false);
  assert.equal(play.steps,3);
  assert.equal(play.overLimit,2);
  assert.deepEqual(play.first.delta,[-5,0,10,0],"centered expansion");
  assert.equal(play.first.stepPx,5);
  assert.equal(play.max.stepPx,80);
  assert.equal(play.max.delayed,null);
  assert.equal(gaps.delayed,1);
  assert.deepEqual(gaps.max,{row:4,ms:135,gapMs:31});
  const capped = inspect(true);
  assert.equal(capped.targets[0].max.stepPx,5);
  assert.equal(capped.targets[0].steps,2);
  assert.deepEqual(capped.gaps,gaps);
  rows[3].bounds[1] = [0,0,0,0];
  assert.deepEqual(inspect(true),capped,"a display:none box has no observed trajectory");
});

test("a scaled multi-target trace keeps each target’s first crossing and earliest maximum",()=>{
  const rows = [0,16,56,72,88,150].map((ms,i)=>{
    const sx = i%2 ? 2 : 1, sy = i%3 ? 1.5 : 1;
    const box = (x,w)=>[i*10+x*sx,i*5,w*sx,20*sy];
    const width = [8,12,0,8,10,10][i];
    return {ms,bounds:[
      box([0,1,4,2,-3,2][i],10),box(0,120),width ? box(9-width/2,width) : null
    ]};
  });
  const trace = {targets:["face","panel","lens"],rows};
  const original = structuredClone(trace);
  const {targets:[face,lens]} = motionReport(trace,
    {hz:60,stepPx:2,relativeTo:"panel",direction:"right"},[],false);
  assert.equal(face.steps,5);
  assert.equal(face.overLimit,3);
  assert.deepEqual(face.first,{row:2,ms:56,gapMs:40,delayed:true,delta:[3,0,0,0],stepPx:3});
  assert.deepEqual(face.max,{row:4,ms:88,gapMs:16,delayed:false,delta:[-5,0,0,0],stepPx:5});
  assert.deepEqual(face.reverse.excursion,{fromRow:2,row:4,reversePx:7});
  assert.equal(lens.steps,3);
  assert.equal(lens.overLimit,0);
  assert.equal(lens.first,null);
  assert.deepEqual(lens.max,{row:1,ms:16,gapMs:16,delayed:null,delta:[-2,0,4,0],stepPx:2});
  assert.equal(lens.reverse.count,0);
  assert.deepEqual(trace,original,"normalization must preserve the captured viewport bounds");
});

test("direction separates a backwards center step from edge growth and callback delays",()=>{
  const rows = [
    [0,0,0,10],[16,10,10,10],[48,8,9.5,10],[64,5,9,10],[80,2,9.5,16],[96,10,14,16]
  ].map(([ms,x,y,w])=>({ms,bounds:[[x,y,w,10]]}));
  const inspect = (direction,reversePx)=>motionReport({rows,targets:["face"]},
    {hz:60,stepPx:16,direction,reversePx},[],false);
  const right = inspect("right");
  assert.equal(right.reversePx,.5);
  const [face] = right.targets;
  assert.equal(face.overLimit,0);
  assert.deepEqual(face.reverse,{
    count:2,totalPx:5,
    first:{row:2,ms:48,gapMs:32,delayed:true,reversePx:2},
    max:{row:3,ms:64,gapMs:16,delayed:false,reversePx:3},
    excursion:{fromRow:1,row:3,reversePx:5},
  });
  const left = inspect("left").targets[0].reverse;
  assert.equal(left.count,2);
  assert.equal(left.totalPx,18);
  assert.equal(left.max.delayed,null);
  assert.equal(left.max.reversePx,10);
  const down = inspect("down").targets[0].reverse;
  assert.deepEqual(down,{count:0,totalPx:0,first:null,max:null,
    excursion:{fromRow:1,row:3,reversePx:1}},"two small steps form a measurable retreat");
  assert.equal(inspect("down",0).targets[0].reverse.count,2);
  assert.equal(inspect("down",1).targets[0].reverse.excursion,null);
  assert.equal(inspect("up").targets[0].reverse.totalPx,14.5);
});

test("reverse travel follows the local scale and never bridges gaps or a capped tail",()=>{
  const frame = [0,0,100,100], zoom = [30,40,200,150], empty = [0,0,0,0];
  const rows = [
    [frame,[50,10,10,10]], [zoom,[130,55,20,15]], [zoom,[132,55,20,15]],
    [zoom,null], [frame,[60,10,10,10]], [empty,[60,10,10,10]], [frame,[70,10,10,10]],
    [frame,empty], [frame,[80,10,10,10]], [frame,[100,10,10,10]],
  ].map(([ref,box],i)=>({ms:16*i,bounds:[ref,box]}));
  const inspect = truncated=>motionReport({rows,targets:["panel","face"],truncated},
    {hz:60,stepPx:4,direction:"left",relativeTo:"panel"},[],false).targets;
  const [face] = inspect(true);
  assert.equal(face.steps,2);
  assert.equal(face.reverse.count,1);
  assert.equal(face.reverse.max.reversePx,1);
  assert.deepEqual(face.reverse.excursion,{fromRow:1,row:2,reversePx:1});
  assert.deepEqual(inspect(false)[0].reverse.excursion,{fromRow:8,row:9,reversePx:20});
});

test("report nested glass and uneven corners without reading content or flagging flat children",async t=>{
  const page = await fixture(t,`
    <div data-gl-inspect="outer" data-gl-live style="width:200px;height:80px;border-radius:999px;padding:10px">
      <div><button data-gl-inspect="inner" data-gl-inspect-surface="private-owner"
        style="height:80px;width:80px;border-radius:20px;display:block">private-label</button></div>
      <div data-gl-live hidden></div>
    </div>
    <div data-gl-inspect-surface data-gl-inspect="offscreen" style="position:absolute;top:1000px;width:50px;height:50px"></div>`);
  const pair = {outer:"outer",inner:"inner"};
  const corners = ["topLeft","bottomLeft"].map(corner=>({...pair,corner,inset:10,actual:20,expected:40}));
  const tree = await inspectTree(page);
  assert.deepEqual(tree.composition,{surfaces:["outer","inner"],nested:[pair],feedback:[],corners});
  assert.doesNotMatch(JSON.stringify(tree.composition),/private/);
  assert.deepEqual((await verifyTargets(page,["inner"])).tree,tree);
  await page.locator("button").evaluate(el=>el.classList.add("gl-selection"));
  assert.deepEqual((await inspectTree(page)).composition,{surfaces:["outer","inner"],nested:[],feedback:[pair],corners});
  await page.locator("button").evaluate(el=>{
    el.removeAttribute("data-gl-inspect-surface");
    el.setAttribute("data-gl-inspect-inset","");
  });
  assert.deepEqual((await inspectTree(page)).composition,{surfaces:["outer"],nested:[],feedback:[],corners});
  await page.locator("button").evaluate(el=>el.style.borderRadius="40px");
  assert.deepEqual((await inspectTree(page)).composition,{surfaces:["outer"],nested:[],feedback:[],corners:[]});
  await page.locator("[data-gl-live]").first().evaluate(el=>el.removeAttribute("data-gl-live"));
  assert.equal((await inspectTree(page)).composition,undefined);
});
