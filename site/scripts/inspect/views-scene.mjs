import {isDeepStrictEqual} from "node:util";
import {quiet,withTouch} from "./contact.mjs";

export const views = {path:"/editor.html",name:"Views",source:"ports/web/example/editor.html#dock",
  implementation:"ports/web/editor-dock.mjs",scenarios:["key-return","drag-switch","drag-reverse","drag-cancel"]};

// Observe the shipped app. No access to note, title, artwork or clipboard data.
function watchDock() {
  const dock = document.getElementById("dock");
  const ids = ["edit","preview"];
  const tabs = ids.map(id=>document.getElementById(id));
  const panels = ["panel","page"].map(id=>document.getElementById(id));
  const marker = dock.querySelector(".gl-selection-face");
  const events = {down:0,up:0,cancel:0,trusted:true,changes:0};
  for (const type of ["down","up","cancel"]) dock.addEventListener("pointer"+type,e => {
    events[type]++;
    events.trusted &&= e.isTrusted && e.pointerType==="touch";
  },true);
  // Each selection changes the first tab once, even if the app immediately
  // changes back and the final attributes look right.
  new MutationObserver(records=>events.changes+=records.length)
    .observe(tabs[0],{attributeFilter:["aria-selected"]});
  function box(el) {
    const {x,y,width,height} = el.getBoundingClientRect();
    return {x:x+width/2,y:y+height/2,width,height};
  }
  return () => {
    const bounds = tabs.map(box);
    return {events,bounds,face:box(marker),
      lift:Number(marker.style.getPropertyValue("--gl-lens-lift")),
      pressed:dock.hasAttribute("data-gl-pressed"),tracking:dock.hasAttribute("data-gl-tracking"),
      moving:dock.getAnimations({subtree:true}).some(a=>a.playState==="running"),
      hit:tabs.map((tab,i)=>tab.contains(document.elementFromPoint(bounds[i].x,bounds[i].y))),
      highlight:tabs.findIndex(tab=>tab.hasAttribute("data-gl-highlight")),
      focused:tabs.indexOf(document.activeElement),indexes:tabs.map(tab=>tab.tabIndex),
      selected:tabs.map(tab=>tab.getAttribute("aria-selected")==="true"),
      panels:panels.map(panel=>panel?.checkVisibility({opacityProperty:true,visibilityProperty:true}) ?? false),
      linked:panels.every((panel,i)=>panel?.getAttribute("aria-labelledby")===ids[i] &&
        tabs[i].getAttribute("aria-controls")===panel.id)};
  };
}

// Query only the two known controls in Chromium's accessibility tree. Return
// matches and booleans rather than arbitrary names from the loaded document.
async function accessibleTabs(session) {
  const {root} = await session.send("DOM.getDocument",{depth:0});
  return Promise.all([["edit","Edit","panel"],["preview","Preview","page"]].map(async ([id,name,panel])=>{
    const {nodeId} = await session.send("DOM.querySelector",{nodeId:root.nodeId,selector:"#"+id});
    if (!nodeId) return null;
    const {nodes} = await session.send("Accessibility.getPartialAXTree",{nodeId,fetchRelatives:false});
    const [node] = nodes;
    const prop = key=>node?.properties?.find(p=>p.name===key)?.value.value;
    return {named:!node?.ignored && node?.role?.value==="tab" && node?.name?.value===name,
      controls:prop("controls")==null ? null : prop("controls")===panel,selected:prop("selected") ?? null,focused:prop("focused")===true};
  }));
}

