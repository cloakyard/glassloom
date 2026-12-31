import assert from "node:assert/strict";

// Work through the versioned JS and CSS with live, nested children.
export async function checkPaneConsumer(page, src) {
  const result = await page.evaluate(async src => {
    const {mountSplitPanes, mountArrangement, mountInspector} = await import(src);
    // An IME can mark the range, the key, or only the legacy key code.
    // Each must leave both editor focus and the pending edit untouched.
    function checkComposition(input, keys) {
      const check = (key,flags) => {
        const free = input.dispatchEvent(new KeyboardEvent("keydown",
          {key,bubbles:true,cancelable:true,...flags}));
        if (!free || document.activeElement !== input) throw Error("IME lost "+key);
      };
      input.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
      for (const key of keys) check(key,{});
      input.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
      for (const key of keys) {
        check(key,{isComposing:true});
        check(key,{keyCode:229});
      }
    }
    const settle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const root = document.body.appendChild(document.createElement("div"));
    root.style.cssText = "position:fixed;left:0;top:0;width:520px;height:302px";
    root.innerHTML = '<div></div><div id="detail"><div><input></div><div></div></div>';
    const [first, detail] = root.children;
    const changes = [];
    const options = {label: "Sidebar", min: 88, secondMin: 112, initial: 240, onResize: v => changes.push(v)};
    const columns = mountSplitPanes(root, options);
    const heights = [];
    const rows = mountSplitPanes(detail, {axis: "vertical", min: 48, secondMin: 64, initial: 110,
      onResize:value => heights.push(value)});
    const editor = detail.querySelector("input");
    editor.value = "draft";
    editor.focus();
    editor.setSelectionRange(1, 3);
    const read = () => [first.offsetWidth, detail.offsetWidth, detail.firstElementChild.offsetHeight,
      detail.lastElementChild.offsetHeight, columns.value, columns.preferred];
    await settle();
    const full = read();
    root.style.width = "280px";
    await settle();
    const narrow = read();
    root.style.width = "150px";
    await settle();
    const clipped = read();
    root.style.width = "520px";
    await settle();
    const restored = read();
    const draft = [editor === document.activeElement, editor.value, editor.selectionStart, editor.selectionEnd];
    // The outer sidebar can displace or shorten the inner rule without
    // changing its vertical limits. Check both before and after observers.
    const dragHeight = (type, y) => rows.divider.dispatchEvent(new PointerEvent(type, {
      bubbles:true, cancelable:true, pointerType:"pen", pointerId:27, isPrimary:true, clientX:263, clientY:y}));
    for (const interruption of ["mirror","width"]) {
      dragHeight("pointerdown",110);
      dragHeight("pointermove",145);
      if (rows.value !== 145) throw Error("Missing nested height preview");
      if (interruption === "mirror") root.dir = "rtl";
      else {
        root.style.width = "490px";
        await settle();
        if (rows.value !== 110) throw Error("A stationary pen retained the old split preview");
      }
      dragHeight("pointerup",150);
      if (rows.value !== 110 || rows.preferred !== 110 || heights.length ||
          rows.divider.getAttribute("aria-valuenow") !== "110" ||
          document.activeElement !== rows.divider) throw Error("Stale nested split after "+interruption);
      root.dir = "ltr";
      root.style.width = "520px";
      await settle();
    }
    dragHeight("pointerdown",110);
    dragHeight("pointerup",135);
    if (heights.join() !== "135" || rows.value !== 135) throw Error("Lost the next height edit");
    rows.update(110);
    root.dir = "rtl";
    columns.divider.focus();
    columns.divider.dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowLeft", bubbles: true}));
    const rtl = [first.offsetWidth, first.offsetLeft, columns.divider.getAttribute("aria-controls") === first.id];
    const saved = columns.preferred;
    rows.destroy();
    columns.destroy();
    const sizeInput = document.body.appendChild(document.createElement("input"));
    sizeInput.type = "number";
    sizeInput.step = "5";
    sizeInput.value = "45";
    const remount = mountSplitPanes(root, {...options, initial: saved, sizeInput});
    const savedSize = first.offsetWidth;
    const invalid = remount.update(NaN);
    remount.update(null);
    const reset = remount.value;
    const contact = (target, type, x) => target.dispatchEvent(new PointerEvent(type, {
      bubbles:true, cancelable:true, pointerType:"touch", pointerId:9, isPrimary:true, clientX:x, clientY:30}));
    // The RTL rule follows the finger in client pixels. A stationary
    // finger must lose its preview if the host moves or mirrors the rule.
    for (const change of ["scale","dir"]) {
      root.style.scale = "1.25 1";
      contact(remount.divider,"pointerdown",260);
      contact(remount.divider,"pointermove",210);
      await settle();
      if (remount.value !== reset+40 || sizeInput.valueAsNumber !== reset+40)
        throw Error("Scaled divider outran its touch");
      if (change === "dir") root.dir = "ltr";
      else root.style.scale = "";
      await settle();
      if (remount.value !== reset || remount.divider.hasAttribute("data-dragging"))
        throw Error("Stationary touch survived a change of "+change);
      root.style.scale = "";
      root.dir = "rtl";
      contact(remount.divider,"pointerup",210);
      if (remount.preferred !== null || changes.length !== 1) throw Error("Stale divider committed");
    }
    editor.focus();
    // The app can redirect focus to a draft before capture starts.
    remount.divider.addEventListener("focus", () => editor.focus(), {once:true});
    contact(remount.divider, "pointerdown", 260);
    contact(remount.divider, "pointerup", 190);
    if (document.activeElement !== editor || remount.value !== reset || remount.preferred !== null ||
        changes.length !== 1 || sizeInput.valueAsNumber !== reset) throw Error("Redirected press resized the split");
    for (const move of [() => root.style.left = "18px", () => root.dir = "ltr"]) {
      editor.focus();
      remount.divider.addEventListener("focus",move,{once:true});
      contact(remount.divider, "pointerdown", 260);
      contact(remount.divider, "pointermove", 220);
      contact(remount.divider, "pointerup", 190);
      if (document.activeElement !== remount.divider || remount.value !== reset ||
          remount.preferred !== null || sizeInput.valueAsNumber !== reset || changes.length !== 1 ||
          remount.divider.getAttribute("aria-valuenow") !== String(reset))
        throw Error("Split resized after its layout changed during focus");
      root.style.left = "0px";
      root.dir = "rtl";
    }
    for (const pause of ["freeze","inert","hidden","aria-disabled","pane","paneAtLift"]) {
      contact(remount.divider, "pointerdown", 260);
      contact(remount.divider, "pointermove", 220);
      if (remount.value === reset) throw Error("Missing split preview before "+pause);
      if (pause === "freeze") {
        document.dispatchEvent(new Event("freeze"));
        document.dispatchEvent(new Event("resume"));
      } else if (pause.startsWith("pane")) {
        first.remove();
        root.prepend(first);
        if (pause==="pane") {
          await Promise.resolve();
          if (remount.value!==reset) throw Error("Detached pane retained its preview");
        }
      } else {
        root.setAttribute(pause,"true");
        root.removeAttribute(pause);
      }
      contact(remount.divider, "pointerup", 190);
      if (remount.value !== reset || remount.preferred !== null || changes.length !== 1 ||
          sizeInput.valueAsNumber !== reset || remount.divider.hasAttribute("data-dragging") ||
          remount.divider.getAttribute("aria-valuenow") !== String(reset)) throw Error("Stale split after "+pause);
    }
    contact(remount.divider, "pointerdown", 260);
    contact(remount.divider, "pointermove", 220);
    const preview = [remount.value, remount.preferred];
    remount.update(null);
    contact(remount.divider, "pointerup", 190);
    preview.push(remount.value, remount.preferred);
    // A shift of the parent alone cannot be observed by ResizeObserver.
    contact(remount.divider, "pointerdown", 260);
    contact(remount.divider, "pointermove", 220);
    root.style.left = "18px";
    contact(remount.divider, "pointerup", 190);
    preview.push(remount.value, remount.preferred);
    root.style.left = "0px";
    const sizing = [sizeInput.value, sizeInput.min, sizeInput.max];
    // The browser can finish editing in the same task as a parent shrink.
    sizeInput.focus();
    sizeInput.value = "310";
    checkComposition(sizeInput,["Enter","Escape"]);
    if (sizeInput.value !== "310" || remount.preferred !== null) throw Error("IME published a width");
    root.style.width = "300px";
    sizeInput.dispatchEvent(new Event("change"));
    await settle();
    sizing.push(sizeInput.value, sizeInput.max, remount.preferred);
    sizeInput.value = "500";
    sizeInput.dispatchEvent(new Event("change"));
    sizing.push(sizeInput.value, remount.preferred);
    // ArrowLeft grows the RTL pane. Step from the newly available half
    // width, even before the observer sees the wider, padded container.
    root.style.boxSizing = "border-box";
    root.style.paddingInline = "8px";
    root.style.width = "536.5px";
    remount.divider.focus();
    remount.divider.dispatchEvent(new KeyboardEvent("keydown", {key:"ArrowLeft", bubbles:true}));
    await settle();
    if (remount.preferred !== 267.75 || remount.value !== 267.75 || sizeInput.valueAsNumber !== 267.75 ||
        remount.divider.getAttribute("aria-valuenow") !== "267.75") throw Error("Key used the previous split width");
    // A contact can start between a layout change and its first resize
    // notification. Only a further change should interrupt the preview.
    remount.update(null);
    root.style.width = "536.33px";
    contact(remount.divider, "pointerdown", 260);
    const start = remount.value;
    await settle();
    contact(remount.divider, "pointermove", 220);
    if (Math.abs(start - 259.665) > 0.01 || remount.value !== start + 40) throw Error("Lost the fractional grab");
    root.style.width = "520px";
    await settle();
    contact(remount.divider, "pointerup", 190);
    if (remount.value !== 251.5 || remount.preferred !== null) throw Error("Drag survived a second resize");
    root.style.paddingInline = root.style.boxSizing = "";
    remount.destroy();
    sizing.push(sizeInput.value, sizeInput.step, sizeInput.required, sizeInput.hasAttribute("max"));
    sizeInput.remove();
    const clean = [root.childElementCount, first.hasAttribute("id"), root.querySelector("[role=separator]") === null];
    const layout = mountArrangement(root, {primary: {width: 300, height: 158}, secondary: {width: 160, height: 92},
      fraction: .32, gap: 12});
    const placements = [];
    for (const [w, h] of [[472, 282], [471.75, 262], [471.75, 261.75], [152, 220], [472, 282]]) {
      root.style.width = w + "px";
      root.style.height = h + "px";
      await settle();
      const {primary, secondary, placement} = layout.frames;
      for (const [el, frame] of [[first, primary], [detail, secondary]]) {
        const rect = el.getBoundingClientRect();
        for (const k of ["x", "y", "width", "height"]) {
          if (Math.abs(rect[k] - frame[k]) > .05) throw new Error([placement, k, rect[k], frame[k]]);
        }
      }
      placements.push(placement);
    }
    layout.update({overlay: true});
    const cover = [first.offsetWidth, detail.offsetLeft, detail.contains(document.elementFromPoint(70, 70)),
      document.elementFromPoint(250, 70) === first];
    layout.destroy();
    root.dir = "ltr";
    root.style.width = "520px";
    root.innerHTML = '<button>Open</button><aside id="properties"><div></div><button>Done</button></aside>';
    const [opener, panel] = root.children;
    const [divider, done] = panel.children;
    const commits = [];
    // ResizeObserver schedules the panel change on a subsequent frame.
    // Await the observable state even when our own callback runs first.
    async function waitForPanel(test) {
      for (let frame = 0; frame < 30; frame++) {
        if (test()) return;
        await new Promise(requestAnimationFrame);
      }
      throw new Error("Inspector did not reach the expected layout");
    }
    const inspector = mountInspector(root, {opener, panel, divider, done, onResize: n => commits.push(n)});
    inspector.open();
    const inspect = () => [Number(divider.ariaValueNow), inspector.preferred];
    contact(divider, "pointerdown", 320);
    contact(divider, "pointermove", 264);
    const sizes = [inspect()];
    inspector.update(200);
    contact(divider, "pointerup", 264);
    sizes.push(inspect());
    contact(divider, "pointerdown", 320);
    contact(divider, "pointerup", 264);
    sizes.push(inspect());
    root.style.width = "350px";
    await waitForPanel(() => Number(divider.ariaValueNow) === 190);
    sizes.push(inspect());
    // A touch release in the same task as a layout change must never
    // replace a wider saved preference with a constrained preview.
    contact(divider, "pointerdown", 160);
    contact(divider, "pointermove", 180);
    root.style.width = "325px";
    contact(divider, "pointerup", 180);
    await waitForPanel(() => Number(divider.ariaValueNow) === 165);
    sizes.push(inspect());
    const rejected = inspector.update(310);
    root.style.width = "520px";
    await waitForPanel(() => Number(divider.ariaValueNow) === 256);
    sizes.push(inspect());
    // A resize can be delivered just before a key. Right must step from the new
    // 380 - 160 limit, even when the inspector still has a repaint queued.
    await new Promise(resolve => {
      const observer = new ResizeObserver(() => {
        observer.disconnect();
        divider.dispatchEvent(new KeyboardEvent("keydown", {key:"ArrowRight", bubbles:true}));
        sizes.push(inspect());
        // Leave this delivery before mounting another observer on the
        // same host. The key above still runs inside the resize callback.
        requestAnimationFrame(resolve);
      });
      observer.observe(root);
      root.style.width = "380px";
    });
    inspector.destroy();
    const disposed = inspector.update(210);
    root.innerHTML = '<main><button>Details</button><input></main><aside id="info"><div></div><button>Done</button><input></aside>';
    const [main, info] = root.children;
    const adaptive = mountInspector(root, {opener:main.firstElementChild, panel:info, divider:info.firstElementChild,
      done:info.children[1], initialFocus:info.lastElementChild, replaceOnCompact:main});
    adaptive.open();
    const compact = [];
    const field = main.lastElementChild;
    field.value = "unsaved";
    field.focus();
    field.setSelectionRange(1,4);
    root.style.width = "310px";
    await waitForPanel(() => main.hidden);
    compact.push(main.hidden, document.activeElement === info.lastElementChild, info.firstElementChild.hidden);
    const text = info.lastElementChild;
    text.value = "draft";
    text.setSelectionRange(1,4);
    checkComposition(text,["Escape"]);
    if (!adaptive.shown || text.selectionStart !== 1 || text.selectionEnd !== 4)
      throw Error("Lost the compact inspector draft");
    text.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true,cancelable:true}));
    if (adaptive.shown || document.activeElement !== main.firstElementChild)
      throw Error("First Escape after composition did not restore focus");
    adaptive.open();
    info.children[1].focus();
    root.style.width = "520px";
    await waitForPanel(() => !main.hidden);
    compact.push(main.hidden, document.activeElement === info.children[1], field.value, field.selectionEnd);
    root.style.width = "310px";
    await waitForPanel(() => main.hidden);
    adaptive.destroy();
    compact.push(main.hidden, document.activeElement === main.firstElementChild, root.hasAttribute("data-gl-inspector-only"));
    root.remove();
    return {sizing, compact, preview, sizes, commits, rejected, disposed, full, narrow, clipped, restored, draft, rtl, changes, savedSize, invalid, reset, clean, placements, cover};
  }, src);
  const full = [240, 279, 110, 191, 240, 240];
  assert.deepEqual(result, {sizing:["259.5","88","407", "149.5","187",null, "149.5",null, "45","5",false,false],
    compact: [true,true,true, false,true,"unsaved",4, false,true,false],
    preview: [299.5, null, 259.5, null, 259.5, null],
    sizes: [[256,200], [200,200], [256,256], [190,256], [165,256], [256,256], [212,212]],
    commits: [256,212], rejected: false, disposed: false, full, narrow: [167, 112, 110, 191, 167, 240], clipped: [88, 112, 110, 191, 88, 240],
    restored: full, draft: [true, "draft", 1, 3], rtl: [248, 272, true], changes: [248,267.75],
    savedSize: 248, invalid: false, reset: 259.5, clean: [2, false, true],
    placements: ["beside", "below", "trailing overlay", "bottom overlay", "beside"], cover: [472, 0, true, true]});
}

