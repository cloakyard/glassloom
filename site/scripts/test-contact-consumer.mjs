import assert from "node:assert/strict";

// A list can change underneath a held contact without resizing the window.
export async function checkContactConsumer(page,src) {
  const style = await page.addStyleTag({url:new URL("presentation.css",new URL(src,page.url())).href});
  const result = await page.evaluate(async src => {
    const {mountSwipeActions,mountPresentation} = await import(src);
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
    const sheet = mountPresentation(dialog,{initial:dialog.querySelector("button"),
      closeButton:dialog.lastElementChild,onDismiss:() => dismissals++});
    const closeEvent = () => new Promise(resolve => dialog.addEventListener("close",resolve,{once:true}));
    button.focus();
    sheet.open(button);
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
    host.remove();
    return {actions,focused,width,skipped,native,reopened,dismissals};
  },src);

  await style.evaluate(el => el.remove());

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
