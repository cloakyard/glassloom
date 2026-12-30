// A dispatched move ending at the down point can hide an entire pan.
// Compare the same path, split and batched, in the mounted controls.
export async function checkContactExcursions(page,src) {
  await page.evaluate(async src=>{
    const {mountTable,mountTree,mountPresentation} = await import(src);
    const items = [{id:"a",name:"One"},{id:"b",name:"Two"}];
    for (const family of ["table","tree","sheet"]) {
      for (const mode of ["separate","batch","diagonal","blur","cancel","small","invalid","unavailable","tap","covered"]) {
        if (mode==="covered" && family==="sheet") continue;
        const wrapper = document.body.appendChild(document.createElement("div"));
        let host = wrapper;
        if (mode==="covered") {
          const shadow = wrapper.attachShadow({mode:"closed"});
          const link = shadow.appendChild(document.createElement("link"));
          link.rel = "stylesheet";
          link.href = new URL("./layout.css",new URL(src,location.href));
          await new Promise((resolve,reject)=>{link.onload=resolve;link.onerror=reject;});
          host = shadow.appendChild(document.createElement("div"));
        }
        host.style.cssText = "position:fixed;left:8px;top:8px;width:280px;height:200px;z-index:99999";
        let controller, target, actions = 0;
        const record = ()=>actions++;
        if (family==="sheet") {
          target = host.appendChild(document.createElement("dialog"));
          target.innerHTML = '<button type="button">Close</button>';
          controller = mountPresentation(target,{initial:target.firstChild,closeButton:target.firstChild,
            spring:{duration:0},onDismiss:record});
          controller.open(host);
        } else if (family==="tree") {
          controller = mountTree(host,{sections:[{id:"tracks",name:"Tracks",items}],selection:"a",
            actions:()=>[{label:"Play",run:record}],onChange:record});
          target = host.querySelector(".gl-item:last-child");
        } else {
          controller = mountTable(host,{label:"Tracks",items,density:"comfortable",
            columns:[{id:"name",label:"Name",width:260}],selection:["a"],onChange:record});
          target = host.querySelector('.gl-table-row[data-key="b"]');
        }
        const b = target.getBoundingClientRect();
        const x = family==="sheet" ? 10 : b.left+b.width/2;
        const y = family==="sheet" ? 10 : b.top+b.height/2;
        const point = (type,dx=0,dy=0,id=7)=>new PointerEvent("pointer"+type,{pointerId:id,
          pointerType:"touch",isPrimary:true,bubbles:true,composed:true,cancelable:true,clientX:x+dx,clientY:y+dy});
        const send = (...args)=>target.dispatchEvent(point(...args));
        // Deliver only the tree's hold deadline, without sleeping or
        // letting a platform context menu launch independently.
        const {setTimeout,clearTimeout} = window;
        let hold, cover;
        try {
          if (family==="tree") {
            window.setTimeout = (fn,ms,...args)=>{
              if (ms!==500) return setTimeout(fn,ms,...args);
              hold = fn;
              return -1;
            };
            window.clearTimeout = id=>{ if (id===-1) hold = undefined; else clearTimeout(id); };
          }
          send("down");
          if (mode==="covered") {
            // A sheet outside the shadow host can cover a stationary row
            // before its context menu opens or selection commits.
            cover = document.body.appendChild(document.createElement("div"));
            cover.style.cssText = "position:fixed;inset:0;z-index:100000";
            if (document.elementFromPoint(x,y)!==cover) throw Error("Missing cover");
          } else if (mode==="separate") { send("move",18); send("move"); }
          else if (mode==="cancel") send("cancel");
          else if (mode==="blur") window.dispatchEvent(new Event("blur"));
          else if (mode!=="tap") {
            const move = point("move");
            Object.defineProperty(move,"getCoalescedEvents",{value:()=>{
              if (mode==="unavailable") throw Error("History unavailable");
              if (mode==="invalid") return [null,point("move",18,0,8),{clientX:x+18}];
              if (mode==="diagonal") return [point("move",8,8),point("move")];
              return [point("move",mode==="small" ? 4 : 18),point("move")];
            }});
            target.dispatchEvent(move);
          }
          hold?.();
          send("up");
          if (family==="sheet") {
            const lift = new Event("touchend",{bubbles:true,cancelable:true});
            Object.assign(lift,{touches:[],changedTouches:[{clientX:x,clientY:y}]});
            target.dispatchEvent(lift);
          }
          const expected = ["small","invalid","unavailable","tap"].includes(mode);
          const active = family==="sheet" ? !target.open : family==="table" ?
            controller.value.cursor==="b" : host.nextElementSibling.matches(":popover-open");
          if (active!==expected || actions!==Number(expected && family!=="tree"))
            throw Error(family+" "+mode+" active="+active+" callbacks="+actions);
        } finally {
          window.setTimeout = setTimeout;
          window.clearTimeout = clearTimeout;
          cover?.remove();
          controller.destroy();
          wrapper.remove();
        }
      }
    }
  },src);
}
