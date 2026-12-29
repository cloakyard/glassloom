// Drive only the public CLI. Every assertion reads a fresh inspection result.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {once} from "node:events";
import {createInterface} from "node:readline";

const rows = [
  ["maya",75.5,["later"]],
  ["nico",111.75,["remind"]],
  ["iris",140.75,["later","flag"]],
];

function node(reply,id) {
  const item = reply.tree.nodes.find(n=>n.id===id);
  assert(item,id);
  return item;
}

async function checkDrag(send) {
  // Derive the contact from the current tree. Never replay phone coordinates
  // into the larger tablet layout, even when the fixture text is unchanged.
  const before = await send("tree");
  const {x,y,width,height} = node(before,"iris").rect;
  const center = {x:Math.floor(x+width/2),y:Math.floor(y+height/2)};
  const travel = 100, stop = 140.75;
  const down = await send("down",{target:"iris",...center});
  assert.deepEqual(node(down,"iris").rect,{x,y,width,height});
  assert(node(down,"iris.tray").hidden);

  const held = await send("move",{x:center.x-travel,y:center.y});
  assert.deepEqual(node(held,"iris").rect,{x:x-travel,y,width,height});
  assert.deepEqual(node(held,"iris.tray").rect,{x:x+width-travel,y,width:travel,height});
  assert(node(held,"iris.tray").inert);
  assert.equal(node(held,"iris").expanded,false);

  const up = await send("up",{trace:{targets:["iris","iris.tray"],ms:750}});
  const samples = up.trace.rows;
  assert.deepEqual(samples[0].bounds,[[x-travel,y,width,height],[x+width-travel,y,travel,height]]);
  // The tray is laid out at its final width before the clipping animation.
  // Check geometry for every frame delivered, without assuming a refresh rate.
  for (const {bounds:[face,tray]} of samples) {
    assert(face && tray,"swipe targets must stay mounted during release");
    assert.deepEqual(face.slice(1),[y,width,height]);
    assert(face[0]>=x-stop && face[0]<=x-travel,"row moved outside its release range");
    assert.equal(tray[0]+tray[2],x+width,"trailing edge moved");
  }
  // A busy compositor can deliver the last frame after the trace ends.
  let landed = up;
  const deadline = performance.now()+4000;
  while (node(landed,"iris").rect.x!==x-stop && performance.now()<deadline)
    landed = await send("tree");
  assert.deepEqual(node(landed,"iris").rect,{x:x-stop,y,width,height});
  assert.deepEqual(node(landed,"iris.tray").rect,{x:x+width-stop,y,width:stop,height});
  assert(node(landed,"iris").expanded && !node(landed,"iris.tray").inert);
  assert(node(landed,"iris.flag-set").hidden);
  await send("verify",{targets:["iris.later","iris.flag"]});
  const flagged = await send("tap",{target:"iris.flag"});
  assert.deepEqual(node(flagged,"iris").rect,{x,y,width,height});
  assert(node(flagged,"iris").focused && !node(flagged,"iris").expanded);
  assert(node(flagged,"iris.tray").hidden && node(flagged,"iris.flag-set").visible);
  assert(node(flagged,"iris.later-set").hidden);
  await send("tap",{target:"inbox.reset"});
}

