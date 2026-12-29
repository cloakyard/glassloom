// Interrupt the same two-action row during pickup and after a fresh grip.
// Use the packaged spring and release animations with scripted input times.
import assert from "node:assert/strict";
import {basename,join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2];
assert(folder,"Pass a versioned Web module directory");

async function replay({dir,hz,reduced}) {
  const {mountSwipeActions} = await import("/swipe.mjs");
  document.body.dir = dir;
  document.body.innerHTML = '<div class="gl-swipe" style="width:360px"><button style="width:100%;height:82px">Message</button></div>';
  const root = document.querySelector(".gl-swipe"), button = root.firstChild;
  const box = root.getBoundingClientRect();
  const pending = new Map(), results = [];
  const native = window.requestAnimationFrame, cancel = window.cancelAnimationFrame;
  let next = 0;
  window.requestAnimationFrame = callback=>{ pending.set(++next,callback); return next; };
  window.cancelAnimationFrame = id=>pending.delete(id);
  const round = n=>+n.toFixed(3);
  function frame(ms) {
    const work = [...pending.values()];
    pending.clear();
    for (const callback of work) callback(ms);
  }
  try {
    for (const side of ["leading","trailing"]) for (const opening of [true,false]) {
      const sign = (dir==="ltr")===(side==="leading") ? 1 : -1;
      const x = ()=>round(sign*(button.getBoundingClientRect().left-box.left));
      const clientX = u=>sign>0 ? box.left+u : box.right-u;
      const start = opening ? 42 : 318;
      const at = dx=>start+(opening?dx:-dx);
      for (const dx of [60,130,239]) for (const cause of ["cancel","first-up","second-up","catch",
        ...(!reduced && opening && dx===239 ? ["tap","vertical","retry-213","retry-214"] : [])]) {
        const calls = [], reveals = [], misses = [];
        const commands = edge=>["Later","Flag"].map((label,i)=>({label,color:i?"orange":"blue",
          fullSwipe:dx===239 && !i,run:()=>calls.push(edge+"-"+label)}));
        const row = mountSwipeActions(root,{button,actionWidth:70.375,activate:()=>calls.push("read"),
          leading:commands("leading"),trailing:commands("trailing"),onReveal:edge=>reveals.push(edge)});
        const tray = root.lastChild;
        const effects = ()=>root.getAnimations({subtree:true});
        const check = (value,issue)=>{ if (!value) misses.push(issue); };
        function send(type,u,stamp,id=7,dy=0) {
          const down = type==="down" || type==="move";
          const event = new PointerEvent(type==="click"?type:"pointer"+type,{bubbles:true,cancelable:true,
            clientX:clientX(u),clientY:box.top+40+dy,isPrimary:id!==8,pointerId:id,pointerType:"touch",
            buttons:down?1:0,detail:type==="click"?1:0});
          Object.defineProperty(event,"timeStamp",{value:stamp});
          button.dispatchEvent(event);
        }
        function state(open,stage) {
          const target = open ? 140.75 : 0;
          check(document.activeElement===button,stage+" focus");
          if (stage==="stale" || stage==="command") {
            const css = getComputedStyle(button);
            const ring = css.outlineStyle!=="none" && parseFloat(css.outlineWidth)>0;
            check(ring===(stage==="command"),stage+" ring");
          }
          check(row.open===open && button.getAttribute("aria-expanded")===String(open),stage+" state");
          check(Math.abs(x()-target)<.1 && Math.abs(tray.getBoundingClientRect().width-target)<.1,stage+" geometry");
          check(tray.hidden===!open && tray.inert===!open && tray.textContent===(open?"LaterFlag":""),stage+" actions");
          check(!pending.size && !effects().length,stage+" motion");
          return x();
        }
        try {
          if (!opening) row.reveal(side);
          send("down",start,0);
          const moves = [[10,10],[30,32],[50,46],[70,dx]];
          for (let tick=1;tick<=hz/10;tick++) {
            const t = tick*1000/hz;
            while (moves.length && moves[0][0]<=t) {
              const [ms,distance] = moves.shift();
              send("move",at(distance),ms);
            }
            frame(t);
          }
          const retry = cause.startsWith("retry-") ? Number(cause.slice(6)) : 0;
          // A held full swipe can leave the returning face beyond its trigger.
          // Pause it twice to test whether a later nudge can repeat the action.
          const double = cause==="tap" || cause==="vertical" || !!retry;
          if (double) for (let i=hz/10+1;i<=hz*.4;i++) frame(i*1000/hz);
          const painted = x();
          check(!calls.length && (opening ? painted>.1 : painted<140.65),"initial pull");
          check((double || !!pending.size!==reduced) && !effects().length,"pickup");
          const caught = cause==="catch" || double, full = dx===239 && opening;
          const open = caught ? opening && !full : !opening;
          const expected = caught && full ? [side+"-Later"] : [];
          let id = 7, grip, held, moved, labels, second;
          if (caught) {
            send("up",at(dx),double?400:100);
            const animations = effects();
            check(!pending.size && animations.length===(reduced?0:2) && calls.join()===expected.join(),"release");
            for (const a of animations) {a.pause(); a.currentTime=double?16:48;}
            grip = x();
            labels = [];
            const observe = ()=>{
              labels.push(tray.textContent);
              if (full) check(tray.inert,"live returning command");
            };
            observe();
            check(grip<232,"grip inside face");
            id = 9;
            send("down",232,double?416:148,id);
            held = x();
            observe();
            check(Math.abs(held-grip)<.1 && !effects().length,"catch jump");
            if (double) {
              const dy = cause==="vertical"?12:0;
              if (dy) send("move",232,430,id,dy);
              send("up",232,448,id,dy);
              observe();
              const back = effects();
              check(back.length===2,"restart");
              const delay = retry?240:16, down = 448+delay;
              for (const a of back) {a.pause(); a.currentTime=delay;}
              id = 11;
              const origin = retry?120:232;
              const end = origin+(retry || 12);
              second = x();
              check(second>0 && second<origin,"second grip inside face");
              send("down",origin,down,id);
              check(Math.abs(second-x())<.1,"second jump");
              send("move",end,down+16,id);
              moved = x();
              observe();
              send("up",end,down+32,id);
              if (retry===214) expected.push(side+"-Later");
              check(calls.join()===expected.join() && !row.open,"retry threshold");
              const last = effects();
              check(last.length===2 && tray.inert,"last return");
              for (const a of last) a.finish();
              await new Promise(resolve=>native(()=>native(resolve)));
            } else {
              send("move",220,160,id);
              moved = x();
              observe();
              check(Math.abs(moved-held+(reduced?0:12))<.1,"catch travel");
              send("cancel",220,168,id);
            }
            if (full && !reduced) check(labels.every(label=>label==="Later"),"changed command");
          } else if (cause==="cancel") {
            send("cancel",at(dx),102);
          } else {
            send("down",260,102,8);
          }
          const restored = state(open,"interrupt"), atInterrupt = calls.length;
          // A revoked finger may deliver another move or a compatibility
          // click after the first rollback. Exercise both lift orders.
          if (cause==="second-up") send("up",260,175,8);
          if (!double) send("move",at(265),182,id);
          if (!double) send("up",at(265),190,id);
          if (cause==="first-up") send("up",260,201,8);
          send("click",at(265),double?760:206,id);
          frame(800);
          state(open,"stale");
          check(calls.length===atInterrupt,"stale command");
          check(reveals.join()===(opening && !open?"":side),"reveal");
          const key = key=>button.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
          const afterLate = calls.length;
          if (!open) key(sign>0?"ArrowLeft":"ArrowRight");
          state(true,"keyboard");
          key("Enter");
          state(false,"command");
          check(calls.slice(afterLate).join()===side+"-Later","keyboard command");
          results.push({side,opening,dx,cause,painted,grip,held,moved,second,labels,restored,atInterrupt,afterLate,calls,misses});
        } finally {row.destroy();}
      }
    }
  } finally {
    window.requestAnimationFrame = native;
    window.cancelAnimationFrame = cancel;
  }
  return results;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:520}});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",
        body:'<!doctype html><link rel="stylesheet" href="/presentation.css"><body>'}) :
        route.fulfill({path:join(folder,path)});
    });
    await page.goto("http://localhost/");
    for (const reduced of [false,true]) {
      await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
      for (const dir of ["ltr","rtl"]) for (const hz of [60,120]) {
        const rows = await page.evaluate(replay,{dir,hz,reduced});
        assert.equal(rows.length,reduced?48:56);
        for (const row of rows)
          console.log(JSON.stringify({module:basename(folder),engine:engine.name(),version:browser.version(),dir,hz,reduced,...row}));
        const failed = rows.filter(r=>r.misses.length);
        if (!process.argv.includes("--baseline")) assert(!failed.length,JSON.stringify(failed[0]));
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
