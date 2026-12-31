// Inspect provisional ink only. The paired browser captures also exercise
// the completed GPU transfer, label geometry and both rendering backends.
import assert from "node:assert/strict";
import test from "node:test";
import {trackMaterial} from "../../ports/web/luminance.mjs";

function probe() {
  let data,reads=0;
  const tones=trackMaterial({ownerDocument:{createElement:()=>({
    getContext() {return {drawImage(){},getImageData(){reads++;return {data}}}}
  })}});
  const plate={getAttribute:()=>null,setAttribute(){},hasAttribute:()=>true};
  const label={parentNode:plate};
  const frame={left:0,top:0,width:64,height:64,right:64,bottom:64};
  const box={x:20,y:28,width:24,height:8};
  return (base,detail=base,index=29*64+21)=>{
    data=new Uint8ClampedArray(64*64*4);
    for (let i=0;i<64*64;i++) {
      data.fill(i===index?detail:base,i*4,i*4+3);
      data[4*i+3]=255;
    }
    const start=reads;
    tones.begin();
    tones.resolve(plate,frame,frame,{},false);
    tones.finish();
    const first=tones.preview(label,box,64,64);
    assert.deepEqual(tones.preview(label,box,64,64),first);
    assert.equal(reads,start+1);
    return first;
  };
}

test("uniform grays and near-black variation leave the backing clear",()=>{
  // Start each ramp sample with an empty hysteresis history.
  for (let byte=0;byte<=255;byte++) assert.equal(probe()(byte).face,null);
  const draw=probe();
  assert.deepEqual(draw(0,10),{color:"white",face:null});
  assert.deepEqual(draw(6,0),{color:"white",face:null});
});

test("protect unresolved local detail without flipping the plate tone",()=>{
  const draw=probe();
  assert.deepEqual(draw(32,60),{color:"white",face:"dark"});
  assert.deepEqual(draw(32,60,0),{color:"white",face:null});
  assert.deepEqual(draw(220,128),{color:"black",face:"light"});
  assert.deepEqual(draw(220,200),{color:"black",face:null});
});
