// Exercise the public process boundary, including independent JSON lines,
// browser input, artifact receipts and the exit code after a recovered error.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {once} from "node:events";
import {mkdir,mkdtemp,readFile,rm} from "node:fs/promises";
import {join,relative} from "node:path";
import {createInterface} from "node:readline";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {isDeepStrictEqual} from "node:util";

const root = fileURLToPath(new URL("../../",import.meta.url));
const output = join(root,"target","inspect");
const app = "app/dispatch";
const privateData = /private-sentinel|Cove Trail|Save route|Simulate blocker|Remove blocker|Above the tree line|The trail opened/;

async function cli(t,command,scene,...args) {
  await mkdir(output,{recursive:true});
  const tmp = await mkdtemp(join(output,"cli-"));
  const defaults = args.includes("--renderer") ? [] : ["--renderer","opaque","--reduced-motion"];
  const child = spawn(process.execPath,["site/scripts/inspect.mjs",command,scene,
    ...defaults,"--scale","1",...args],
    {cwd:root,env:{...process.env,TMPDIR:tmp,TMP:tmp,TEMP:tmp},timeout:45000});
  const closed = once(child,"close");
  let stderr = "", session;
  child.stderr.setEncoding("utf8").on("data",text=>{ stderr+=text; });
  const replies = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  t.after(async ()=>{
    child.stdin.end();
    await closed;
    if (session) await rm(join(output,session),{recursive:true,force:true});
    await rm(tmp,{recursive:true,force:true});
  });

  async function receive() {
    const {value,done} = await replies.next();
    assert(!done,"Missing CLI reply");
    assert.doesNotMatch(value,privateData);
    const row = JSON.parse(value);
    assert.equal(row.schema,1);
    if (row.op==="ready") assert.equal(row.status,"passed","Session startup: "+(row.reason ?? row.status));
    if (row.status==="passed" && ["ready","reset","reload"].includes(row.op)) {
      const method = {"WebGPU":"queue","WebGL 2":"fence",Solid:"none"}[row.backend];
      assert(method);
      assert.equal(row.startup.method,method);
      const {waitMs} = row.startup;
      assert(Number.isFinite(waitMs) && waitMs>=0 && waitMs<=row.elapsedMs+1);
      if (method==="none") assert.equal(waitMs,0);
    } else assert.equal(row.startup,undefined);
    assert.equal(row.scene,scene);
    assert.match(row.session,/^session-[A-Za-z0-9_-]+$/);
    session ??= row.session;
    assert.equal(row.session,session);
    return row;
  }
  let id = 0;
  async function send(command,status="passed") {
    const raw = typeof command==="string";
    const line = raw ? command : JSON.stringify({...command,id:++id});
    child.stdin.write(line+"\n");
    const row = await receive();
    assert.equal(row.id,raw ? null : id);
    assert.equal(row.status,status,(row.op ?? "command")+" "+(row.reason ?? row.status));
    return row;
  }
  async function end(code) {
    if (command==="drive") await send({op:"quit"});
    child.stdin.end();
    assert((await replies.next()).done,"Unexpected CLI reply");
    assert.deepEqual(await closed,[code,null]);
    assert.doesNotMatch(stderr,privateData);
  }
  return {receive,send,end};
}

function node(row,id) {
  const result = row.tree.nodes.find(n=>n.id===id);
  assert(result,"Missing node "+id);
  return result;
}

async function checkFrame(row,index) {
  assert.equal(row.artifacts.length,1);
  const [frame] = row.artifacts;
  const file = join(output,row.session,String(index),"frame.png");
  assert.equal(frame.stage,"frame");
  assert.equal(frame.path,relative(root,file));
  const png = await readFile(file);
  assert.equal(png.subarray(0,8).toString("hex"),"89504e470d0a1a0a");
  assert.equal(frame.sha256,createHash("sha256").update(png).digest("hex"));
  assert.equal(frame.width,png.readUInt32BE(16));
  assert.equal(frame.height,png.readUInt32BE(20));
  assert.deepEqual({width:frame.width,height:frame.height},row.tree.viewport);
}

