import assert from "node:assert/strict";
import {checkContactExcursions} from "./test-contact-excursions.mjs";
import {checkActivationOverlap} from "./test-activation-overlap.mjs";
import {checkDragOwnership} from "./test-drag-ownership.mjs";
import {checkContactAxis} from "./test-contact-axis.mjs";
import {checkContactMotion} from "./test-contact-motion.mjs";
import {checkStepperClock} from "./test-stepper-clock.mjs";
import {readFile} from "node:fs/promises";

// A list can change underneath a held contact without resizing the window.
export async function checkContactConsumer(page,src) {
  const style = await page.addStyleTag({url:new URL("presentation.css",new URL(src,page.url())).href});
  const result = await page.evaluate(async src => {
    const {mountSwipeActions,mountPresentation,mountConfirmation} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;left:0;top:0;width:300px;z-index:100";
    host.innerHTML = '<div class="gl-swipe"><button style="height:52px;width:100%">Message</button></div>';
    const row = host.firstElementChild, button = row.firstElementChild;
    const actions = [];
    const action = label => ({label,color:"blue",fullSwipe:true,run:() => actions.push(label)});
    const swipe = mountSwipeActions(row,{button,activate:() => actions.push("tap"),
      leading:[action("Pin")],trailing:[action("Archive")]});
    const send = (type,x) => button.dispatchEvent(new PointerEvent(type,{
      bubbles:true,cancelable:true,pointerId:7,isPrimary:true,pointerType:"touch",clientX:x,clientY:20,
    }));
    const pull = change => {
      send("pointerdown",280);
      send("pointermove",30);
      change();
      send("pointerup",25);
      if (swipe.open) swipe.close();
    };
    const frame = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    pull(() => { host.style.width = "230px"; });
    host.style.width = "300px";
    pull(() => { row.dir = "rtl"; });
    row.dir = "ltr";
    pull(() => { button.disabled = true; });
    button.disabled = false;
    pull(() => {
      document.dispatchEvent(new Event("freeze"));
      document.dispatchEvent(new Event("resume"));
    });
    // A visible reflow and reversal cannot re-arm a stale release.
    send("pointerdown",280);
    send("pointermove",30);
    host.style.width = "230px";
    await frame();
    host.style.width = "300px";
    send("pointerup",25);
    // A fresh full swipe must still run exactly once.
    pull(() => {});
    swipe.reveal("trailing");
    const archive = row.querySelector(".gl-swipe-actions button");
    archive.focus();
    host.style.width = "100px";
    await frame();
    const focused = document.activeElement === archive && archive.isConnected;
    const width = Math.round(archive.getBoundingClientRect().width);
    swipe.destroy();

    const dialog = host.appendChild(document.createElement("dialog"));
    dialog.innerHTML = '<form method="dialog"><button>Done</button></form><fieldset disabled><button>Skip</button></fieldset><button style="visibility:hidden">Hidden</button><button>Close</button>';
    let dismissals = 0;
    const checkBackdrop = () => {
      const supported = CSS.supports("backdrop-filter","blur(1px)");
      const opaque = matchMedia("(prefers-reduced-transparency: reduce), (prefers-contrast: more), (forced-colors: active)").matches;
      if (supported && (getComputedStyle(dialog).backdropFilter==="none")!==opaque)
        throw Error("Unexpected presentation material on "+dialog.className);
    };
    dialog.className = "gl-sheet gl-translucent";
    const sheet = mountPresentation(dialog,{initial:dialog.querySelector("button"),
      closeButton:dialog.lastElementChild,onDismiss:() => dismissals++});
    const closeEvent = () => new Promise(resolve => dialog.addEventListener("close",resolve,{once:true}));
    button.focus();
    sheet.open(button);
    checkBackdrop();
    const [entry] = dialog.getAnimations();
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced ? entry : !entry?.effect.getKeyframes()[0].translate)
      throw Error("Sheet motion ignored placement or accessibility");
    dialog.querySelector("button").dispatchEvent(new KeyboardEvent("keydown",{key:"Tab",bubbles:true}));
    const skipped = document.activeElement === dialog.lastElementChild;
    // macOS WebKit can use Option+Tab for button traversal. Keep the
    // same focus loop and leave unrelated shortcuts to their owners.
    const optionTab = /^Mac/.test(navigator.platform);
    for (const [key,modifiers,handled] of [
      ["Tab",{altKey:true,ctrlKey:true},false],["Tab",{metaKey:true},false],
      ["Tab",{altKey:true,isComposing:true},false],["Escape",{altKey:true},false],
      ["Tab",{altKey:true},optionTab],["Tab",{altKey:true,shiftKey:true},optionTab],
    ]) {
      const before = document.activeElement;
      const event = new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true,...modifiers});
      before.dispatchEvent(event);
      const expected = !handled ? before : modifiers.shiftKey ? dialog.lastElementChild : dialog.querySelector("button");
      if (!dialog.open || event.defaultPrevented!==handled || document.activeElement!==expected)
        throw Error("Incorrect modal navigation for "+key+" "+JSON.stringify(modifiers));
    }
    const first = closeEvent();
    dialog.querySelector("button").click();
    await first;
    const native = [dismissals,document.activeElement === button];
    // The browser queues close events. An earlier close must never take
    // focus from a sheet that was opened again in the same task.
    sheet.open(button);
    const second = closeEvent();
    sheet.dismiss();
    sheet.open(button);
    await second;
    const reopened = [dismissals,dialog.open,dialog.contains(document.activeElement)];
    const last = closeEvent();
    sheet.destroy();
    await last;
    if (entry && entry.playState!=="idle") throw Error("Dismissed sheet kept animating");
    dialog.className = "gl-confirmation";
    const cancel = dialog.lastElementChild;
    const confirmation = mountConfirmation({opener:button,dialog,cancel,confirm:dialog.querySelector("button")});
    confirmation.open();
    checkBackdrop();
    const [alert] = dialog.getAnimations();
    if (document.activeElement!==cancel || (reduced ? alert : !(Number(alert?.effect.getKeyframes()[0].scale)>1)))
      throw Error("Confirmation lost cancel focus or its opening spring");
    cancel.click();
    confirmation.destroy();
    confirmation.open();
    if (dialog.open || document.activeElement!==button || (alert && alert.playState!=="idle"))
      throw Error("Interrupted confirmation retained motion or focus");
    host.remove();
    return {actions,focused,width,skipped,native,reopened,dismissals};
  },src);

  const viewport = page.viewportSize();
  const resize = async size => {
    await page.setViewportSize(size);
    // Let Firefox deliver visualViewport.resize before opening the dialog.
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  };
  try {
    for (const size of [{width:402,height:874},{width:820,height:1180}]) {
      await resize(size);
      await checkSheetControls(page,src);
    }
    await page.emulateMedia({reducedMotion:"reduce"});
    await checkSheetControls(page,src);
  } finally {
    await page.emulateMedia({reducedMotion:null});
    await resize(viewport);
    await style.evaluate(el => el.remove());
  }

  const layout = await page.addStyleTag({url:new URL("layout.css",new URL(src,page.url())).href});
  try {
    await checkPanelInput(page,src);
    await checkActivationOverlap(page,src);
    await checkSlottedControls(page,src);
    await checkScrollHandoff(page,src);
    await checkContactMotion(page,src);
    await checkIndicators(page);
    await checkReducedControls(page,src);
    await checkStepperRepeat(page,src);
    await checkStepperClock(page,src);
    await checkContactAxis(page,src);
    await checkContactExcursions(page,src);
    await checkDragOwnership(page,src);
    await page.evaluate(async src => {
      const {mountGlassButton} = await import(src);
      const button = document.body.appendChild(document.createElement("button"));
      // Keep both sides in the viewport and use integer boundaries even
      // when the host font would give the face a fractional width.
      button.style.cssText = "position:fixed;left:80px;top:20px;z-index:1000";
      button.innerHTML = '<span style="width:128px">Soundings</span>';
      const face = button.firstChild;
      let clicks = 0;
      button.onclick = () => clicks++;
      let draws = 0;
      const control = mountGlassButton(button,{invalidate:()=>draws++});
      const width = () => button.getBoundingClientRect().width;
      const rest = width();
      const scale = () => face.getBoundingClientRect().width/rest;
      const until = async check => {
        const start = performance.now();
        while (!check()) {
          if (performance.now()-start > 2500) throw Error("Unsettled button at "+scale());
          await new Promise(requestAnimationFrame);
        }
      };
      const send = (type,x=144) => button.dispatchEvent(new PointerEvent("pointer"+type,{
        isPrimary:true,bubbles:true,pointerType:"touch",pointerId:13,clientX:x,clientY:35,
      }));
      const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const raised = () => +face.style.getPropertyValue("--gl-pressure")>.98;
      try {
        // With the default scale a keyboard press only changes the
        // shader on entry and exit. Its intermediate tint lives in CSS.
        const key = type=>button.dispatchEvent(new KeyboardEvent(type,{key:" ",bubbles:true}));
        const pressed = () => control.layer.material(face.getBoundingClientRect()).pressed;
        key("keydown");
        await until(raised);
        if (!pressed() || draws!==1) throw Error("Unchanged button redrew while held");
        key("keyup");
        await until(() => !face.style.getPropertyValue("--gl-pressure"));
        if (pressed() || draws!==2) throw Error("Button did not clear the optical press once");
        send("down");
        await until(raised);
        if (width()!==rest || Math.abs(scale()-(reduced?1:1+16/rest))>.015 || control.layer.target!==face ||
            (!reduced && draws<=2))
          throw Error("Button pressure changed its target or missed its optical face");
        // The last measured touch sample on either side keeps the plate
        // up. One more pixel drops it. Neither move grows the action box.
        const {left,right} = button.getBoundingClientRect();
        for (const [edge,sign] of [[left,-1],[right,1]]) {
          const x = edge+sign*64;
          send("move",x);
          await new Promise(resolve=>setTimeout(resolve,180));
          if (!raised() || width()!==rest || button.contains(document.elementFromPoint(x,35)))
            throw Error("Unexpected button feedback at "+sign*64+"px");
          send("move",x+sign);
          await until(() => !face.style.getPropertyValue("--gl-pressure"));
          send("move");
          await until(raised);
        }
        button.disabled = true;
        await until(() => !face.style.getPropertyValue("--gl-pressure"));
        send("up");
        button.disabled = false;
        if (clicks) throw Error("Pressure synthesized a click");
        send("down");
        await until(raised);
        button.setAttribute("aria-disabled","true");
        button.removeAttribute("aria-disabled");
        await until(() => !face.style.getPropertyValue("--gl-pressure"));
        send("up");
        button.click();
        send("down");
        await until(raised);
        control.destroy();
        send("up");
        if (clicks!==1 || control.layer.enabled() || face.style.getPropertyValue("--gl-pressure") ||
            button.classList.contains("gl-button")) throw Error("Button retained a grip after teardown");
        const custom = mountGlassButton(button,{touchScale:1.13});
        try {
          send("down");
          await until(raised);
          if (Math.abs(scale()-(reduced?1:1.13))>.015) throw Error("Explicit touchScale was ignored");
          send("cancel");
          await until(()=>!face.style.getPropertyValue("--gl-pressure"));
        } finally { custom.destroy(); }
      } finally { control.destroy(); button.remove(); }
    },src);
  } finally { await layout.evaluate(el => el.remove()); }

  // Use real pointer capture so Escape and the subsequent release travel
  // through the browser rather than a mocked controller.
  const host = await page.evaluateHandle(async src => {
    const {mountRefreshable} = await import(src);
    const panel = document.body.appendChild(document.createElement("div"));
    panel.style.cssText = "position:fixed;inset:0;z-index:2147483647;user-select:none";
    const content = panel.appendChild(document.createElement("div"));
    content.style.height = "100%";
    const state = {progress:0,refreshes:0};
    const pull = mountRefreshable(panel,{progress:p => state.progress=p, refresh:() => state.refreshes++});
    return {panel,content,pull,state};
  },src);
  const counts = [];
  try {
    for (const interrupt of ["Escape","replace","freeze","none"]) {
      await page.mouse.move(80,75);
      await page.mouse.down();
      await page.mouse.move(80,160);
      assert.equal(await host.evaluate(h => h.state.progress),1);
      if (interrupt === "Escape") await page.keyboard.press("Escape");
      if (interrupt === "freeze") await page.evaluate(() => {
        document.dispatchEvent(new Event("freeze"));
        document.dispatchEvent(new Event("resume"));
      });
      if (interrupt === "replace") await host.evaluate(({panel,content}) => {
        content.remove();
        panel.append(content);
      });
      await page.mouse.up();
      counts.push(await host.evaluate(h => [h.state.progress,h.state.refreshes]));
    }
  } finally {
    await host.evaluate(({panel,pull}) => { pull.destroy(); panel.remove(); });
    await host.dispose();
  }
  assert.deepEqual({...result,counts},{actions:["Archive"],focused:true,width:80,skipped:true,native:[1,true],
    reopened:[2,true,true],dismissals:3,counts:[[0,0],[0,0],[0,0],[0,1]]});
}

