// Read only the controls on the two static package pages.
(async command => {
  const get = selector => document.querySelector(selector);
  const frame = () => new Promise(resolve=>requestAnimationFrame(resolve));
  const wait = async test => {
    const deadline = performance.now()+29000;
    for (;;) {
      if (performance.now()>deadline) throw Error("Timed out "+command);
      if (test()) {
        await frame(); await frame();
        if (test()) return;
      }
      await new Promise(resolve=>setTimeout(resolve,60));
    }
  };
  const coast=()=>get("#coast");
  const status=()=>coast()?.dataset.renderer || get("p[role=status]")?.textContent || "";
  const ready=()=>/^(WebGPU|WebGL 2|Opaque . )/.test(status());
  const dark=()=>matchMedia("(prefers-color-scheme: dark)").matches;
  const active=()=>document.activeElement;
  const ownsCenter=el=>{
    const r=el.getBoundingClientRect();
    return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
  };
  function searchFacts() {
    const bar=get(".bar"), input=get("#coast-query"), stage=bar.dataset.glTabSearch;
    const amount=name=>Number(bar.style.getPropertyValue("--gl-search-"+name));
    const events=window.glassloomProbeEvents;
    return {tabs:stage==="tabs",selected:stage==="selected",editing:stage==="editing",
      folded:amount("fold")===1,expanded:amount("edit")===1,collapsed:amount("edit")===0,
      pullAtRest:amount("pull")===0,ownsCenter:ownsCenter(input),inert:input.inert,
      focused:active()===input,resultsVisible:!get(".results").hidden,
      pageFocused:document.hasFocus(),pageVisible:!document.hidden,
      pointerDown:!!events?.pointerdown,mouseDown:!!events?.mousedown,clicked:!!events?.click,
      receivedFocus:!!events?.focus,blurred:!!events?.blur};
  }
  // The binding changes at the start of the animation. A screenshot of
  // the destination also requires the moving lens to have landed.
  function routeState() {
    const bar=get(".bar"), tab=get("#route"), marker=get(".tabs > .gl-selection");
    const center=el=>{const r=el.getBoundingClientRect(); return r.x+r.width/2;};
    const target=center(tab), face=center(marker.firstElementChild);
    const atRest=bar.dataset.glTabSearch==="tabs" &&
      ["fold","edit","pull"].every(key=>Number(bar.style.getPropertyValue("--gl-search-"+key))===0) &&
      !marker.hidden && Math.abs(face-target)<.5 && !marker.getAnimations({subtree:true}).some(a=>a.playState==="running");
    return {atRest,target,face};
  }
  const renderer=()=>{
    const canvas=coast() ? get("#coast > canvas + canvas") : get("#lens");
    const visible=!!canvas && !canvas.hidden && canvas.getBoundingClientRect().width>0;
    let gpu=null;
    if (status().startsWith("WebGL 2") && visible) {
      const gl=canvas.getContext("webgl2");
      const debug=gl?.getExtension("WEBGL_debug_renderer_info");
      if (debug) gpu=gl.getParameter(debug.UNMASKED_RENDERER_WEBGL);
    }
    return {status:status(), visible, gpu, dark:dark(), buffer:[canvas.width,canvas.height],
      viewport:[innerWidth,innerHeight,devicePixelRatio]};
  };
  switch(command){
    case "light":
    case "dark":
      await wait(()=>!!get("#volume") && ready() && dark()===(command==="dark"));
      const info=await navigator.userAgentData?.getHighEntropyValues(["architecture","bitness","platformVersion"]);
      return {...renderer(),value:get("#volume").valueAsNumber,secure:isSecureContext,
        architecture:info?.architecture,bitness:info?.bitness,platformVersion:info?.platformVersion};
    case "focus":
      get("#volume").focus();
      return active()===get("#volume");
    case "adjusted":
      await wait(()=>get("#volume").value==="51" && get("output").value==="51%");
      return {value:get("#volume").valueAsNumber,readout:get("output").value};
    case "automatic":
    case "reversed":
      await wait(()=>get("#auto")?.getAttribute("aria-pressed")==="true" &&
        (!renderer().visible || get("#name").style.color));
      await new Promise(done=>setTimeout(done,1200));
      const ink=[...document.querySelectorAll("#name,output,#stops span")].map(el=>el.style.color);
      const art=get("#art");
      return {...renderer(),ink,pixel:Array.from(art.getContext("2d").getImageData(2,2,1,1).data)};
    case "coast":
      await wait(()=>coast() && !get(".bar").inert && ready() && !dark());
      return {...renderer(),selected:get('[role=tab][aria-selected=true]').id};
    case "route":
      await wait(()=>get("#route").getAttribute("aria-selected")==="true" && !get("#coast-route").hidden && routeState().atRest);
      return {...routeState(),selected:"route",distance:get(".story p").textContent};
    case "searchFacts":
      return searchFacts();
    case "editing":
      await wait(()=>{
        const f=searchFacts();
        return f.editing && f.expanded && f.folded && f.pullAtRest && f.focused && f.resultsVisible && !f.inert;
      });
      return searchFacts();
    case "typed":
      await wait(()=>get("#coast-query").value==="Bay" && get(".results button")?.textContent==="Sunset Bay" &&
        document.querySelectorAll(".results button").length===1);
      await new Promise(done=>setTimeout(done,400));
      return {...renderer(),results:document.querySelectorAll(".results button").length};
    case "returned":
      await wait(()=>get("h1").textContent==="Sunset Bay" && get(".results").hidden &&
        !get(".story").hidden && get("#route").getAttribute("aria-selected")==="true" && routeState().atRest);
      return {...renderer(),...routeState(),selected:get('[role=tab][aria-selected=true]').id,heading:get("h1").textContent};
    default:
      const query={auto:"#auto",swap:"#swap",chooseRoute:"#route",query:"#coast-query",search:"[data-gl-search-field] button"}[command];
      if (!query) throw Error("No such action");
      const el=get(query);
      await wait(()=> {
        if (command!=="query") return ownsCenter(el);
        // CDP dispatch crosses the process boundary. Never aim at the
        // moving search cap on its way from tabs to selected.
        const f=searchFacts();
        return f.selected && f.folded && f.collapsed && f.pullAtRest && f.ownsCenter && !f.inert;
      });
      if (command==="query") {
        const events=window.glassloomProbeEvents={};
        for (const type of ["pointerdown","mousedown","click","focus","blur"])
          el.addEventListener(type,()=>{events[type]=true;},{once:true,capture:true});
      }
      const box=el.getBoundingClientRect();
      return {x:box.x+box.width/2,y:box.y+box.height/2};
  }
})
