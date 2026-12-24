import assert from "node:assert/strict";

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
    dialog.className = "gl-sheet";
    const sheet = mountPresentation(dialog,{initial:dialog.querySelector("button"),
      closeButton:dialog.lastElementChild,onDismiss:() => dismissals++});
    const closeEvent = () => new Promise(resolve => dialog.addEventListener("close",resolve,{once:true}));
    button.focus();
    sheet.open(button);
    const [entry] = dialog.getAnimations();
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced ? entry : !entry?.effect.getKeyframes()[0].translate)
      throw Error("Sheet motion ignored placement or accessibility");
    dialog.querySelector("button").dispatchEvent(new KeyboardEvent("keydown",{key:"Tab",bubbles:true}));
    const skipped = document.activeElement === dialog.lastElementChild;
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
    dialog.className = "";
    const cancel = dialog.lastElementChild;
    const confirmation = mountConfirmation({opener:button,dialog,cancel,confirm:dialog.querySelector("button")});
    confirmation.open();
    const [alert] = dialog.getAnimations();
    if (document.activeElement!==cancel || (reduced ? alert : !alert?.effect.getKeyframes()[0].scale))
      throw Error("Confirmation lost cancel focus or its opening spring");
    cancel.click();
    confirmation.destroy();
    confirmation.open();
    if (dialog.open || document.activeElement!==button || (alert && alert.playState!=="idle"))
      throw Error("Interrupted confirmation retained motion or focus");
    host.remove();
    return {actions,focused,width,skipped,native,reopened,dismissals};
  },src);

  await style.evaluate(el => el.remove());

  const layout = await page.addStyleTag({url:new URL("layout.css",new URL(src,page.url())).href});
  try {
    await page.evaluate(async src => {
      const {mountGlassButton} = await import(src);
      const button = document.body.appendChild(document.createElement("button"));
      button.style.cssText = "position:fixed;left:20px;top:20px;z-index:1000";
      button.innerHTML = "<span>Soundings</span>";
      const face = button.firstChild;
      let clicks = 0;
      button.onclick = () => clicks++;
      const control = mountGlassButton(button);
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
      const send = (type,x=40) => button.dispatchEvent(new PointerEvent("pointer"+type,{
        isPrimary:true,bubbles:true,pointerType:"touch",pointerId:13,clientX:x,clientY:35,
      }));
      const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const raised = () => +face.style.getPropertyValue("--gl-pressure")>.98;
      try {
        send("down");
        await until(raised);
        if (width()!==rest || Math.abs(scale()-(reduced?1:1.13))>.015 || control.layer.target!==face)
          throw Error("Button pressure changed its target or missed its optical face");
        send("move",21+rest);
        await until(() => !face.style.getPropertyValue("--gl-pressure"));
        send("move");
        await until(raised);
        button.disabled = true;
        await until(() => !face.style.getPropertyValue("--gl-pressure"));
        send("up");
        button.disabled = false;
        if (clicks) throw Error("Pressure synthesized a click");
        button.click();
        send("down");
        await until(raised);
        control.destroy();
        send("up");
        if (clicks!==1 || control.layer.enabled() || face.style.getPropertyValue("--gl-pressure") ||
            button.classList.contains("gl-button")) throw Error("Button retained a grip after teardown");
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