// The host can be 4 px high while the browser paints just a 2 px fill.
// Measure both axes of the painted area on the 288 pt SwiftUI track.
export async function checkIndicators(page) {
  const tray = await page.evaluateHandle(() => {
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;top:0;left:0;z-index:1000;width:288px";
    host.innerHTML = `
      <progress class="gl-progress" max="4" value="1" aria-label="Upload"></progress>
      <progress class="gl-progress" max="4" value="3" aria-label="Download"></progress>
      <meter class="gl-gauge" min="10" max="18" value="12" aria-label="Capacity"></meter>
      <meter class="gl-gauge" min="10" max="18" value="16" low="13" high="15" optimum="10" aria-label="Usage"></meter>
      <meter class="gl-gauge" min="10" max="18" value="14" low="13" high="15" optimum="10" aria-label="Level"
        dir="rtl" style="--gl-progress-height:8px;--gl-progress-tint:red;--gl-progress-track:black"></meter>`;
    for (const bar of host.children) bar.style.width = "100%";
    return host;
  });
  async function measure(scheme,background,tint,track) {
    await tray.evaluate((host,style) => Object.assign(host.style,style),{colorScheme:scheme,background});
    const png = await tray.screenshot({scale:"css"});
    const rows = await tray.evaluate(async (host,data) => {
      const frame = new Image();
      frame.src = "data:image/png;base64,"+data;
      await frame.decode();
      const canvas = document.createElement("canvas");
      canvas.width = frame.width;
      canvas.height = frame.height;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(frame,0,0);
      return Array.from(host.children, bar => {
        const {offsetTop:y,offsetWidth:w,offsetHeight:h} = bar;
        const pixels = ctx.getImageData(0,y,w,h).data;
        const rtl = bar.dir==="rtl";
        const rgb = (x,y) => [...pixels.subarray(4*(y*w+x),4*(y*w+x)+3)];
        const filled = ([r,,b]) => (rtl ? r-b : b-r)>100;
        const width = Array.from({length:w},(_,x)=>rgb(x,h/2)).filter(filled).length;
        const height = Array.from({length:h},(_,y)=>rgb(rtl ? w-12 : 12,y)).filter(filled).length;
        return {bounds:[w,h,width,height],tint:rgb(rtl ? w-12 : 12,h/2),track:rgb(rtl ? 12 : w-12,h/2)};
      });
    },png.toString("base64"));
    assert.deepEqual(rows.map(row=>row.bounds),[[288,4,72,4],[288,4,216,4],[288,4,72,4],[288,4,216,4],[288,8,144,8]]);
    const near = (actual,expected) => assert(actual.every((v,i)=>Math.abs(v-expected[i])<=2),
      scheme+" on "+background+" found "+actual+" expected "+expected);
    const custom = rows.pop();
    near(custom.tint,[255,0,0]);
    near(custom.track,[0,0,0]);
    for (const row of rows) {
      near(row.tint,tint);
      near(row.track,track);
    }
  }
  try {
    assert.equal(await page.getByRole("meter",{name:"Capacity"}).count(),1);
    assert.equal(await page.getByRole("progressbar",{name:"Upload"}).count(),1);
    // Check the same translucent track over grouped and plain backgrounds.
    await measure("light","#f2f2f7",[0,135,252],[218,218,223]);
    await measure("light","#fff",[0,135,252],[228,228,229]);
    await measure("dark","#1c1c1e",[0,144,252],[61,61,65]);
    await measure("dark","#000",[0,144,252],[43,43,46]);
    await page.emulateMedia({forcedColors:"active"});
    assert(await tray.evaluate(host => Array.from(host.children).every(bar => getComputedStyle(bar).appearance==="auto")));
  } finally {
    await page.emulateMedia({forcedColors:null});
    await tray.evaluate(host => host.remove());
    await tray.dispose();
  }
}

