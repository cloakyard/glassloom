// Use the same WebKit pointer packets in every browser and compare the
// rendered positions at native display times, beginning at finger lift.
import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";

const load = async (folder,model)=>{
  const path = "../../evidence/verification/swipe-motion/speed/"+folder+"/"+model+".json";
  return JSON.parse(await readFile(new URL(path,import.meta.url),"utf8"));
};
const series = (path,count)=>Promise.all(["iPhone-17","iPad-A16"].map(async model=>{
  const {records} = await load(path+"baseline",model);
  const {samples} = await load(path+"swiftui",model);
  assert.equal(records.length,count);
  assert.equal(samples.length,records.length);
  return {origin:model==="iPhone-17"?16:20,samples,records};
}));

const paired = await series("",19);
const narrow = await series("single/",18);
const wide = await series("wide/",18);

export async function checkSwipeSpeed(page,dir,baseline,variant="paired") {
  const trials = {paired,narrow,wide}[variant];
  return page.evaluate(async ({trials,dir,baseline,variant})=>{
    const single = variant!=="paired", wide = variant==="wide";
    const {mountSwipeActions} = await import("/swipe.mjs");
    const check = (ok,label)=>{if (!ok) throw Error(dir+" "+label)};
    document.body.dir = dir;
    document.body.innerHTML = '<div class="gl-swipe"><button style="width:100%;height:60px">Message</button></div>';
    const root = document.querySelector(".gl-swipe"), button = root.firstChild;
    const actions = [];
    const row = mountSwipeActions(root,{button,actionWidth:wide ? 111.75 : single ? 75.5 : 70.375,
      activate:()=>actions.push("read"),
      trailing:(wide ? ["Remind Me"] : single ? ["Later"] : ["Later","Flag"]).map((label,i)=>({label,color:i?"orange":"blue",run:()=>actions.push(label)}))});
    const tray = root.querySelector(".gl-swipe-actions");
    const sign = dir==="rtl"?-1:1;
    const position = ()=>sign*(button.getBoundingClientRect().left-root.getBoundingClientRect().left);
    function send(type,x=0,time,history) {
      const e = new PointerEvent("pointer"+type,{pointerId:31,pointerType:"touch",bubbles:true,
        cancelable:true,isPrimary:true,clientX:190+x*sign,clientY:30,buttons:type==="up"?0:1});
      if (time!=null) Object.defineProperty(e,"timeStamp",{value:time});
      if (history) Object.defineProperty(e,"getCoalescedEvents",{value:()=>history.map(([timeStamp,dx])=>({
        timeStamp,clientX:190+dx*sign,clientY:30
      }))});
      button.dispatchEvent(e);
    }
    const errors = [], holds = [];
    let caughtOpen = 0, caughtClosed = 0;
    for (const {origin,samples,records} of trials) {
      for (const [i,{dx,moves,up}] of records.entries()) {
        send("down",0,0);
        for (const [time,offset] of moves) send("move",offset,time);
        send("up",dx,up);
        check(row.open===(dx<0) && tray.inert===!row.open,"wrong stop "+i);
        const pair = root.getAnimations({subtree:true});
        // Within half a pixel of a stop the controller lands immediately.
        // Still score the resting position against every native frame.
        const landed = single && !pair.length && !row.open && tray.hidden && position()===0;
        check(landed || pair.length===2,"missing tray or row animation "+i);
        for (const [time,x] of samples[i]) {
          for (const a of pair) { a.pause(); a.currentTime=time; }
          (single || i>=7 ? errors : holds).push(Math.abs(x-origin-position()));
        }
        // Catch the elastic return at its extremum, including a closing
        // face that crosses rest. Re-gripping must preserve the visible
        // position and cancellation must restore just the committed stop.
        const face = button.getAnimations()[0];
        const keys = face?.effect.getKeyframes();
        if (single && !baseline && keys?.length===3) {
          const duration = face.effect.getTiming().duration;
          const open = row.open, stop = wide ? 111.75 : 75.5;
          const at = keys[1].computedOffset*duration;
          for (const a of pair) a.currentTime = at;
          const apex = position();
          if (open) {
            check(apex < -stop && !tray.hidden && !tray.inert,"inner edge missing "+apex);
            const edge = sign>0 ? root.getBoundingClientRect().right : root.getBoundingClientRect().left;
            const inside = document.elementFromPoint(edge+sign*(apex+2),30);
            check(tray.contains(inside),"tray did not cover peak "+apex);
            caughtOpen++;
          } else {
            check(apex>0 && tray.inert,"opposite action became live "+apex);
            caughtClosed++;
          }
          send("down");
          check(!root.getAnimations({subtree:true}).length && Math.abs(position()-apex)<.1,"jump on catch");
          if (!open) check(tray.hidden && tray.inert,"opposite edge revealed");
          send("cancel");
          check(row.open===open && Math.abs(position()+(open?stop:0))<.1,"lost stop on cancel");
        }
        if (row.open) row.reveal("trailing");
        else row.close();
      }
    }
    check(!actions.length,"unexpected action during swipe");
    const peak = Math.max(...errors), mean = errors.reduce((a,b)=>a+b,0)/errors.length;
    // A short burst can leave the rendered row behind the finger even
    // after 100 ms. Crossing the hold threshold must not skip that gap.
    let holdJump = 0, releaseJump = 0, flickJump = 0, pickupJump = 0;
    const pulls = (wide ? [128] : single ? [91] : [100,154]).map(dx=>[[10,8],[26,dx]]);
    // A 100 pt flick sampled over three intervals crosses the initial
    // pickup ramp while the row is only a few points from rest.
    if (!single) pulls.push([[150,25+1/3],[167,55+2/3],[183,84+1/3],[200,100]]);
    // Around 900 pt/s the row can catch up to half the pull just as the
    // finger lifts. Check continuity on both sides of that crossover.
    const pickup = [[150,13],[166,29],[183,46],[200,63],[216,79+1/3],[233,93+1/3],[250,100]];
    if (!single) pulls.push(pickup);
    for (const closing of [false,true]) for (const pull of pulls) {
      const toward = closing ? 1 : -1;
      const [last,dx] = pull.at(-1);
      // Check the moving face as well as its origin. A one-millisecond
      // timing change must not select a visibly different release curve.
      let previous;
      for (let hold=0;hold<=101;hold++) {
        if (closing) row.reveal("trailing");
        else row.close();
        send("down",0,0);
        for (const [time,distance] of pull) send("move",toward*distance,time);
        send("up",toward*dx,last+hold);
        const pair = root.getAnimations({subtree:true});
        check(row.open!==closing && tray.inert===closing && pair.length===2,"hold stop");
        const positions = [0,80].map(time=>{
          for (const a of pair) { a.pause(); a.currentTime=time; }
          return position();
        });
        if (previous) {
          const launch = Math.abs(positions[0]-previous[0]);
          if (hold>=100) holdJump = Math.max(holdJump,launch);
          const jump = Math.abs(positions[1]-previous[1]);
          if (pull===pickup) pickupJump = Math.max(pickupJump,launch,jump);
          if (hold<50) flickJump = Math.max(flickJump,jump);
          else releaseJump = Math.max(releaseJump,jump);
        }
        previous = positions;
      }
    }
    row.close();
    if (!baseline) check(flickJump<5,"flick release jump "+flickJump);
    if (!baseline) check(pickupJump<1.5,"pickup release jump "+pickupJump);
    if (!baseline) check(holdJump<1.5,"hold threshold jump "+holdJump);
    if (!baseline) check(releaseJump<3,"hold release jump "+releaseJump);
    if (single) {
      row.destroy();
      if (!baseline) {
        check(peak<20 && mean<1.25,variant+" motion "+mean+" peak "+peak);
        check(caughtOpen>0 && caughtClosed>0,"missing elastic return");
      }
      return {count:errors.length,mean,peak,caughtOpen,caughtClosed,holdJump,releaseJump,flickJump};
    }
    const holdPeak = Math.max(...holds);
    if (!baseline) check(holdPeak<6,"held pair "+holdPeak);
    if (!baseline) check(peak<16 && mean<1.75,"motion "+mean+" peak "+peak);

    // Reach and cross each stop before the next animation frame. The
    // face must leave from the follower, while hit testing uses the finger.
    if (!baseline) {
      for (const closing of [false,true]) for (const dx of [165.75,175]) {
        const toward = closing ? 1 : -1;
        const compare = [];
        for (const batched of [false,true]) {
          if (closing) row.reveal("trailing");
          else row.close();
          send("down",0,0);
          const path = [[10,toward*8],[26,toward*dx]];
          if (!batched) send("move",path[0][1],10);
          send("move",toward*dx,26,batched ? path : undefined);
          send("up",toward*dx,34);
          const effects = root.getAnimations({subtree:true});
          check(effects.length===2 && row.open!==closing && tray.inert===closing,"lost fast release");
          const frames = [0,80].map(time=>{
            for (const a of effects) { a.pause(); a.currentTime=time; }
            return position();
          });
          const launch = toward*(frames[0]+(closing?140.75:0));
          check(launch>3 && launch<11 && (frames[1]-frames[0])*toward>20,"jump at stop "+frames);
          compare.push(frames);
        }
        check(compare[0].every((x,i)=>Math.abs(x-compare[1][i])<.05),"packet mismatch");
      }
      row.close();
      send("down",0,0);
      send("move",-90,10);
      send("move",-20,26);
      send("up",-20,34);
      check(!row.open && tray.inert && position()<-50,"pull back into pickup snapped shut");
      row.close();
    }

    // Interleave paints with a live contact. Measure requests for width and
    // style updates, not a guess at the number of actual browser layouts.
    let reads = 0, writes = 0;
    const width = Object.getOwnPropertyDescriptor(Element.prototype,"clientWidth").get;
    Object.defineProperty(root,"clientWidth",{get(){reads++;return width.call(this)}});
    const original = CSSStyleDeclaration.prototype.setProperty;
    const frame = ()=>new Promise(resolve=>requestAnimationFrame(resolve));
    send("down");
    send("move",-10);
    try {
      CSSStyleDeclaration.prototype.setProperty = function(name,...args) {
        if (name==="--gl-action-width") writes++;
        return original.call(this,name,...args);
      };
      for (let i=0;i<40;i++) {
        send("move",-30-3*i);
        if (i%5===4) await frame();
      }
      send("move",-179);
      const start = performance.now();
      while (position()>-146 && performance.now()-start<1500) await frame();
    } finally {
      CSSStyleDeclaration.prototype.setProperty = original;
    }
    check(Math.abs(position()+146.85)<1,"finger held before release");
    const inner = tray.lastElementChild;
    const box = tray.getBoundingClientRect(), end = inner.getBoundingClientRect();
    const gap = Math.abs(sign>0 ? box.left-end.left : box.right-end.right);
    const fill = getComputedStyle(inner,"::before").backgroundColor;
    const sweep = {reads,writes,continuous:gap<.5 && fill==="rgb(255, 165, 0)"};
    if (!baseline) check(reads===1 && writes===0 && sweep.continuous && tray.style.getPropertyValue("--gl-action-width")==="70.375px","tray "+JSON.stringify(sweep));
    send("move",-110);
    send("cancel",-110);
    await frame();
    check(position()===0 && tray.hidden && tray.inert && !row.open,"late paint after cancellation");
    send("down");
    send("move",-8);
    send("move",-85);
    row.reveal("trailing");
    send("up",-85);
    await frame();
    check(position()===-140.75 && row.open,"host reveal lost to contact");
    row.close();
    send("down");
    send("move",-8);
    send("move",-120);
    row.destroy();
    await frame();
    check(!actions.length && !button.style.transform && !tray.isConnected,"late action or style after teardown");
    return {count:errors.length,mean,peak,holdPeak,sweep,holdJump,releaseJump,flickJump,pickupJump};
  },{trials,dir,baseline,variant});
}