test("WebGPU reports the initial queue wait once per document",async t=>{
  const {receive,send,end} = await cli(t,"drive","app/inbox","--renderer","webgpu","--capture","never");
  const ready = await receive();
  assert.equal(ready.backend,"WebGPU");
  for (const op of ["reset","reload"]) {
    const row = await send({op});
    assert.equal(row.backend,ready.backend);
    assert.equal(row.build,ready.build);
    assert.equal(node(await send({op:"tree"}),"iris").expanded,false);
  }
  await end(0);
});

test("tree and verify report the same opaque app and a failed point exits nonzero",async t=>{
  const tree = await cli(t,"tree",app,"--capture","never");
  const observed = await tree.receive();
  assert.equal(observed.status,"passed");
  assert.equal(node(observed,"route.save").role,"button");
  assert.equal(node(observed,"route.overlay").hidden,true);
  assert.equal(observed.artifacts,undefined);
  await tree.end(0);
  for (const outside of [false,true]) {
    const more = outside ? ["--at","0,0"] : ["--target","map.block"];
    const verify = await cli(t,"verify",app,"--target","route.save",...more);
    const row = await verify.receive();
    assert.equal(row.build,observed.build);
    assert.equal(row.input,observed.input);
    assert.equal(row.status,outside ? "failed" : "passed");
    assert.equal(row.hits[0].reason,outside ? "outside-target" : "hit");
    if (!outside) assert.deepEqual(row.hits.map(hit=>hit.target),["route.save","map.block"]);
    assert.equal(row.passed,!outside);
    assert.equal(node(row,"route.save").pressed,false);
    await checkFrame(row,1);
    await verify.end(outside ? 1 : 0);
  }
});

test("verify --edges checks each target in the same frame without dispatching input",async t=>{
  const verify = await cli(t,"verify",app,"--target","route.save","--target","map.block","--edges");
  const row = await verify.receive();
  assert.equal(row.status,"passed");
  assert.deepEqual(row.hits.map(h=>[h.target,h.sample]),["route.save","map.block"].flatMap(
    id=>["center","top","right","bottom","left"].map(sample=>[id,sample])));
  assert(!node(row,"route.save").pressed && !node(row,"map.block").pressed);
  await checkFrame(row,1);
  await verify.end(0);
});

test("a reachable tap can fail its effect check and recover in the same session",async t=>{
  const {receive,send,end} = await cli(t,"drive",app,"--capture","never");
  assert((await receive()).ops.includes("check"));
  const initial = await send({op:"check",expect:{"route.save":{pressed:false,minHeight:44}}});
  assert(initial.passed && !initial.tree);
  // The card's center is reachable but tapping the card does not save it.
  const tap = {op:"tap",target:"route"};
  const unchanged = await send(tap);
  assert.equal(node(unchanged,"route.save").pressed,false);
  const expect = {"route.save":{pressed:true},"map.block":{pressed:false}};
  const miss = await send({...tap,expect},"failed");
  assert(!miss.passed && !miss.tree);
  assert.deepEqual(miss.failures,[{target:"route.save",field:"pressed",expected:true,actual:false}]);
  const good = await send({op:"tap",target:"route.save",expect,trace:{targets:["route.save"],ms:60}});
  assert(good.passed && !good.tree && good.trace.rows.length>=2);
  assert.deepEqual(good.failures,[]);
  const full = await send({op:"tree"});
  assert.deepEqual(good.observed.nodes,full.tree.nodes.filter(n=>good.observed.nodes.some(m=>m.id===n.id)));
  await send({op:"click",target:"map.block",expect:{"route.overlay":{hidden:false}}});
  const blocked = await send({op:"tap",target:"route.save",expect},"failed");
  assert(!blocked.observed && blocked.tree);
  assert.equal(blocked.hits[0].interceptedBy,"route.overlay");
  await end(1);
});