async function checkCompetingFingers(send) {
  const before = await send("tree");
  const rect = node(before,"iris").rect;
  const x = Math.floor(rect.x+rect.width/2), y = Math.floor(rect.y+rect.height/2);
  const neutral = reply=>{
    for (const [id,,names] of rows) {
      assert.deepEqual(node(reply,id).rect,node(before,id).rect);
      assert(!node(reply,id).expanded && !node(reply,id).pressed);
      assert(node(reply,id+".tray").hidden);
      for (const name of names) assert(node(reply,id+"."+name+"-set").hidden);
    }
  };
  for (const firstLift of [1,2]) {
    await send("touchStart",{target:"iris",x,y});
    const drag = await send("touchMove",{x:x-100,y});
    assert.equal(node(drag,"iris.tray").rect.width,75);
    // Interrupt from a different row and then from the same moving face.
    const target = firstLift===1 ? "maya" : "iris";
    const add = await send("touchAdd",{finger:2,target,x,y:Math.floor(node(drag,target).rect.y+30),
      trace:{targets:["iris","iris.tray","maya","inbox.messages"],ms:120,
        motion:{hz:60,stepPx:0,relativeTo:"inbox.messages"}}});
    neutral(add);
    assert.deepEqual(add.touch.active,[1,2]);
    const [primary,other] = add.touch.contacts;
    assert(primary.primary && !other.primary && primary.matched && other.matched);
    assert.equal(primary.pointerEnd,null);
    assert.equal(add.trace.rows[0].bounds[0][0],rect.x-75);
    assert.equal(add.trace.rows.at(-1).bounds[0][0],rect.x);
    const downAt = add.trace.touchStartMs+other.startMs;
    assert(downAt>=-1 && downAt<=add.trace.actionMs+1);
    const {events,targets:[iris,,maya]} = add.trace.motion;
    const second = events.find(e=>e.type==="pointerdown");
    assert(!second.primary && second.pointer==="touch" && Math.abs(second.ms-downAt)<=1);
    assert(iris.overLimit>0 && iris.first.delta[0]>0);
    assert.equal(maya.overLimit,0);
    const survivor = 3-firstLift;
    const partial = await send("touchEnd",{finger:firstLift});
    neutral(partial);
    assert.deepEqual(partial.touch.active,[survivor]);
    assert.equal(partial.touch.contacts[firstLift-1].touchEnd,"touchend");
    assert.equal(partial.touch.contacts[survivor-1].pointerEnd,null);
    const current = add.touch.contacts[survivor-1];
    const moved = await send("touchMove",{finger:survivor,x:x-145,y:current.start[1]});
    neutral(moved);
    assert.deepEqual(moved.touch.contacts[survivor-1].moves.at(-1).slice(1),[x-145,current.start[1]]);
    assert.deepEqual(moved.touch.contacts[firstLift-1],partial.touch.contacts[firstLift-1]);
    const end = await send("touchEnd");
    neutral(end);
    assert.deepEqual(end.touch.active,[]);
    assert(end.touch.contacts.every(c=>c.pointerEnd==="pointerup" && c.touchEnd==="touchend"));
  }
}

async function checkTouch(send) {
  const before = await send("tree");
  const rect = node(before,"iris").rect;
  const x = Math.floor(rect.x+rect.width/2), y = Math.floor(rect.y+rect.height/2);
  const start = await send("touchStart",{target:"iris",x,y});
  assert.deepEqual(start.touch.start,[x,y]);
  await send("wait",{ms:120});
  const held = await send("touchMove",{x:x-100,y});
  assert.equal(held.touch.pointerEnd,null);
  assert.equal(held.touch.touchEnd,null);
  assert.equal(node(held,"iris").rect.x,rect.x-75,"touch retains 25 px of pickup");
  assert.equal(node(held,"iris.tray").rect.width,75);
  assert(node(held,"iris.tray").inert);
  const cancelled = await send("touchCancel",{trace:{targets:["iris","iris.tray"],ms:140,
    motion:{hz:120,stepPx:0,direction:"left",reversePx:1}}});
  assert(cancelled.trace.motion.events.some(e=>e.type==="pointercancel" && e.primary));
  assert.equal(cancelled.trace.motion.targets[0].max.stepPx,75);
  const {reverse} = cancelled.trace.motion.targets[0];
  assert.equal(reverse.count,1);
  assert.equal(reverse.max.reversePx,75,"an intentional cancellation returns the full pull");
  assert.equal(reverse.max.row,cancelled.trace.motion.targets[0].max.row);
  assert.equal(cancelled.touch.pointerEnd,"pointercancel");
  assert.equal(cancelled.touch.touchEnd,"touchcancel");
  assert(cancelled.trace.touchStartMs<0);
  assert(cancelled.trace.touchStartMs+cancelled.touch.lastEventMs>=-1);
  assert(!("clockStart" in cancelled.touch));
  assert.deepEqual(node(cancelled,"iris").rect,rect);
  assert(node(cancelled,"iris.tray").hidden && !node(cancelled,"iris").pressed);

  // Use only real Chromium timestamps. Event delivery can be slower than
  // requested, especially at first launch, and move events may coalesce.
  const path = [12,60,100].map((dx,i)=>({ms:30*(i+1),x:x-dx,y}));
  const swipe = await send("touchStroke",{target:"iris",x,y,path,endMs:110,
    trace:{targets:["iris","iris.tray"],ms:750,motion:{hz:60,stepPx:4}}});
  assert.equal(swipe.touch.pointerEnd,"pointerup");
  assert.equal(swipe.touch.touchEnd,"touchend");
  const {moves,pointerMoves,lastEventMs} = swipe.touch;
  const {events,gaps} = swipe.trace.motion;
  assert.equal(events[0].type,"pointerdown");
  assert.equal(events.at(-1).type,"pointerup");
  assert.equal(events.filter(e=>e.type==="pointermove").length,pointerMoves);
  assert(events.every(e=>e.pointer==="touch" && e.primary && swipe.trace.rows[e.nextRow]));
  assert(events.every(e=>e.pointerId===events[0].pointerId &&
    swipe.trace.rows[e.nextRow-1].ms<=e.observedMs && e.observedMs<=swipe.trace.rows[e.nextRow].ms));
  assert.equal(gaps.intervals,Math.max(0,swipe.trace.frames-1));
  assert(swipe.trace.touchStartMs>=0);
  assert(swipe.trace.touchStartMs+lastEventMs<=swipe.trace.actionMs+1);
  assert(pointerMoves>0 && pointerMoves===moves.length);
  assert.deepEqual(moves.at(-1).slice(1),[x-100,y]);
  assert(moves.every(([ms],i)=>ms>=(i ? moves[i-1][0] : 0) && ms<=lastEventMs));
  assert.equal(swipe.trace.summary[0].detachedAtMs,null);
  assert(node(swipe,"iris").expanded && !node(swipe,"iris.tray").inert);
  assert(!node(swipe,"iris").pressed && node(swipe,"iris.flag-set").hidden);
  // A recording can end before the compositor has advanced the spring.
  // Require the exact landing independently from the sampled frame count.
  let landed = swipe;
  const deadline = performance.now()+4000;
  while (node(landed,"iris").rect.x!==rect.x-140.75 && performance.now()<deadline)
    landed = await send("tree");
  assert.equal(node(landed,"iris").rect.x,rect.x-140.75);
  assert.equal(node(landed,"iris.tray").rect.width,140.75);
  await send("verify",{targets:["iris.later","iris.flag"]});
  const acted = await send("tap",{target:"iris.flag"});
  assert(node(acted,"iris.flag-set").visible && node(acted,"iris.later-set").hidden);
  assert(node(acted,"iris").focused && !node(acted,"iris").expanded);
  await send("tap",{target:"inbox.reset"});
}