// A native number field remains the single source of truth through
// touch, repeat, form reset, mirroring and a change to the step size.
async function checkSheetControls(page,src) {
  const result = await page.evaluate(async src => {
    const {mountPresentation,mountStepper,setIndicator} = await import(src);
    const form = document.body.appendChild(document.createElement("form"));
    form.innerHTML = '<dialog class="gl-sheet"><div aria-label="Height"></div><progress max="1" class="gl-progress"></progress><input hidden type="number" value="0.2" min="0" max="0.5" step="0.1"><span><button type="button">−</button><button type="button">+</button></span><button type="button">Done</button></dialog>';
    const dialog = form.firstElementChild;
    const [grip,progress,field,group,done] = dialog.children;
    const title = grip.appendChild(document.createElement("strong"));
    title.textContent = "Level";
    dialog.style.setProperty("--gl-sheet-safe-bottom","34px");
    const compact = innerWidth===402 && innerHeight===874;
    const minimum = compact ? 282 : 260;
    const [minus,plus] = group.children;
    const commits = [], detents = [];
    field.addEventListener("input",() => setIndicator(progress,field.valueAsNumber));
    field.addEventListener("change",() => commits.push(field.valueAsNumber));
    const sheet = mountPresentation(dialog,{initial:grip,grip,closeButton:done,detents:[minimum,420],
      onChange:value=>detents.push(value)});
    const stepper = mountStepper(field,{decrement:minus,increment:plus,repeatDelay:35,repeatInterval:20});
    const send = (node,type,dy=0,at=node,pointerType="touch") => {
      const box = at.getBoundingClientRect();
      node.dispatchEvent(new PointerEvent("pointer"+type,{isPrimary:true,pointerId:7,pointerType,
        buttons:type==="up"?0:1,bubbles:true,cancelable:true,
        clientX:box.left+box.width/2,clientY:box.top+box.height/2+dy}));
    };
    try {
      sheet.open();
      const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const settled = () => Promise.all(dialog.getAnimations().map(a => a.finished));
      await settled();
      const rest = dialog.getBoundingClientRect();
      const hit = minus.getBoundingClientRect();
      if (hit.width<44 || hit.height<44) throw Error("Small stepper target");
      if (innerWidth===820 && innerHeight===1180 && (rest.width!==580 || rest.bottom!==1160))
        throw Error("Unexpected tablet placement "+JSON.stringify(rest));
      if (compact && (rest.width!==386 || rest.top!==584 || rest.bottom!==866 ||
          getComputedStyle(dialog).paddingBottom!=="26px" ||
          getComputedStyle(dialog).borderBottomLeftRadius!=="54px"))
        throw Error("Unexpected compact placement "+JSON.stringify(rest));
      send(title,"down");
      send(title,"move",42.5);
      if (document.activeElement!==grip || getComputedStyle(grip).outlineStyle!=="none")
        throw Error("Title drag lost focus or showed a keyboard ring");
      const pull = dialog.getBoundingClientRect().top-rest.top;
      if (Math.abs(pull-(reduced ? 0 : 31))>1 || grip.getAttribute("aria-valuenow")!==String(minimum))
        throw Error("Unbounded or missing sheet resistance "+pull);
      send(title,"up",42.5-pull);
      if (!reduced && !dialog.getAnimations().length) throw Error("No sheet recoil");
      // Catch the moving edge before the next paint. Cancel the new drag
      // without allowing the previous animation to move the restored sheet.
      const y = dialog.getBoundingClientRect().top;
      send(grip,"down");
      if (Math.abs(y-dialog.getBoundingClientRect().top)>1) throw Error("Re-grip jumped");
      send(grip,"cancel");
      if (dialog.getAnimations().length || dialog.getBoundingClientRect().top!==rest.top)
        throw Error("Interrupted recoil survived");
      send(grip,"down");
      send(grip,"up",-132);
      await settled();
      if (sheet.height!==420 || grip.getAttribute("aria-valuenow")!=="420")
        throw Error("Lost release sample");
      grip.dispatchEvent(new KeyboardEvent("keydown",{key:"End",bubbles:true,cancelable:true}));
      if (getComputedStyle(grip).outlineStyle==="none")
        throw Error("Keyboard focus stayed hidden after a drag");
      send(plus,"down");
      send(plus,"move",0,minus);
      send(plus,"up");
      group.dir = "rtl";
      send(plus,"down");
      send(plus,"up");
      plus.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1}));
      if (progress.value!==.3 || commits.length!==1) throw Error("Touch committed twice or crossed seam");
      send(plus,"down",0,plus,"mouse");
      const start = performance.now();
      while (field.valueAsNumber<.5 && performance.now()-start<1500)
        await new Promise(resolve=>setTimeout(resolve,20));
      if (plus.hasAttribute("data-gl-stepping")) throw Error("Stepper stayed pressed at the limit");
      send(plus,"up",0,plus,"mouse");
      plus.click();
      if (plus.getAttribute("aria-disabled")!=="true") throw Error("Missing bound");
      form.reset();
      await Promise.resolve();
      if (plus.getAttribute("aria-disabled")!=="false") throw Error("Reset left a stale bound");
      // A field edit takes over the live value. Crossing the divider
      // after that edit must not restart the timer or depress either face.
      send(plus,"down",0,plus,"mouse");
      field.value = ".4";
      field.dispatchEvent(new Event("input",{bubbles:true}));
      send(plus,"move",0,minus,"mouse");
      await new Promise(resolve=>setTimeout(resolve,90));
      if (group.querySelector("[data-gl-stepping]") || field.valueAsNumber!==.4 || progress.value!==.4)
        throw Error("A held repeat overrode an external edit");
      send(plus,"up",0,minus,"mouse");
      send(plus,"down");
      field.dispatchEvent(new Event("change",{bubbles:true}));
      send(plus,"up");
      if (field.valueAsNumber!==.4) throw Error("A late tap overrode an external confirmation");
      form.reset();
      await Promise.resolve();
      send(plus,"down");
      field.step = "0.2";
      await Promise.resolve();
      send(plus,"up");
      minus.click();
      sheet.dismiss();
      return {commits,detents,value:field.valueAsNumber};
    } finally {
      stepper.destroy();
      sheet.destroy();
      form.remove();
    }
  },src);
  assert.deepEqual(result,{commits:[.3,.4,.5,.3,.4,0],detents:[420],value:0});
}

