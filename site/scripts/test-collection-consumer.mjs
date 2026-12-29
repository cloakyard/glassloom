import {checkCollectionScroll} from "./test-collection-scroll.mjs";
import assert from "node:assert/strict";

// Exercise the installed stylesheet and modules without the showcase.
export async function checkCollectionConsumer(page, src) {
  await checkTreeSelection(page,src);
  await checkRowSlide(page,src);
  const report = await page.evaluate(async src => {
    const {mountLazyCollection, mountLazyPicker} = await import(src);
    const frame = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const root = document.createElement("div");
    root.style.cssText = "position:fixed;inset:0 auto auto 0;width:136px;height:88px;scrollbar-width:none";
    root.tabIndex = -1;
    root.hidden = true;
    document.body.append(root);
    const items = Array.from({length: 10000}, (_, i) => ({id: "record/" + i}));
    let built = 0;
    const options = {items, cellWidth: 40, cellHeight: 40, lanes: "auto"};
    const list = mountLazyCollection(root, {...options, create() {
      built++;
      return document.createElement("input");
    }});
    list.scrollTo("record/701");
    list.scrollTo("record/61", "start");
    const hidden = built;
    root.hidden = false;
    await frame();
    const jump = [built, root.scrollTop, list.visibleRange];
    const editor = list.get("record/61");
    editor.focus({preventScroll: true});
    editor.value = "unfinished";
    editor.setSelectionRange(3, 6);
    const inserted = [{id: "x"}, {id: "y"}, {id: "z"}, ...items];
    list.update(inserted);
    const retained = [editor === list.get("record/61"), editor === document.activeElement, editor.value,
      editor.selectionStart, editor.selectionEnd, root.scrollTop];
    root.style.width = "88px";
    await frame();
    const resized = [list.visibleRange, root.scrollTop, list.get("record/61") === editor];
    let duplicate = false;
    try { list.update([items[1], items[1]]); } catch (error) { duplicate = error instanceof TypeError; }
    const unchanged = [duplicate, list.count, list.scrollTo("missing"), root.scrollTop];
    // Collapse while a track is partly scrolled. Reflow to three lanes
    // and prepend items while hidden, then verify the leading key and inset.
    root.scrollTop += 13;
    list.refresh();
    root.hidden = true;
    await frame();
    root.style.width = "136px";
    list.update([{id:"a"},{id:"b"},{id:"c"},...inserted]);
    root.hidden = false;
    await frame();
    const resumed = [root.scrollTop, list.visibleRange.lanes, !!list.get("record/59")];
    root.hidden = true;
    await frame();
    list.update(inserted, {preserveOffset:true});
    root.hidden = false;
    await frame();
    resumed.push(root.scrollTop);
    root.hidden = true;
    await frame();
    list.scrollTo("record/120", "start");
    root.style.width = "88px";
    root.hidden = false;
    await frame();
    resumed.push(root.scrollTop);
    // Hiding the viewport removed focus along with its mounted cells.
    // Start the offscreen focus test with the new leading editor active.
    list.get("record/120").focus({preventScroll:true});
    list.scrollTo("record/9999", "end");
    const last = [list.visibleRange, root.firstChild.childElementCount, document.activeElement === root];
    list.destroy();
    if (list.count || list.itemAt(0) || list.indexOf("record/61") !== -1 || list.visibleRange.end) {
      throw new Error("Destroyed collection still has rows");
    }
    root.dir = "rtl";
    root.setAttribute("aria-label", "Records");
    const changes = [];
    const picker = mountLazyPicker(root, {...options, axis: "horizontal", create(item) {
      const node = document.createElement("div");
      node.textContent = item.id;
      return node;
    }, onChange: id => changes.push(id)});
    list.destroy(); // A stale handle must leave the new owner alone.
    if (root.dataset.glScroll !== "horizontal") throw new Error("Lost the replacement viewport");
    const key = key => root.dispatchEvent(new KeyboardEvent("keydown", {key, bubbles: true}));
    root.focus();
    key("ArrowLeft");
    key("ArrowDown");
    key("ArrowRight");
    key("End");
    const current = () => document.getElementById(root.getAttribute("aria-activedescendant"));
    const tail = [root.scrollLeft, current().textContent, current().getAttribute("aria-posinset"),
      current().getAttribute("aria-setsize"), current().getAttribute("aria-selected")];
    root.hidden = true;
    await frame();
    root.hidden = false;
    await frame();
    resumed.push(root.scrollLeft, current()?.textContent);
    root.focus({preventScroll:true});
    root.scrollLeft = 0;
    await frame();
    const away = [current() === null, picker.selection, document.activeElement === root];
    key("Home");
    picker.update([items[3], items[0]]);
    const reordered = [current().textContent, current().getAttribute("aria-posinset")];
    picker.update([items[3]]);
    picker.update([]);
    picker.destroy();
    const clean = [root.childElementCount, root.tabIndex, root.getAttribute("role"), root.hasAttribute("data-gl-scroll")];
    root.remove();
    return {hidden, jump, retained, resized, unchanged, resumed, last, tail, away, reordered, changes, clean};
  }, src);
  assert.deepEqual(report, {
    hidden: 0, jump: [6, 960, {start: 60, end: 66, lanes: 3}],
    retained: [true, true, "unfinished", 3, 6, 1008],
    resized: [{start: 62, end: 66, lanes: 2}, 1488, true],
    unchanged: [true, 10003, false, 1488],
    resumed: [1021, 3, true, 1021, 2928, -239904, "record/9999"],
    last: [{start: 10000, end: 10003, lanes: 2}, 3, true],
    tail: [-239904, "record/9999", "10000", "10000", "true"],
    away: [true, "record/9999", true], reordered: ["record/0", "2"],
    changes: ["record/2", "record/3", "record/1", "record/9999", "record/0", "record/3", undefined],
    clean: [0, -1, null, false],
  });
  await checkPickerContact(page,src);
  await checkCollectionScroll(page,src);
}

