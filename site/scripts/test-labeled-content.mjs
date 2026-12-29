// Compare the shipped field layout with SwiftUI Form columns before, during
// and after a resize that wraps the subtitle while the user edits the form.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";

const reference = new URL("../../evidence/verification/labeled/web/swiftui/",import.meta.url);
const {states} = JSON.parse(await readFile(new URL("states.json",reference),"utf8"));
assert.equal(states.length,18);
const modulePath = process.argv[2];
const layout = await readFile(modulePath ? join(modulePath,"layout.css") :
  new URL("../../ports/web/layout.css",import.meta.url),"utf8");
const digest = createHash("sha256").update(layout).digest("hex");
const captures = process.env.GLASSLOOM_LABELED_CAPTURES;
const baseline = process.argv.includes("--baseline");
// Supply equivalent caption typography when isolating baseline alignment in
// the previous build. The current run must use the shipped rules directly.
const caption = baseline ? ".gl-field-subtitle{display:block;font-size:calc(10em / 13);line-height:1.3;margin-block-start:.2em;text-wrap:balance}" : "";
const html = `<!doctype html><meta charset=utf-8><style>
${layout}
${caption}
:root{color-scheme:light dark}
body{margin:16px;font:13px/1.230769 system-ui;background:light-dark(white,black);color:light-dark(black,white)}
input{box-sizing:border-box;width:100%;height:calc(24em / 13);font:inherit}
.time{font-size:calc(22em / 13);line-height:calc(26 / 22)}
@media(max-width:319px){.gl-form{grid-template-columns:45% minmax(0,1fr)}}
</style>
<div class="gl-form">
  <label class="gl-field"><span><span id="name"></span><small class="gl-field-subtitle" id="hint"></small></span><input dir="auto" id="place" aria-labelledby="name" aria-describedby="hint" value="Lake"></label>
  <label class="gl-field"><span id="target"></span><input dir="auto" id="route" value="Bay"></label>
  <div class="gl-field"><span id="arrival"></span><span class="time">08:30</span></div>
</div>`;

function geometry() {
  const ids=["#name","#hint","#target","#arrival",".time","#place","#route"];
  return ids.map(id=>{
    const {x,y,width,height}=document.querySelector(id).getBoundingClientRect();
    return [x,y,width,height].map(n=>+n.toFixed(2));
  });
}

// Bound the visible ink on each side of the gap. For the editor remove
// the rim and the focus ring. Empty slots must fail even if their AX box fits.
async function measure(image,boxes,{width,height,dark,scale}) {
  const {data,info} = await sharp(image).removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.deepEqual([info.width,info.height,info.channels],[width*scale,height*scale,3]);
  return boxes.map(([x,y,w,h],index)=>{
    const inset = index>=5 ? 4 : 0;
    let top=info.height,bottom=0,left=info.width,right=0,count=0;
    for(let j=Math.round((y+inset)*scale);j<Math.round((y+h-inset)*scale);j++)
      for(let i=Math.round((x+inset)*scale);i<Math.round((x+w-inset)*scale);i++) {
        const intensity=data[(j*info.width+i)*3];
        if(dark ? intensity>82 : intensity<178) {
          count++;
          top=Math.min(top,j);bottom=Math.max(bottom,j+1);
          left=Math.min(left,i);right=Math.max(right,i+1);
        }
      }
    assert(count>40,`Missing ink at ${index}: ${boxes[index]}`);
    return [left,top,right,bottom].map(p=>p/scale);
  });
}

