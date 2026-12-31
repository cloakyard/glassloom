// Compare inter-draw label states with the pixel-graded photographic poses.
// Uppercase means the renderer supplied an opaque local backing.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const [mode,folder,reference,flag,apple,...extra]=process.argv.slice(2);
if (flag!==undefined) assert(mode==="--live" && reference && flag==="--apple" &&
  ["chromium","webkit"].includes(apple) && !extra.length,
  "Use --live MOTION GRADED --apple chromium|webkit to compare hardware motion with graded poses");
if (reference) assert(["--live","--pixels"].includes(mode),"Pass a fresh capture before its graded reference");
const root=reference ?? fileURLToPath(new URL("../../evidence/verification/luminance-split/photos/",import.meta.url));
const read=async file=>JSON.parse(await readFile(file,"utf8"));
const graded=(await read(join(root,"captures.json"))).after;
const stems=["webgpu-light","webgpu-dark","webgl2-light","webgl2-dark"];
const photos=["coffee","camera","rocket","chelsea"];
const travel=[0,1,2,3,4,5,4,3,2,1];
function state(labels) {
  return labels.map(({ink,backing})=>{
    assert(["rgb(0, 0, 0)","rgb(255, 255, 255)"].includes(ink));
    const letter=ink==="rgb(0, 0, 0)"?"b":"w";
    if(backing) assert.equal(backing,letter==="w"?"dark":"light");
    return backing?letter.toUpperCase():letter;
  }).join("");
}

async function verify(file,revised) {
  const data=await read(file);
  if (reference) assert.equal(data.package,graded.package);
  assert.deepEqual(data.runs.map(r=>r.stem),stems);
  let intervals=0,reopens=0,reversals=0,changes=0,reads=0;
  for(const [index,run] of data.runs.entries()) {
    const source=graded.runs[index];
    for(const key of ["stem","theme","backend"]) assert.equal(run[key],source[key]);
    // A hardware replay must match the same ink states as the software
    // atlas. Validate its actual adapter separately for each draw sequence.
    if (!apple) assert.equal(run.adapter,source.adapter);
    else if (run.backend==="WebGPU") {
      assert.equal(run.adapter.vendor,"apple");
      assert.equal(run.adapter.isFallbackAdapter,false);
      assert.match(run.adapter.architecture,apple==="webkit" ? /^apple$/ : /^metal-/);
    } else assert.match(run.adapter,apple==="webkit" ? /^Apple GPU$/ : /ANGLE Metal Renderer: Apple M\d/);
    assert.equal(run.keyed,run.theme==="light");
    assert(Number.isInteger(run.reads) && run.reads>=1 && run.reads<=121);
    assert(Number.isInteger(run.movingReads) && run.movingReads>=0 && run.movingReads<=run.reads);
    reads+=run.reads;
    const poses=[];
    for(let pass=0;pass<3;pass++) for(const [i,photo] of photos.entries()) for(const step of travel) {
      const pose=source.poses[i*6+step];
      assert.equal(pose.photo,photo);
      assert.equal(pose.step,step);
      poses.push(pose);
    }
    assert.deepEqual(run.submitted,poses.map(p=>state(p.preview)));
    assert.equal(run.atRest,state(poses.at(-1).settled));
    assert.equal(run.nextPaint.length,poses.length-1);
    for(const [i,during] of run.nextPaint.entries()) {
      const first=run.submitted[i],last=run.submitted[i+1];
      assert(during===first || during===state(poses[i].settled),"Unexpected intermediate ink");
      for(let j=0;j<3;j++) {
        intervals++;
        if(/[BW]/.test(first[j]) && /[bw]/.test(during[j]) && /[BW]/.test(last[j])) reopens++;
        if(first[j]!==during[j] && first[j]===last[j]) reversals++;
        changes+=Number(first[j]!==during[j])+Number(during[j]!==last[j]);
      }
    }
    if(revised) assert.deepEqual(run.nextPaint,run.submitted.slice(0,-1),"Ink changed before next draw");
  }
  console.log(data.package,{intervals,reopens,reversals,changes,reads});
  return data;
}

// Fresh delayed reads must preserve each graded pixel of the three
// label crops. Compare masks, previews and final faces with and without ink.
async function compareCrops(folder) {
  const {default:sharp}=await import("sharp");
  const report=await read(join(folder,"capture.json"));
  if (reference) assert.equal(report.package,graded.package);
  assert.deepEqual(report.runs.map(r=>r.stem),stems);
  const atlas=await sharp(join(root,"pixels.png")).removeAlpha().raw().toBuffer();
  const stride=152*3;
  let matches=0;
  for(const [index,run] of report.runs.entries()) {
    const source=graded.runs[index];
    async function match(name,ids) {
      const file=join(folder,run.stem+"-"+name+".png");
      const {data,info}=await sharp(file).removeAlpha().raw().toBuffer({resolveWithObject:true});
      assert.deepEqual([info.width,info.height,info.channels,ids.length],[1152,160,3,3]);
      for(const [i,id] of ids.entries()) {
        for(let y=0;y<48;y++) {
          const at=((56+y)*1152+384*i+116)*3,ref=(id*48+y)*stride;
          assert(data.subarray(at,at+stride).equals(atlas.subarray(ref,ref+stride)),file);
        }
        matches++;
      }
    }
    await match("mask",source.mask);
    await match("reverse",source.reverse);
    assert.equal(run.poses.length,24);
    for(const [i,pose] of run.poses.entries()) {
      const original=source.poses[i];
      for(const key of ["id","photo","step","preview","settled"]) assert.deepEqual(pose[key],original[key]);
      for(const name of ["preview","preview-under","settled","settled-under"])
        await match(i+"-"+name,original[name+"-pixels"]);
    }
  }
  console.log(report.package,matches,"label crops matched");
}

if(mode==="--pixels") await compareCrops(folder);
else if(mode==="--live") await verify(join(folder,"motion.json"),true);
else {
  assert.equal(mode,undefined,"Pass --pixels or --live and a fresh capture folder, or no flags for the archive");
  for(const pass of ["first","repeat"]) for(const build of ["before","after"]) {
    const data=await verify(join(root,"motion",pass+"-"+build+".json"),build==="after");
    assert.equal(data.package,build==="before"?graded.package:"glassloom-ba14313eee37089b");
    assert.equal(data.browser,graded.browser);
  }
  for(const [name,version] of [["integrated","glassloom-3e1c07acfba1c294"],["sibling","glassloom-8ea27363203d77e8"]]) {
    const data=await verify(join(root,"motion",name+".json"),true);
    assert.equal(data.package,version);
    assert.equal(data.browser,graded.browser);
  }
}