test("state checks can follow contact, release and keyboard focus without ending a gesture",async t=>{
  const {receive,send,end} = await cli(t,"drive",app,"--capture","never");
  await receive();
  const target = "route.save";
  const expect = {[target]:{pressed:false}};
  const down = await send({op:"touchStart",target,expect});
  assert.deepEqual(down.touch.active,[1]);
  assert.deepEqual((await send({op:"check",expect})).touch.active,[1]);
  const up = await send({op:"touchEnd",expect:{[target]:{pressed:true}},trace:{targets:[target],ms:80}});
  assert.deepEqual(up.touch.active,[]);
  assert(Number.isFinite(up.trace.touchStartMs));
  assert.equal(up.touch.pointerEnd,"pointerup");
  await send({op:"focus",target,expect:{[target]:{focused:true}}});
  await send({op:"key",key:"Space",expect});
  await end(0);
});

test("Aperture keeps the lens under the pointer through pickup, reversal and release",async t=>{
  const script = await readFile(join(root,"evidence/interaction/aperture/gesture.jsonl"),"utf8");
  const commands = script.trim().split(/\r?\n/).map(line=>JSON.parse(line));
  const {receive,send,end} = await cli(t,"drive","app/aperture","--renderer","webgl",
    "--viewport","390x844","--capture","never");
  const ready = await receive();
  assert.equal(ready.source,"site/src/aperture");
  assert.equal(ready.backend,"WebGL 2");
  const sample = "aperture.sample";
  const targets = ["reset","adjust","expand","sample","scene-1","scene-2","scene-3",
    "clear","regular","frosted","circle","tile","capsule","play"].map(id=>"aperture."+id);
  const edges = await send({op:"verify",targets,edges:true});
  assert.equal(edges.hits.length,targets.length*5);
  assert(edges.hits.every(h=>h.reachable));
  const center = ({x,y,width,height}) => [x+width/2,y+height/2];
  const near = (a,b) => assert(Math.abs(a-b)<1,`Expected ${a} within 1 CSS px of ${b}`);
  let rest, position, moves=0, released=false;
  assert.equal(commands.pop().op,"quit");
  for (const command of commands) {
    if (command.op==="snapshot") {
      // The end of a 400 ms trace can precede the last picker animation
      // frame. Confirm a stable layout before requesting the PNG. Keep
      // the inspector's independent post-capture check in place.
      let before = (await send({op:"tree"})).tree;
      for (let i=0;;i++) {
        assert(i<12,"Aperture did not settle after the shape change");
        const after = (await send({op:"wait",ms:0})).tree;
        if (isDeepStrictEqual(before,after)) break;
        before = after;
      }
    }
    const row = await send(command);
    const rect = node(row,sample).rect;
    if (command.op==="verify") {
      assert(row.passed);
      rest ??= rect;
    } else if (command.op==="down") {
      assert(row.trace.summary[0].stretchPx>0);
      assert(rect.width>rest.width);
      position = center(rest);
    } else if (command.op==="move") {
      position = [command.x,command.y];
      moves++;
    } else if (command.op==="up") {
      near(rect.width,rest.width);
      released = true;
    } else if (command.op==="snapshot") {
      assert.equal(node(row,"aperture.scenes").role,"tablist");
      for (const index of [1,2,3]) {
        const tab = node(row,"aperture.scene-"+index);
        assert.equal(tab.role,"tab");
        assert.equal(tab.selected,index===3);
      }
      assert.equal(row.tree.nodes.filter(n=>n.role==="tabpanel" && n.visible).length,1);
      assert(node(row,"aperture.tile").checked);
      await checkFrame(row,1);
    }
    if (position) center(rect).forEach((value,i)=>near(value,position[i]));
  }
  assert(moves>=2 && released);
  await end(0);
});

