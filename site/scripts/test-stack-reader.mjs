// Replay the same 344 x 240 recording with the production readers and CSS.
// --baseline runs the preexisting fixed-track edit case on an older checkout.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import sharp from "sharp";
import {chromium,firefox,webkit} from "playwright";

const baseline=process.argv.includes("--baseline");
const [packageDir,referenceDir]=process.argv.slice(2).filter(s=>s!=="--baseline");
const modules=packageDir ? resolve(packageDir) : fileURLToPath(new URL("../../ports/web",import.meta.url));
const native=referenceDir ? resolve(referenceDir) :
  fileURLToPath(new URL("../../evidence/verification/stack-reader/swiftui",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(modules,"collections.mjs")],bundle:true,write:false,format:"esm"});
const src="data:text/javascript;base64,"+Buffer.from(outputFiles[0].contents).toString("base64");
const reference=async name=>JSON.parse(await readFile(join(native,name+".json"),"utf8"));
const raw=img=>sharp(img).removeAlpha().raw().toBuffer({resolveWithObject:true});
const axes=["vertical","horizontal"];

async function install(page) {
  await page.setContent('<!doctype html><body></body>');
  await page.addStyleTag({path:join(modules,"layout.css")});
  await page.addStyleTag({content:`
    :root{color-scheme:light dark}
    body{margin:0;display:flex;gap:8px;background:light-dark(rgb(242 242 242),rgb(30 30 30))}
    main{scrollbar-width:none;flex:none}
    button{appearance:none;padding:0;border:0}
    .gl-tracks input{position:absolute;inset:0;margin:auto;box-sizing:border-box;width:100%;height:24px}`});
  await page.evaluate(async src=>{
    const {mountLazyCollection,mountLazyPicker}=await import(src);
    const key=i=>"row / ["+i+"] #水";
    const rows=count=>Array.from({length:count},(_,i)=>({id:key(i),size:[48,72,56,80][i%4]}));
    const hits=[];
    const strip=(axis,mode,count=16,extra={})=>{
      const h=axis==="horizontal";
      const root=document.body.appendChild(document.createElement("main"));
      root.style.cssText=h?"width:240px;height:96px":"height:240px;width:96px";
      root.tabIndex=-1;
      root.ariaLabel=axis;
      const items=rows(count);
      let reads=0;
      const owner=(mode==="picker"?mountLazyPicker:mountLazyCollection)(root,{
        axis,items,cellWidth:h?48:"fill",cellHeight:h?"fill":48,
        itemSize:mode==="fixed"?undefined:row=>{reads++;return row.size},
        create(item,i) {
          const node=document.createElement(mode==="paint"?"button":"div");
          if (mode==="paint") {
            node.ariaLabel=item.id;
            node.style.background="rgb("+(32+12*i)+",120,"+(220-11*i)+")";
            node.onclick=()=>hits.push((h?"h ":"v ")+i);
          } else if (mode==="picker") node.textContent=item.id;
          else if (item.id===key(1)||item.id===key(2)) {
            const field=node.appendChild(document.createElement("input"));
            field.ariaLabel=item.id===key(1)?"Name":"City";
          }
          return node;
        },...extra
      });
      const pos=()=>h?Math.abs(root.scrollLeft):root.scrollTop;
      return {owner,reader:owner.reader||owner,root,items,pos,reads:()=>reads,
        remove(){owner.destroy();root.remove()}};
    };
    Object.assign(window,{strip,key,hits});
  },src);
}

