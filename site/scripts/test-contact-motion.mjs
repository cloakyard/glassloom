// A blocked main thread may deliver an entire gesture just before paint.
// Compare the same press and release times with and without input delay.
// Use the mounted controls so both optical and binding clocks participate.
export async function checkContactMotion(page,src) {
  const records = await sampleContactMotion(page,src);
  const failures = records.filter(row=>!row.matched);
  if (failures.length) throw Error("Delayed contact motion "+JSON.stringify(failures));
  return records;
}

export async function sampleContactMotion(page,src) {
  return page.evaluate(async src=>{
    const {mountGlassButton,mountSwitch,mountPicker,mountMediaSlider} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;z-index:2147483647;left:0;top:0;width:270px";
    const {requestAnimationFrame:request,cancelAnimationFrame:cancel} = window;
    const clock = Object.getOwnPropertyDescriptor(performance,"now");
    const frames = new Map();
    let now = performance.now()+1000, id = 0;
    function paint() {
      const batch = [...frames.values()];
      frames.clear();
      for (const fn of batch) fn(now);
    }
    function replay(name,delay,up,at,ending,pointerType) {
      const start = now+1200;
      now = start;
      const changes = [];
      let control,field,read,fraction=.5;
      switch (name) {
        case "button":
          host.innerHTML = '<button><span>Save</span></button>';
          field = host.firstChild;
          control = mountGlassButton(field);
          read = ()=>[+field.firstChild.style.getPropertyValue("--gl-pressure"),
            +field.firstChild.style.getPropertyValue("--gl-scale") || 1];
          break;
        case "switch":
          host.innerHTML = '<span><input type="checkbox"></span>';
          field = host.firstChild.firstChild;
          fraction = .25;
          field.onchange = ()=>changes.push(field.checked);
          control = mountSwitch(field);
          read = ()=>[+(control.thumb.dataset.lift || 0),
            parseFloat(getComputedStyle(control.rail).getPropertyValue("--gl-slide")),
            parseFloat(control.rail.style.getPropertyValue("--gl-tint") || (field.checked ? "100" : "0"))];
          break;
        case "picker": {
          host.innerHTML = '<div class="gl-segmented"><button role="radio">A</button><button role="radio">B</button></div>';
          const group = host.firstChild;
          field = group.firstChild;
          control = mountPicker(group,i=>{ changes.push(i); control.update(i); });
          control.update(0);
          read = ()=>[+group.style.getPropertyValue("--gl-lift"),+group.style.getPropertyValue("--gl-index")];
          break;
        }
        case "slider":
          host.innerHTML = '<div><input type="range" value="50" style="width:252px"></div>';
          field = host.firstChild.firstChild;
          field.onchange = ()=>changes.push(field.value);
          control = mountMediaSlider(field);
          read = ()=>[+(control.thumb.dataset.lift || 0),control.thumb.getBoundingClientRect().width];
      }
      function send(type,time,offset=0,dy=0,primary=true) {
        now = start+(delay ? at : time);
        const b = field.getBoundingClientRect();
        const chord = type==="chord";
        const event = type==="escape" ? new KeyboardEvent("keydown",{key:"Escape",bubbles:true,cancelable:true})
          : new PointerEvent(chord ? "pointermove" : type==="lostpointercapture" ? type : "pointer"+type,
          {bubbles:true,cancelable:true,pointerId:primary ? 9 : 10,isPrimary:primary,pointerType,
          buttons:chord ? (pointerType==="mouse" ? 2 : 3) : Number(type==="down" || type==="move"),
          clientX:b.left+b.width*fraction+offset,clientY:b.top+b.height/2+dy});
        Object.defineProperty(event,"timeStamp",{value:start+time});
        field.dispatchEvent(event);
      }
      try {
        send("down",0);
        if (up!=null) {
          if (ending==="pan") send("move",up,0,32);
          else if (ending==="drag" || ending==="reverse") {
            send("move",up/3,24);
            if (ending==="reverse") send("move",2*up/3,0);
            send("up",up,ending==="drag" ? 24 : 0);
          } else {
            if (name==="picker") send("move",up/2,132);
            if (ending && name==="switch") send("move",up/2,24);
            if (ending==="second") send("down",up,0,0,false);
            else if (ending==="regrip") {
              send("cancel",up);
              send("down",up+2);
            } else send(ending ?? "up",up,name==="picker" ? 132 : 0);
          }
        }
        now = start+at;
        paint();
        const values = read();
        return {values,changes,pending:frames.size};
      } finally {
        control.destroy();
        host.replaceChildren();
      }
    }
    try {
      Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
      window.requestAnimationFrame = fn=>{ frames.set(++id,fn); return id; };
      window.cancelAnimationFrame = i=>frames.delete(i);
      const records = [];
      for (const name of ["switch","picker","button","slider"]) for (const pointerType of ["touch","pen","mouse"]) {
        // Test interruption at the original event time, with no intervening
        // paint. Include a reused pointer ID and a different finger.
        const cases = [[null,94],[32,82],[204,250],[204,1100],[32,190,"cancel"],
          [128,164,"lostpointercapture"],[32,190,"regrip"],[32,190,"down"]];
        if (pointerType==="touch") cases.push([104,149,"second"]);
        if (name==="switch") {
          cases.push([104,149,"pan"],[240,275,"drag"],[240,275,"reverse"],[240,1100,"drag"],[128,164,"escape"]);
          // Primary mouse button lifted while secondary is held, or a pen barrel press.
          if (pointerType!=="touch") cases.push([128,164,"chord"]);
        }
        for (const [up,at,ending] of cases) {
          const a = replay(name,false,up,at,ending,pointerType), b = replay(name,true,up,at,ending,pointerType);
          // Synthetic pointerup does not generate the native mouse or pen click.
          const tap = up!=null && !ending;
          const toggle = name==="switch" && (ending==="drag" || (tap && pointerType==="touch"));
          const expected = toggle ? "true" : name==="picker" && tap ? "1" : "";
          const reduced = matchMedia("(prefers-reduced-motion: reduce), (forced-colors: active), (prefers-contrast: more)").matches;
          const matched = (up!=null || reduced || a.values[0]!==0) &&
            a.changes.join()===expected && b.changes.join()===expected && a.pending===b.pending &&
            a.values.every((v,i)=>Math.abs(v-b.values[i])<.001) && (at!==1100 || !b.pending);
          records.push({name,pointerType,up,at,ending,onTime:a,queued:b,matched});
        }
      }
      return records;
    } finally {
      if (clock) Object.defineProperty(performance,"now",clock);
      else delete performance.now;
      window.requestAnimationFrame = request;
      window.cancelAnimationFrame = cancel;
      host.remove();
    }
  },src);
}
