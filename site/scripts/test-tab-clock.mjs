// Hold the first display frame until the same time in both replays.
// Keep the document timeline and Web Animations on the manual clock
// too so a correct pressure spring can't conceal a lagging tab centre.
export async function sampleTabClock(page,src) {
  return page.evaluate(async src=>{
    const {mountTabDock,tabDockLayers} = await import(src);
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
    function replay(width,at,events,queued,dir,shape="equal",spring,pointerType="touch") {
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
        const sizes = {shrink:[158,52],equal:[94,94],double:[94,94],pulse:[94,94],widen:[66,130],narrow:[130,66]}[shape];
        if (shape==="pulse" && width===820) root.style.setProperty("--gl-tab-height","44px");
        root.style.width=sizes[0]+sizes[1]+8+"px";
        root.querySelectorAll("button").forEach((tab,i)=>tab.style.flexBasis=sizes[i]+"px");
      }
      const dock=mountTabDock(root,{selection:"clock-a",adaptive:{container:host,spring},onChange:key=>changes.push(key)});
      const marker = dock.indicator;
      const layers = shape==="pulse" ? tabDockLayers(dock) : null;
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
            isPrimary:true,pointerId:2,pointerType,buttons:type==="down" || type==="move" ? 1 : 0,
            clientX:x+travel*offset,clientY:box.top+box.height/2});
          Object.defineProperty(e,"timeStamp",{value:origin+(queued ? t : Math.max(0,t))});
          start.dispatchEvent(e);
          seek();
          if (dir && !queued) paint();
          if (type!=="up" && changes.length) throw Error("Early tab selection");
        }
        presented=now=origin+at;
        seek();
        paint();
        if (layers) {
          const area=root.getBoundingClientRect();
          function read() {
            layers[0].material(area,2,false);
            const f=marker.firstChild.getBoundingClientRect();
            return [dock.lift,dock.verticalLift ?? dock.lift,dock.strain,dock.releaseStrain ?? 0,
              f.width,f.height,b.getBoundingClientRect().height,dock.edgeRate ?? 0];
          }
          const flying=read();
          const send=type=>{
            const event=new PointerEvent(type,{bubbles:true,cancelable:true,isPrimary:true,pointerId:3,
              pointerType:"touch",clientX:x+travel,clientY:box.top+box.height/2});
            Object.defineProperty(event,"timeStamp",{value:now});
            b.dispatchEvent(event);
            seek();
            paint();
          };
          send("pointerdown");
          const caught=read();
          send("pointercancel");
          now+=1000;
          seek();
          paint();
          const rest=read();
          return {selection:dock.value,changes,flying,caught,rest,pending:frames.size};
        }
        if (shape==="widen" || shape==="narrow") {
          if (Math.abs(Math.abs(travel)-98)>.01 || !active) throw Error("Missing width transition");
          const read = () => {
            const r=marker.getBoundingClientRect(), f=marker.firstChild.getBoundingClientRect();
            const center=rect=>Math.sign(travel)*(rect.left+rect.width/2-x);
            return {position:center(r),rim:center(f),width:f.width,
              edge:travel>0 ? r.right-end.right : end.left-r.left};
          };
          const lift = read();
          now += 80;
          seek();
          paint();
          const flying = read();
          // Catch the lens without advancing the optical or layout clock.
          const down=new PointerEvent("pointerdown",{bubbles:true,cancelable:true,
            isPrimary:true,pointerId:3,pointerType:"touch",clientX:x+travel,clientY:box.top+box.height/2});
          Object.defineProperty(down,"timeStamp",{value:now});
          b.dispatchEvent(down);
          paint();
          const caught = read();
          return {selection:dock.value,changes,lift,flying,caught};
        }
        if (shape==="shrink") {
          if (Math.abs(Math.abs(travel)-105)>.01 || !active) throw Error("Missing unequal tab landing");
          const edges = [];
          for (let ms=0;ms<=320;ms+=8) {
            active.currentTime=ms;
            const r=marker.getBoundingClientRect();
            edges.push(travel>0 ? r.right-box.left : box.right-r.left);
          }
          return {selection:dock.value,changes,first:edges[0],peak:Math.max(...edges)};
        }
        if (dir && shape==="equal") {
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
        if (layers) for (const layer of layers) layer.destroy();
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
      for (const pointerType of ["touch","pen","mouse"]) for (const width of [390,820]) for (const [name,at,events] of trials) {
        const run=queued=>replay(width,at,events,queued,undefined,"equal",undefined,pointerType);
        const a=run(false),b=run(true);
        // These synthetic pointer sequences omit the browser's native mouse click.
        const commit=name==="drag" || (pointerType!=="mouse" && (name==="tap" || name==="settled"));
        const matched=[a,b].every(r=>r.selection===(commit?"clock-b":"clock-a") &&
          r.changes.join()===(commit?"clock-b":"")) &&
          a.values.every((v,i)=>Math.abs(v-b.values[i])<(i<6 ? .001 : .1));
        records.push({width,pointerType,name,at,matched,onTime:a,queued:b});
      }
      // Force each layout through both switch timings. After a long
      // stationary press the fast switch releases more slowly, unless
      // the caller chose the release period. Check the plate separately.
      for (const width of [390,820]) {
        const events=[["down",0,0],["up",800,0]];
        const fast={phoneSwitchDuration:157.5,tabletSwitchDuration:157.5};
        for (const [name,spring,at,expected] of [
          ["fast-hold",fast,900,.67985],
          ["slow-hold",{phoneSwitchDuration:315,tabletSwitchDuration:315},900,.33725],
          ["fixed-hold",{...fast,releaseDuration:332.5},900,.33725],
          ["hold-rest",fast,1300,0],
        ]) {
          const run=queued=>replay(width,at,events,queued,undefined,"equal",spring);
          const a=run(false),b=run(true);
          const matched=[a,b].every(({values,selection,changes})=>selection==="clock-a" &&
            changes.length===0 && Math.abs(values[0]-expected)<.001) &&
            a.values.every((v,i)=>Math.abs(v-b.values[i])<(i<6 ? .001 : .1));
          records.push({width,name,at,matched,onTime:a,queued:b});
        }
      }
      // Same rounded iPhone 27.3 stroke as GPUI navigation/lens.rs.
      // Model positions on a 94 pt pitch at lift and through the return.
      // Check the default and force the other layout's follower as well.
      const phone = [63.012,67.057,70.895,77.518,82.588,86.265,90.600,93.406];
      const tablet = [59.107,63.143,67.007,73.859,79.346,83.535,88.870,92.880];
      const moves = [[86,7],[103,16],[120,25],[136,35],[153,44],[170,54],
        [186,64],[203,73],[220,82],[236,89],[253,94]];
      const stroke = [["down",0,0],...moves.map(([t,x])=>["move",t,x/94]),["up",254,1]];
      const flick = [["down",0,0],...moves.map(([t,x])=>["move",t*1.5,x/94]),["up",400,1]];
      const held = [["down",0,0],["move",90,60/94],["move",690,1]];
      for (const width of [390,820]) for (const dir of ["ltr","rtl"]) {
        // Catch the pulse once during recoil and once after the
        // horizontal pressure has expired. Exercise both switch periods
        // on both layouts, plus an explicit release override.
        // Last two columns are expected optical heights (54 and 44 px
        // targets), independent of the unchanged DOM button heights.
        for (const [name,period,delay,fixed,delta,compact,wide] of [
          ["fast-rise",157.5,80,undefined,.3226,62.35,46.01],
          ["late-rise",157.5,220,undefined,.2695,59.09,40.95],
          ["slow-rise",315,80,undefined,0,63.64,46.58],
          ["fixed-rise",157.5,80,332.5,0,56.46,40.17],
        ]) {
          const spring={phoneSwitchDuration:period,tabletSwitchDuration:period,releaseDuration:fixed};
          const at=254+delay;
          const run=queued=>replay(width,at,stroke,queued,dir,"pulse",spring);
          const onTime=run(false),queued=run(true);
          const matched=[onTime,queued].every(({selection,changes,flying,caught,rest,pending})=>
            selection==="clock-b" && changes.join()==="clock-b" && !pending &&
            flying.every((v,i)=>Math.abs(v-caught[i])<.05) && flying[6]===rest[6] &&
            rest.slice(0,4).every(v=>v===0) && Math.abs(rest[5]-rest[6])<.05 &&
            Math.abs(flying[1]-flying[0]-delta)<.001 && Math.abs(flying[5]-(width===820?wide:compact))<.05 &&
            (delay===80 ? flying[3]>0 && flying[3]<=flying[2] : flying[0]===0 && flying[3]===0)) &&
            onTime.flying.every((v,i)=>Math.abs(v-queued.flying[i])<.05);
          records.push({width,dir,name,at,matched,onTime,queued});
        }
        // A partial flick should share lift between the two axes.
        // The leading edge compresses on approach, then relaxes while
        // the pulse is still wide. Test each spring on both layouts.
        for (const [name,period,delay,rate,vertical,compact,wide] of [
          ["flick-load",157.5,110,0,.5685,63.04,45.35],
          ["flick-return",315,110,-1,.5080,63.26,45.19],
          ["edge-arrive",315,40,1,.9131,61.26,45.70],
          ["edge-unload",315,90,-1,.6737,63.38,46.13],
        ]) {
          const spring={phoneSwitchDuration:period,tabletSwitchDuration:period};
          const path=name.startsWith("flick") ? flick : stroke;
          const run=queued=>replay(width,path.at(-1)[1]+delay,path,queued,dir,"pulse",spring);
          const onTime=run(false),queued=run(true);
          const matched=[onTime,queued].every(({selection,changes,flying,caught,rest,pending})=>
            selection==="clock-b" && changes.join()==="clock-b" && !pending &&
            flying.every((v,i)=>Math.abs(v-caught[i])<.05) && flying[6]===rest[6] &&
            Math.sign(flying[7])===rate && Math.abs(flying[7])<=1 && rest[7]===0 &&
            Math.abs(flying[5]-(width===820?wide:compact))<.05 &&
            Math.abs(flying[1]-vertical)<.001 && flying[3]>0 && flying[3]<=flying[2] &&
            rest.slice(0,4).every(v=>v===0) && Math.abs(rest[5]-rest[6])<.05) &&
            onTime.flying.every((v,i)=>Math.abs(v-queued.flying[i])<.05);
          records.push({width,dir,name,at:path.at(-1)[1]+delay,matched,onTime,queued});
        }
        if (width===390) {
          // The first lift has no edge load. A second flick to the stop
          // within that half-cycle must still get its own stretch.
          const twice=[["down",0,0],["move",250,.13],["move",270,.28],["up",272,.28],
            ["down",288,0],["move",301,.18],["move",323,.39],["move",345,.62],["move",365,.82],
            ["move",392,1],["up",395,1]];
          const run=queued=>replay(width,415,twice,queued,dir,"double");
          const onTime=run(false),queued=run(true);
          const matched=[onTime,queued].every(r=>r.selection==="clock-b" &&
            r.changes.join()==="clock-b" && r.values[2]>.99);
          records.push({width,dir,name:"second-flick",at:415,matched,onTime,queued});
        }
        for (const events of [stroke,held]) {
          const release = events===stroke, at=events.at(-1)[1];
          const a=replay(width,at,events,false,dir), b=replay(width,at,events,true,dir);
          const expected = release ? (width===390 ? phone : tablet) : [82];
          const alternate = release && replay(width,at,events,true,dir,"equal",{followDuration:width===390 ? 215 : 190});
          const matched = (!alternate || (width===390 ? tablet : phone).every((v,i)=>Math.abs(alternate.travel[i]-v)<.12)) &&
            [a,b].every(r=>r.selection===(release?"clock-b":"clock-a") &&
            r.changes.join()===(release?"clock-b":"") &&
            expected.every((v,i)=>Math.abs(r.travel[i]-v)<.12));
          records.push({width,dir,name:release?"landing":"restart",at,matched,onTime:a,queued:b});
        }
        // With the outer shoulder already flush, any extra translation
        // crosses the rail while the 158 pt marker shrinks to 52 pt.
        const shrink = [["down",0,0],["move",700,1],["up",730,1]];
        const a=replay(width,730,shrink,false,dir,"shrink"), b=replay(width,730,shrink,true,dir,"shrink");
        const matched=[a,b].every(r=>r.selection==="clock-b" && r.changes.join()==="clock-b" &&
          Math.abs(r.first-210)<.05 && r.peak<=210.05);
        records.push({width,dir,name:"shrink",at:730,matched,onTime:a,queued:b});
        // Delivered positions rounded from a 98 pt iPad sweep. Reverse
        // the slot widths independently of the physical direction.
        const offsets=[7,15.5,24.5,34.5,44,54,64,73.5,82.5,90,96.5,98];
        const turn=[["down",0,0],...offsets.map((x,i)=>["move",150+Math.round(i*1000/60),x/98]),["up",333,1]];
        for (const shape of ["widen","narrow"]) for (const swap of [false,true]) {
          const spring=swap ? {phoneSwitchDuration:157.5,tabletSwitchDuration:315} : undefined;
          const onTime=replay(width,333,turn,false,dir,shape,spring);
          const queued=replay(width,333,turn,true,dir,shape,spring);
          // At +80 ms the widening face spends some speed on expansion.
          // The shrinking rim can flex past its marker while the marker
          // stays inside the rail. Neither may jump when touched again.
          const [position,rim]=width===390
            ? (shape==="widen" ? [92.52,92.52] : [90.57,93.67])
            : (shape==="widen" ? [90.60,90.60] : [89.15,92.08]);
          // A slower switch leans into the stop, a fast one holds back
          // briefly. Swapping the clocks must swap the rim response.
          const lean=(width===820)!==swap ? -.17 : 1.50;
          const matched=[onTime,queued].every(({selection,changes,lift,flying,caught})=>
            selection==="clock-b" && changes.join()==="clock-b" &&
            Math.abs(lift.position-lift.rim)<.05 && lift.edge<=.05 && flying.edge<=.05 &&
            Math.abs(flying.position-position)<.1 && Math.abs(flying.rim-rim-lean)<.1 &&
            Math.abs(flying.rim-caught.rim)<.05 && Math.abs(flying.width-caught.width)<.05);
          records.push({width,dir,name:swap ? shape+"-swapped" : shape,at:333,matched,onTime,queued});
        }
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
