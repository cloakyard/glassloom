// Hold the first display frame until the same time in both replays.
// Keep the document timeline and Web Animations on the manual clock
// too so a correct pressure spring can't conceal a lagging tab centre.
export async function sampleTabClock(page,src) {
  return page.evaluate(async src=>{
    const {mountTabDock} = await import(src);
    const {requestAnimationFrame:request,cancelAnimationFrame:cancel} = window;
    const clock = Object.getOwnPropertyDescriptor(performance,"now");
    const timeline = document.timeline;
    const current = Object.getOwnPropertyDescriptor(timeline,"currentTime");
    const host = document.body.appendChild(document.createElement("main"));
    host.style.cssText = "position:fixed;z-index:100;top:0;left:0;height:690px";
    const frames = new Map();
    let now = performance.now()+1500, id = 0;
    let presented;
    const trials = [
      ["press",86,[["down",0,0]]],
      ["switch",76,[["down",0,1]]],
      ["tap",110,[["down",0,1],["up",51,1]]],
      ["held",304,[["down",0,0],["up",256,0]]],
      ["reverse",175,[["down",0,0],["move",96,1],["move",151,.45]]],
      ["drag",240,[["down",0,0],["move",112,.66],["move",160,1],["up",192,1]]],
      ["edge",161,[["down",0,0],["move",90,-.9],["move",140,-.35]]],
      ["cancel",140,[["down",0,0],["move",91,.65],["cancel",118,.65]]],
      ["regrip",255,[["down",0,0],["up",108,0],["down",189,0]]],
      ["cross",121,[["down",0,1],["move",80,.68]]],
      ["redirect",171,[["down",0,1],["move",80,.68],["up",137,0]]],
      // A stale down predating the last frame may only affect the
      // unpainted interval. Compare to a down at that boundary.
      ["prior-press",86,[["down",-36,0]]],
      ["prior-switch",76,[["down",-36,1]]],
      ["settled",1280,[["down",0,1],["up",180,1]]],
    ];
    function replay(width,at,events,queued,dir,shrink=false) {
      const origin = now+1600;
      presented = now = origin;
      host.style.width = width+"px";
      host.innerHTML = '<nav style="width:272px;--gl-tab-height:54px"><div data-gl-section="views" role="tablist">'+
        '<button id="clock-a" role="tab" aria-controls="clock-pa" style="flex:0 0 88px">Map</button>'+
        '<button id="clock-b" role="tab" aria-controls="clock-pb" style="flex:0 0 176px">Destinations</button>'+
        '</div></nav><section id="clock-pa"></section><section id="clock-pb"></section>';
      const root=host.firstChild,changes=[];
      if (dir) {
        root.dir=dir;
        const sizes = shrink ? [158,52] : [94,94];
        root.style.width=sizes[0]+sizes[1]+8+"px";
        root.querySelectorAll("button").forEach((tab,i)=>tab.style.flexBasis=sizes[i]+"px");
      }
      const dock=mountTabDock(root,{selection:"clock-a",adaptive:{container:host},onChange:key=>changes.push(key)});
      const marker = dock.indicator;
      const [a,b] = root.querySelectorAll("button");
      const start = events[0][2] ? b : a;
      const box = a.getBoundingClientRect(),end = b.getBoundingClientRect();
      const x = box.left+box.width/2;
      const travel = end.left+end.width/2-x;
      let active, launch;
      function seek() {
        const animation = marker.getAnimations()[0];
        if (!animation) return;
        if (animation!==active) {
          active = animation;
          launch = now-(active.currentTime ?? 0);
          active.pause();
        }
        const duration = active.effect.getTiming().duration;
        active.currentTime = Math.min(duration,now-launch);
        if (now-launch>=duration) active.onfinish?.();
      }
      function paint() {
        presented=now;
        const batch=[...frames.values()];
        frames.clear();
        for (const tick of batch) tick(now);
      }
      try {
        for (const [type,t,offset] of events) {
          // Let a rendered hold go fully idle. The queued case must
          // infer the same rest without that intermediate paint.
          if (dir && !queued && origin+t-presented>500) {
            now = presented+500;
            paint();
          }
          now = origin+(queued ? at : Math.max(0,t));
          seek();
          const e = new PointerEvent("pointer"+type,{bubbles:true,cancelable:true,
            isPrimary:true,pointerId:2,pointerType:"touch",clientX:x+travel*offset,clientY:box.top+box.height/2});
          Object.defineProperty(e,"timeStamp",{value:origin+(queued ? t : Math.max(0,t))});
          start.dispatchEvent(e);
          seek();
          if (dir && !queued) paint();
          if (type!=="up" && changes.length) throw Error("Early tab selection");
        }
        presented=now=origin+at;
        seek();
        paint();
        if (shrink) {
          if (Math.abs(Math.abs(travel)-105)>.01 || !active) throw Error("Missing unequal tab landing");
          const edges = [];
          for (let ms=0;ms<=320;ms+=8) {
            active.currentTime=ms;
            const r=marker.getBoundingClientRect();
            edges.push(travel>0 ? r.right-box.left : box.right-r.left);
          }
          return {selection:dock.value,changes,first:edges[0],peak:Math.max(...edges)};
        }
        if (dir) {
          if (Math.abs(Math.abs(travel)-94)>.01) throw Error("Tab pitch changed");
          const times = active ? [0,8,16,32,48,64,96,160] : [0];
          const distance = times.map(ms=>{
            if (active) active.currentTime=ms;
            const r=marker.getBoundingClientRect();
            return Math.sign(travel)*(r.left+r.width/2-x);
          });
          return {selection:dock.value,changes,travel:distance};
        }
        const rect=marker.getBoundingClientRect(), face=marker.firstChild.getBoundingClientRect();
        return {selection:dock.value,changes,
          values:[dock.lift,dock.plateLift,dock.strain,dock.sweep,dock.tension,dock.flex,
            rect.left-box.left,rect.width,face.left-box.left,face.width]};
      } finally {
        dock.destroy();
        host.replaceChildren();
        frames.clear();
      }
    }
    try {
      Object.defineProperty(timeline,"currentTime",{configurable:true,get:()=>presented});
      Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
      window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id;};
      window.cancelAnimationFrame=i=>frames.delete(i);
      const records=[];
      for(const width of [390,820]) for(const [name,at,events] of trials) {
        const a=replay(width,at,events,false),b=replay(width,at,events,true);
        const commit=["tap","drag","settled"].includes(name);
        const matched=[a,b].every(r=>r.selection===(commit?"clock-b":"clock-a") &&
          r.changes.join()===(commit?"clock-b":"")) &&
          a.values.every((v,i)=>Math.abs(v-b.values[i])<(i<6 ? .001 : .1));
        records.push({width,name,at,matched,onTime:a,queued:b});
      }
      // Same rounded iPhone 27.3 stroke as GPUI navigation/lens.rs.
      // Distances are model positions on a 94 pt pitch, not native rim
      // measurements. Check both the lift position and residual velocity.
      const moves = [[86,7],[103,16],[120,25],[136,35],[153,44],[170,54],
        [186,64],[203,73],[220,82],[236,89],[253,94]];
      const stroke = [["down",0,0],...moves.map(([t,x])=>["move",t,x/94]),["up",254,1]];
      const held = [["down",0,0],["move",90,60/94],["move",690,1]];
      for (const width of [390,820]) for (const dir of ["ltr","rtl"]) {
        for (const events of [stroke,held]) {
          const release = events===stroke, at=events.at(-1)[1];
          const a=replay(width,at,events,false,dir), b=replay(width,at,events,true,dir);
          const expected = release ? [59.107,63.143,67.007,73.859,79.346,83.535,88.870,92.880] : [82];
          const matched = [a,b].every(r=>r.selection===(release?"clock-b":"clock-a") &&
            r.changes.join()===(release?"clock-b":"") &&
            expected.every((v,i)=>Math.abs(r.travel[i]-v)<.12));
          records.push({width,dir,name:release?"landing":"restart",at,matched,onTime:a,queued:b});
        }
        // With the outer shoulder already flush, any extra translation
        // crosses the rail while the 158 pt marker shrinks to 52 pt.
        const shrink = [["down",0,0],["move",700,1],["up",730,1]];
        const a=replay(width,730,shrink,false,dir,true), b=replay(width,730,shrink,true,dir,true);
        const matched=[a,b].every(r=>r.selection==="clock-b" && r.changes.join()==="clock-b" &&
          Math.abs(r.first-210)<.05 && r.peak<=210.05);
        records.push({width,dir,name:"shrink",at:730,matched,onTime:a,queued:b});
      }
      return records;
    } finally {
      if (current) Object.defineProperty(timeline,"currentTime",current);
      else delete timeline.currentTime;
      if (clock) Object.defineProperty(performance,"now",clock);
      else delete performance.now;
      window.requestAnimationFrame=request;
      window.cancelAnimationFrame=cancel;
      host.remove();
    }
  },src);
}

export async function checkTabClock(page,src) {
  const records = await sampleTabClock(page,src);
  const failures = records.filter(r=>!r.matched);
  if (failures.length) throw Error("Queued tab motion differed "+JSON.stringify(failures));
  return records;
}
