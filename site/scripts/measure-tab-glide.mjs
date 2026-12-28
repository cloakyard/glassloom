// Compare two extracted Web packages. The isolated probe exposes the private
// glide factory in memory. The touch test imports each normal public entry.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile,readdir} from "node:fs/promises";
import {arch,release} from "node:os";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folders=process.argv.slice(2);
assert.equal(folders.length,2,"Use measure-tab-glide.mjs BEFORE_PACKAGE AFTER_PACKAGE");
const builds=[],files=new Map();
for (const [i,folder] of folders.entries()) {
  const packages=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(packages.length,1,"Expected one module directory in "+folder);
  const [name]=packages;
  builds.push(name);
  for (const file of await readdir(join(folder,name)))
    if (/\.(mjs|css)$/.test(file)) files.set("/"+i+"/"+file,join(folder,name,file));
}
assert.notEqual(builds[0],builds[1],"Use two different builds");
for (const css of ["editor.css","layout.css"])
  assert.deepEqual(await readFile(files.get("/0/"+css)),await readFile(files.get("/1/"+css)),"Expected identical "+css);
const os=process.platform==="darwin" ? "macOS "+execFileSync("sw_vers",["-productVersion"],{encoding:"utf8"}).trim()
  : process.platform+" "+release();
const report={os,arch:arch(),builds,browsers:[]};
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,hasTouch:true,
      isMobile:engine!==firefox,reducedMotion:"no-preference"});
    await page.route("http://localhost/**",async route=>{
      const {pathname,search}=new URL(route.request().url());
      if (pathname==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html>'+
        '<meta name="viewport" content="width=device-width,initial-scale=1">'+
        '<link rel="stylesheet" href="/0/layout.css"><link rel="stylesheet" href="/0/editor.css"><body>'});
      const path=files.get(pathname);
      if (!path) return route.abort();
      if (search==="?probe" && pathname.endsWith("/editor-dock.mjs"))
        return route.fulfill({contentType:"text/javascript",body:await readFile(path,"utf8")+"\nexport {glide};"});
      return route.fulfill({path});
    });
    await page.goto("http://localhost/");
    const result=await page.evaluate(study);
    assert.deepEqual(await page.pageErrors(),[]);
    assert(result.keys[1]<result.keys[0],"Expected fewer keys");
    for (const error of Object.values(result.peak)) assert(error<.1,"Glide drift "+JSON.stringify(result.peak));
    report.browsers.push({engine:engine.name(),version:browser.version(),...result});
  } finally {await browser.close();}
}
console.log(JSON.stringify(report,null,2));

