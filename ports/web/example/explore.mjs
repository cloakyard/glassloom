import {mountTabDock} from "../navigation.mjs";
import {mountTabSearch} from "../tab-search.mjs";
import {mountSurface} from "../surface.mjs";
import {availableArea} from "../editing-viewport.mjs";
import {mountCommands} from "../commands.mjs";

// Only the landscape enters the backdrop. Never copy a search or a result.
function landscape(el,dark,index) {
  const ctx = el.getContext("2d"), w = el.width, h = el.height;
  const hue = [201,242,183,213][index];
  const color = (delta,s,l)=>"hsl("+(hue+delta)+" "+s+"% "+l+"%)";
  function wash(y,bottom,stops) {
    const gradient = ctx.createLinearGradient(0,y,0,bottom);
    for (const [i,c] of stops.entries()) gradient.addColorStop(i/(stops.length-1),c);
    ctx.fillStyle = gradient;
    ctx.fillRect(0,y,w,bottom-y);
  }
  wash(0,h,[color(6,62,dark?13:23),color(-4,54,dark?28:41),dark?"#e39979":"#ffdcab"]);
  function sun(x,y,r,ink) {
    ctx.beginPath();
    ctx.arc(w*x,h*y,r*Math.min(w,h),0,Math.PI*2);
    ctx.fillStyle=ink;
    ctx.fill();
  }
  sun(.74,.49,.14,"#ffeda51a");
  sun(.74,.49,.095,"#ffebc9");
  for (let layer=0;layer<4;layer++) {
    ctx.beginPath();ctx.moveTo(0,h);
    for (let i=0;i<=360;i++) {
      const x = i/360;
      const ridge = .52+.043*layer+.054*Math.sin(x*6+index+layer)+.03*Math.cos(11*x-layer)
        +.012*Math.sin(37*x+layer)+.004*Math.cos(112*x+layer);
      ctx.lineTo(x*w,ridge*h);
    }
    ctx.lineTo(w,h);
    ctx.fillStyle = color(8-layer*5,34+layer*6, (dark?38:52)-layer*9);
    ctx.fill();
  }
  const horizon = .685*h;
  wash(horizon,h,[color(-16,54,dark?25:58),color(3,63,dark?9:35)]);
  let seed = 78;
  const random = ()=> (seed=seed*16807%2147483647)/2147483647;
  for (let i=0;i<380;i++) {
    const v = random(), x = random();
    ctx.fillStyle = Math.abs(x-.74)<.015+.08*v ? "#ffefb875" : i%2 ? "#eafffe36" : "#041f401d";
    ctx.fillRect(w*x,horizon+v*(h-horizon),w*(.01+random()*.13),h*(.0006+.003*v));
  }
}
export function mountCoast(root,shader) {
  const get = sel=>root.querySelector(sel);
  const [art,canvas] = root.querySelectorAll("canvas");
  const input = get("input"), results = get(".results"), story = get(".story");
  // When a software keyboard pans a fixed page, keep the suggestions
  // in the visible area. Let the browser handle pinch zoom.
  const viewport = window.visualViewport;
  let lastTop, lastHeight;
  function alignResults() {
    const area = viewport && viewport.scale!==1 ? {top:0,bottom:innerHeight} : availableArea(window);
    const height = Math.max(0,area.bottom-area.top);
    if (area.top===lastTop && height===lastHeight) return;
    lastTop = area.top;
    lastHeight = height;
    root.style.setProperty("--visible-top",area.top+"px");
    root.style.setProperty("--visible-height",height+"px");
    root.toggleAttribute("data-shallow",height<260);
  }
  alignResults();
  window.addEventListener("resize",alignResults);
  navigator.virtualKeyboard?.addEventListener("geometrychange",alignResults);
  viewport?.addEventListener("scroll",alignResults);
  viewport?.addEventListener("resize",alignResults);
  const names = ["North Pier","Sunset Bay","Lake Cove","Blue Point"];
  const paths = new Map([...root.querySelectorAll('[role=tab]')].map(tab=>
    [tab,new Path2D(tab.querySelector("path").getAttribute("d"))]));
  let selected = 0, surface;
  const invalidate = ()=>surface?.invalidate();
  function show() {
    const id = dock.value;
    get(".story small").textContent = ["North coast","Island trail","Lake district","South coast"][selected];
    get("h1").textContent = names[selected];
    get(".story p").textContent = id==="guide" ? ["A walk along the water","Follow the western shore","A still morning by the lake","Where the cliffs meet the sea"][selected]
      : id==="route" ? ["2.4 km · 32 min","1.6 km · 20 min","3.5 km · 45 min","4 km · 50 min"][selected] : "Saved to Coastal walks";
    get("[data-gl-search-back] span").replaceChildren(get("#"+id+" svg").cloneNode(true),
      get("[data-gl-search-field] svg").cloneNode(true));
    invalidate();
  }
  const bar = get(".bar");
  bar.inert = false;
  const dock = mountTabDock(get(".tabs"),{adaptive:{container:root,invalidate},onChange:show});
  const search = mountTabSearch(bar,dock,{invalidate,results,
    paintIcon(ctx,tab,active) {
      ctx.lineWidth=active ? 2.25 : 1.85;
      ctx.stroke(paths.get(tab));
    },
    onChange(stage) {
      story.hidden = stage!=="tabs";
      results.hidden = !story.hidden;
      if (story.hidden && !results.childElementCount) filter();
      if (!story.hidden) show();
    },
  });
  const jump = index=>{
    selected = index;
    if (search.stage==="tabs") show();
    else {
      // Closing hides the results. Return keyboard focus before it falls
      // back to the document, without moving focus out of another control.
      const returning = results.contains(root.getRootNode().activeElement);
      search.close();
      if (returning) get("[data-gl-search-field] button").focus({preventScroll:true});
    }
  };
  function filter() {
    results.replaceChildren();
    const term = input.value.toLowerCase().trim();
    for (const [i,name] of names.entries()) {
      if (!name.toLowerCase().includes(term)) continue;
      const choice = document.createElement("button");
      choice.type = "button";
      choice.textContent = name;
      choice.onclick = ()=>jump(i);
      results.append(choice);
    }
    if (!results.childElementCount) {
      const empty = document.createElement("p");
      empty.textContent="No places found";
      results.append(empty);
    }
  }
  input.addEventListener("input",e=>{if (!e.isComposing) filter();});
  input.addEventListener("compositionend",filter);
  input.addEventListener("keydown",e=>{
    if (e.key!=="Enter" || e.defaultPrevented || e.isComposing || e.keyCode===229) return;
    const first = results.querySelector("button");
    if (!first) return;
    // Returning focus to Search must not activate it again on this Enter.
    e.preventDefault();
    first.click();
  });
  mountCommands(root,{bar:get(".commands"),menus:[{label:"Places",groups:[{id:"coast",
    items:names.map((label,i)=>({id:"place"+i,label,run:()=>jump(i)}))}]}]});
  // The opaque landscape is already visible underneath the controls.
  // Keep the GPU transfers local to the tab bar and moving Search caps.
  surface = mountSurface({art,canvas,shader,eager:true,overlay:true,preferStandalone:"controls",layers:search.layers,backdropKey:()=>selected,
    paintBackdrop:(el,dark)=>landscape(el,dark,selected),
    onState:state=>{root.dataset.renderer=state.backend || state.mode;}});
  show();
}