const signedGap = ink => [ink[0][3]-ink[5][3],ink[2][3]-ink[6][3],ink[3][3]-ink[4][3]];
async function probe(page,ax,scenario) {
  const {text,lang,dark}=scenario[0];
  await page.emulateMedia({colorScheme:dark?"dark":"light",reducedMotion:"no-preference"});
  await page.setContent(html);
  await page.evaluate(({text,lang})=>{
    document.documentElement.lang=lang;
    document.documentElement.dir=lang==="ar" ? "rtl" : "ltr";
    ["name","hint","target","arrival"].forEach((id,i)=>document.getElementById(id).textContent=text[i]);
  },{text,lang});
  const focus=()=>page.evaluate(()=>document.activeElement.id);
  const results=[];
  for(const [step,state] of scenario.entries()) {
    const {key,width,height,items}=state;
    await page.setViewportSize({width,height});
    const first=await page.evaluate(geometry);
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    const boxes=await page.evaluate(geometry);
    assert.deepEqual(first,boxes);
    const fields=items.filter(i=>i.role==="AXTextField");
    const labels=[...text,"08:30"].map(t=>items.find(i=>i.role==="AXStaticText"&&i.value===t));
    assert.deepEqual(fields.map(i=>i.label),[text[0],text[2]]);
    assert.equal(fields[0].help,text[1]);
    const active=await focus();
    assert.equal(active,["","place","route"][step]);
    const values=[];
    for (const {label,value} of fields) {
      const editor=page.getByRole("textbox",{name:label,exact:true});
      const entered=await editor.inputValue();
      assert.equal(entered,value);
      values.push(entered);
      assert.equal(await editor.evaluate(el=>el.labels.length),1);
    }
    let tree;
    if(ax) {
      const {nodes}=await ax.send("Accessibility.getFullAXTree");
      tree=nodes.filter(n=>n.role.value==="textbox").map(n=>[n.name.value,n.value.value,n.description?.value??""]);
      assert.deepEqual(tree,fields.map(i=>[i.label,i.value,i.help]));
    }
    const nativeBoxes=[...labels,...fields].map(i=>i.frame);
    const native=await measure(await readFile(new URL(key+".png",reference)),nativeBoxes,state);
    const image=await page.screenshot({caret:"hide"});
    const web=await measure(image,boxes,state);
    if(captures) {
      const engine=page.context().browser().browserType().name();
      await writeFile(join(captures,engine+"-"+key+".png"),image,{flag:"wx"});
    }
    const dy=signedGap(web).map((delta,i)=>delta-signedGap(native)[i]);
    // The widest label in these wide layouts is always the subtitle. Its
    // script-dependent ink width moves the editor by the same amount.
    const inkWidth=box=>box[2]-box[0];
    const advance=width<320 ? 0 : inkWidth(web[1])-inkWidth(native[1]);
    const dx=boxes.slice(5).map(([,,w],i)=>fields[i].frame[2]-w);
    const gap=boxes.slice(5).map(([x,,w],i)=>{
      const [left,,span]=boxes[i*2];
      return lang==="ar" ? left-x-w : x-left-span;
    });
    const top=boxes.slice(5).map(([,y],i)=>y-fields[i].frame[1]);
    if(!baseline) {
      assert(dx.every(d=>Math.abs(d)<=8 && Math.abs(d-advance)<=2),JSON.stringify({key,dx,advance}));
      assert(gap.every(d=>Math.abs(d-8)<0.25),JSON.stringify({key,gap}));
      assert(top.every(d=>Math.abs(d)<=3),JSON.stringify({key,top}));
      assert(dy.every(d=>Math.abs(d)<=1),JSON.stringify({key,dy}));
      assert(Math.abs(boxes[1][3]-nativeBoxes[1][3])<1);
      // Latin place names still start on the left in the mirrored form.
      for(const i of [5,6]) {
        const inset = web[i][0]-boxes[i][0], target = native[i][0]-nativeBoxes[i][0];
        assert(Math.abs(inset-target)<=4,JSON.stringify({key,inset,target}));
      }
    }
    results.push({key,active,values,tree,boxes,web,native,dx:dx.map(v=>+v.toFixed(2)),dy});
    if(step===0) {
      await page.locator("#hint").click();
      assert.equal(await focus(),"place");
    } else if(step===1) {
      await page.keyboard.press("Tab");
      assert.equal(await focus(),"route");
    } else break;
    await page.keyboard.press("Home");
    await page.keyboard.press("Shift+End");
    await page.keyboard.insertText(step===0 ? "Walk" : "Hill");
  }
  assert.deepEqual(results[0].boxes,results[2].boxes);
  await page.keyboard.press("Shift+Tab");
  assert.equal(await focus(),"place");
  await page.locator("#target").tap();
  assert.equal(await focus(),"route");
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.setViewportSize({width:264,height:540});
  const stress=await page.evaluate(()=>{
    document.body.style.fontSize="26px";
    const form=document.querySelector(".gl-form");
    return {overflow:form.scrollWidth-form.clientWidth,overlap:
      document.querySelector("#hint").getBoundingClientRect().bottom >
      document.querySelector("#route").getBoundingClientRect().top};
  });
  assert(stress.overflow<=1 && !stress.overlap);
  assert.equal(await focus(),"route");
  assert.equal(await page.locator("#route").inputValue(),"Hill");
  return {rows:results,stress};
}

for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({deviceScaleFactor:2,hasTouch:true});
    page.setDefaultTimeout(4000);
    const ax=engine===chromium ? await page.context().newCDPSession(page) : null;
    for(let i=0;i<states.length;i+=3) {
      const result=await probe(page,ax,states.slice(i,i+3));
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),digest,...result}));
    }
  } finally { await browser.close(); }
}