// A collapsed selection has a visible cursor but no selected treeitem.
// Selecting that ancestor and moving into its children must keep one tab
// stop and avoid rewriting the rest of the mounted tree.
async function checkTreeSelection(page,src) {
  const report = await page.evaluate(async src => {
    const {mountTree} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    root.style.cssText = "position:fixed;left:0;top:0;width:260px;height:130px";
    const children = Array.from({length:64}, (_,i)=>({id:"row"+i,name:"Track "+i}));
    const sections = [{id:"tracks",name:"Tracks",items:[{id:"mix",name:"Mix",badge:2,children}]}];
    const changes = [];
    let prefix = "Folder";
    const tree = mountTree(root,{sections,selection:"row10",
      branchLabel: ({name,count}) => prefix+" "+name+" "+count,
      onChange: state => changes.push(state.selection)});
    const observer = new MutationObserver(()=>{});
    const key = key => document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true}));
    function state() {
      const ids = selector => Array.from(root.querySelectorAll(selector),node=>node.dataset.key);
      return [tree.value.selection,document.activeElement.dataset.key,ids('[tabindex="0"]'),ids('[aria-selected="true"]')];
    }
    try {
      root.focus();
      const collapsed = state();
      prefix = "Album";
      key("Enter");
      const selected = state();
      const label = document.activeElement.getAttribute("aria-label");
      key("ArrowRight");
      observer.observe(root,{subtree:true,attributes:true,childList:true,characterData:true});
      key("ArrowDown");
      const writes = observer.takeRecords().map(record=>record.target.dataset.key+" "+record.attributeName).sort();
      const first = state();
      key("End");
      const tail = state();
      tree.update(sections,{filter:"Track 12"});
      const filtered = state();
      root.querySelector('[data-key="row12"]').click();
      const clicked = state();
      return {collapsed,selected,label,writes,first,tail,filtered,clicked,changes};
    } finally { observer.disconnect(); tree.destroy(); root.remove(); }
  },src);
  assert.deepEqual(report,{
    collapsed:["row10","mix",["mix"],[]], selected:["mix","mix",["mix"],["mix"]],
    label:"Album Mix 64 2", writes:["mix aria-selected","mix tabindex","row0 aria-selected","row0 tabindex"],
    first:["row0","row0",["row0"],["row0"]], tail:["row63","row63",["row63"],["row63"]],
    filtered:["row63","mix",["mix"],[]], clicked:["row12","row12",["row12"],["row12"]],
    changes:["mix","mix","row0","row63","row12"],
  });
}