// A focused cell can move well past the retained leading row when an app
// reorders its records. A surviving key must keep its exact HTML input.
async function move(page,axis,dir,mode) {
  const obs=await page.evaluate(({axis,dir,mode})=>{
    document.dir=dir;
    const {reader,root,items,pos,remove}=strip(axis,mode,10000);
    const input=reader.get(key(1)).firstChild;
    input.focus({preventScroll:true});
    input.value="unchanged draft";
    input.setSelectionRange(3,8,"backward");
    if (axis==="horizontal") root.scrollLeft=dir==="rtl"?-74:74;
    else root.scrollTop=74;
    reader.refresh();
    reader.update(items);
    const keptPan=pos()===74 && document.activeElement===input;
    reader.scrollTo(key(0),"start");
    const next=items.filter((_,i)=>i!==1);
    next.splice(9800,0,items[1]);
    const snapshots=[];
    for (const data of [next,items]) {
      reader.update(data);
      const field=reader.get(key(1))?.firstChild;
      const viewport=root.getBoundingClientRect();
      const box=field?.getBoundingClientRect();
      snapshots.push({
        retained:field===input,focused:document.activeElement===input,
        draft:field?.value==="unchanged draft" && field?.selectionStart===3 &&
          field.selectionEnd===8 && field.selectionDirection==="backward",
        visible:!!box && box.left>=viewport.left && box.right<=viewport.right &&
          box.top>=viewport.top && box.bottom<=viewport.bottom
      });
    }
    reader.update(next,{preserveOffset:true});
    const released=document.activeElement===root && !reader.get(key(1));
    remove();
    document.dir="ltr";
    return {axis,dir,mode,snapshots,released,keptPan};
  },{axis,dir,mode});
  if (!baseline) {
    for (const sample of obs.snapshots) assert.deepEqual(sample,
      {retained:true,focused:true,draft:true,visible:true},JSON.stringify(obs));
    assert(obs.released && obs.keptPan,JSON.stringify(obs));
  }
  return obs;
}

// Drive the real reader's RAF callback at the elapsed times reported by
// onScrollGeometryChange. This measures the path, never display cadence.
async function timeline(page,trace) {
  const samples=await page.evaluate(trace=>{
    const original=window.requestAnimationFrame,cancel=window.cancelAnimationFrame;
    const queue=new Map();
    let n=0;
    window.requestAnimationFrame=fn=>{queue.set(++n,fn);return n};
    window.cancelAnimationFrame=id=>queue.delete(id);
    Object.defineProperty(performance,"now",{configurable:true,value:()=>0});
    const tick=t=>{
      for (const [id,fn] of [...queue]) if (queue.delete(id)) fn(t);
    };
    try {
      return ["vertical","horizontal"].map((axis,i)=>{
        const {reader,pos,remove,root}=strip(axis,"geometry");
        reader.scrollTo(key(5),"center",{animated:true});
        const offsets=trace.filter(s=>s[0]===i).map(([,t,y])=>{
          tick(t);
          return [pos(),y];
        });
        tick(1100);
        const settled=pos();
        const stopped=[];
        for (const type of ["wheel","pointerdown","keydown","jump","update","destroy"]) {
          reader.scrollTo(key(0),"start");
          reader.scrollTo(key(5),"center",{animated:true});
          tick(60);
          const moving=pos()>0 && pos()<260;
          if (type==="jump") reader.scrollTo(key(15),"end");
          else if (type==="update") reader.update([reader.itemAt(0)]);
          else if (type==="destroy") reader.destroy();
          else root.dispatchEvent(new Event(type));
          const immediate=pos();
          tick(1100);
          stopped.push(moving && pos()===immediate && !queue.size);
          if (type==="update") reader.update(Array.from({length:16},(_,i)=>({id:key(i),size:[48,72,56,80][i%4]})));
        }
        remove();
        return {offsets,settled,stopped};
      });
    } finally {
      delete performance.now;
      window.requestAnimationFrame=original;
      window.cancelAnimationFrame=cancel;
    }
  },trace);
  return samples.map(({offsets,settled,stopped})=>{
    assert(offsets.length>5 && offsets.at(-1)[1]===260);
    assert.equal(settled,260);
    assert.deepEqual(stopped,Array(6).fill(true));
    const max=Math.max(...offsets.map(([a,b])=>Math.abs(a-b)));
    assert(max<10,"animation deviation "+max);
    return {count:offsets.length,max,settled,stopped:stopped.length};
  });
}