// The system preference can change while a thumb is already under the
// finger. Keep input live, clear raised layers and restore the next grip.
async function checkReducedControls(page,src) {
  const fixture = await page.evaluateHandle(async src=>{
    const {mountGlassButton,mountSwitch,mountPicker,mountMediaSlider} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;top:0;left:0;z-index:2147483647;width:252px";
    host.innerHTML = '<button type="button"><span>Go</span></button><div><input type="checkbox"></div>'+
      '<div class="gl-segmented"><button role="radio">A</button><button role="radio">B</button></div>'+
      '<div><input type="range" min="0" max="100" value="50" step="any"></div>';
    const [button,check,group,range] = host.children;
    const field = check.firstChild, value = range.firstChild;
    const action = mountGlassButton(button), toggle = mountSwitch(field);
    const picker = mountPicker(group,i=>picker.update(i));
    picker.update(0);
    const slider = mountMediaSlider(value,{width:37,height:24});
    function send(el,type,x) {
      const b = el.getBoundingClientRect();
      el.dispatchEvent(new PointerEvent("pointer"+type,{isPrimary:true,bubbles:true,cancelable:true,
        pointerType:"touch",pointerId:10,clientX:b.x+x*b.width,clientY:b.y+b.height/2}));
    }
    const width = el=>el.getBoundingClientRect().width;
    const frame = ()=>new Promise(requestAnimationFrame);
    const assert = (condition,message)=>{ if (!condition) throw Error(message); };
    const solid = () => Math.abs(width(slider.thumb)-37)<.1 && !slider.thumb.style.transform &&
      !slider.layers.some(layer=>layer.enabled()) && !slider.rail.style.getPropertyValue("--gl-pull-left");
    return {
      async start() {
        send(value,"down",.5);
        send(value,"move",1.3);
        for (let n=0;n<60 && width(slider.thumb)<=50;n++) await frame();
        assert(width(slider.thumb)>50 && value.valueAsNumber===100,`Missing initial raised slider (width ${width(slider.thumb)}, value ${value.valueAsNumber})`);
      },
      async reduced() {
        await frame(); await frame();
        assert(solid(),"Reduce Motion left a lifted slider or stretched rail");
        send(value,"up",1.3);
        send(value,"down",.95);
        send(value,"move",.4);
        await frame();
        assert(solid() && value.valueAsNumber<80,"Solid slider must still track a finger");
        send(value,"up",.4);
        send(button,"down",.5);
        await frame();
        assert(Math.abs(width(button.firstChild)-width(button))<.1 &&
          +button.firstChild.style.getPropertyValue("--gl-pressure")===1,"Missing still button feedback");
        send(button,"up",.5);
        for (const [el,control] of [[group,picker],[field,toggle]]) {
          send(el,"down",.25);
          send(el,"move",.75);
          await frame();
          assert(!control.layers.some(layer=>layer.enabled()),"Reduced selection exposed a raised lens");
          send(el,"up",.75);
        }
        await frame();
        assert(field.checked && group.lastChild.ariaChecked==="true","Reduced selection lost a binding");
      },
      async restore() {
        send(value,"down",.4);
        for (let n=0;n<60 && width(slider.thumb)<=50;n++) await frame();
        assert(width(slider.thumb)>50,"Standard lift did not return");
        send(value,"cancel",.4);
        await frame();
        assert(solid(),"Cancelled slider retained its lens");
      },
      destroy() { for (const c of [action,toggle,picker,slider]) c.destroy(); host.remove(); }
    };
  },src);
  try {
    await page.emulateMedia({reducedMotion:"no-preference"});
    await fixture.evaluate(f=>f.start());
    await page.emulateMedia({reducedMotion:"reduce"});
    await fixture.evaluate(f=>f.reduced());
    await page.emulateMedia({reducedMotion:"no-preference"});
    await fixture.evaluate(f=>f.restore());
  } finally {
    await fixture.evaluate(f=>f.destroy());
    await fixture.dispose();
    await page.emulateMedia({reducedMotion:null});
  }
}

