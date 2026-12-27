// Score screenshot pairs independently of the renderer and its color conversion.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import sharp from "sharp";

const [out,chromium,webkit,prior] = process.argv.slice(2);
assert(out && chromium && webkit,
  "Usage: node site/scripts/test-luminance-report.mjs output-directory chromium-captures webkit-captures [prior-chromium-captures]");
const json = async dir=>JSON.parse(await readFile(join(dir,"capture.json")));
const report = {engines:[],failures:[],decisions:[]};
const count = (label,rows) => ({
  [label]:rows.length,
  cores:rows.reduce((n,r)=>n+r.cores,0),
  backed:rows.filter(r=>r.backing).length,
  minimum:Math.min(...rows.map(r=>r.minimum)),
  below:rows.filter(r=>r.below).length,
  pixelsBelow:rows.reduce((n,r)=>n+r.below,0)
});
const linear = byte=>byte<=10 ? byte/3294.6 : ((byte/255+.055)/1.055)**2.4;
const luma = (pixels,p)=>.2126*linear(pixels[p])+.7152*linear(pixels[p+1])+.0722*linear(pixels[p+2]);
const ratio = (a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
const round = value=>Number(value.toFixed(4));

function verifyPanel(glass,panel,width,scale) {
  const {x,y,width:w,height:h} = panel.box;
  const samples = [[.5,.5],[.2,.3],[.8,.3],[.2,.7],[.8,.7]].map(([u,v])=>
    luma(glass,3*(Math.floor((x+u*w)*scale)+width*Math.floor((y+v*h)*scale))));
  const black = ratio(0,Math.min(...samples)), white = ratio(1,Math.max(...samples));
  assert.equal(panel.ink,black>white?"black":"white");
  assert.equal(panel.backing,Math.max(black,white)>=4.5 ? null : black>white?"light":"dark");
}

// The intersection of two reversed masks omits antialiased edges in both
// polarities. Check actual ink and background bytes at exactly those pixels.
function score(entry,core,text,under,origin=0) {
  const {ink,backing} = entry;
  assert.ok(ink==="white" || ink==="black");
  if (backing) assert.equal(backing,ink==="white"?"dark":"light");
  const byte = ink==="white"?255:0;
  let minimum = Infinity, below = 0;
  for (const p of core) {
    const i = p-origin;
    for (let j=i;j<i+3;j++) {
      assert.equal(text[j],byte);
      if (backing) assert.equal(under[j],255-byte);
    }
    const contrast = ratio(luma(text,i),luma(under,i));
    minimum = Math.min(minimum,contrast);
    if (contrast<4.5) below++;
  }
  return {ink,backing,minimum:round(minimum),cores:core.length,below};
}

const panels=[],labels=[],moving=[],histories=[];
for (const dir of [chromium,webkit]) {
  const {version,engine,browser,device,scale,viewport,photo,runs,history} = await json(dir);
  assert.equal(engine,dir===chromium?"chromium":"webkit");
  report.version ??= version;
  report.photo ??= photo;
  assert.equal(version,report.version);
  assert.equal(photo,report.photo);
  const record = {engine,browser,device,scale,viewport,runs:[]};
  report.engines.push(record);
  const width = viewport.width*scale;
  assert.deepEqual(runs.map(r=>r.stem),["webgpu-light","webgpu-dark","webgl2-light","webgl2-dark"]);
  if (history) {
    assert.deepEqual(history.map(row=>row.stem),runs.map(row=>row.stem));
    histories.push({engine,browser,history});
  }
  for (const {stem,setup,original,text:hash,target,label,motion} of runs) {
    const file = name=>join(dir,stem+"-"+name+".png");
    const digest = async name=>createHash("sha256").update(await readFile(file(name))).digest("hex");
    assert.equal(await digest("default"),original);
    assert.equal(await digest("off"),original);
    assert.equal(await digest("text"),hash);
    const read = async (name,height=viewport.height)=>{
      const {data,info} = await sharp(file(name)).removeAlpha().raw().toBuffer({resolveWithObject:true});
      assert.deepEqual([info.width,info.height,info.channels],[width,height*scale,3]);
      return data;
    };
    const [mask,negative,text,under,glass,whole] = await Promise.all(
      ["mask","negative","text","under","glass","target"].map(n=>read(n)));
    assert.equal(target.reads,1);
    assert.equal(label.reads,1);
    assert.equal(label.cases.length,viewport.height/96*2);
    const split = label.cases.findIndex(c=>c.field==="000000-FFFFFF");
    const rows=[],steps=[],cores=[];
    const add = (list,row,name)=>{
      list.push(row);
      if (row.below) report.failures.push([engine,stem,name,row.material,row.minimum,row.below]);
    };
    for (const [i,entry] of label.cases.entries()) {
      const panel = target.cases[i];
      assert.deepEqual(panel.label,entry.box);
      assert.equal(panel.field,entry.field);
      assert.equal(panel.material,entry.material);
      const {x,y,width:w,height:h} = entry.box;
      const core = [];
      let low=1, high=0;
      for (let b=Math.floor(y*scale);b<(y+h)*scale;b++) for (let a=Math.floor(x*scale);a<(x+w)*scale;a++) {
        const p=3*(b*width+a);
        if (mask[p]===255 && negative[p]===0) core.push(p);
        const light=luma(glass,p);
        low=Math.min(low,light);
        high=Math.max(high,light);
      }
      assert.ok(core.length>0);
      cores.push(core);
      verifyPanel(glass,panel,width,scale);
      const {field,material} = entry;
      const black=ratio(0,low),white=ratio(1,high);
      const expected=black>white?"black":"white";
      const backing=Math.max(black,white)>=4.5 ? null : black>white?"light":"dark";
      if (entry.ink!==expected || entry.backing!==backing)
        report.decisions.push([engine,stem,field,material,entry.ink,entry.backing,expected,backing]);
      const midpoint=3*(width*Math.floor((y+h/2)*scale)+Math.floor((x+w/2)*scale));
      const center=glass.subarray(midpoint,midpoint+3).toString("hex").toUpperCase();
      // The bare panel requests color only. Backing is an attribute until
      // the app opts its text into the gl-legible CSS rule.
      const bare = score({...panel,backing:null},core,whole,glass);
      const detail = score(entry,core,text,under);
      panels.push(bare);
      labels.push(detail);
      add(rows,{field,material,center,...detail,panel:[bare.ink,panel.backing,bare.minimum,bare.below]},field);
    }
    for (const {x,values} of motion.trace) {
      if (steps.some(s=>s.x===x)) continue;
      const pixels = await read("step"+x,96), beneath = await read("beneath"+x,96);
      for (const [col,[ink,backing]] of values.entries()) {
        const origin = 3*width*scale*96*(split/2);
        const detail = score({ink,backing},cores[split+col],pixels,beneath,origin);
        moving.push(detail);
        add(steps,{x,material:label.cases[split+col].material,...detail},"step "+x);
      }
    }
    record.runs.push({stem,adapter:setup.adapter,original,hash,burstEnd:motion.end,idle:motion.idle,rows,steps});
  }
}
report.panels = count("cases",panels);
report.labels = count("cases",labels);
report.moving = count("cases",moving);
console.log(report.version,report.panels,report.labels,report.moving);
await mkdir(out,{recursive:true});
// Keep each measurement on one line so that changes are visible in a diff.
const pretty = JSON.stringify(report,null,2).replace(/\{\n\s+"(field|x)": [^{}]+?\}/g,row=>JSON.stringify(JSON.parse(row)));
await writeFile(join(out,"contrast.json"),pretty+"\n");

// A repeat visit exercises the measured colors. Keep the two uncached
// passes separate because GPU completion can vary between passes.
if (histories.length) {
  assert.equal(histories.length,2,"Run both engines with --history");
  const summary=[];
  for (const {engine,history} of histories) for (const {stem,records} of history) {
    assert.equal(records.length,8);
    for (const [i,row] of records.entries()) {
      const period=i%2===0 ? 1 : 4;
      const mode=["off","cold","warm","off"][Math.floor(i/2)];
      assert.equal(row.mode,mode);
      assert.equal(row.period,period);
      assert.equal(row.mismatches.length,period);
      assert.equal(row.extraReads,0,engine+" "+stem+" read after settling");
      const sum=summary[i] ??= {mode,period,labelsPerCallback:0,transfers:0,
        mismatches:Array(period).fill(0),callbacksToFinalInk:0};
      sum.labelsPerCallback+=row.labelsPerCallback;
      sum.transfers+=row.transfers;
      sum.callbacksToFinalInk=Math.max(sum.callbacksToFinalInk,row.callbacksToFinalInk);
      row.mismatches.forEach((n,j)=>sum.mismatches[j]+=n);
    }
  }
  const measured={version:report.version,summary,histories};
  const lines=JSON.stringify(measured,null,2).replace(/\{\n\s+"mode": [^{}]+?\}/g,row=>JSON.stringify(JSON.parse(row)));
  await writeFile(join(out,"history.json"),lines+"\n");
}

// Use unscaled browser pixels. Labels in the margins are outside the crops.
const title = (x,y,value,size=24)=>`<text x="${x}" y="${y}" font-size="${size}">${value}</text>`;
async function sheet(name,width,height,labels,cells) {
  const header = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}">
    <rect width="100%" height="100%" fill="#f2f2f4"/><g fill="#161618" font-family="Helvetica">${labels}</g></svg>`);
  await sharp(header).composite(cells).png().toFile(join(out,name+".png"));
}
async function crop(dir,name,col,row,left,top) {
  const input = await sharp(join(dir,"webgpu-"+name+".png"))
    .extract({left:col*384,top:row*192+28,width:384,height:136}).png().toBuffer();
  return {input,left,top};
}
const fieldName = name=>({
  "000000-FFFFFF":"Black / white","FFFFFF-000000":"White / black",stripes:"8 px stripes",
  photo:"Photo","photo-split":"Split photo",detail:"3 px detail"
}[name]??"#"+name);
const rows=report.engines[0].runs[0].rows.filter(r=>r.material==="clear");
const cells=[];
const model=report.engines[0].device.deviceString.match(/Apple M\d+[^,]*/)[0];
let text=title(24,48,"Glassloom   /   Adaptive foreground",34)+title(24,86,"Chromium   ·   WebGPU   ·   "+model+"   ·   2×");
for (const [i,field] of rows.entries()) {
  text+=title(24,227+144*i,fieldName(field.field));
  for (let c=0;c<4;c++) {
    const left=232+c*392,theme=c<2?"light":"dark";
    if (!i) text+=title(left,133,(c%2?"Regular":"Clear")+"   /   "+theme);
    cells.push(await crop(chromium,theme+"-text",c%2,i,left,150+144*i));
  }
}
await sheet("labels",1816,166+144*rows.length,text,cells);

if (prior) {
  const before = await json(prior);
  assert.equal(before.engine,"chromium");
  assert.equal(before.browser,report.engines[0].browser);
  assert.equal(before.photo,report.photo);
  assert.notEqual(before.version,report.version);
  assert.deepEqual(before.device,report.engines[0].device);
  assert.deepEqual(before.viewport,report.engines[0].viewport);
  const tiles=[];
  let heading=title(24,48,"Glassloom   /   Detail behind text",32)+title(24,86,"Chromium   ·   WebGPU   ·   Light   ·   2×");
  for (const [i,label] of ["3 px detail","Edge −16 px","Edge +16 px","Edge −8 px"].entries()) {
    const top=160+i*152;
    heading+=title(24,top+58,label)+title(24,top+90,i===3?"Regular":"Clear",21);
    for (const [j,dir] of [prior,chromium].entries()) {
      const left=232+j*400;
      if (!i) heading+=title(left,136,j?"Label area":"Five points");
      const detail=(j?rows:before.runs[0].label.cases.filter(c=>c.material==="clear")).findIndex(c=>c.field==="detail");
      tiles.push(await crop(dir,["light-text","light-step-16","light-step16","light-step-8"][i],i===3?1:0,i?0:detail,left,top));
    }
  }
  await sheet("edges",1040,776,heading,tiles);
}
assert.equal(report.decisions.length,0,"A choice did not match the label area. See contrast.json.");
assert.equal(report.failures.length,0,"A gl-legible label fell below 4.5∶1. See contrast.json.");
