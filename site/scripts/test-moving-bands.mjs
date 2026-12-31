import assert from "node:assert/strict";
import test from "node:test";
import {overlayCopies,planSnapshot,prepareLayers,writeBounds} from "../../ports/web/glass.mjs";

const source={width:600,height:768};
const box=(x,y,width=128,height=64)=>({x,y,width,height});
// Use exact read footprints to exercise the upload budget at single-pixel boundaries.
function plan(parts,previous,art="coast",levels=4) {
  const layers=parts.map(read=>({read,rect:read}));
  return planSnapshot([{layers,bounds:writeBounds(layers),remainingDepth:3}],art,previous,source,levels);
}
const pair=(dx=0,dy=0)=>[box(80+dx,80+dy),box(288-dx,576-dy)];

test("two moving bands upload only their advancing strips and remember the reverse margin",()=>{
  const first=plan(pair());
  const next=plan(pair(8),first);
  assert.equal(next.reuse,true);
  assert.deepEqual(next.patches,[box(208,80,24),box(264,576,24)]);
  assert.deepEqual(next.parts,[box(80,80,152),box(264,576,152)]);
  const back=plan(pair(),next);
  assert.equal(back.reuse,true);
  assert.equal(back.patches,undefined);
  const reverse=plan(pair(-8),back);
  assert.deepEqual(reverse.patches,[box(56,80,24),box(416,576,24)]);
  assert.deepEqual(first.parts,pair());
});

test("vertical strips also work across horizontally separated bands",()=>{
  const first=plan([box(20,80),box(450,80)]);
  const next=plan([box(20,88),box(450,72)],first);
  assert.deepEqual(next.patches,[box(20,144,128,16),box(450,64,128,16)]);
});

test("rebuild both fresh footprints if two calls or half the fresh area would be exceeded",()=>{
  const first=plan(pair());
  assert.deepEqual(plan(pair(48),first).patches,[box(208,80,64),box(224,576,64)]);
  const diagonal=plan([box(81,81),pair()[1]],first);
  assert.deepEqual(diagonal.patches,[box(80,144,145,9),box(208,80,17,64)]);
  for(const parts of [pair(49),pair(140),pair(1,1),[box(81,81),box(287,576)]]) {
    const next=plan(parts,first);
    assert.equal(next.reuse,false);
    assert.equal(next.patches,undefined);
    assert.deepEqual(next.parts,parts);
  }
});

test("a new source, allocation or reader in the gap invalidates the split",()=>{
  const first=plan(pair());
  for(const next of [plan(pair(8),first,"waves"),plan(pair(8),first,"coast",3),
                     plan([...pair(),box(150,320)],first)]) {
    assert.equal(next.reuse,false);
    assert.equal(next.patches,undefined);
  }
});

test("only full tint skips a standard material's blur footprint",()=>{
  const plate=(tintScale,blurScale=1)=>prepareLayers([{...box(80,80),radius:16,
    standard:{thickness:"ultraThick",tintScale,blurScale}}],source.width,source.height,true).batches[0];
  const opaque=plate(1.1);
  assert.equal(opaque.depth,0);
  assert.deepEqual(opaque.layers[0].read,plate(1,0).layers[0].read);
  assert.equal(plate(1.07).depth,4);
});

test("odd material snapshots cover both filter neighbors through every mip",()=>{
  const panel={...box(97.5,143,90,38),radius:18,standard:{thickness:"regular"}};
  const read=prepareLayers([panel],333,247,true).batches[0].bounds;
  assert.ok(read.width*read.height < 333*247/4);
  // Follow each outer bilinear tap back through the actual chain of
  // half-sized textures, including axes that reach one texel early.
  for (const size of [7,159,256,333]) for (const scale of [.5,1,1.25,2]) {
    const lens={...panel,x:size*.4/scale-18,y:5,width:36,scale};
    const {read,level,values:p}=prepareLayers([lens],size,128,true).batches[0].layers[0];
    for (const side of [-1,1]) for (let d=1;d<=level;d++) {
      let count=Math.max(1,size>>d);
      const edge=p[0]+side*(p[2]+.5+.75*p[7]);
      let x=edge*count/size;
      for (let i=d;i>0;i--) {
        const index=Math.max(0,Math.min(count-1,Math.floor(x-.5)+(side>0?1:0)));
        const parent=Math.max(1,size>>(i-1));
        x=(index+.5)*parent/count;
        count=parent;
      }
      const pixel=Math.max(0,Math.min(size-1,Math.floor(x-.5)+(side>0?1:0)));
      assert.ok(pixel>=read.x && pixel<read.x+read.width);
    }
  }
});

