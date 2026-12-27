import {isDeepStrictEqual} from "node:util";
import {quiet} from "./contact.mjs";

export const searchScenes = {
  "coast/search": {path:"/explore.html",name:"Search",source:"ports/web/example/explore.html#coast-query",
    implementation:"ports/web/tab-search.mjs",scenarios:["submit","escape","back","resume"]},
};

// Only this known example's control geometry, enumerated stages and
// comparisons with the synthetic query may leave the inspection page.
function readSearch() {
  const get = selector=>document.querySelector(selector);
  const bar = get(".bar"), field = get("#coast-query");
  const trigger = get("[data-gl-search-field] button");
  const back = get("[data-gl-search-back]"), close = get("[data-gl-search-close]");
  const box = el=>{
    const {left,top,width,height} = el.getBoundingClientRect();
    return [left,top,width,height].map(n=>Math.round(n*100)/100);
  };
  const hit = el=>{
    const [x,y,w,h] = box(el);
    return el.contains(document.elementFromPoint(x+w/2,y+h/2));
  };
  const stage = bar.dataset.glTabSearch;
  const wide = bar.hasAttribute("data-gl-search-wide");
  const tabs = get("[data-gl-tab-rail]");
  return {stage:["tabs","selected","editing"].includes(stage) ? stage : null,wide,
    rail:box(tabs),field:box(field),back:box(back),
    closeHidden:getComputedStyle(close).visibility==="hidden",
    hit:hit(stage==="tabs" ? trigger : field),
    returnHit:stage==="tabs" || (stage==="editing" && close.inert) ? null : hit(stage==="selected" ? back : close),
    route:get("#route").ariaSelected==="true",story:get(".story").checkVisibility(),
    lake:get("h1").textContent==="Lake Cove",query:field.value==="lake",
    matches:get(".results").querySelectorAll("button").length,
    focused:[trigger,back,field].indexOf(document.activeElement),
    inert:[trigger,back,field,close].map(el=>el.inert),
    settled:+bar.style.getPropertyValue("--gl-search-fold")===Number(stage!=="tabs")
      && +bar.style.getPropertyValue("--gl-search-edit")===Number(stage==="editing")
      && +bar.style.getPropertyValue("--gl-search-pull")===0};
}

export async function replaySearch(page,scene,scenario,checkpoint,{viewport}) {
  const checks = [], observations = {input:scenario==="back" ? "touch" : "touch+keyboard",checkpoints:[]};
  const read = ()=>page.evaluate(readSearch);
  const button = name=>page.getByRole("button",{name,exact:true});
  const wide = viewport.width>=700;
  const field = page.getByRole("searchbox",{name:"Find places",exact:true});
  async function capture(phase,stage,typed=false) {
    const state = await quiet(page,read,s=>s.settled);
    observations.checkpoints.push({phase,...state});
    const tabs = stage==="tabs", editing = stage==="editing";
    const width = wide ? (editing ? 280 : tabs ? 49 : 44) :
      tabs ? 62 : viewport.width-(editing ? 72 : 116);
    const want = {stage,wide,closeHidden:wide,route:true,story:tabs,hit:true,settled:true,
      returnHit:tabs || (wide && editing) ? null : true,query:typed,lake:phase==="final" && scenario==="submit",
      inert:[!tabs,stage!=="selected",tabs,wide || !editing]};
    if (phase!=="initial") want.focused = tabs ? 0 : editing ? 2 : phase==="dismissed" ? -1 : 1;
    if (wide) {
      const center = viewport.width/2;
      if (!editing) want.rail = [center-150,32,300,44];
      if (stage==="selected") want.back = [center+97,32,49,44];
      want.field = [tabs ? center+97 : viewport.width-10-width,32,width,44];
    }
    if (!tabs) want.matches = typed ? 1 : 4;
    for (const [key,expected] of Object.entries(want)) {
      const actual = state[key];
      checks.push({name:phase+"."+key,actual,expected,pass:isDeepStrictEqual(actual,expected)});
    }
    checks.push({name:phase+".width",actual:state.field[2],expected:width,pass:Math.abs(state.field[2]-width)<.5});
    await checkpoint(phase,state,read);
  }
  await page.getByRole("tab",{name:"Route",exact:true}).tap();
  await capture("initial","tabs");
  await button(scene.name).tap();
  await capture("selected","selected");
  if (scenario==="back") {
    await button("Back to tabs").tap();
  } else {
    await field.tap();
    await capture("editing","editing");
    await page.keyboard.type("lake");
    await capture("filtered","editing",true);
    if (scenario==="resume") {
      if (wide) {
        // Outside the results and command bar, even at short heights.
        await page.touchscreen.tap(10,viewport.height-24);
        await capture("dismissed","selected",true);
      } else {
        await button("Close").tap();
        await capture("dismissed","tabs",true);
        await button(scene.name).tap();
        await capture("restored","selected",true);
      }
      await field.tap();
      await capture("reopened","editing",true);
    }
    await page.keyboard.press(scenario==="submit" ? "Enter" : "Escape");
  }
  await capture("final","tabs",scenario!=="back");
  return {checks,observations};
}
