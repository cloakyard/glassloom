// Use the real sample planner with deterministic staged bytes and completion
// order. Keep driver timing and presentation out of these cache checks.
import assert from "node:assert/strict";
import {test} from "node:test";
import {trackForeground} from "../../ports/web/foreground.mjs";
import {prepareLayers} from "../../ports/web/glass.mjs";

const backing = "data-gl-contrast-backing";
function label() {
  const attrs = new Map();
  return {isConnected:true, classList:{contains:name=>name==="gl-legible"},
    getAttribute:key=>attrs.get(key) ?? null, removeAttribute:key=>attrs.delete(key),
    setAttribute:(key,value)=>attrs.set(key,value),
    style:{color:"navy",priority:"important",
      getPropertyPriority() { return this.priority; },
      setProperty(_name,color,priority) { this.color = color; this.priority = priority; }},
    getBoundingClientRect:()=>({left:8,top:8,width:8,height:4})};
}

function setup() {
  let scheduled = 0;
  const tracker = trackForeground(()=>scheduled++);
  const el = label();
  function draw(key,{labels=[el],remember=true,dark=false,edges,foreground,width=80,stack=1,strength=.2}={}) {
    const painting = key===undefined ? undefined : {key,dark,edges};
    const area = {left:0,top:0,width,height:30};
    const inspect = tracker.inspect(labels,area,painting,undefined,25,remember);
    const lens = {x:0,y:0,width:80,height:30,radius:3,strength,foreground};
    return prepareLayers(Array(stack).fill(lens),width,area.height,true,inspect).request;
  }
  return {draw,el,scheduled:()=>scheduled,clear:tracker.clear};
}
function complete(request,gray) {
  assert(request,"expected a new read");
  const bytes = new Uint8Array(request.size);
  for (let i=0; i<bytes.length; i+=4) {
    const tone = gray==="split" ? (i%8 ? 255 : 0) : gray;
    bytes.set([tone,tone,tone,255],i);
  }
  request.finish(bytes);
}

test("a cached choice retains current legible ink and restores the latest host style",()=>{
  const {draw,el,clear} = setup();
  complete(draw(0),0);
  complete(draw("gray"),117);
  assert.equal(el.style.color,"white");
  complete(draw(-0),255);
  assert.equal(el.style.color,"black");
  assert.equal(draw("gray"),undefined);
  assert.equal(el.style.color,"black");
  el.style.setProperty("color","teal","");
  assert.equal(draw(0),undefined);
  assert.equal(el.style.color,"white");
  clear();
  assert.deepEqual([el.style.color,el.style.priority],["teal",""]);
  assert(draw(0),"clear must drop remembered choices");
});

for (const outcome of ["success","failure","timeout"]) {
  test("obsolete "+outcome+" preserves a newer hit and schedules only the last miss",t=>{
    t.mock.timers.enable({apis:["setTimeout"]});
    const {draw,el,scheduled,clear} = setup();
    complete(draw("mixed"),"split");
    complete(draw("dark"),0);
    const slow = draw("pending");
    let releases = 0, cancels = 0;
    slow.reserve({},()=>({release:()=>releases++}));
    slow.cancel = ()=>cancels++;
    slow.submitted();
    assert.equal(draw("mixed"),undefined);
    assert.equal(el.getAttribute(backing),"light");
    assert.equal(draw("unseen"),undefined);
    assert.equal(draw("last"),undefined);
    if (outcome==="timeout") t.mock.timers.tick(25);
    else if (outcome==="failure") slow.finish();
    else complete(slow,0);
    assert.deepEqual([scheduled(),cancels,releases],[1,+(outcome==="timeout"),+(outcome!=="success")]);
    assert.equal(el.getAttribute(backing),"light");
    const fresh = draw("last");
    complete(slow,255); // A late map after expiry must not consume the new read.
    complete(fresh,0);
    assert.equal(el.style.color,"white");
    assert.equal(draw("mixed"),undefined);
    assert.equal(el.getAttribute(backing),"light");
    clear();
    assert.equal(releases,1);
    assert.equal(el.getAttribute(backing),null);
  });
}

test("an active deadline restores host styles and ignores a late transfer",t=>{
  t.mock.timers.enable({apis:["setTimeout"]});
  const {draw,el,scheduled} = setup();
  complete(draw("saved"),"split");
  const slow = draw("other");
  slow.submitted();
  t.mock.timers.tick(25);
  complete(slow,255);
  assert.equal(el.getAttribute(backing),null);
  assert.deepEqual([el.style.color,el.style.priority,scheduled()],["navy","important",0]);
  assert(draw("saved"));
});

test("opting out while an obsolete read is outstanding releases it and forgets matching keys",t=>{
  t.mock.timers.enable({apis:["setTimeout"]});
  const {draw,el,scheduled} = setup();
  complete(draw(1),"split");
  const pending = draw(2);
  let cancelled = 0;
  pending.cancel = ()=>cancelled++;
  pending.submitted();
  assert.equal(draw(1),undefined);
  draw(1,{labels:false});
  const next = draw(1);
  t.mock.timers.tick(25);
  complete(pending,255);
  assert.deepEqual([cancelled,scheduled(),el.style.color,el.getAttribute(backing)],[1,0,"navy",null]);
  complete(next,0);
  assert.equal(el.style.color,"white");
});

test("a detached label with a stale nonzero box retires even on a history hit",()=>{
  const {draw,el} = setup();
  complete(draw("first"),0);
  complete(draw("second"),"split");
  assert.equal(el.getAttribute(backing),"light");
  // A later material callback removed this target after measurement.
  el.isConnected = false;
  assert.equal(draw("first"),undefined);
  assert.deepEqual([el.style.color,el.style.priority,el.getAttribute(backing)],["navy","important",null]);
});

test("history excludes mutable inputs and large sets and invalidates changed glass",()=>{
  for (const [key,options] of [
    ...[undefined,null,{},NaN,Infinity,"x".repeat(257)].map(key=>[key,{}]),
    [1,{edges:[{}]}],[1,{foreground:{width:8,height:4}}],[1,{stack:65}],
    [1,{labels:Array.from({length:65},label)}],[1,{remember:false}],
  ]) {
    const {draw} = setup();
    complete(draw(key,options),0);
    complete(draw(2,options),255);
    assert(draw(key,options),"unsupported history entry");
  }
  for (const options of [{dark:true},{strength:.3},{width:81}]) {
    const {draw} = setup();
    complete(draw(false),0);
    complete(draw(true,options),255);
    assert(draw(false),"old stack survived invalidation");
  }
});

test("the seventeenth key evicts the oldest choice",()=>{
  const {draw} = setup();
  for (let i=0;i<=16;i++) complete(draw(i),0);
  assert.equal(draw(1),undefined);
  assert(draw(0));
});
