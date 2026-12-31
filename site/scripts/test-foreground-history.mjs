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
  function draw(key,{labels=[el],remember=true,dark=false,edges,foreground,width=80,stack=1,strength=.2,tones}={}) {
    const painting = key===undefined ? undefined : {key,dark,edges};
    const area = {left:0,top:0,width,height:30};
    const inspect = tracker.inspect(labels,area,painting,undefined,25,remember,tones);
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

test("a provisional face survives a late unkeyed read and yields to the final pixels",()=>{
  const {draw,el,scheduled,clear} = setup();
  const tones = {preview:()=>({color:"white",face:null})};
  const late = draw(undefined,{tones});
  assert.equal(el.style.color,"white");
  tones.preview = ()=>({color:"black",face:"light"});
  assert.equal(draw(undefined,{tones}),undefined);
  complete(late,0);
  assert.equal(scheduled(),1);
  assert.deepEqual([el.style.color,el.getAttribute(backing)],["black","light"]);
  complete(draw(undefined,{tones}),255);
  assert.deepEqual([el.style.color,el.getAttribute(backing)],["black",null]);
  clear();
  assert.deepEqual([el.style.color,el.style.priority],["navy","important"]);
});

test("moving back to the original position before completion revokes the preview",()=>{
  const el = label();
  let left = 10;
  el.getBoundingClientRect = ()=>({left,top:8,width:8,height:4});
  const tones = {preview:(_el,box)=>box.x<20 ? {color:"white",face:null} : {color:"black",face:"light"}};
  const painting = {key:0,dark:false};
  const tracker = trackForeground(()=>{});
  function move(x) {
    left=x;
    const inspect = tracker.inspect([el],{left:0,top:0,width:80,height:30},painting,undefined,25,false,tones);
    return prepareLayers([{x:0,y:0,width:80,height:30,radius:3}],80,30,true,inspect).request;
  }
  const early = move(10);
  move(26);
  assert.equal(el.getAttribute(backing),"light");
  move(10);
  assert.deepEqual([el.style.color,el.getAttribute(backing)],["white",null]);
  complete(early,255);
  assert.equal(el.style.color,"white");
  complete(move(10),0);
  tracker.clear();
  assert.equal(el.style.color,"navy");
});

test("a cached result outranks an older estimate, including during opt-out",()=>{
  const {draw,el,clear} = setup();
  const tones = {preview:()=>({color:"white",face:"dark"})};
  complete(draw(1,{tones}),255);
  const slow = draw(2,{tones});
  assert.equal(el.getAttribute(backing),"dark");
  assert.equal(draw(1,{tones}),undefined);
  assert.deepEqual([el.style.color,el.getAttribute(backing)],["black",null]);
  complete(slow,0);
  assert.equal(el.style.color,"black");
  const last = draw(3,{tones});
  clear();
  complete(last,255);
  assert.deepEqual([el.style.color,el.style.priority,el.getAttribute(backing)],["navy","important",null]);
});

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

function motion() {
  let queued = true, redraws = 0;
  const tracker = trackForeground(()=>redraws++,()=>queued);
  const el = label();
  const dark = {preview:()=>({color:"white",face:"dark"})};
  const light = {preview:()=>({color:"black",face:"light"})};
  const area = {left:0,top:0,width:80,height:30};
  const draw = (painting,tones=dark,remember=false)=>{
    const inspect = tracker.inspect([el],area,painting,undefined,25,remember,tones);
    return prepareLayers([{x:0,y:0,width:80,height:30,radius:3}],80,30,true,inspect).request;
  };
  const choice = ()=>[el.style.color,el.getAttribute(backing)];
  return {el,draw,choice,clear:tracker.clear,dark,light,stop:()=>{queued=false},redraws:()=>redraws};
}

test("an existing next draw coalesces short-lived backing changes and the final read settles",()=>{
  const {draw,choice,stop,redraws} = motion();
  for (let i=0;i<12;i++) {
    complete(draw(undefined),[0,255,"split"][i%3]);
    assert.deepEqual(choice(),["white","dark"]);
  }
  stop();
  complete(draw(undefined),255);
  assert.deepEqual(choice(),["black",null]);
  assert.equal(redraws(),0);
});

test("a queued geometry check uses the exact deferred color without another transfer",()=>{
  const {draw,choice,light,redraws} = motion();
  for (const [i,gray] of [255,0,"split"].entries()) {
    const painting={key:i};
    complete(draw(painting),gray);
    assert.deepEqual(choice(),["white","dark"]);
    assert.equal(draw(painting,light),undefined);
    assert.deepEqual(choice(),[gray===0?"white":"black",gray==="split"?"light":null]);
  }
  assert.equal(redraws(),0);
});

test("unprotected previews get a needed backing immediately, even during animation",()=>{
  const {draw,choice} = motion();
  complete(draw(undefined,{preview:()=>({color:"white",face:null})}),"split");
  assert.deepEqual(choice(),["black","light"]);
});

test("a new preview, a cache hit or opting out supersedes a deferred answer",()=>{
  const {draw,choice,dark,light,clear} = motion();
  complete(draw({key:1},dark,true),255);
  const slow=draw({key:2},light,true);
  assert.deepEqual(choice(),["black","light"]);
  assert.equal(draw({key:1},dark,true),undefined);
  assert.deepEqual(choice(),["black",null]);
  complete(slow,"split");
  complete(draw({key:3}),0);
  assert.deepEqual(choice(),["white","dark"]);
  const plain=draw({key:4},null);
  assert.deepEqual(choice(),["white",null]);
  complete(plain,255);
  assert.deepEqual(choice(),["black",null]);
  complete(draw({key:5}),255);
  clear();
  assert.deepEqual(choice(),["navy",null]);
});

test("a host color edit revokes provisional protection and is restored at teardown",()=>{
  const {draw,el,choice,clear} = motion();
  const request=draw({key:1});
  el.style.setProperty("color","orange","");
  complete(request,255);
  assert.deepEqual(choice(),["black",null]);
  clear();
  assert.deepEqual(choice(),["orange",null]);
  assert.equal(el.style.priority,"");
});

test("host redraws cannot strip a required backing from a stable or cached label",t=>{
  const {draw,el,choice,light,stop,clear,redraws} = motion();
  stop();
  const painting={key:1};
  complete(draw(painting,light,true),"split");
  el.removeAttribute(backing);
  el.style.setProperty("color","orange","");
  assert.equal(draw(painting,light,true),undefined);
  assert.deepEqual(choice(),["black","light"]);
  el.setAttribute(backing,"dark");
  assert.equal(draw({key:1},light,true),undefined);
  assert.deepEqual(choice(),["black","light"]);
  const set=t.mock.method(el,"setAttribute"), ink=t.mock.method(el.style,"setProperty");
  for(let i=0;i<120;i++) assert.equal(draw(painting,light,true),undefined);
  assert.deepEqual([set.mock.callCount(),ink.mock.callCount(),redraws()],[0,0,0]);
  clear();
  assert.deepEqual(choice(),["orange",null]);
});

test("a late read repairs a removed preview backing and opt-out restores host ink",()=>{
  const {draw,el,choice,light,clear,redraws} = motion();
  const request=draw({key:1},light);
  el.removeAttribute(backing);
  el.style.setProperty("color","orange","");
  complete(request,"split");
  assert.deepEqual(choice(),["black","light"]);
  clear();
  assert.deepEqual(choice(),["orange",null]);
  assert.equal(el.style.priority,"");
  assert.equal(redraws(),0);
});

test("plain ink skips backing checks until the label needs protection",t=>{
  const {draw,el,clear} = setup();
  const read=t.mock.method(el,"getAttribute");
  complete(draw(0),0);
  for(let i=0;i<120;i++) assert.equal(draw(0),undefined);
  assert.equal(read.mock.callCount(),0);
  el.setAttribute(backing,"dark");
  complete(draw(1),"split");
  assert.equal(el.getAttribute(backing),"light");
  clear();
  assert.equal(el.getAttribute(backing),"dark");
});

test("mixed point and box reads preserve channel order, byte offsets, alpha and row padding",()=>{
  const {draw,clear} = setup();
  const hint = label(), box = label();
  hint.classList.contains = ()=>false;
  box.getBoundingClientRect = ()=>({left:3,top:3,width:67,height:3});
  for (const [packed,bgra] of [[true,false],[false,false],[false,true]]) {
    for (const redBox of [true,false]) {
      const request = draw(undefined,{labels:[hint,box]});
      assert.equal(request.copies.length,6);
      const bytes = new Uint8Array(request.size+9).fill(255).subarray(5,5+request.size);
      const color = red=>red!==bgra ? [255,0,0,255] : [0,0,255,255];
      for (const point of request.copies.slice(0,5)) bytes.set(color(!redBox),point.offset);
      const {offset,width,height,stride} = request.copies.at(-1);
      assert.deepEqual([offset,width,height,stride],[20,67,3,512]);
      // Only the very last pixel is opaque. The white padding and the
      // almost-opaque black pixels must never affect the decision.
      for (let y=0;y<height;y++) for (let x=0;x<width;x++) {
        bytes.set(y===height-1 && x===width-1 ? color(redBox) : [0,0,0,254],
          offset+y*(packed?4*width:stride)+4*x);
      }
      request.finish(bytes,bgra,packed);
      assert.equal(hint.style.color,redBox?"white":"black");
      assert.equal(box.style.color,redBox?"black":"white");
      assert.equal(box.getAttribute(backing),null);
    }
  }
  clear();
});

test("three photo labels share aligned rows on WebGPU and pack tightly on WebGL",()=>{
  const area={left:0,top:0,width:576,height:80};
  const batches=[{layers:[{rect:{x:0,y:0,width:1152,height:160}}]}];
  const targets=[0,1,2,1].map(i=>{
    const el=label();
    el.getBoundingClientRect=()=>({left:63+192*i,top:31,width:67,height:18});
    return el;
  });
  for (const webgl of [false,true]) {
    const tracker=trackForeground(()=>{});
    const inspect=tracker.inspect(targets,area,undefined,undefined,25,false,undefined,webgl);
    const read=inspect(batches,1152,160);
    assert.equal(read.size,webgl ? 57888 : 64512);
    assert.deepEqual(read.copies.map(c=>c.offset),webgl ? [0,19296,38592] : [0,536,1072]);
    const data=new Uint8Array(read.size);
    for (const [i,copy] of read.copies.entries()) {
      if (!webgl) assert.equal(copy.stride,1792);
      const stride=webgl ? 4*copy.width : copy.stride;
      const last=copy.offset+(copy.height-1)*stride+4*(copy.width-1);
      data.set(i===1 ? [255,255,255,255] : [0,0,0,255],last);
    }
    read.finish(data,false,webgl);
    assert.deepEqual(targets.map(el=>el.style.color),["white","black","white","black"]);
    tracker.clear();
  }
});