test("moving glass restores just the two lower scissors when artwork changes",()=>{
  const ink={width:24,height:24};
  function frame(dx,key,previous) {
    const rails=pair().map(({x,y})=>({...box(x+48,y+16,24,24),radius:12,
      foregroundOnly:true,foreground:ink,foregroundKey:key}));
    const lenses=pair(dx).map(rect=>({...rect,radius:32}));
    const {batches}=prepareLayers([...rails,...lenses],source.width,source.height,true);
    return planSnapshot(batches,"coast",previous,source,4);
  }
  const first=frame(0,1);
  const next=frame(8,1,first);
  assert.equal(next.patches.length,2);
  assert.equal(next.compose,false);
  assert.deepEqual(overlayCopies(next),first.lower.map(layer=>layer.rect));
  const changed=frame(16,2,next);
  assert.equal(changed.reuse,false);
  assert.equal(changed.compose,true);
  assert.deepEqual(changed.patches,first.lower.map(layer=>layer.rect));
  assert.deepEqual(overlayCopies(changed),changed.patches);
});

function compose(read,rect,token,previous,levels=4,key="coast") {
  return planSnapshot([
    {layers:[{read,rect,values:[token]}],bounds:read,remainingDepth:3},
    {layers:[{read,rect:read,values:[0]}],remainingDepth:3},
  ],key,previous,source,levels);
}

test("a reversing search reuses clean margins but filters only the current footprint",()=>{
  const outer=box(50,60,300,128),inner=box(140,92,96,64),dirty=box(145,120,48,24);
  const start=compose(outer,dirty,1);
  const inwards=compose(inner,dirty,2,start);
  assert.deepEqual(inwards.patches,[dirty]);
  assert.deepEqual(inwards.base,outer);
  assert.deepEqual(inwards.region,box(128,84,120,80)); // includes filter padding
  const back=compose(outer,dirty,3,inwards);
  assert.deepEqual(back.patches,[dirty]);
  assert.equal(back.compose,true);
  assert.equal(compose(outer,dirty,3,inwards,3).patches,undefined);
  assert.equal(compose(outer,dirty,3,inwards,4,"dusk").patches,undefined);
});

test("discard clean margins if an old write was only partially erased",()=>{
  const outer=box(50,60,300,128),inner=box(140,92,96,64);
  const start=compose(outer,box(120,120,48,24),1);
  const inwards=compose(inner,box(150,120,48,24),2,start);
  assert.deepEqual(inwards.patches,[box(128,120,40,24)]);
  assert.equal(inwards.base,undefined);
  assert.deepEqual(compose(outer,box(145,120,48,24),3,inwards).patches,[outer]);
});

test("only split a covered repair when old rows save enough area within four uploads",()=>{
  const read = box(0,0,600,768);
  const lower = [box(10,650),box(10,30),box(95,345),box(400,60)];
  function draw(rects,previous,split=true) {
    return planSnapshot([
      {layers:rects.map(rect=>({rect,read,values:[0]})),bounds:read,remainingDepth:3},
      {layers:[{rect:read,read,values:[0]}]},
    ],"coast",previous,source,4,false,split);
  }
  const old = draw(lower);
  const moved = [box(10,140)];
  assert.deepEqual(draw(moved,old).patches,[box(10,30,518,94),lower[2],lower[0]]);
  assert.deepEqual(old.lower.map(layer=>layer.rect),lower);
  assert.deepEqual(draw(moved,old,false).patches,[old.restore]);
  for (const prior of [draw([...lower,box(5,200),box(5,500)]),
                       draw([box(0,0,500,310),box(0,400,500,310)])]) {
    assert.deepEqual(draw(moved,prior).patches,[prior.restore]);
  }
});