// Switch inputs on a live hybrid display. Observe real layout and item
// identity, including the release after a disappearing or reordered cell.
async function checkPickerContact(page,src) {
  const result = await page.evaluate(async src => {
    const {mountLazyPicker} = await import(src);
    const root = document.createElement("div");
    root.style.cssText = "position:fixed;inset:0 auto auto 0;width:136px;height:104px;scrollbar-width:none;z-index:99";
    document.body.append(root);
    const mql = Object.assign(new EventTarget(),{matches:false});
    const media = window.matchMedia;
    const rows = Array.from({length:1000},(_,i)=>({id:String(i)}));
    const create = () => document.createElement("div");
    const changes = [];
    let picker;
    try {
      window.matchMedia = query => query==="(any-pointer: coarse)" ? mql : media.call(window,query);
      picker = mountLazyPicker(root,{items:rows,cellWidth:40,cellHeight:40,lanes:"auto",create,
        onChange:id=>changes.push(id)});
      const reader = picker.reader;
      root.scrollTop = 492;
      reader.refresh();
      const retained = reader.get("30");
      function switchMode(matches) {
        mql.matches = matches;
        mql.dispatchEvent(new Event("change"));
        return [reader.visibleRange.lanes,root.scrollTop,retained===reader.get("30"),
          retained.offsetWidth,retained.offsetHeight];
      }
      const expanded = switchMode(true);
      const compact = switchMode(false);
      switchMode(true);
      reader.scrollTo("0","start");
      const press = (type,node,dx=0) => {
        const {x,y} = node.getBoundingClientRect();
        node.dispatchEvent(new PointerEvent(type,{bubbles:true,isPrimary:true,pointerId:5,pointerType:"touch",
          clientX:x+12+dx,clientY:y+12,buttons:type==="pointerup"?0:1}));
      };
      const activate = node => node.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1,cancelable:true}));
      const second = reader.get("1");
      for (const reason of ["move","scroll","freeze","resize","reorder"]) {
        press("pointerdown",second);
        if (!second.hasAttribute("data-gl-pressed")) throw Error("Missing picker contact");
        if (reason==="move") press("pointermove",second,14);
        if (reason==="scroll") root.dispatchEvent(new Event("scroll"));
        if (reason==="freeze") document.dispatchEvent(new Event("freeze"));
        if (reason==="resize") root.style.left = "2px";
        if (reason==="reorder") picker.update([rows[1],rows[0],...rows.slice(2)]);
        press("pointerup",second);
        activate(second);
        if (second.hasAttribute("data-gl-pressed") || changes.length) throw Error("Stale release after "+reason);
        root.style.left = "0px";
        if (reason==="reorder") picker.update(rows);
      }
      const observer = new MutationObserver(()=>{});
      observer.observe(root,{subtree:true,attributes:true,attributeFilter:["aria-selected","aria-posinset","aria-setsize"]});
      press("pointerdown",second);
      press("pointerup",second);
      activate(second);
      const writes = observer.takeRecords().map(r=>r.attributeName);
      observer.disconnect();
      picker.destroy();
      const bars = [24,16].map(height => {
        const bar = create();
        bar.style.cssText = "position:fixed;top:0;height:"+height+"px";
        document.body.append(bar);
        return bar;
      });
      picker = mountLazyPicker(root,{items:rows,cellWidth:"fill",cellHeight:32,gap:0,create,touchTarget:0,
        startBar:bars[0],endBar:bars[1]});
      root.focus({preventScroll:true});
      root.dispatchEvent(new KeyboardEvent("keydown",{key:"PageDown",bubbles:true}));
      bars.forEach(bar=>bar.remove());
      return {expanded,compact,changes,writes,page:picker.selection};
    } finally {
      window.matchMedia = media;
      picker?.destroy();
      root.remove();
    }
  },src);
  assert.deepEqual(result,{expanded:[2,793,true,44,44],compact:[3,492,true,40,40],
    changes:["1"],writes:["aria-selected","aria-selected"],page:"2"});
}