test("a transparent blocker stops clicks and taps until removed, then reload resets the app",async t=>{
  const {receive,send,end} = await cli(t,"drive",app);
  const ready = await receive();
  assert.equal(ready.op,"ready");
  assert.equal(ready.backend,"Solid");
  assert.equal(ready.generation,1);
  const save = {target:"route.save",generation:1};
  assert.equal((await send({...save,op:"probe"})).hit.reachable,true);
  const visible = await send({op:"click",target:"map.block"});
  const overlay = node(visible,"route.overlay");
  assert.equal(overlay.zIndex,40);
  assert.equal(overlay.opacity,0);
  assert.equal(overlay.pointerEvents,"auto");
  assert.equal(node(visible,"map.block").pressed,true);
  for (const op of ["verify","click","tap","touchStart","touchStroke"]) {
    const request = op==="verify" ? {op,targets:["route.save","map.block","route.save"]} : {...save,op};
    if (op==="touchStroke") request.path = [{ms:50,x:100,y:100}];
    const blocked = await send(request,"failed");
    const [hit] = blocked.hits;
    assert.equal(hit.reason,"intercepted");
    assert.equal(hit.actual,"route.overlay");
    assert.equal(hit.interceptedBy,"route.overlay");
    assert.deepEqual(hit.stack.slice(0,2),["route.overlay","route.save"]);
    assert(!hit.reachable && !node(blocked,"route.save").pressed);
    if (op==="verify") {
      assert.deepEqual(blocked.hits.map(h=>[h.target,h.reachable]),[["route.save",false],["map.block",true]]);
      await checkFrame(blocked,1);
    }
  }
  await send({op:"touchStart",target:"map.block"});
  const rejected = await send({...save,op:"touchAdd",finger:2},"failed");
  assert.equal(rejected.hits[0].interceptedBy,"route.overlay");
  assert.deepEqual((await send({op:"tree"})).touch.active,[1]);
  const cancel = await send({op:"touchCancel"});
  assert(!node(cancel,"route.save").pressed && node(cancel,"map.block").pressed);
  const edges = await send({...save,op:"verify",edges:true},"failed");
  assert.equal(edges.hits.length,5);
  assert(edges.hits.every(h=>h.interceptedBy==="route.overlay"));
  await checkFrame(edges,2);
  const removed = await send({op:"tap",target:"map.block"});
  assert(node(removed,"route.overlay").hidden);
  const fixed = await send({...save,op:"verify"});
  assert.equal(fixed.hits[0].actual,"route.save");
  assert.equal(fixed.hits[0].interceptedBy,null);
  assert(!fixed.hits[0].stack.includes("route.overlay"));
  await checkFrame(fixed,3);
  assert(node(await send({...save,op:"click"}),"route.save").pressed);
  const reload = await send({op:"reload",generation:1});
  assert.equal(reload.generation,2);
  assert.equal(reload.build,ready.build);
  assert.equal((await send({op:"quit",generation:1},"invalid")).reason,"wrong-generation");
  assert.equal((await send({...save,op:"click"},"invalid")).reason,"wrong-generation");
  assert(!node(await send({op:"tree",generation:2}),"route.save").pressed);
  assert(node(await send({op:"tap",target:"route.save",generation:2}),"route.save").pressed);
  await end(1);
});

