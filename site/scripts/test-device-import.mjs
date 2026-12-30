// Never use a system camera. Chromium runs in an isolated context with either
// zero fake devices or one generated Y4M file, checked before any media request.
import assert from "node:assert/strict";
import {mkdtemp,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";

const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const root=join(folder,versions[0]);
const files=new Set(await readdir(root));
const origin="http://127.0.0.1";
const html=`<!doctype html><link rel="stylesheet" href="/commands.css">
<main><nav></nav><video width="160" height="120" muted playsinline></video>
<canvas width="160" height="120" aria-label="Imported picture"></canvas><output>Empty</output></main>`;

function generateMovie() {
  const frames=[Buffer.from("YUV4MPEG2 W160 H120 F15:1 Ip A1:1 C420\n")];
  for (let i=0;i<30;i++) {
    const y=Buffer.alloc(160*120,16);
    for (let row=0;row<120;row++) {
      if (row<96) [16,80,160,235].forEach((v,k)=>y.fill(v,row*160+k*40,row*160+k*40+40));
      else y.fill(235,row*160+i*5,row*160+i*5+10);
    }
    frames.push(Buffer.from("FRAME\n"),y,Buffer.alloc(160*120/2,128));
  }
  return Buffer.concat(frames);
}

async function mount(filename) {
  const api=await import("/index.mjs");
  if ("importFromDevices" in api) throw Error("Camera policy belongs to the host");
  const {mountImport}=await import("/fixture.mjs");
  const app=mountImport(document.querySelector("main"),api);
  const [opener]=app.commands.triggers;
  const permission=await navigator.permissions.query({name:"camera"});
  const tracks=[];
  let hold,release,requests=0,denials=0;
  const video=document.querySelector("video");
  const camera={
    async open() {
      requests++;
      let stream;
      try {
        stream=await navigator.mediaDevices.getUserMedia({
          video:{deviceId:{exact:camera.id},width:{exact:160},height:{exact:120}},audio:false,
        });
      } catch(error) {
        if (error.name==="NotAllowedError") denials++;
        throw error;
      }
      tracks.push(...stream.getTracks());
      // Keep the native result outside the host to force a late resolution.
      // The host can only release these tracks once the promise resolves.
      if (hold) {
        hold=false;
        await new Promise(done=>{release=done});
      }
      return stream;
    },
  };
  function connect(value) {app.connect(value)}
  async function refresh() {
    const devices=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==="videoinput");
    if (filename && permission.state==="granted") {
      if (devices.length!==1 || devices[0].label!==filename || !devices[0].deviceId)
        throw Error("Synthetic camera is missing");
      camera.id=devices[0].deviceId;
      connect(camera);
    } else connect(null);
    return devices.length;
  }
  const revoke=()=>{if (permission.state!=="granted") connect(null)};
  permission.addEventListener("change",revoke);
  const read=()=>{
    const active=document.activeElement;
    return {
      permission:permission.state,
      commands:["photo","save","cancel"].filter(id=>app.commands.enabled(id)),
      action:document.querySelector("output").textContent,imports:app.imports,
      focus:active===opener?"Capture":active.getAttribute("aria-label")??active.localName,
      expanded:opener.getAttribute("aria-expanded")==="true",requests,denials,
      attached:!!video.srcObject,held:!!release,
      previewTrack:tracks.indexOf(video.srcObject?.getVideoTracks()[0]),
      tracks:tracks.map(t=>[t.kind,t.readyState]),
    };
  };
  window.study={
    read,refresh,
    disconnect:()=>connect(null),
    disconnectOnFocus:()=>opener.addEventListener("focus",()=>connect(null),{once:true}),
    reconnectOnFocus:()=>opener.addEventListener("focus",()=>{
      connect(null);
      connect(camera);
    },{once:true}),
    delay:()=>{hold=true},
    release:()=>{release();release=null},
    deny:async()=>{
      try {const s=await camera.open();s.getTracks().forEach(t=>t.stop());return "unexpected"}
      catch(error) {return error.name}
    },
    async preview() {
      const track=video.srcObject.getVideoTracks()[0];
      const {width,height,frameRate,deviceId}=track.getSettings();
      const canvas=document.createElement("canvas");
      canvas.width=width;canvas.height=height;
      const ctx=canvas.getContext("2d",{willReadFrequently:true});
      const positions=new Set();
      for (let i=0;i<4;i++) {
        await new Promise(resolve=>video.requestVideoFrameCallback(resolve));
        ctx.drawImage(video,0,0);
        const row=ctx.getImageData(0,110,width,1).data;
        positions.add(row.findIndex((v,k)=>k%4===0 && v>200));
      }
      return {width,height,frameRate,moving:positions.size>1 && !positions.has(-1),
        source:track.label===filename && deviceId===camera.id};
    },
    image() {
      const canvas=document.querySelector("canvas");
      return [20,60,100,140].map(x=>[...canvas.getContext("2d").getImageData(x,50,1,1).data]);
    },
    destroy() {
      permission.removeEventListener("change",revoke);
      app.destroy();
    },
  };
  opener.focus();
}

