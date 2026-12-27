import assert from "node:assert/strict";

// A horizontal start must not reorder or select a row just because
// the last sample of the same packet lands on a valid destination.
export async function checkDragOwnership(page,src) {
  await page.evaluate(async src=>{
    const {mountTable} = await import(src);
    const items = ["a","b","c","d"].map(id=>({id,label:id}));
    const paths = {side:[[18,1]],small:[[8,0]],back:[[18,1]],vertical:[[0,20],[22,0]],
      tap:[],other:[[18,0,1,5]],barrel:[[0,-19],[1,-21,3]]};
    for (const type of ["touch","pen"]) for (const dir of ["ltr","rtl"]) {
      for (const [mode,path] of Object.entries(paths)) for (const batch of [false,true]) {
        if (mode==="barrel" && type!=="pen") continue;
        const host = document.body.appendChild(document.createElement("div"));
        host.style.cssText = "position:fixed;top:10px;left:10px;width:320px;height:280px;z-index:9999";
        host.dir = dir;
        const moves = [], picks = [];
        const table = mountTable(host,{items,selection:["a"],label:"Tracks",density:"comfortable",
          columns:[{id:"label",label:"Title",width:290}],
          onMove:req=>moves.push(req),onChange:s=>picks.push(...s.selection)});
        try {
          const grip = host.querySelector('.gl-table-row[data-key="b"] .gl-table-move');
          const b = grip.getBoundingClientRect();
          const point = (name,dx=0,dy=0,buttons=1,pointerId=2)=>new PointerEvent("pointer"+name,{
            bubbles:true,cancelable:true,isPrimary:true,pointerType:type,pointerId,buttons,
            clientX:b.left+b.width/3+dx,clientY:b.top+b.height/2+dy});
          const end = mode==="tap" || mode==="back" ? 0 : -54;
          grip.dispatchEvent(point("down"));
          const move = point("move",0,end);
          const history = path.map(p=>point("move",...p));
          if (batch) Object.defineProperty(move,"getCoalescedEvents",{value:()=>history});
          else for (const sample of history) grip.dispatchEvent(sample);
          grip.dispatchEvent(move);
          grip.dispatchEvent(point("up",0,end,0));

          const drop = mode==="vertical" || mode==="other" || (mode==="small" && type==="touch");
          const tap = mode==="tap";
          if (moves.length!==Number(drop) || (drop && (moves[0].row!=="b" || moves[0].before!=="a")) ||
              picks.join()!==(tap ? "b" : "") || table.value.selection.join()!==(tap ? "b" : "a"))
            throw Error("Unexpected handle action "+JSON.stringify({type,dir,mode,batch,moves,picks}));
        } finally { table.destroy(); host.remove(); }
      }
    }
  },src);

  // Keep real mouse capture and release. Inject only the otherwise
  // hardware-dependent path between them, at the same pointer ID.
  const panel = await page.evaluateHandle(async src=>{
    const {mountRefreshable} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0;z-index:2147483647;user-select:none";
    const state = {count:0,progress:0};
    host.onpointerdown = e=>{ state.id = e.pointerId; };
    const control = mountRefreshable(host,{progress:v=>state.progress=v,refresh:()=>state.count++});
    return {host,control,state};
  },src);
  try {
    for (const mode of ["side","up","exit","small","reverse","other"]) for (const batch of [false,true]) {
      await page.mouse.move(100,100);
      await page.mouse.down();
      await panel.evaluate(({state,host},{mode,batch})=>{
        const point = (dx,dy,pointerId=state.id)=>new PointerEvent("pointermove",{pointerId,
          pointerType:"mouse",isPrimary:true,bubbles:true,buttons:1,clientX:100+dx,clientY:100+dy});
        const paths = {side:[[18,1]],up:[[1,-14]],exit:[[1,15],[18,0]],small:[[5,1]],
          reverse:[[0,20],[0,-23]],other:[[19,0,state.id+1]]};
        const history = paths[mode].map(p=>point(...p));
        const move = point(0,85);
        if (batch) Object.defineProperty(move,"getCoalescedEvents",{value:()=>history});
        else for (const sample of history) host.dispatchEvent(sample);
        host.dispatchEvent(move);
      },{mode,batch});
      await page.mouse.move(100,185);
      await page.mouse.up();
      const actual = await panel.evaluate(({state})=>{
        const result = [state.count,state.progress];
        state.count = 0;
        return result;
      });
      assert.deepEqual(actual,[Number(["small","reverse","other"].includes(mode)),0],
        "Refresh "+mode+" batch="+batch);
    }
  } finally {
    await panel.evaluate(({host,control})=>{ control.destroy(); host.remove(); });
    await panel.dispose();
  }
}