// The first decisive sample can precede delivery by an entire hold.
// Check both pan ownership and the binding after capture ends.
async function checkScrollHandoff(page,src) {
  // Reconstruct the three measured movement landmarks as a delayed input
  // packet. Real browser scrolling is checked separately in test-touch-scroll.
  const samples = [];
  const fixtures = new URL("./fixtures/scroll-timing/",import.meta.url);
  for (const family of ["iPhone","iPad"]) for (const suffix of ["","-speed"]) {
    const file = family+suffix+".json";
    const report = JSON.parse(await readFile(new URL(file,fixtures),"utf8"));
    for (const mode of ["light","dark"]) {
      const run = report.modes[mode];
      assert(run.matchingConditions && run.tests.testScrollTiming==="Passed");
      assert.equal(run.tracking.length,suffix ? (mode==="light" ? 14 : 2) : 36);
      for (const r of run.tracking) {
        const label = [file,mode,r.control,r.holdMs,r.speed ?? 300].join(" ");
        const path = [1,10,17].map(d=>[d,Math.round(r.contact["at"+d+"Ms"]*1000)/1000]);
        samples.push({label,path,control:r.control,keep:Math.abs(r.scrollPt)<1,after:r.after});
      }
    }
  }
  await page.evaluate(async ({src,samples})=>{
    const {mountSwitch,mountPicker,mountTouchSlider} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;top:0;left:0;width:280px;z-index:2147483647";
    const root = host.attachShadow({mode:"open"});
    root.innerHTML = '<section style="height:190px;overflow:auto"><slot></slot><div style="height:400px"></div></section>';
    const panel = root.firstChild;
    host.innerHTML = '<span><input type="checkbox"></span>'+
      '<div class="gl-segmented"><button role="radio">A</button><button role="radio">B</button><button role="radio">C</button></div>'+
      '<input type="range" value="50" style="width:200px">';
    const [box,group,range] = host.children, field = box.firstChild;
    const toggle = mountSwitch(field,{spring:{duration:0}});
    const changes = [];
    field.onchange = () => changes.push(field.checked);
    const picker = mountPicker(group,i=>changes.push(i),{spring:{duration:0}});
    picker.update(1);
    const slider = mountTouchSlider(range);
    range.oninput = () => changes.push(range.value);
    function press(target,fraction=.5,pointerType="touch") {
      const b = target.getBoundingClientRect();
      function point(type,dy,ms,dx=0) {
        const event = new PointerEvent("pointer"+type,{bubbles:true,cancelable:true,composed:true,
          isPrimary:true,pointerType,pointerId:17,clientX:b.left+b.width*fraction+dx,clientY:b.top+b.height/2+dy});
        Object.defineProperty(event,"timeStamp",{value:1000+ms});
        return event;
      }
      target.dispatchEvent(point("down",0,0));
      return {
        move(ms,path) {
          const event = point("move",-148,ms);
          if (path) Object.defineProperty(event,"getCoalescedEvents",{
            value:()=>path.map(([distance,time])=>point("move",-distance,time)),
          });
          target.dispatchEvent(event);
        },
        across(dx,ms,interrupt,dy=0) {
          target.dispatchEvent(point("move",dy,ms,dx));
          if (changes.length) throw Error("A press committed before release");
          interrupt?.();
          target.dispatchEvent(point("up",dy,ms+550,dx));
        },
        pan(count=1,cancelable=true) {
          const e = new Event("touchmove",{bubbles:true,cancelable,composed:true});
          Object.defineProperty(e,"touches",{value:Array(count)});
          return !target.dispatchEvent(e);
        },
        end(type="up") { target.dispatchEvent(point(type,-148,1600)); },
      };
    }
    try {
      const grips = [[field,.25],[field,.75],[range,.5],[range,.75],
        ...Array.from(group.children,button=>[button,.5])];
      for (const [target,fraction] of grips) {
        for (const early of [149,150]) {
          const grip = press(target,fraction);
          grip.move(720,[[7,120],[10,early],[24,210]]);
          const keep = (target===range && fraction===.5) || early===150;
          if (grip.pan()!==keep || grip.pan(2) || grip.pan(1,false))
            throw Error("Wrong scroll handoff for "+target.tagName+" at "+early);
          if (keep) {
            panel.setAttribute("inert","");
            panel.removeAttribute("inert");
            if (grip.pan()) throw Error("Interrupted contact kept the scroll view");
          }
          grip.end();
        }
      }
      for (const [target,fraction] of grips) {
        // A pen on a bare rail seeks immediately and rolls back on
        // cancel. Check that independent input pair separately below.
        if (target===range && fraction!==.5) continue;
        const contact = press(target,fraction,"pen");
        contact.move(720);
        if (contact.pan()) throw Error("Pen captured a touch pan");
        contact.end("cancel");
      }
      if (changes.length || field.checked || range.value!=="50") throw Error("Pan or interruption edited a value "+JSON.stringify(changes));
      const pen = press(range,.75,"pen");
      pen.move(720);
      if (pen.pan()) throw Error("A pen seek took touch scrolling");
      pen.end("cancel");
      if (changes.length!==2 || !(+changes[0]>50) || changes[1]!=="50" || range.value!=="50")
        throw Error("Interrupted pen seek failed to roll back "+changes);
      changes.length = 0;
      for (const start of [.25,.75]) {
        const contact = press(field,start);
        contact.move(720);
        if (!contact.pan()) throw Error("A fresh switch hold failed after a pan");
        contact.end();
        if (contact.pan()) throw Error("Completed switch captured the next pan");
        field.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true,cancelable:true}));
      }
      if (field.checked || changes.join()!=="true,false") throw Error("Held switch committed incorrectly "+changes);

      // The rail and the thumb can end at the same x with different
      // results. Keep the hit from before the thumb expanded or moved.
      for (const dir of ["ltr","rtl"]) {
        host.dir = dir;
        const sign = dir==="ltr" ? 1 : -1;
        const dark = dir==="rtl";
        group.style.colorScheme = dark ? "dark" : "light";
        group.style.color = dark ? "white" : "black";
        const bare = sign>0 ? .75 : .25;
        for (const ms of [80,450]) {
          for (const checked of [false,true]) {
            field.checked = checked;
            toggle.refresh();
            await new Promise(requestAnimationFrame);
            const direction = checked ? sign : -sign;
            const x = checked ? 1-bare : bare;
            changes.length = 0;
            press(field,x).across(direction*96,ms,()=>{
              panel.setAttribute("aria-disabled","true");
              panel.removeAttribute("aria-disabled");
            });
            if (changes.length || field.checked!==checked) throw Error("Interrupted rail press committed");
            press(field,x).across(direction*96,ms);
            field.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true,cancelable:true}));
            if (field.checked===checked || changes.join()!==String(!checked))
              throw Error("Wrong rail release "+dir+" "+ms+" "+checked);
          }
          for (const direction of [-1,1]) {
            changes.length = 0;
            const offset = group.offsetWidth/3*direction*sign;
            const held = press(group.children[1]);
            held.across(offset,ms,()=>{
              if (held.pan()!==(ms===450)) throw Error("Wrong diagonal ownership");
            },-148);
            if (changes.join()!==(ms===450 ? String(1+direction) : ""))
              throw Error("Wrong release on diagonal "+dir+" "+ms+" "+changes);
            changes.length = 0;
            press(group.children[1]).across(3*offset,ms,undefined,-350);
            if (changes.length) throw Error("Released past the end of the picker");
          }
          changes.length = 0;
          for (const [i,d] of [[0,sign],[2,-sign]]) {
            for (const [distance,landing] of [[20,i],[group.offsetWidth*2/3,2-i]]) {
              changes.length = 0;
              press(group.children[i]).across(d*distance,ms,()=>{
                if (group.querySelector("[data-pressed]")!==group.children[landing] ||
                    group.children[1].getAttribute("aria-checked")!=="true" ||
                    +group.style.getPropertyValue("--gl-index")!==1 ||
                    +group.style.getPropertyValue("--gl-lift")!==0)
                  throw Error("Unselected press missed the label or moved the lens "+[dir,i,landing]);
                if (matchMedia("(prefers-contrast: no-preference) and (forced-colors: none)").matches &&
                    CSS.supports("color","light-dark(black,white)")) {
                  const style = getComputedStyle(group.children[landing]);
                  const ctx = document.createElement("canvas").getContext("2d");
                  ctx.fillStyle = style.color;
                  ctx.fillRect(0,0,1,1);
                  const alpha = ctx.getImageData(0,0,1,1).data[3]/255 * Number(style.opacity);
                  if (Math.abs(alpha-(dark ? .41 : .20))>.01)
                    throw Error("Unexpected unselected label contrast "+[dir,style.color,alpha]);
                }
              });
              if (changes.length!==1 || changes[0]!==landing)
                throw Error("Wrong unselected drag release "+dir+" "+ms+" "+changes);
              changes.length = 0;
              press(group.children[i]).across(d*distance,ms,()=>{
                group.children[landing].disabled = true;
                group.children[landing].disabled = false;
              });
              if (changes.length) throw Error("Unselected drag committed a revoked option");
            }
          }
        }
      }
      host.dir = "ltr";
      const targets = {Toggle:[field,.25],Picker:[group.children[1],.5],Slider:[range,.5],SliderTrack:[range,.75]};
      for (const {label,control,path,keep,after} of samples) {
        changes.length = 0;
        const grip = press(...targets[control]);
        grip.move(path.at(-1)[1]+450,path);
        if (grip.pan()!==keep || changes.length) throw Error("Native scroll handoff mismatch "+label);
        grip.end(keep ? "up" : "cancel");
        const index = [...group.querySelectorAll("button")].findIndex(b=>b.getAttribute("aria-checked")==="true");
        const actual = "Alerts "+Number(field.checked)+", range "+index+", level "+range.value;
        if (actual!==after || changes.join()!==(field.checked ? "true" : ""))
          throw Error("Native binding mismatch "+label+" "+actual+" "+changes);
        field.checked = false;
        toggle.refresh();
      }
    } finally {
      for (const control of [toggle,picker,slider]) control.destroy();
      host.remove();
    }
  },{src,samples});
}