// The browser's contextmenu can win the race with the hold timer.
// Pointer events still target the row during a slide, including at lift.
async function checkRowSlide(page,src) {
  const result = await page.evaluate(async src => {
    const {mountTree} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    root.style.cssText = "position:fixed;left:10px;top:10px;width:260px;height:160px;z-index:50";
    const log = [];
    const tree = mountTree(root,{sections:[{id:"s",name:"Tracks",items:[
      {id:"a",name:"First Light"},{id:"b",name:"Canopy"}]}],selection:"a",
      actions:()=>["Next","Queue","Remove"].map((label,i)=>({label,disabled:i===1,run:()=>log.push(label)})),
      onChange:()=>log.push("selected")});
    try {
      const row = root.querySelector(".gl-item:last-child");
      const send = (type,node=row) => {
        const box = node.getBoundingClientRect();
        row.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,pointerId:3,
          pointerType:"touch",isPrimary:true,clientX:box.x+box.width/2,clientY:box.y+box.height/2}));
      };
      for (const path of ["reverse","outside","replace","cancel"]) {
        send("pointerdown");
        send("contextmenu");
        const menu = root.nextElementSibling;
        if (menu.nextElementSibling?.matches(".gl-menu-return")) throw Error("Stale row menu on reopen");
        for (const animation of menu.getAnimations()) animation.finish();
        const [first,disabled,last] = menu.children;
        send("pointermove",last);
        if (!last.hasAttribute("data-gl-preview")) throw Error("Hold lost its row preview");
        send("pointermove",disabled);
        if (menu.querySelector("[data-gl-preview]")) throw Error("Disabled row kept a preview");
        send("pointermove",first);
        if (path==="replace") first.replaceWith(first.cloneNode(true));
        if (path==="cancel") send("pointercancel");
        send("pointerup",path==="outside" ? document.documentElement : menu.firstElementChild);
        row.dispatchEvent(new MouseEvent("click",{bubbles:true,cancelable:true,detail:1}));
        if (menu.hasAttribute("data-gl-sliding") || menu.querySelector("[data-gl-preview]"))
          throw Error("A row slide outlived its contact");
        if (menu.matches(":popover-open")) {
          log.push(path);
          menu.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true}));
        }
        if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
          const shell = menu.nextElementSibling;
          if (!shell?.matches(".gl-menu-return") || !shell.inert || shell.childElementCount ||
              getComputedStyle(shell).pointerEvents!=="none") throw Error("Missing inert row menu dismissal");
        }
      }
      return log;
    } finally { tree.destroy(); root.remove(); }
  },src);
  assert.deepEqual(result,["Next","outside","replace","cancel"]);
}

// Keep the handles alive, as an app might between route changes. A DOM
// count alone misses the offscreen records held by a closure or index.
export async function checkReleasedRows(page, src) {
  const probe = await page.evaluateHandle(async src => {
    const {mountLazyCollection, mountLazyPicker, mountTable, mountTree} = await import(src);
    const host = () => document.createElement("div");
    const refs = {};
    function rows(key) {
      const item = {id:key, name:key};
      refs[key] = new WeakRef(item);
      return [item];
    }
    const cell = {cellWidth:40, cellHeight:40, create:host};
    const picker = mountLazyPicker(host(), {...cell,items:rows("replaced")});
    picker.update(rows("active"));
    const list = mountLazyCollection(host(), {...cell,items:rows("list")});
    const tree = mountTree(host(), {sections:[{id:"root",name:"Root",items:rows("tree")}]});
    const table = mountTable(host(), {label:"Table", items:rows("table"),
      columns:[{id:"name",label:"Name",width:120,value:item => item.name}]});
    for (const control of [list,tree,table]) control.destroy();
    return {refs, picker, list, tree, table};
  }, src);
  try {
    await page.requestGC();
    assert.deepEqual(await probe.evaluate(({refs}) =>
      Object.keys(refs).filter(key => refs[key].deref())), ["active"]);
  } finally {
    await probe.evaluate(({picker}) => picker.destroy());
    await probe.dispose();
  }
}