async function paint(page,theme) {
  const ref=await reference(theme);
  assert(ref.keyWindow && ref.scale===2 && !ref.reduceMotion);
  if (theme==="dark") await page.emulateMedia({reducedMotion:"no-preference"});
  const path=await timeline(page,ref.axisTimeOffset);
  if (theme==="dark") await page.emulateMedia({reducedMotion:"reduce"});
  await page.evaluate(()=>{
    window.panels=["vertical","horizontal"].map(axis=>strip(axis,"paint"));
    hits.length=0;
  });
  const stages=[];
  for (const [name,id,anchor] of [["first",0,"start"],["animated",5,"center"],["end",15,"end"],
    ["start",10,"start"],["nearest",8,"nearest"],["missing",99,"nearest"],["restored",0,"start"]]) {
    const result=await page.evaluate(({name,id,anchor})=>panels.map(({reader,pos})=>[
      reader.scrollTo(key(id),anchor,{animated:name==="animated"}),pos()
    ]),{name,id,anchor});
    for (const [found,pos] of result) {
      assert.equal(found,name!=="missing");
      if (name==="animated") assert.equal(pos,theme==="light"?0:260);
    }
    if (name==="animated") await page.waitForFunction(()=>panels.every(p=>p.pos()===260));
    const [actual,expected]=await Promise.all([page.screenshot().then(raw),raw(join(native,theme+"-"+name+".png"))]);
    assert.equal(actual.info.width,expected.info.width);
    assert.equal(actual.info.height,expected.info.height);
    let max=0,different=0;
    for (let i=0;i<actual.data.length;i++) {
      const d=Math.abs(actual.data[i]-expected.data[i]);
      max=Math.max(max,d);
      if (d) different++;
    }
    assert(max<=1,name+" image error "+max+", "+different+" channel differences");
    for (const [x,y] of [[48,116],[220,48]]) {
      if (theme==="dark") await page.touchscreen.tap(x,y);
      else await page.mouse.click(x,y);
    }
    stages.push({name,max,different});
  }
  const hits=await page.evaluate(()=>{panels.forEach(p=>p.remove());return window.hits});
  assert.deepEqual(hits,ref.hits);
  assert.equal(hits.length,14);
  return {path,stages,hits};
}

async function fields(page,axis) {
  const ref=await reference(axis);
  await page.evaluate(axis=>{window.editor=strip(axis,"edit")},axis);
  for (const s of ref.states) {
    if (s.step==="focus-first") await page.getByRole("textbox",{name:"Name"}).focus();
    else if (s.step!=="initial") await page.keyboard.press({
      "type-first":"a",tab:"Tab","type-second":"b",backtab:"Shift+Tab"
    }[s.step]);
    const observed=await page.getByRole("textbox").evaluateAll(nodes=>({
      appFocus:nodes.indexOf(document.activeElement),controls:nodes.map(n=>{
        const b=n.getBoundingClientRect();
        return {name:n.ariaLabel,bounds:[b.x,b.y,b.width,b.height],enabled:!n.disabled,
          focused:n===document.activeElement,value:n.value};
      })
    }));
    const controls=s.controls.map(({role,...control})=>{assert.equal(role,"AXTextField");return control});
    assert.deepEqual(observed,{appFocus:s.appFocus,controls},axis+" "+s.step+" "+JSON.stringify(observed));
  }
  await page.evaluate(()=>editor.remove());
  return ref.states.length;
}

