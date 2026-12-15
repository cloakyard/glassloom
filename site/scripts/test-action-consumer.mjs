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
    commands.triggers[0].click();
    const order = [...root.querySelectorAll('[role="menuitem"]')].map(el => el.getAttribute("aria-label"));
    source = {};
    const stale = commands.invoke("scan");
    commands.destroy();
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