async function study() {
  const builds=[];
  for (const i of [0,1]) {
    const {glide,dockOptions}=await import("/"+i+"/editor-dock.mjs?probe");
    const {createSpring}=await import("/"+i+"/spring.mjs");
    const {mountTabDock}=await import("/"+i+"/index.mjs");
    const marker=document.body.appendChild(document.createElement("i"));
    const spring=createSpring({duration:157.5}),follow=createSpring({duration:215});
    const instant=createSpring({duration:0});
    const make=([from,to,width,next],rate=0,carry=0,curve=spring)=>{
      const speed=rate*curve.omega*(to-from+(next-width)/2);
      return glide(marker,from,to,0,width,next,speed,curve,.16,
        carry ? {wave:follow,velocity:carry*400,distance:35,room:34,resize:5} : undefined);
    };
    if (make([0,.019,81,81]) || make([0,100,81,81],0,0,instant)) throw Error("Unnecessary animation");
    for (const reversalImpulse of [0,1]) dockOptions({spring:{reversalImpulse}});
    for (const spring of [{duration:-1},{tabletSwitchDuration:Infinity},
      ...[-.01,1.01,NaN,Infinity].map(reversalImpulse=>({reversalImpulse}))]) {
      let rejected=false;
      try { dockOptions({spring}); }
      catch (e) { if (!(e instanceof RangeError)) throw e; rejected=true; }
      if (!rejected) throw Error("Accepted invalid spring options");
    }
    builds.push({make,spring,marker,mountTabDock});
  }

  const routes={search:[243,0,49,81],near:[0,66,66,86.5],far:[0,152.5,66,80],wide:[0,66,66,130]};
  const profiles=[],keys=[0,0],examples={};
  for (const [name,route] of Object.entries({...routes,long:[0,810,60,60],resize:[0,45,130,40]}))
    for (const rate of [0,.16,.5,1,2,-1]) profiles.push({name,route,rate});
  for (const distance of [.02,1.99,2,2.01,31.99,32,32.01])
    profiles.push({route:[0,distance,81,81],rate:0});
  for (const carry of [.5,1]) profiles.push({route:[0,110,130,44],rate:.6,carry});
  const peak={center:0,width:0,edge:0,analyticalEdge:0};
  let samples=0;
  for (const {name,route,rate,carry} of profiles) {
    const [from,to,width,next]=route;
    const pair=builds.map(({make,marker},i)=>{
      marker.style.cssText="position:absolute;left:0;top:0;display:block;height:44px;width:"+next+
        "px;transform:translate("+to+"px,0)";
      const motion=make(route,rate,carry);
      const {animation}=motion;
      animation.pause();
      const count=animation.effect.getKeyframes().length;
      keys[i]+=count;
      if (name && !rate) (examples[name]??=[]).push(count);
      return {...motion,marker,duration:animation.effect.getTiming().duration};
    });
    const [{duration}]=pair;
    if (!(duration>0) || duration!==pair[1].duration) throw Error("Changed endpoint time");
    const {spring}=builds[1];
    const travel=to-from+(next-width)/2;
    const launch=!travel ? 0 : (rate<0 ? .16 : Math.min(rate,1))*spring.omega;
    if (!carry && Math.abs(pair[1].speed()-travel*launch)>1e-5) throw Error("Wrong launch speed");
    for (let t=0;t<duration;t+=2) {
      for (const {animation} of pair) animation.currentTime=t;
      if (pair[0].speed()!==pair[1].speed() || pair[0].span?.()!==pair[1].span?.())
        throw Error("Changed analytical spring");
      const [a,b]=pair.map(p=>p.marker.getBoundingClientRect());
      peak.center=Math.max(peak.center,Math.abs(a.left+a.right-b.left-b.right)/2);
      peak.width=Math.max(peak.width,Math.abs(a.width-b.width));
      peak.edge=Math.max(peak.edge,Math.abs(a.left-b.left),Math.abs(a.right-b.right));
      if (!carry) {
        const f=spring.sample(0,1,launch,t).value;
        const left=from+(to-from)*f,right=left+width+(next-width)*f;
        peak.analyticalEdge=Math.max(peak.analyticalEdge,Math.abs(b.left-left),Math.abs(b.right-right));
      }
      samples++;
    }
    for (const {animation} of pair) animation.cancel();
  }

  const clock=performance.now.bind(performance);
  function compare(loops,actions) {
    const batch=action=>{
      const start=clock();
      for (let i=0;i<loops;i++) action(i);
      return Math.round(10000*(clock()-start)/loops)/10;
    };
    actions.forEach(batch);
    const times=[[],[]];
    for (let i=0;i<9;i++)
      for (const k of i%2 ? [1,0] : [0,1]) times[k].push(batch(actions[k]));
    return {loops,medianUs:times.map(values=>[...values].sort((a,b)=>a-b)[4]),batchUs:times};
  }
  const inputs=Object.values(routes);
  const isolated=compare(120,builds.map(({make})=>i=>make(inputs[i%inputs.length]).animation.cancel()));
  for (const {marker} of builds) marker.remove();

  // Drive real mount, hit testing, press, release and one frame of travel.
  // Advance to rest explicitly so every new press starts at its own slot.
  const frames=new Map(),timeline=document.timeline;
  let now=1000,id=0;
  Object.defineProperty(performance,"now",{value:()=>now});
  Object.defineProperty(timeline,"currentTime",{get:()=>now});
  window.requestAnimationFrame=cb=>{frames.set(++id,cb);return id;};
  window.cancelAnimationFrame=n=>frames.delete(n);
  function paint(dt) {
    now+=dt;
    if (document.timeline!==timeline || timeline.currentTime!==now) throw Error("Lost tab timeline");
    for (const [key,cb] of [...frames]) if (frames.delete(key)) cb(now);
  }
  const docks=builds.map(({mountTabDock},k)=>{
    const bar=document.body.appendChild(document.createElement("nav"));
    bar.style.cssText="position:fixed;box-sizing:border-box;padding-inline:4px;--gl-tab-height:44px;left:260px;width:300px;top:"+(28+100*k)+"px";
    const row=bar.appendChild(document.createElement("div"));
    row.dataset.glSection="views";
    row.role="tablist";
    const tabs=["Guide","Route","Saved","Find"].map((label,i)=>{
      const tab=row.appendChild(document.createElement("button"));
      tab.style.flex="0 0 "+(i===3 ? 49 : 81)+"px";
      tab.textContent=label;
      tab.id=label+k;
      tab.setAttribute("role","tab");
      const panel=document.body.appendChild(document.createElement("section"));
      panel.id=tab.id+"-panel";
      tab.setAttribute("aria-controls",panel.id);
      return tab;
    });
    let commits=0;
    const dock=mountTabDock(bar,{selection:tabs[3].id,adaptive:{},onChange:()=>commits++});
    function tap(i) {
      const target=tabs[i%2 ? 3 : 0];
      const before=commits;
      const r=target.getBoundingClientRect(),clientX=r.left+r.width/2,clientY=r.top+r.height/2;
      if (document.elementFromPoint(clientX,clientY)!==target) throw Error("Missed tab");
      function send(type,buttons) {
        const e=new PointerEvent(type,{bubbles:true,pointerType:"touch",pointerId:1,isPrimary:true,
          button:0,buttons,clientX,clientY});
        Object.defineProperty(e,"timeStamp",{value:now});
        target.dispatchEvent(e);
      }
      send("pointerdown",1);
      const [animation]=dock.indicator.getAnimations();
      if (!animation || dock.value===target.id || commits!==before) throw Error("Expected flight before commit");
      animation.pause();
      animation.currentTime=16;
      paint(16);
      const face=dock.indicator.firstElementChild.getBoundingClientRect();
      const gap=Math.abs(face.x+face.width/2-clientX);
      if (!(gap>100 && gap<227)) throw Error("Lost travel");
      now+=50;
      animation.currentTime=66;
      send("pointerup",0);
      animation.onfinish?.();
      paint(2000);
      const rest=dock.indicator.getBoundingClientRect();
      if (dock.value!==target.id || frames.size || commits!==before+1 ||
          Math.abs(rest.left-r.left)>.1 || Math.abs(rest.right-r.right)>.1) throw Error("Unsettled tab");
    }
    return {dock,tap};
  });
  const touch=compare(40,docks.map(d=>d.tap));
  for (const {dock} of docks) dock.destroy();
  return {profiles:profiles.length,samples,keys,examples,peak,isolated,touch};
}
