// Count inspected pixels in the real material and text samplers. No
// compositor, clock or GPU driver is involved in these operation counts.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const folder = process.argv[2];
const src = folder ? pathToFileURL(resolve(folder)+"/") : new URL("../../ports/web/",import.meta.url);
const {trackMaterial} = await import(new URL("luminance.mjs",src));
const {trackForeground} = await import(new URL("foreground.mjs",src));
const {prepareLayers} = await import(new URL("glass.mjs",src));
const baseline = process.argv.includes("--baseline");
const report = {baseline};

// Count one alpha check per pixel in the material grid and old byte
// scanner. New foreground reads fetch alpha and RGB together.
function observed(bytes, count) {
  return new Proxy(bytes,{get(target,key) {
    if (Number(key)%4===3) count();
    return target[key];
  }});
}
function rect(left,top,width,height) {
  return {left,top,width,height,right:left+width,bottom:top+height};
}
function element() {
  const attrs = new Map();
  return {getAttribute:key=>attrs.get(key) ?? null, removeAttribute:key=>attrs.delete(key),
    hasAttribute:key=>attrs.has(key), setAttribute:(key,value)=>attrs.set(key,value)};
}

let probes = 0, visits = 0, boundary = 32, blocked = false;
const tones = trackMaterial({ownerDocument:{createElement:()=>({
  getContext() { return {
    canvas:this, drawImage() {},
    getImageData() {
      probes++;
      if (blocked) throw Error("Protected artwork");
      const pixels = new Uint8ClampedArray(64*64*4);
      for (let i=0;i<pixels.length;i+=4) {
        if (i/4%64>=boundary) pixels.fill(255,i,i+3);
        pixels[i+3] = 255;
      }
      return {data:observed(pixels,()=>visits++)};
    }
  }; }
})}});
const plates = [element(),element(),element()];
const labels = plates.map(plate=>({parentNode:plate,closest:()=>plate}));
const frame = rect(0,0,576,96);
for (const mode of ["still","moving","unkeyed"]) {
  const painting = {};
  probes = visits = 0;
  let plateCells = 0, labelCells = 0;
  for (let i=0;i<120;i++) {
    tones.begin();
    const delta = mode==="moving" && i%2 ? 9 : 0;
    // Moving only the first control leaves the others eligible for reuse.
    for (let j=0;j<3;j++) {
      const x = 16+j*192+(j===0 ? delta : 0);
      let start = visits;
      const dark = tones.resolve(plates[j],rect(x,24,160,48),frame,mode==="unkeyed"?undefined:painting,true);
      plateCells += visits-start;
      assert.equal(dark,j===0);
      start = visits;
      const box = {x:x+53,y:36,width:54,height:24};
      assert.deepEqual(tones.preview(labels[j],box,576,96),
        {color:dark?"white":"black",face:j===1?"light":null});
      labelCells += visits-start;
    }
    assert(tones.finish());
  }
  assert.equal(probes,mode==="unkeyed"?120:1);
  const all = baseline || mode==="unkeyed";
  assert.equal(plateCells,11*(all?360:mode==="moving"?122:3));
  const first = 7*16, middle = 1, last = 7*16;
  assert.equal(labelCells,all ? 120*(first+middle+last)
    : (mode==="moving" ? 120 : 1)*first+middle+last);
  report[mode] = {draws:120,probes,plateCells,labelCells};
  tones.clear();
  assert(plates.every(el=>el.getAttribute("data-gl-tone")===null));
}

// Mutating the same rectangles must not reuse old decisions. Move only
// the label, then the plate, resize, repaint, lose access and recover.
const painting = {key:1}, plate = plates[0], label = labels[0];
const bounds = rect(24,24,120,48), text = {x:48,y:30,width:36,height:30};
function check(expected, face, image=painting) {
  tones.begin();
  const dark = tones.resolve(plate,bounds,frame,image,false);
  assert.equal(tones.finish(),expected!==null);
  assert.equal(plate.getAttribute("data-gl-tone"),expected);
  assert.equal(dark,expected==="dark");
  assert.deepEqual(tones.preview(label,text,frame.width,frame.height),
    expected===null ? undefined : {color:dark?"white":"black",face});
}
check("dark",null);
text.x=330;
check("dark","dark");
Object.assign(bounds,rect(300,24,120,48));
check("light",null);
Object.assign(frame,rect(0,0,960,96));
check("dark",null);
boundary=0;
check("light",null,{key:1});
blocked=true;
check(null,null,{key:2});
blocked=false;
boundary=64;
const recovery = {key:3};
check("dark",null,recovery);
Object.assign(bounds,rect(960,24,120,48));
check(null,null,recovery);
Object.assign(bounds,rect(120,24,120,48));
for (const split of [64,0,64,0]) {
  boundary = split;
  check(split?"dark":"light",null,null);
}
tones.clear();

