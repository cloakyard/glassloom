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
    await checkActions(send);
    await send("quit");
    assert((await replies.next()).done);
    assert.deepEqual(await closed,[0,null]);
    console.log(ready.backend,"Inbox passed pointer drag, release, three tray widths, four actions and reset");
  } finally {
    child.stdin.end();
    await closed;
  }
}