async function checkActions(send) {
  const initial = await send("tree");
  for (const [id,width,names] of rows) for (const key of names) {
    await send("focus",{target:id});
    const opened = await send("key",{key:"ArrowRight"});
    const targets = names.map(name=>id+"."+name);
    await send("verify",{targets});
    const acted = await send("tap",{target:id+"."+key});
    assert.equal(node(initial,id).expanded,false);
    assert.equal(node(opened,id).expanded,true);
    assert.equal(node(opened,id+".tray").rect.width,width);
    assert.equal(node(initial,id).rect.x-node(opened,id).rect.x,width);
    for (const target of targets) {
      assert.equal(node(opened,target).rect.width,width/targets.length);
      assert.equal(node(acted,target+"-set").visible,target===id+"."+key);
    }
    assert.equal(node(acted,id).focused,true);
    assert.equal(node(acted,id).expanded,false);
    assert.equal(node(acted,id+".tray").hidden,true);
  }
  const reset = await send("tap",{target:"inbox.reset"});
  for (const [id,,names] of rows) for (const key of names)
    assert.equal(node(reset,id+"."+key+"-set").visible,false);
}

for (const options of [
  ["--renderer","webgl","--viewport","390x520"],
  ["--renderer","opaque","--viewport","820x1180","--appearance","dark","--reduced-motion"],
]) {
  const child = spawn(process.execPath,["site/scripts/inspect.mjs","drive","app/inbox","--capture","never",...options],
    {stdio:["pipe","pipe","inherit"],timeout:90000});
  const closed = once(child,"close");
  const replies = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  let id = 0;
  async function send(op,options={}) {
    if (op!=="ready") child.stdin.write(JSON.stringify({id:++id,op,...options})+"\n");
    const {done,value} = await replies.next();
    assert(!done,"Missing reply for "+op);
    const reply = JSON.parse(value);
    assert.equal(reply.id,id);
    assert.equal(reply.op,op);
    assert.equal(reply.status,"passed",JSON.stringify([id,op,reply.reason]));
    return reply;
  }
  try {
    const ready = await send("ready");
    await checkDrag(send);
    await checkCompetingFingers(send);
    await checkTouch(send);
    await checkActions(send);
    await send("quit");
    assert((await replies.next()).done);
    assert.deepEqual(await closed,[0,null]);
    console.log(ready.backend,"Inbox passed mouse drag, both finger lift orders, touch cancellation, timed swipe, three tray widths, four actions and reset");
  } finally {
    child.stdin.end();
    await closed;
  }
}