export async function replayViews(page,scene,scenario,onCheckpoint,{reducedMotion}) {
  const keyboard = scenario==="key-return";
  const checks = [], observations = {input:keyboard ? "keyboard" : "touch",checkpoints:[]};
  const result = {checks,observations};
  const check = (name,actual,expected,pass=isDeepStrictEqual(actual,expected)) => checks.push({name,actual,expected,pass});
  const group = page.getByRole("tablist",{name:scene.name,exact:true});
  check("dock.visible",await group.count(),1);
  for (const [id,name] of [["edit","Edit"],["preview","Preview"]]) {
    const tab = group.getByRole("tab",{name,exact:true});
    check(id+".unique",await tab.and(page.locator("#"+id)).count(),1);
  }
  check("dock.lens",await page.locator("#dock .gl-selection-face").count(),1);
  if (checks.some(c=>!c.pass)) return result;
  const observe = await page.evaluateHandle(watchDock);
  const session = await page.context().newCDPSession(page);
  const geometry = () => observe.evaluate(fn=>fn());
  const read = async () => ({...await geometry(),ax:await accessibleTabs(session)});
  let bounds;
  async function sample(phase,selected,changes,highlight=-1) {
    await quiet(page,geometry);
    const state = await read();
    bounds ??= state.bounds;
    observations.checkpoints.push({phase,...state});
    const verify = (prop,...args) => check(phase+"."+prop,...args);
    const pressed = highlight!==-1;
    const expected = [selected===0,selected===1];
    verify("selected",state.selected,expected);
    verify("panels",state.panels,expected);
    verify("linked",state.linked,true);
    verify("indexes",state.indexes,expected.map(active=>active ? 0 : -1));
    verify("focused",state.focused,selected);
    // Chromium drops the link to a hidden panel from its exposed tree.
    // Require the visible relation and keep checking both IDREFs in the DOM.
    verify("ax",state.ax,expected.map((active,i)=>({named:true,
      controls:active || state.ax[i]?.controls!=null ? true : null,selected:active,focused:active})));
    verify("bounds",state.bounds,bounds);
    verify("hit",state.hit,[true,true]);
    verify("targets",state.bounds,">=44",state.bounds.every(b=>Math.min(b.width,b.height)>=44));
    verify("changes",state.events.changes,changes);
    verify("trusted",state.events.trusted,true);
    verify("pressed",state.pressed,pressed);
    verify("tracking",state.tracking,pressed && phase!=="held");
    verify("highlight",state.highlight,highlight);
    verify("lift",state.lift,Number(pressed && !reducedMotion));
    verify("moving",state.moving,false);
    const anchor = bounds[pressed ? highlight : selected];
    const raised = pressed && !reducedMotion;
    verify("alignment",state.face.x,anchor.x,Math.abs(state.face.x-anchor.x)<(raised ? 6 : .1));
    verify("width",state.face.width,raised ? ">"+anchor.width : anchor.width,
      raised ? state.face.width>anchor.width : Math.abs(state.face.width-anchor.width)<.1);
    await onCheckpoint(phase,state,read);
    return state;
  }
  // Keep the scoped accessibility session alive through the final stability
  // check. Closing the isolated browser context detaches it.
  await page.keyboard.press("Tab");
  await sample("initial",0,0);
  if (checks.some(c=>!c.pass)) return result;
  if (keyboard) {
    await page.keyboard.press("ArrowRight");
    await sample("preview",1,1);
    await page.keyboard.press("Home");
    await sample("final",0,2);
  } else {
    const [from,to] = bounds;
    await withTouch(page,async touch=>{
      await touch.start(from.x,from.y);
      await sample("held",0,0,0);
      const sweep = async (a,b) => {
        for (let step=1;step<=5;step++)
          await touch.move(a.x+(b.x-a.x)*step/5,a.y+(b.y-a.y)*step/5);
      };
      await sweep(from,to);
      await sample("crossed",0,0,1);
      if (scenario==="drag-reverse") {
        await sweep(to,from);
        await sample("reversed",0,0,0);
      }
      if (scenario==="drag-cancel") await touch.cancel();
      else await touch.lift();
    });
    const commit = Number(scenario==="drag-switch");
    const final = await sample("final",commit,commit);
    check("input.down",final.events.down,1);
    check("input.up",final.events.up,Number(scenario!=="drag-cancel"));
    check("input.cancel",final.events.cancel,Number(scenario==="drag-cancel"));
  }
  return result;
}