test("invalid touch requests preserve the active contact, reset and reload drop it",async t=>{
  const {receive,send,end} = await cli(t,"drive",app,"--capture","never");
  const ready = await receive();
  for (const op of ["touchStart","touchAdd","touchMove","touchEnd","touchCancel","touchStroke"])
    assert(ready.ops.includes(op));
  const press = {op:"touchStart",target:"route.save"};
  const add = {op:"touchAdd",target:"map.block",finger:2};
  const p = {x:100,y:110,ms:10};
  const stroke = {...press,op:"touchStroke",path:[p]};
  for (const [request,reason] of [
    [{op:"touchMove",...p},"no-touch"],[{op:"touchEnd"},"no-touch"],[{op:"touchCancel"},"no-touch"],
    [add,"no-touch"],[{...press,finger:2},"bad-finger"],[{...stroke,finger:1},"bad-finger"],
    [{...press,x:390,y:0},"bad-point"],[{...press,targets:["map.block"]},"bad-target"],
    [{...stroke,path:[]},"bad-path"],[{...stroke,path:[p,p]},"bad-path"],
    [{...stroke,path:[null]},"bad-path"],[{...stroke,path:[p,{ms:23,x:100,y:520}]},"bad-point"],
    [{...stroke,path:Array.from({length:61},(_,i)=>({...p,ms:i+1}))},"bad-path"],
    [{...stroke,endMs:9},"bad-duration"],[{...stroke,endMs:5001},"bad-duration"]
  ]) assert.equal((await send(request,"invalid")).reason,reason);
  const start = await send(press);
  assert(start.touch.matched);
  assert.equal(start.touch.pointerEnd,null);
  for (const [request,reason] of [
    [press,"already-pressed"],[stroke,"already-pressed"],[{op:"down",target:"route.save"},"already-pressed"],
    [{op:"tap",target:"route.save"},"already-pressed"],[{op:"up"},"no-press"],
    [{op:"touchMove"},"bad-point"],[{op:"touchMove",x:-1,y:0},"bad-point"],
    [{op:"touchCancel",x:1,y:1},"bad-point"],[{op:"touchEnd",target:"map.block"},"bad-target"],
    [{op:"touchEnd",generation:0},"wrong-generation"]
  ]) assert.equal((await send(request,"invalid")).reason,reason);
  for (const finger of [0,1.1,"1",6,null,undefined])
    assert.equal((await send({...add,finger},"invalid")).reason,"bad-finger");
  assert.equal((await send({...add,finger:1},"invalid")).reason,"finger-used");
  await send(add);
  for (const [request,reason] of [
    [add,"finger-used"],[{op:"touchMove",...p},"bad-finger"],
    [{op:"touchMove",finger:3,...p},"inactive-finger"],[{op:"touchEnd",finger:3},"inactive-finger"],
    [{op:"touchCancel",finger:2},"bad-finger"],[{op:"touchEnd",finger:2,generation:0},"wrong-generation"]
  ]) assert.equal((await send(request,"invalid")).reason,reason);
  assert.deepEqual((await send({op:"touchEnd",finger:2})).touch.active,[1]);
  assert.equal((await send(add,"invalid")).reason,"finger-used");
  assert.equal((await send({op:"touchEnd",finger:2},"invalid")).reason,"inactive-finger");
  await send({...add,finger:3});
  const cancelled = await send({op:"touchCancel"});
  assert.equal(cancelled.touch.pointerEnd,"pointercancel");
  assert.equal(cancelled.touch.touchEnd,"touchcancel");
  assert.deepEqual(cancelled.touch.contacts.map(c=>[c.finger,c.touchEnd]),
    [[1,"touchcancel"],[2,"touchend"],[3,"touchcancel"]]);
  assert(!node(cancelled,"route.save").pressed);
  for (const op of ["reset","reload"]) {
    await send(press);
    await send(add);
    await send({op});
    assert.equal((await send({op:"touchEnd"},"invalid")).reason,"no-touch");
    assert(!node(await send({op:"tree"}),"route.save").pressed);
  }
  await send({op:"down",target:"route.save"});
  assert.equal((await send(press,"invalid")).reason,"already-pressed");
  assert.equal((await send({op:"touchEnd"},"invalid")).reason,"no-touch");
  assert(node(await send({op:"up"}),"route.save").pressed);
  await end(1);
});

test("a competing finger cancels a switch preview and neither release toggles the switch",async t=>{
  const {receive,send,end} = await cli(t,"drive","player/repeat","--capture","never");
  await receive();
  const field = row=>node(row,"repeat");
  const {x,y,width,height} = field(await send({op:"tree"})).rect;
  const press = {op:"touchStart",target:"repeat",x:x+width*.25,y:y+height*.5};
  const move = {op:"touchMove",finger:1,x:x+width*.75,y:press.y};
  for (const terminal of ["touchCancel","touchEnd"]) {
    await send(press);
    await send(move);
    const add = await send({op:"touchAdd",target:"play",finger:2});
    assert.deepEqual(add.touch.active,[1,2]);
    const release = await send({op:terminal,trace:{targets:["repeat","play"],ms:120}});
    assert(!field(release).checked);
    assert.deepEqual(release.touch.active,[]);
    assert.equal(release.touch.contacts.length,2);
    const cancelled = terminal==="touchCancel";
    for (const contact of release.touch.contacts) {
      assert.equal(contact.pointerEnd,cancelled ? "pointercancel" : "pointerup");
      assert.equal(contact.touchEnd,cancelled ? "touchcancel" : "touchend");
    }
  }
  await send(press);
  await send(move);
  assert(field(await send({op:"touchEnd"})).checked);
  await end(0);
});

