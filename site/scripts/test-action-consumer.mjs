import assert from "node:assert/strict";

// Install two independent command contexts. Detaching one must not steal
// shortcuts, select a stale provider or dismiss another host's presentation.
export async function checkActionConsumer(page,src) {
  const result = await page.evaluate(async src => {
    const {mountCommands,placeCommandGroup,importFromDevices,mountShareLink,mountSwipeActions} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    const bar = root.appendChild(document.createElement("div"));
    const target = root.appendChild(document.createElement("button"));
    const other = document.body.appendChild(document.createElement("button"));
    const actions = [];
    let source = {scan:() => actions.push("scan")};
    const group = importFromDevices(() => source);
    const before = {id:"before",items:[{id:"mark",label:"Mark",shortcut:"Ctrl+M",run:() => actions.push("mark")}]};
    const groups = placeCommandGroup([group],"devices","before",before);
    const commands = mountCommands(root,{bar,menus:[{label:"File",groups}],apple:false});
    const press = el => el.dispatchEvent(new KeyboardEvent("keydown",{key:"m",ctrlKey:true,bubbles:true,cancelable:true}));
    const scoped = [press(other),press(target)];
    // A desktop command list is fully available on the first paint.
    // Switch the same trigger to touch and check the flipped reveal.
    bar.style.cssText = "position:fixed;bottom:6px;right:6px";
    const popup = root.querySelector(".gl-command-popup");
    popup.style.cssText = "position:fixed;inset:auto;margin:0;width:220px;height:160px";
    commands.triggers[0].click();
    const desktop = popup.getBoundingClientRect();
    if (popup.getAnimations().length || document.activeElement !== popup ||
        !popup.contains(document.elementFromPoint(desktop.left+18,desktop.top+18)))
      throw Error("Desktop commands were masked on opening");
    commands.close();
    commands.triggers[0].dispatchEvent(new PointerEvent("pointerdown",
      {pointerType:"touch",isPrimary:true,bubbles:true}));
    commands.triggers[0].dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true}));
    const [reveal] = popup.getAnimations();
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      reveal.pause();
      reveal.currentTime = 0;
      const box = popup.getBoundingClientRect();
      const hit = (x,y) => popup.contains(document.elementFromPoint(x,y));
      if (document.activeElement !== popup || !hit(box.right-12,box.bottom-10) ||
          hit(box.left+18,box.top+18)) throw new Error("Menu missed its opener after flipping");
      reveal.currentTime = 130;
      const soft = getComputedStyle(popup).filter;
      reveal.currentTime = 360;
      if (soft === getComputedStyle(popup).filter || !hit(box.left+18,box.top+18))
        throw new Error("Menu did not sharpen and expand to its far edge");
    }
    const order = [...root.querySelectorAll('[role="menuitem"]')].map(el => el.getAttribute("aria-label"));
    source = {};
    const stale = commands.invoke("scan");
    commands.destroy();
    if (reveal && reveal.playState !== "idle") throw new Error("Detached menu kept animating");
    scoped.push(press(target));

    const swipe = mountSwipeActions(root,{button:target,activate:() => actions.push("tap"),
      leading:[{label:"Pin",color:"green",run:() => actions.push("pin")}]});
    swipe.reveal("leading");
    target.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true,cancelable:true}));
    swipe.destroy();

    const dialog = root.appendChild(document.createElement("dialog"));
    const results = [];
    let release;
    const request = new Promise(resolve => { release = resolve; });
    const link = mountShareLink(target,{dialog,item:() => ({text:"Keep & retry"}),
      share:() => { actions.push("choose"); return request; },
      copy:async () => { throw new DOMException("Denied","NotAllowedError"); },
      onResult:value => results.push(value)});
    target.click();
    dialog.querySelector("button:last-child").click();
    target.click();
    const locked = link.busy && !dialog.open;
    release();
    await request;
    target.click();
    dialog.querySelector("button:nth-child(2)").click();
    await Promise.resolve();
    const returned = document.activeElement === target;
    link.destroy();
    root.remove();
    other.remove();
    return {scoped,order,stale,actions,results,locked,returned};
  },src);
  assert.deepEqual(result,{scoped:[true,false,true],order:["Mark","Take Photo","Scan Document","Add Sketch"],
    stale:false,actions:["mark","pin","choose"],results:["HandedOff","Failed"],locked:true,returned:true});
  return result;
}