// The control stays in light DOM. A panel wrapped around the slot can
// interrupt the edit without moving or disabling the control itself.
async function checkSlottedControls(page,src) {
  await page.evaluate(async src=>{
    const {mountSwitch,mountGlassButton,mountPicker,mountTouchSlider} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;top:0;left:0;width:252px;z-index:2147483647";
    const root = host.attachShadow({mode:"open"});
    root.innerHTML = '<section><slot></slot></section><slot name="other"></slot>';
    const gate = root.firstChild;
    const panel = host.appendChild(document.createElement("div"));
    panel.innerHTML = '<button type="button"><span>Go</span></button><div><input type="checkbox"></div>'+
      '<div class="gl-segmented"><button role="radio">A</button><button role="radio">B</button></div>'+
      '<input type="range" value="50" style="width:252px">';
    const [button,box,group,range] = panel.children, field = box.firstChild;
    const action = mountGlassButton(button,{spring:{duration:0}}), toggle = mountSwitch(field,{spring:{duration:0}});
    const slider = mountTouchSlider(range);
    let commits = 0;
    const picker = mountPicker(group,i=>{ commits++; picker.update(i); });
    picker.update(0);
    function send(el,type,x) {
      const b = el.getBoundingClientRect();
      el.dispatchEvent(new PointerEvent("pointer"+type,{composed:true,bubbles:true,cancelable:true,
        isPrimary:true,pointerType:"touch",pointerId:2,clientX:b.x+x*b.width,clientY:b.y+b.height/2}));
    }
    const frame = ()=>new Promise(requestAnimationFrame);
    async function press(change,enabled=false) {
      send(button,"down",.5);
      await frame();
      change();
      await frame(); await frame();
      if (+button.firstChild.style.getPropertyValue("--gl-pressure")!==Number(enabled))
        throw Error("Button pressure crossed the slot boundary");
      send(button,"up",.5);
      for (const [el,x] of [[field,.2],[group,.25],[range,.5]]) {
        send(el,"down",x);
        send(el,"move",.8);
        change();
        send(el,"up",.8);
      }
      if (field.checked!==enabled || commits!==Number(enabled) || (enabled ? range.valueAsNumber<=50 : range.valueAsNumber!==50))
        throw Error("Incorrect slotted switch, picker or range binding");
    }
    try {
      gate.setAttribute("aria-disabled","true");
      await press(()=>{});
      gate.removeAttribute("aria-disabled");
      await press(()=>{ gate.inert=true; gate.inert=false; });
      await press(()=>{ panel.slot="other"; panel.slot=""; });
      await press(()=>{ gate.remove(); root.prepend(gate); });
      await press(()=>{ panel.slot=""; },true);
    } finally {
      for (const control of [action,toggle,picker,slider]) control.destroy();
      host.remove();
    }
  },src);
}