test("five contacts retain separate clocks and endings when added out of order",async t=>{
  const {receive,send,end} = await cli(t,"drive","app/inbox","--capture","never");
  await receive();
  await send({op:"touchStart",target:"iris"});
  await send({op:"touchAdd",target:"maya",finger:5});
  await send({op:"touchAdd",target:"nico",finger:3});
  await send({op:"touchAdd",target:"iris",finger:2,x:125,y:354});
  const all = await send({op:"touchAdd",target:"nico",finger:4,x:125,y:267});
  assert.deepEqual(all.touch.contacts.map(c=>c.finger),[1,5,3,2,4]);
  assert.deepEqual([...all.touch.active].sort(),[1,2,3,4,5]);
  let previous = 0;
  for (const contact of all.touch.contacts) {
    assert.equal(contact.primary,contact.finger===1);
    assert(contact.startMs>=previous && contact.startMs<=contact.lastEventMs);
    assert.deepEqual(contact.latestTouch.slice(1),contact.start);
    previous = contact.startMs;
  }
  const first = await send({op:"touchEnd",finger:2});
  const second = await send({op:"touchEnd",finger:1});
  assert.deepEqual([...second.touch.active].sort(),[3,4,5]);
  const cancelled = await send({op:"touchCancel"});
  assert.deepEqual(cancelled.touch.active,[]);
  for (const contact of cancelled.touch.contacts) {
    const {finger} = contact;
    if (finger===1 || finger===2) {
      const released = (finger===1 ? second : first).touch.contacts.find(c=>c.finger===finger);
      assert.deepEqual(contact,released);
      assert.equal(contact.touchEnd,"touchend");
    } else assert.equal(contact.touchEnd,"touchcancel");
  }
  for (const id of ["maya","nico","iris"]) assert(!node(cancelled,id).pressed);
  await end(0);
});

test("Chromium cancels a control for scrolling while its touch remains active",async t=>{
  const {receive,send,end} = await cli(t,"drive","scroll/soundings","--capture","never");
  await receive();
  const down = await send({op:"touchStart",target:"moving"});
  const [x,y] = down.touch.start;
  const top = node(down,"moving").rect.y;
  await send({op:"touchMove",x,y:y-90});
  const pan = await send({op:"touchMove",x,y:y-150,trace:{targets:["moving","fixed"],ms:180}});
  assert.equal(pan.touch.pointerEnd,"pointercancel");
  assert.equal(pan.touch.touchEnd,null);
  assert.deepEqual(pan.touch.active,[1]);
  assert.deepEqual(pan.touch.latestTouch.slice(1),[x,y-150]);
  assert(pan.touch.latestTouch[0]>=pan.touch.pointerEndMs);
  assert(node(pan,"moving").rect.y < top);
  assert.deepEqual(node(down,"fixed").rect,node(pan,"fixed").rect);
  const lift = await send({op:"touchEnd"});
  assert.equal(lift.touch.pointerEnd,"pointercancel");
  assert.equal(lift.touch.touchEnd,"touchend");
  await end(0);
});

