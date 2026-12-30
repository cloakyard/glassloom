// Compare delivered and queued contact times without sleeping or relying
// on a browser's timer resolution. The input remains a real number field.
export async function checkStepperClock(page,src) {
  await page.evaluate(async src=>{
    const {mountStepper} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;left:0;top:0;width:240px;height:112px;overflow:auto";
    host.innerHTML = '<input hidden type="number" min="-100" max="100" value="0">'+
      '<span><button type="button">−</button><button type="button">+</button></span><div></div>';
    const [field,group,filler] = host.children, [minus,plus] = group.children;
    const saved = [window.setTimeout,window.clearTimeout];
    const clock = Object.getOwnPropertyDescriptor(performance,"now");
    const pending = new Map(), inputs = [], changes = [];
    let now = 0, id = 0, control;
    const check = (ok,message)=>{ if (!ok) throw Error(message); };
    const point = (el,timeStamp,dy=0)=>{
      const b = el.getBoundingClientRect();
      return {timeStamp,clientX:b.left+b.width/2,clientY:b.top+b.height/2+dy};
    };
    function send(type,p,history=[],pointerType="touch") {
      const event = new PointerEvent("pointer"+type,{...p,bubbles:true,cancelable:true,
        isPrimary:true,pointerType,pointerId:7});
      Object.defineProperty(event,"timeStamp",{value:p.timeStamp});
      Object.defineProperty(event,"getCoalescedEvents",{value:()=>[...history,p]});
      plus.dispatchEvent(event);
    }
    function tick(time) {
      now = time;
      for (const [key,timer] of [...pending]) if (timer.at<=now) {
        pending.delete(key);
        timer.fn();
      }
    }
    function start(delay,scroll=false,minimum=-100) {
      check(!pending.size && !group.querySelector("[data-gl-stepping]"),"Previous stepper press survived");
      check(inputs.join()===changes.join(),"Unpaired queued stepper events");
      inputs.length = changes.length = 0;
      filler.style.height = scroll ? "220px" : "0px";
      field.min = String(minimum);
      field.value = "0";
      now = 10000+delay;
      send("down",point(plus,10000));
      check(!changes.length,"A queued press edited synchronously");
    }
    try {
      Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
      window.setTimeout = (fn,delay)=>{ pending.set(++id,{fn,at:now+delay}); return id; };
      window.clearTimeout = key=>pending.delete(key);
      field.oninput = ()=>inputs.push(field.value);
      field.onchange = ()=>changes.push(field.value);
      control = mountStepper(field,{decrement:minus,increment:plus,touchRepeat:true});
      for (const scroll of [false,true]) {
        const due = scroll ? 10652 : 10502;
        start(250,scroll);
        tick(due-1);
        check(!changes.length,"Early queued repeat");
        tick(due);
        check(changes.join()==="1","First repeat waited for delivery");
        send("up",point(plus,due));
        check(changes.length===1,"Queued lift repeated");
        start(due-10000,scroll);
        send("move",point(minus,10220));
        tick(due);
        check(changes.join()==="-1","A seam crossing restarted the pending repeat");
        send("up",point(minus,due));
        // Leaving and returning within a single packet is still an exit.
        start(260,scroll);
        send("move",point(plus,10260),[point(plus,10220,-68)]);
        const pan = new Event("touchmove",{bubbles:true,cancelable:true});
        Object.defineProperty(pan,"touches",{value:[{}]});
        check(!plus.dispatchEvent(pan)===scroll,"Lost ownership on a late exit");
        tick(11200);
        send("up",point(plus,11200));
        check(!changes.length,"Coalesced exit revived a repeat");
      }
      // A sheet can cover a stationary finger before or between edits.
      // Removing it before lift must not revive a cancelled repeat.
      for (const first of [false,true]) {
        start(0);
        if (first) tick(10502);
        const cover = host.appendChild(document.createElement("div"));
        cover.style.cssText = "position:absolute;inset:0;z-index:3";
        tick(first ? 11004 : 10502);
        cover.remove();
        tick(11600);
        send("up",point(plus,11600));
        check(changes.length===Number(first) && !pending.size &&
          !group.querySelector("[data-gl-stepping]"),"Covered repeat survived");
      }
      start(280,true);
      send("move",point(minus,10220));
      send("move",point(plus,10280),[point(minus,10250,-68)]);
      tick(11200);
      send("up",point(plus,11200));
      check(!changes.length,"An exit after crossing escaped the coalesced path");
      start(800,true);
      send("move",point(plus,10240),[point(plus,10080,-12)]);
      tick(10800);
      send("up",point(plus,10800));
      check(!changes.length,"Queued pan committed a repeat");
      start(2100);
      send("cancel",point(plus,10080));
      tick(12100);
      check(!changes.length,"Cancelled queued down edited the field");
      start(2100);
      send("move",point(minus,10220));
      tick(12100);
      tick(12601);
      check(changes.join()==="-1","Blocked page replayed missed ticks");
      tick(12602);
      send("up",point(minus,12602));
      check(changes.join()==="-1,-2","Blocked page lost repeat cadence");
      // Pause while over a disabled half. Returning after a missed
      // deadline waits for the next interval, even within one packet.
      start(800,false,0);
      send("move",point(plus,10700),[point(minus,10220)]);
      tick(11201);
      check(!changes.length,"Disabled half retained an overdue tick");
      tick(11202);
      send("up",point(plus,11202));
      check(changes.join()==="1" && inputs.join()==="1" && !pending.size,"Paused repeat did not resume once");

      // Crossing the seam cancels ordinary taps, but redirects a repeating
      // finger. A short off-face excursion cancels either kind, including
      // before axis lock and while a scrolling panel can still take over.
      for (const touchRepeat of [false,true]) {
        control.destroy();
        field.min = "-100";
        control = mountStepper(field,{decrement:minus,increment:plus,touchRepeat});
        for (const device of ["touch","pen"]) for (const packet of [false,true]) {
          for (const path of ["seam","near","pan"]) {
            filler.style.height = path==="pan" ? "220px" : "0px";
            field.value = "0";
            inputs.length = changes.length = 0;
            now += 1000;
            const down = point(plus,now), away = point(minus,now+100);
            if (path!=="seam") {
              down.clientY = plus.getBoundingClientRect().top+2;
              away.clientX = down.clientX;
              away.clientY = down.clientY-(path==="near" ? 4 : 8);
            }
            send("down",down,[],device);
            tick(now+160);
            if (!packet) send("move",away,[],device);
            send("move",{...down,timeStamp:now},packet ? [away] : [],device);
            tick(now+540);
            send("up",{...down,timeStamp:now},[],device);
            const expected = path==="seam" && touchRepeat && device==="touch" ? "1" : "";
            check(inputs.join()===expected && changes.join()===expected && !pending.size,
              "Wrong "+device+" edit on "+path+" with repeat="+touchRepeat+" and packet="+packet);
            send("down",point(plus,now),[],device);
            tick(now+30);
            send("up",point(plus,now),[],device);
            check(changes.join()===(expected ? "1,2" : "1") && inputs.join()===changes.join() &&
              !pending.size && !group.querySelector("[data-gl-stepping]"),"Lost fresh tap after "+path);
          }
        }
      }
    } finally {
      control?.destroy();
      host.remove();
      [window.setTimeout,window.clearTimeout] = saved;
      if (clock) Object.defineProperty(performance,"now",clock);
      else delete performance.now;
    }
  },src);
}