// Use trusted mouse input. A rejected pointerdown can still produce a
// browser click, including after the panel becomes available again.
async function checkPanelInput(page,src) {
  const panel = await page.evaluateHandle(async src=>{
    const {mountStepper,mountSwitch,mountTabDock,mountSplitPanes,mountGlassButton,mountPopover,mountPicker} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;top:4px;left:4px;width:300px;z-index:2147483647";
    const root = host.attachShadow({mode:"open"});
    root.innerHTML = '<span><input type="checkbox"></span><div style="height:60px"><div></div><div></div></div>'+
      '<input hidden type="number" value="0"><span><button>−</button><button>+</button></span>'+
      '<nav><div data-gl-section="tabs"><button role="tab" id="a" aria-controls="one">A</button>'+
      '<button role="tab" id="b" aria-controls="two">B</button></div></nav>'+
      '<section id="one"></section><section id="two"></section><input id="editor">'+
      '<button><span>Details</span></button><dialog>Details</dialog>'+
      '<div class="gl-segmented"><button role="radio">A</button><button role="radio">B</button></div>';
    const [wrap,panes,field,buttons,nav,,,editor,opener,dialog,group] = root.children;
    const checkbox = wrap.firstChild, [minus,plus] = buttons.children;
    minus.type = plus.type = "button";
    await Promise.all(["layout","editor"].map(name=>new Promise((resolve,reject)=>{
      const link = root.appendChild(document.createElement("link"));
      link.rel = "stylesheet";
      link.onload = resolve;
      link.onerror = reject;
      link.href = new URL(name+".css",new URL(src,location.href));
    })));
    const commits = [];
    const toggle = mountSwitch(checkbox);
    const split = mountSplitPanes(panes,{initial:100,onResize:x=>commits.push(x)});
    const stepper = mountStepper(field,{decrement:minus,increment:plus,repeatDelay:60000});
    const dock = mountTabDock(nav,{adaptive:{container:host},onChange:key=>{ commits.push(key); editor.focus(); }});
    const button = mountGlassButton(opener,{spring:{duration:0}});
    const popup = mountPopover({opener,dialog});
    const picker = mountPicker(group,i=>{ picker.update(i); editor.focus(); });
    picker.update(0);
    return {host,checkbox,plus,editor,opener,dialog,choice:group.lastChild,divider:split.divider,tab:root.getElementById("b"),
      read:()=>[checkbox.checked,field.valueAsNumber,split.value,dock.value,commits.slice()],
      destroy(){for(const control of [picker,popup,button,dock,stepper,toggle,split]) control.destroy(); host.remove();}};
  },src);
  async function press(name,dx=0) {
    const [x,y] = await panel.evaluate((p,key)=>{
      const b=p[key].getBoundingClientRect();
      return [b.left+b.width/2,b.top+b.height/2];
    },name);
    await page.mouse.move(x,y);
    await page.mouse.down();
    if (dx) await page.mouse.move(x+dx,y);
  }
  try {
    await panel.evaluate(p=>p.host.setAttribute("aria-disabled","true"));
    await press("opener");
    assert(await panel.evaluate(async p=>{
      await new Promise(requestAnimationFrame);
      return !p.opener.firstChild.style.getPropertyValue("--gl-pressure");
    }),"Blocked popover button reacted to a press");
    await page.mouse.up();
    assert(await panel.evaluate(p=>!p.dialog.open),"Popover crossed a disabled shadow host");
    for (const key of ["checkbox","tab","divider","plus"]) {
      await press(key,key==="divider" ? 34 : 0);
      if (key==="plus") await panel.evaluate(p=>p.host.removeAttribute("aria-disabled"));
      await page.mouse.up();
    }
    for (const key of ["checkbox","opener"]) {
      await panel.evaluate((p,key)=>p[key].disabled=true,key);
      await press(key);
      await panel.evaluate((p,key)=>p[key].disabled=false,key);
      await page.mouse.up();
      assert(await panel.evaluate(p=>!p.checkbox.checked && !p.dialog.open),key+" accepted a disabled press");
    }
    await press("checkbox",22);
    await panel.evaluate(p=>{
      p.host.setAttribute("aria-disabled","TRUE");
      p.host.removeAttribute("aria-disabled");
    });
    await page.mouse.up();
    assert.deepEqual(await panel.evaluate(p=>p.read()),[false,0,100,"a",[]]);
    await panel.evaluate(p=>p.plus.addEventListener("focus",()=>p.editor.focus(),{once:true}));
    await press("plus");
    await page.mouse.up();
    assert(await panel.evaluate(p=>p.editor.matches(":focus") && p.read()[1]===0));
    await press("plus");
    await panel.evaluate(p=>p.editor.focus());
    assert(await panel.evaluate(p=>!p.plus.hasAttribute("data-gl-stepping")));
    await page.mouse.up();
    await press("checkbox",22);
    await page.mouse.up();
    await press("divider",34);
    await page.mouse.up();
    await press("tab");
    await page.mouse.up();
    assert.deepEqual(await panel.evaluate(p=>p.read()),[true,1,134,"b",[134,"b"]]);
    assert(await panel.evaluate(p=>p.editor.matches(":focus")),"Dock overrode the host's new focus");
    await press("choice");
    await page.mouse.up();
    assert(await panel.evaluate(p=>p.editor.matches(":focus") && p.choice.ariaChecked==="true"),
      "Picker overrode the host's new focus");
    await press("opener");
    await page.mouse.up();
    assert(await panel.evaluate(p=>p.dialog.open),"Enabled popover did not reopen");
  } finally {
    await panel.evaluate(p=>p.destroy());
    await panel.dispose();
  }
}