const directory=await mkdtemp(join(tmpdir(),"glassloom-video-"));
const movie=join(directory,"test-pattern.y4m");
const report={package:versions[0],cases:[]};
try {
  await writeFile(movie,generateMovie());
  for (const present of [false,true]) {
    const args=["--enable-automation",...(present?
      ["--use-fake-device-for-media-stream","--use-file-for-fake-video-capture="+movie]:
      ["--use-fake-device-for-media-stream=device-count=0"])];
    const browser=await chromium.launch({channel:"chromium",args});
    try {
      report.browser=browser.version();
      const session=await browser.newBrowserCDPSession();
      const launch=await session.send("Browser.getBrowserCommandLine");
      for (const arg of args) assert(launch.arguments.includes(arg));
      const context=await browser.newContext({serviceWorkers:"block"});
      const page=await context.newPage();
      const client=await context.newCDPSession(page);
      const {targetInfo}=await client.send("Target.getTargetInfo");
      assert(targetInfo.browserContextId);
      const set=setting=>session.send("Browser.setPermission",{permission:{name:"camera"},
        setting,origin,browserContextId:targetInfo.browserContextId});
      await page.route("**/*",route=>{
        const url=new URL(route.request().url());
        if (url.origin!==origin) return route.abort();
        const file=url.pathname.slice(1);
        if (!file) return route.fulfill({body:html,contentType:"text/html"});
        if (file==="fixture.mjs") return route.fulfill({
          path:fileURLToPath(new URL("./device-import-fixture.mjs",import.meta.url)),contentType:"text/javascript"});
        if (!files.has(file)) return route.abort();
        return route.fulfill({path:join(root,file),contentType:file.endsWith(".mjs")?"text/javascript":"text/css"});
      });
      await page.goto(origin);
      await page.evaluate(mount,present?movie:null);
      await exercise(page,present,set,movie);
      assert.deepEqual(await page.pageErrors(),[]);
      await context.close();
    } finally {await browser.close()}
  }
} finally {await rm(movie);await rm(directory,{recursive:true})}
console.log(JSON.stringify(report,null,2));