// Overlapping legible spans share copies while keeping independent styles.
for (const packed of [true,false]) {
  const tracker = trackForeground(()=>assert.fail("unexpected redraw"));
  const labels = ["navy","orange","teal"].map((color,i)=>({
    ...element(),isConnected:true,classList:{contains:()=>true},
    getBoundingClientRect:()=>rect(8,6,48,18),
    style:{color,priority:i?"important":"",
      getPropertyPriority(){return this.priority;},
      setProperty(key,value,priority){this[key]=value;this.priority=priority;}}
  }));
  const original = labels.map(el=>[el.style.color,el.style.priority]);
  let calls = 0, cells = 0;
  for (let i=0;i<24;i++) {
    const inspect = tracker.inspect(labels,rect(0,0,80,30),undefined);
    const {request} = prepareLayers([{x:0,y:0,width:80,height:30,radius:5}],80,30,true,inspect);
    assert.equal(request.copies.length,1);
    const bytes = new Uint8Array(request.size);
    const phase = i%4;
    for (let y=0;y<18;y++) for (let x=0;x<48;x++) {
      const start = y*(packed ? 48*4 : 256)+4*x;
      if (phase===1 || (phase===2 && x%2)) bytes.fill(255,start,start+3);
      if (phase!==3) bytes[start+3]=255;
    }
    const read = DataView.prototype.getUint32;
    try {
      DataView.prototype.getUint32 = function(offset,little) {
        if (this.buffer === bytes.buffer) cells++;
        return read.call(this,offset,little);
      };
      request.finish(observed(bytes,()=>cells++),!packed,packed);
    } finally {
      DataView.prototype.getUint32 = read;
    }
    calls++;
    for (const [j,el] of labels.entries()) {
      assert.equal(el.style.color,["white","black","black",original[j][0]][phase]);
      assert.equal(el.style.priority,original[j][1]);
      assert.equal(el.getAttribute("data-gl-contrast-backing"),phase===2 ? "light":null);
    }
  }
  tracker.clear();
  assert.deepEqual(labels.map(el=>[el.style.color,el.style.priority]),original);
  assert.equal(cells,calls*48*18*(baseline?labels.length:1));
  report[packed?"packed":"aligned"] = {calls,cells};
}

// Two independently sampled spans can use opposite ink on the same
// mid-gray. A shared measurement must not erase either prior choice.
const tracker = trackForeground(()=>assert.fail("unexpected redraw"));
let joined = false;
const pair = [0,1].map(i=>({...element(),isConnected:true,
  classList:{contains:()=>true},
  getBoundingClientRect:()=>rect(joined ? 20 : 10+i*20,6,16,12),
  style:{color:"teal",getPropertyPriority:()=>"",setProperty(key,value){this[key]=value;}}
}));
for (const step of [false,true]) {
  joined = step;
  const inspect = tracker.inspect(pair,rect(0,0,80,30),undefined);
  const {request} = prepareLayers([{x:0,y:0,width:80,height:30,radius:5}],80,30,true,inspect);
  assert.equal(request.copies.length,joined ? 1 : 2);
  const bytes = new Uint8Array(request.size);
  for (const [j,copy] of request.copies.entries()) {
    for (let y=0;y<copy.height;y++) for (let x=0;x<copy.width;x++) {
      const offset = copy.offset+y*copy.stride+4*x;
      bytes.fill(joined ? 117 : j*255,offset,offset+3);
      bytes[offset+3]=255;
    }
  }
  request.finish(bytes);
  assert.deepEqual(pair.map(el=>el.style.color),["white","black"]);
}
tracker.clear();
assert.deepEqual(pair.map(el=>el.style.color),["teal","teal"]);
console.log(JSON.stringify(report,null,2));