test("malformed or out-of-scope input emits a sanitized error and the next command still runs",async t=>{
  const {receive,send,end} = await cli(t,"drive",app);
  await receive();
  for (const [request,reason] of [
    ['{"private-sentinel":',"invalid-command"],["private-sentinel"+"x".repeat(4096),"invalid-command"],
    [{op:"private-sentinel"},"invalid-command"],[{op:"key",key:"private-sentinel"},"bad-key"],
    [{op:"fill",target:"route.save",text:"private-sentinel"},"bad-fill"],
    [{op:"verify",targets:["map.block","route.save"],x:10,y:10},"bad-point"],
    [{op:"verify",target:"route.save",x:10,y:10,edges:true},"bad-point"],
    [{op:"verify",target:"route.save",edges:"false"},"bad-edges"],
    [{op:"tap",target:"route.save",edges:true},"bad-edges"],
    [{op:"check"},"bad-expect"],[{op:"verify",target:"route.save",expect:{play:{}}},"bad-expect"],
    ...[{},[],null,{n0:{}},{n03:{}},{play:[]},{play:{value:"private-sentinel"}},
      {play:{visible:"true"}},{play:{pressed:"private-sentinel"}},{play:{present:false,visible:false}},
      {play:{maxHeight:-1}},{play:{minWidth:44,maxWidth:32}},
      Object.fromEntries(Array.from({length:17},(_,i)=>["item"+i,{}]))]
      .map(expect=>[{op:"tap",target:"route.save",expect},"bad-expect"]),
    [{op:"verify",target:"route.save",targets:["map.block"]},"bad-target"],
    [{op:"click",target:"route.save",trace:{targets:["route.save"],ms:0}},"bad-trace"],
    ...[null,{hz:0,stepPx:1},{hz:60,stepPx:-1},{hz:120,stepPx:1,relativeTo:"unknown"},
      {hz:60,stepPx:4,direction:"private-sentinel"},{hz:60,stepPx:4,reversePx:0},
      {hz:60,stepPx:4,direction:"up",reversePx:-1},{hz:60,stepPx:4,direction:"left",reversePx:null},
      {hz:60,stepPx:4,selector:"private-sentinel"}].map(motion=>
      [{op:"click",target:"route.save",trace:{targets:["route.save"],motion}},"bad-trace"]),
    [{op:"click",target:"route.save",trace:{targets:["missing"]}},"unknown-trace-target"],
    [{op:"click",target:"#private-sentinel"},"bad-target"],[{op:"move",x:10,y:20},"no-press"],
    [{op:"tap",target:"route.save",x:390,y:10},"bad-point"],[{op:"wait",ms:5001},"bad-duration"]
  ]) {
    const row = await send(request,"invalid");
    assert.equal(row.reason,reason);
    assert(!row.artifacts && !row.tree);
  }
  assert(!node(await send({op:"tree"}),"route.save").pressed);
  await end(1);
});

test("an editor fill changes focus without echoing synthetic text or capturing it",async t=>{
  const {receive,send,end} = await cli(t,"drive","editor/title-size","--capture","never");
  await receive();
  for (const target of ["title","note"]) {
    const row = await send({op:"fill",target,text:"private-sentinel"});
    assert(node(row,target).focused);
    assert(!row.artifacts);
    assert(row.tree.nodes.every(n=>!("value" in n) && !("text" in n)));
  }
  await end(0);
});

test("player keyboard, mouse drag and reset use the same live switch",async t=>{
  const {receive,send,end} = await cli(t,"drive","player/repeat","--capture","never");
  await receive();
  const field = row=>node(row,"repeat");
  const start = field(await send({op:"focus",target:"repeat"}));
  assert(start.focused && !start.checked);
  assert(field(await send({op:"key",key:"Space"})).checked);
  assert(!field(await send({op:"key",key:"Space"})).checked);
  const {x,y,width,height} = start.rect;
  const press = {op:"down",target:"repeat",x:x+width*.25,y:y+height*.5};
  const down = await send({...press,trace:{targets:["repeat","play"],ms:125}});
  assert(!field(down).checked);
  assert.equal(down.trace.summary.length,2);
  assert.equal(down.trace.rows[0].bounds[0][2],width);
  assert.equal(down.trace.summary[0].detachedAtMs,null);
  assert(!field(await send({op:"move",x:x+width*.75,y:press.y})).checked);
  assert(field(await send({op:"up"})).checked);
  await send(press);
  assert.equal((await send({op:"reset"})).generation,2);
  assert(!field(await send({op:"tree"})).checked);
  assert(field(await send({op:"click",target:"repeat"})).checked);
  await end(0);
});