// Independently accumulate all track starts, then compare the browser's
// mounted cells and both pinned edges at slivers, gaps and distant IDs.
async function pinned(page,axis,dir) {
  const data=await page.evaluate(({axis,dir})=>{
    document.dir=dir;
    const h=axis==="horizontal",rtl=h && dir==="rtl";
    function bar(edge,size) {
      const node=document.body.appendChild(document.createElement("aside"));
      node.style.cssText="position:absolute;z-index:1;pointer-events:none;"+
        (h?"inset-inline-start:"+edge+"px;top:0;width:"+size+"px;height:96px":
          "inset-inline-start:0;top:"+edge+"px;height:"+size+"px;width:96px");
      return node;
    }
    const startBar=bar(0,32),endBar=bar(196,44);
    const {reader,items,root,reads,pos,remove}=strip(axis,"geometry",10000,{startBar,endBar,paddingStart:12,paddingEnd:8});
    let head=44,checks=0,maxMounted=0;
    const tracks=items.map(({size})=>{
      const result={start:head,end:head+size};
      head+=size+8;
      return result;
    });
    const fail=message=>{throw new Error(axis+" "+dir+" "+message+" at "+pos())};
    const box=node=>{
      const b=node.getBoundingClientRect();
      return h ? (rtl?[innerWidth-b.right,innerWidth-b.left]:[b.left,b.right]) : [b.top,b.bottom];
    };
    function check() {
      const p=pos(),indices=[];
      for (let i=0;i<tracks.length;i++) if (tracks[i].start<p+240 && tracks[i].end>p) indices.push(i);
      const {start,end}=reader.visibleRange;
      if (indices[0]!==start || indices.at(-1)!==end-1 || root.firstChild.childElementCount!==indices.length)
        fail("incorrect mounted range");
      for (const i of indices) {
        const [a,b]=box(reader.get(key(i)));
        if (a!==tracks[i].start-p || b!==tracks[i].end-p) fail("incorrect box");
        checks++;
      }
      maxMounted=Math.max(maxMounted,indices.length);
    }
    for (const p of [0,43,44,91,92,99,100,101,127,180,224,232,288,49811]) {
      if (h) root.scrollLeft=rtl?-p:p;
      else root.scrollTop=p;
      reader.refresh();
      check();
    }
    const first=box(startBar)[1],last=box(endBar)[0];
    for (const id of [11,7009,384,9990]) {
      for (const anchor of ["start","center","end","nearest"]) {
        if (!reader.scrollTo(key(id),anchor)) fail("missing key");
        check();
        const [a,b]=box(reader.get(key(id)));
        if (a<first || b>last || (anchor==="start" && a!==first) ||
            (anchor==="end" && b!==last) ||
            (anchor==="center" && a+b!==first+last)) fail("pinned bar overlap");
      }
    }
    if (reads()!==10000) fail("item sizes read during scrolling");
    const before=reader.get(key(9990)),old=pos();
    let invalid=0;
    for (const size of [0,-1,NaN,Infinity]) {
      try {reader.update([{id:key(1),size}])} catch (e) {if(e instanceof RangeError) invalid++}
    }
    if (invalid!==4 || reader.count!==10000 || before!==reader.get(key(9990)) || pos()!==old)
      fail("invalid update mutated the reader");
    reader.scrollTo(key(177),"start");
    if (h) root.scrollLeft+=rtl?-13:13;
    else root.scrollTop+=13;
    reader.refresh();
    const previous=box(reader.get(key(177)));
    const next=items.map((row,i)=>i<177?{...row,size:row.size+16}:row);
    next.unshift({id:"inserted",size:100});
    reader.update(next);
    if (box(reader.get(key(177)))[0]!==previous[0]) fail("leading key moved");
    root.hidden=true;
    reader.refresh();
    reader.scrollTo(key(500),"end");
    reader.scrollTo(key(201),"center");
    root.hidden=false;
    reader.refresh();
    const [a,b]=box(reader.get(key(201)));
    if (a+b!==first+last) fail("last hidden request lost");
    reader.update([]);
    if (reader.count || root.firstChild.childElementCount || reader.scrollTo(key(3))) fail("empty reader");
    remove();
    startBar.remove();endBar.remove();
    document.dir="ltr";
    return {axis,dir,checks,maxMounted,invalid};
  },{axis,dir});
  return data;
}

async function pages(page,axis) {
  await page.evaluate(axis=>{
    window.list=strip(axis,"picker");
    list.root.focus();
  },axis);
  const steps=[];
  for (const [command,index] of [["PageDown",3],["PageDown",6],["PageUp",3],["End",15],["Home",0]]) {
    await page.keyboard.press(command);
    const result=await page.getByRole("listbox").evaluate((root,index)=>{
      const {reader,owner}=list;
      const node=reader.get(key(index));
      return !!node && document.activeElement===root && owner.selection===key(index) &&
        root.getAttribute("aria-activedescendant")===node.id && node.ariaSelected==="true" &&
        +node.ariaPosInSet===index+1 && node.ariaSetSize==="16";
    },index);
    assert(result,axis+" "+command+" "+index);
    steps.push(index);
  }
  await page.evaluate(()=>list.remove());
  return steps;
}

const results=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const report={browser:engine.name(),version:browser.version(),edits:[]};
    for (const theme of baseline?["light"]:["light","dark"]) {
      const page=await browser.newPage({viewport:{width:344,height:240},deviceScaleFactor:2,
        colorScheme:theme,hasTouch:theme==="dark",reducedMotion:theme==="dark"?"reduce":"no-preference"});
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await install(page);
      if (theme==="light") for (const axis of axes) {
        for (const dir of ["ltr","rtl"]) for (const mode of baseline?["fixed"]:["fixed","variable"])
          report.edits.push(await move(page,axis,dir,mode));
      }
      if (!baseline) {
        report[theme]=await paint(page,theme);
        if (theme==="light") {
          report.pinned=[];
          for (const axis of axes) {
            report[axis]=await fields(page,axis);
            report[axis+"Pages"]=await pages(page,axis);
            for (const dir of ["ltr","rtl"]) report.pinned.push(await pinned(page,axis,dir));
          }
        }
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
    results.push(report);
  } finally {await browser.close()}
}
console.log(JSON.stringify(results,null,2));