// The browser clock must not cause duplicate changes on release or burst
// edits after a delayed frame. Advance only the stepper's timeout queue.
async function checkStepperRepeat(page,src) {
  await page.evaluate(async src=>{
    const {mountStepper} = await import(src);
    const form = document.body.appendChild(document.createElement("form"));
    form.style.cssText = "position:fixed;top:0;left:0;z-index:2147483647";
    form.innerHTML = '<input hidden type="number" min="-100" max="100" value="0">'+
      '<span><button type="button">−</button><button type="button">+</button></span>';
    const [field,group] = form.children, [minus,plus] = group.children;
    const save = [window.setTimeout,window.clearTimeout];
    const clock = Object.getOwnPropertyDescriptor(performance,"now");
    const pending = new Map(), changes = [], inputs = [];
    let now = 0, id = 0, control;
    const assert = (ok,message)=>{ if (!ok) throw Error(message); };
    function tick(ms) {
      now += ms;
      for (const [id,t] of [...pending]) if (t.at<=now) {
        pending.delete(id);
        t.fn();
      }
    }
    function send(el,type,y=0,pointerType="touch") {
      const b = el.getBoundingClientRect();
      const event = new PointerEvent("pointer"+type,{bubbles:true,cancelable:true,composed:true,
        pointerType,pointerId:5,isPrimary:true,clientX:b.left+b.width/2,clientY:b.top+b.height/2+y});
      Object.defineProperty(event,"timeStamp",{value:now});
      el.dispatchEvent(event);
    }
    function prevented(count=1,cancelable=true) {
      const move = new Event("touchmove",{bubbles:true,cancelable});
      Object.defineProperty(move,"touches",{value:Array(count)});
      return !plus.dispatchEvent(move);
    }
    function scrollingHost() {
      // The button group is slotted into a scrolling shadow tree. Its
      // ordinary parent chain ends at a fixed, non-scrolling form.
      const host = form.appendChild(document.createElement("div"));
      const root = host.attachShadow({mode:"open"});
      root.innerHTML = '<div style="height:84px;width:200px;overflow:auto"><slot></slot><div></div></div>';
      const viewport = root.firstChild, filler = viewport.lastChild;
      host.append(group);
      send(plus,"down");
      tick(502);
      send(plus,"up");
      assert(changes.join()==="1","An empty scroll container delayed a standalone stepper");
      filler.style.height = "240px";
      assert(viewport.scrollHeight>viewport.clientHeight,"Missing scroll fixture");
      send(plus,"down");
      tick(80);
      send(plus,"move",-12);
      assert(!prevented() && !pending.size,"Early swipe failed to yield to the scroll view");
      tick(800);
      send(plus,"up");
      send(plus,"down");
      tick(100);
      send(plus,"move",-3);
      tick(120);
      send(plus,"move",-48);
      assert(prevented() && !prevented(2) && !prevented(1,false),"Late exit took over pinch zoom or lost the contact");
      send(minus,"move");
      tick(900);
      send(minus,"up");
      assert(changes.join()==="1" && !pending.size && !prevented(),"Returning after an exit restarted a stepper");
      send(plus,"down");
      tick(590);
      assert(changes.length===1,"Standalone deadline used inside a scroll view");
      send(plus,"up");
      assert(changes.join()==="1,2","Short hold lost its single lift edit");
      send(plus,"down");
      tick(220);
      send(minus,"move");
      assert(prevented(),"The browser could take a seam crossing");
      tick(431);
      assert(changes.length===2,"Scroll grace expired early");
      tick(1);
      tick(502);
      send(plus,"move");
      for (const delay of [502,502,502,102]) tick(delay);
      send(plus,"up");
      assert(changes.join()==="1,2,1,0,1,2,3,4" && !pending.size,"Crossing reset the scroll-host clock");
      send(plus,"down");
      tick(652);
      send(plus,"cancel");
      tick(1000);
      assert(changes.at(-1)===5 && !pending.size && !prevented(),"Cancellation retained a repeat");
      send(plus,"down",0,"mouse");
      assert(changes.at(-1)===6,"A scroll view delayed the mouse press");
      tick(500);
      send(plus,"up",0,"mouse");
      assert(changes.at(-1)===7 && !pending.size,"A scroll view changed mouse repeat");
      send(plus,"down",0,"pen");
      tick(900);
      send(minus,"move",0,"pen");
      send(minus,"up",0,"pen");
      assert(changes.at(-1)===7 && !pending.size,"Pen adopted touch repeat or seam crossing");
      control.destroy();
      control = mountStepper(field,{decrement:minus,increment:plus});
      send(plus,"down");
      tick(900);
      assert(changes.at(-1)===7 && !pending.size,"Default stepper began repeating");
      send(plus,"up");
      assert(changes.at(-1)===8,"Default stepper lost its lift edit");
      control.destroy();
      control = mountStepper(field,{decrement:minus,increment:plus,touchRepeat:true});
      assert(inputs.join()===changes.join(),"Unpaired scroll-host edits");
      form.append(group);
      host.remove();
      inputs.length = changes.length = 0;
      field.value = "0";
      control.refresh();
    }
    try {
      Object.defineProperty(performance,"now",{value:()=>now,configurable:true});
      window.setTimeout = (fn,delay)=>{ pending.set(++id,{fn,at:now+delay}); return id; };
      window.clearTimeout = id=>pending.delete(id);
      field.onchange = ()=>changes.push(field.valueAsNumber);
      field.oninput = ()=>inputs.push(field.valueAsNumber);
      control = mountStepper(field,{decrement:minus,increment:plus,touchRepeat:true});
      scrollingHost();
      send(plus,"down");
      tick(367);
      assert(!changes.length,"Short touch fired early");
      send(plus,"up");
      assert(changes.join()==="1" && !pending.size,"Short touch did not commit once");
      send(plus,"down");
      for (let n=0;n<43;n++) {
        const interval = n<5 ? 502 : n<20 ? 102 : 52;
        tick(interval-1);
        assert(changes.length===n+1,"Early repeat");
        tick(1);
        assert(changes[n+1]===n+2 && pending.size===1,"Missed repeat");
      }
      send(plus,"up");
      assert(changes.length===44 && !pending.size,"Extra lift edit");
      send(plus,"down");
      tick(502); tick(502);
      send(minus,"move");
      tick(502); tick(502); tick(502); tick(102); tick(102);
      send(minus,"up");
      assert(changes.slice(-7).join()==="45,46,45,44,43,42,41","Crossing restarted the repeat clock");
      send(minus,"down");
      tick(2400);
      tick(1);
      assert(changes.at(-1)===40,"Stalled clock replayed missed ticks");
      send(minus,"move",-125);
      tick(5000);
      send(minus,"up");
      assert(changes.at(-1)===40 && !pending.size,"Leaving the control did not stop repeat");
      for (const action of ["cancel","reset","change","remount","field","fieldRepeat","limit","disable",
          "removeHalf","inertHalf","hideHalf","destroy"]) {
        send(plus,"down");
        if (action==="cancel") send(plus,"cancel");
        if (action==="reset") form.reset();
        if (action==="change") field.dispatchEvent(new Event("input"));
        if (action==="remount") { group.remove(); form.append(group); }
        if (action==="field" || action==="fieldRepeat") {
          field.remove(); form.prepend(field);
          if (action==="fieldRepeat") tick(502);
        }
        if (action==="limit") field.max="90";
        if (action==="disable") { plus.disabled=true; plus.disabled=false; }
        if (action==="removeHalf") { plus.remove(); group.append(plus); }
        if (action==="inertHalf") { plus.inert=true; plus.inert=false; }
        if (action==="hideHalf") { plus.hidden=true; plus.hidden=false; }
        if (action.endsWith("Half")) tick(502);
        if (action==="destroy") control.destroy();
        send(plus,"up");
        tick(1000);
        assert(!pending.size && !group.querySelector("[data-gl-stepping]") && changes.at(-1)===40,
          "Interrupted repeat committed after "+action);
      }
      assert(inputs.slice(0,-1).join()===changes.join(),"Unpaired stepper input and change");
    } finally {
      control?.destroy();
      [window.setTimeout,window.clearTimeout] = save;
      if (clock) Object.defineProperty(performance,"now",clock);
      else delete performance.now;
      form.remove();
    }
  },src);
}
