// A swipe over a row and a drag on a split divider share the first
// decisive displacement. Deliver identical moves separately and in
// packets, including a turn back through the starting point.
export async function checkContactAxis(page,src) {
  await page.evaluate(async src=>{
    const {mountSwipeActions,mountSplitPanes} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;left:0;top:0;width:300px;z-index:2147483647";
    host.innerHTML = '<div class="gl-swipe" style="height:52px"><button style="width:100%;height:52px">Message</button></div>'+
      '<div style="height:70px"><div></div><div></div></div>';
    const [row,panes] = host.children, button = row.firstChild;
    const actions = [], widths = [];
    const swipe = mountSwipeActions(row,{button,activate:()=>actions.push("tap"),
      trailing:[{label:"Archive",color:"blue",fullSwipe:true,run:()=>actions.push("archive")}]});
    const split = mountSplitPanes(panes,{initial:100,onResize:w=>widths.push(w)});
    const divider = panes.querySelector('[role="separator"]');
    const check = (ok,message)=>{ if (!ok) throw Error(message); };
    function stroke(target,pointerType,vertical,mode) {
      const box = target.getBoundingClientRect();
      const x = box.left+(target===button ? 275 : box.width/2), y = box.top+20;
      const dx = target===button ? -250 : 50;
      let time = 1000;
      const point = (a,b,buttons=1)=>({clientX:x+a,clientY:y+b,timeStamp:time+=4,
        pointerId:27,pointerType,isPrimary:true,bubbles:true,cancelable:true,buttons});
      function send(type,p,history) {
        const e = new PointerEvent(type==="lostpointercapture" ? type : "pointer"+type,p);
        Object.defineProperty(e,"timeStamp",{value:p.timeStamp});
        if (history) Object.defineProperty(e,"getCoalescedEvents",{value:history});
        target.dispatchEvent(e);
      }
      send("down",point(0,0));
      const horizontal = [Math.sign(dx)*6,1], upright = [0,12];
      const path = [[1,-5],vertical ? upright : horizontal,[0,0],vertical ? horizontal : upright,[1,-12]];
      const points = path.map(([a,b])=>point(a,b));
      const end = point(dx,0);
      if (mode==="separate") for (const p of points) send("move",p);
      if (mode==="mixed") {
        const turn = points[2];
        send("move",turn,()=>points.slice(0,2));
        send("move",points[3]);
      }
      if (mode==="barrel") {
        send("move",points[1]);
        points[3].buttons = 3;
      }
      const history = {
        packet:()=>[...points,end],
        mixed:()=>[points[4],end],
        barrel:()=>points.slice(2),
        empty:()=>[],
        unsupported:()=>{ throw Error("No pointer history"); },
        malformed:()=>[null,,{...points[1],clientX:NaN},{...points[1],pointerId:92},
          {...points[1],pointerType:"mouse"},{...points[1],timeStamp:Infinity}],
        partial:()=>[null,...points,{}],
      }[mode];
      send("move",end,history);
      if (mode==="lostpointercapture") send(mode,point(dx,0));
      if (mode==="second") send("down",{...point(0,0),pointerId:28,isPrimary:false});
      send("up",point(dx,0,0));
      target.dispatchEvent(new MouseEvent("click",{bubbles:true,cancelable:true,detail:1}));
    }
    try {
      for (const pointer of ["touch","pen","mouse"]) {
        for (const mode of ["separate","packet","mixed"]) for (const vertical of [true,false]) {
          stroke(button,pointer,vertical,mode);
          check(actions.splice(0).join()===(vertical ? "" : "archive") && !swipe.open,
            "Row action changed with "+[pointer,mode,vertical]);
        }
      }
      stroke(button,"pen",false,"barrel");
      check(!actions.length,"A hidden pen barrel chord ran an action");
      for (const mode of ["lostpointercapture","second"]) {
        stroke(button,"touch",false,mode);
        check(!actions.length && !swipe.open,"An interrupted touch ran an action after "+mode);
      }
      for (const mode of ["absent","empty","unsupported","malformed","partial"]) {
        // Each history variant starts from rest. During a full swipe's
        // return the same button-relative endpoint can lie outside the row.
        const effects = row.getAnimations({subtree:true});
        for (const effect of effects) effect.finish();
        if (effects.length) {
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
          check(!row.getAnimations({subtree:true}).length &&
            button.getBoundingClientRect().left===row.getBoundingClientRect().left,"Row failed to return");
        }
        stroke(button,"touch",true,mode);
        check(actions.splice(0).join()===(mode==="partial" ? "" : "archive"),
          "Unexpected fallback for "+mode+" pointer history");
      }
      for (const mode of ["separate","packet","mixed"]) {
        stroke(divider,"touch",true,mode);
        check(!widths.length && divider.getAttribute("aria-valuenow")==="100" &&
          !divider.hasAttribute("data-dragging"),"Vertical drag resized the split in "+mode);
      }
      stroke(divider,"touch",false,"packet");
      check(widths.join()==="150","A fresh horizontal drag did not commit exactly once");
    } finally {
      swipe.destroy();
      split.destroy();
      host.remove();
    }
  },src);
}