export async function checkDockConsumer(page, src) {
  const result = await page.evaluate(async src => {
    const {mountTabs, mountTabDock} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    root.innerHTML = '<div data-gl-accessory><button>Next</button></div>' +
      [["log", ["a", "b", "c"]], ["more", ["d"]]].map(([key, ids]) =>
        '<div role="tablist" data-gl-section="' + key + '" aria-label="' + key + '">' +
        ids.map(id => '<button role="tab" id="' + id + '" aria-controls="panel-' + id + '">' + id + '</button>').join("") +
        '</div>').join("");
    const panels = document.body.appendChild(document.createElement("div"));
    panels.innerHTML = [..."abcd"].map(id => '<div role="tabpanel" id="panel-' + id + '"></div>').join("");
    // Reopening a disabled tab or section under a held pointer must not
    // activate it. A fresh click still belongs to the browser.
    const section = root.querySelector('[role="tablist"]');
    for (const flat of [true, false]) {
      const tabs = flat ? mountTabs(section) : mountTabDock(root);
      const tab = section.querySelector(flat ? "#b" : "#c");
      const press = type => tab.dispatchEvent(new PointerEvent(type, {pointerType:"mouse",pointerId:1,
        isPrimary:true,bubbles:true,cancelable:true,detail:type==="click" ? 1 : 0}));
      const before = tabs.value;
      if (flat) tab.disabled = true;
      else section.setAttribute("aria-disabled","true");
      press("pointerdown");
      tab.disabled = false;
      section.removeAttribute("aria-disabled");
      press("pointerup");
      press("click");
      if (tabs.value!==before) throw Error("Reopened tab took an old click");
      for (const type of ["pointerdown","pointerup","click"]) press(type);
      if (tabs.value!==tab.id) throw Error("Fresh tab click lost");
      tabs.destroy();
    }
    const changes = [];
    const dock = mountTabDock(root, {selection: "d", onChange: key => changes.push(key)});
    const focus = () => document.activeElement.id;
    document.getElementById("d").focus();
    dock.update({hiddenSections: ["more"], order: ["unknown", "b"], minimized: true});
    const hidden = [dock.value, dock.selection, focus(), dock.placement];
    dock.update({hiddenSections: []});
    const shown = [dock.value, focus(), panels.querySelector(":not([hidden])").id];
    dock.update({hiddenSections: ["more"]});
    document.getElementById("b").click();
    dock.update({hiddenSections: []});
    const chosen = [dock.value, dock.selection, focus()];
    root.dir = "rtl";
    document.activeElement.dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowLeft", bubbles: true}));
    const next = [dock.value, focus()];
    dock.update({hiddenSections: ["log", "more"]});
    const empty = [dock.placement, panels.querySelectorAll(":not([hidden])").length, document.activeElement.textContent];
    dock.destroy();
    document.getElementById("c").click();
    root.remove();
    panels.remove();
    return {hidden, shown, chosen, next, empty, changes};
  }, src);
  assert.deepEqual(result, {hidden: ["b", "d", "b", "inline"], shown: ["d", "d", "panel-d"],
    chosen: ["b", "b", "b"], next: ["a", "a"], empty: ["expanded", 0, "Next"], changes: ["b", "a"]});
}