async function exercise(page,present,set,movie) {
  const call=method=>page.evaluate(method=>window.study[method](),method);
  const key=name=>page.keyboard.press(name);
  const opener=page.getByRole("button",{name:"Capture"});
  const until=target=>page.waitForFunction(target=>{
    const row=window.study.read();
    return Object.entries(target).every(([k,v])=>row[k]===v);
  },target,{timeout:15000});
  const grant=async()=>{
    await set("granted");
    await until({permission:"granted"});
    assert.equal(await call("refresh"),Number(present));
  };
  const snapshot=async(name,commands,imports,active=0)=>{
    const row=await call("read");
    assert.deepEqual(row.commands,commands,name);
    assert.equal(row.imports,imports,name);
    assert.equal(row.focus,"Capture",name);
    assert.equal(row.expanded,false,name);
    assert(row.tracks.every(([kind])=>kind==="video"));
    assert.equal(row.tracks.filter(([,s])=>s==="live").length,active,name);
    assert.equal(row.attached,commands.includes("save"),name);
    assert.equal(row.previewTrack,row.attached?row.tracks.length-1:-1,name);
    report.cases.push({name,...row});
  };
  const open=async enabled=>{
    await key("Enter");
    assert.equal(await page.getByRole("menu",{name:"Capture"}).isVisible(),true);
    const entries=await page.getByRole("menuitem").evaluateAll(els=>
      els.map(el=>[el.getAttribute("aria-label"),!el.disabled]));
    assert.deepEqual(entries,["Take Photo","Use Photo","Cancel"].map(label=>[label,enabled.includes(label)]));
    await key("ArrowDown");
    assert.equal((await call("read")).focus,enabled[0]??"Capture");
  };
  const take=async()=>{
    await key("ArrowDown");
    assert.equal((await call("read")).focus,"Take Photo");
    await key("Enter");
    await until({action:"Preview"});
  };
  const denied=async()=>{
    await set("denied");
    await until({permission:"denied",attached:false});
    assert.equal(await call("deny"),"NotAllowedError");
  };
  await grant();
  if (!present) {
    await open([]);
    await key("Escape");
    await snapshot("No camera",[],0);
    assert.equal((await call("read")).requests,0);
    await call("destroy");
    return;
  }

  await denied();
  await open([]);
  await key("Escape");
  await snapshot("Permission denied",[],0);
  await grant();
  await open(["Take Photo"]);
  await call("disconnectOnFocus");
  await key("Enter");
  await snapshot("Lost on focus return",[],0);
  assert.equal((await call("read")).requests,1);

  await call("refresh");
  await open(["Take Photo"]);
  await call("reconnectOnFocus");
  await key("Enter");
  assert.equal((await call("read")).requests,1,"A reconnected camera needs a fresh command");
  await snapshot("Reconnected on focus return",["photo"],0);
  await take();
  report.video=await call("preview");
  assert.deepEqual(report.video,{width:160,height:120,frameRate:15,moving:true,source:true});
  await snapshot("Preview after grant",["save","cancel"],0,1);
  await open(["Use Photo","Cancel"]);
  await key("Enter");
  await snapshot("Imported by keyboard",["photo"],1);
  const expected=[0,75,168,255];
  const pixels=await call("image");
  for (const [i,pixel] of pixels.entries()) {
    assert.equal(pixel[3],255);
    assert(pixel.slice(0,3).every(v=>Math.abs(v-expected[i])<=3),JSON.stringify(pixels));
  }
  report.importedPixels=pixels;

  await opener.click();
  await page.getByRole("menuitem",{name:"Take Photo"}).click();
  await until({action:"Preview"});
  await opener.click();
  await page.getByRole("menuitem",{name:"Cancel"}).click();
  await snapshot("Cancelled by pointer",["photo"],1);
  await take();
  await open(["Use Photo","Cancel"]);
  await denied();
  await snapshot("Revoked with menu open",[],1);
  await grant();
  await take();
  await call("disconnect");
  await snapshot("Source removed during preview",[],1);

  const pending=async()=>{
    await call("delay");
    await key("ArrowDown"); await key("Enter");
    await until({held:true});
  };
  await call("refresh");
  await pending();
  await call("disconnect");
  await call("release");
  await snapshot("Source removed during acquisition",[],1);
  await call("refresh");
  await pending();
  await open(["Cancel"]);
  await key("Enter");
  await snapshot("Cancelled during acquisition",["photo"],1,1);
  await take();
  await call("release");
  await snapshot("Old result after retry",["save","cancel"],1,1);
  assert.deepEqual(await call("image"),pixels);
  await opener.click();
  await page.getByRole("menuitem",{name:"Use Photo"}).click();
  await snapshot("Imported by pointer",["photo"],2);
  assert.deepEqual(await call("image"),pixels);

  await pending();
  await denied();
  await call("release");
  await snapshot("Revoked during acquisition",[],2);
  await grant();

  await pending();
  await call("destroy");
  await call("release");
  const final=await call("read");
  assert.equal(await opener.count(),0);
  assert.deepEqual(final.commands,[]);
  assert.equal(final.imports,2);
  assert.equal(final.attached,false);
  assert.equal(final.denials,3);
  assert.equal(final.requests,12);
  assert.equal(final.tracks.length,9);
  assert(final.tracks.every(([kind,state])=>kind==="video" && state==="ended"));
  report.cases.push({name:"Unmount during acquisition",...final});

  // Record at pagehide, before the browser releases the document and tracks.
  // A destination page can then check what the application itself released.
  for (const wait of [false,true]) {
    await page.goto(origin+"/?capture");
    await page.evaluate(mount,movie);
    await grant();
    if (wait) await pending();
    else await take();
    await open(wait?["Cancel"]:["Use Photo","Cancel"]);
    await page.evaluate(wait=>{
      // Complete any test-owned request as the page departs. The application
      // should reject the late stream before the final listener runs.
      if (wait) window.addEventListener("pagehide",()=>study.release(),{once:true});
      window.addEventListener("pagehide",event=>{
        sessionStorage.setItem("departure",JSON.stringify({trusted:event.isTrusted,...study.read()}));
      },{once:true});
    },wait);
    await page.goto(origin+"/?result");
    const row=await page.evaluate(()=>{
      const saved=sessionStorage.getItem("departure");
      sessionStorage.removeItem("departure");
      return JSON.parse(saved);
    });
    const name=wait?"Navigation during acquisition":"Navigation during preview";
    assert.deepEqual(row.commands,["photo"],name);
    assert.equal(row.trusted,true,name);
    assert.equal(row.action,"Cancelled",name);
    assert.equal(row.attached,false,name);
    assert.equal(row.expanded,false,name);
    assert.notEqual(row.focus,"Capture",name);
    assert.equal(row.held,false,name);
    assert.equal(row.imports,0,name);
    assert.deepEqual(row.tracks,[["video","ended"]],name);
    report.cases.push({name,...row});
  }
}
