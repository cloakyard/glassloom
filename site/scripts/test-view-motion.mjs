import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,rm,stat,symlink,writeFile} from "node:fs/promises";
import {basename,join,relative} from "node:path";
import {test} from "node:test";
import {fileURLToPath,pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";
import {renderMotion} from "./view-motion.mjs";

const root=fileURLToPath(new URL("../../",import.meta.url));
const base=join(root,"target","inspect");
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");

async function fixture(dir) {
  const width=320,height=360,scene="player/position",scenario="stretch-return";
  const checkpoints=[{phase:"initial",ms:0,width:37,height:24,center:160,centerY:180,lift:0},
    {phase:"held",ms:38000/60},{phase:"final",ms:2200}];
  const trajectory=Array.from({length:132},(_,i)=>{
    const t=(i+1)*1000/60;
    const face=t<1200 ? 57 : 37;
    return [Math.round(t*1000)/1000,160,180,face,24,1,160,180,face,24,1,0,0,50,0];
  });
  const backgrounds=["light","dark","detail"].map(background=>({background,checkpoints,
    stretchPx:20,overshootPx:2,compressionPx:1,overtravelPx:6,settleMs:472,maxLensErrorPx:0,
    measuredCadence:{p50Ms:17,p95Ms:26}}));
  const artifacts=[];
  const frames=join(dir,"1","matrix");
  await mkdir(frames,{recursive:true});
  for (const [i,{background}] of backgrounds.entries()) for (const [j,{phase}] of checkpoints.entries()) {
    const stage=background+"-"+phase, file=join(frames,stage+".png");
    const png=await sharp({create:{width,height,channels:3,background:{r:40+i*80,g:10+j*90,b:180}}}).png().toBuffer();
    await writeFile(file,png);
    artifacts.push({stage,path:relative(root,file),width,height,sha256:sha(png)});
  }
  return {schema:1,phase:"matrix",scene,scenario,session:basename(dir),generation:1,backend:"WebGL 2",
    settings:{scene,scenario,matrix:true,capture:"frames",adapter:"software",viewport:{width,height},scale:1,hz:60},
    observations:{clock:"virtual",hz:60,trajectory,backgrounds,columns:["ms","center","centerY","width","height",
      "lift","lensX","lensY","lensWidth","lensHeight","lensLift","centerSpeed","widthSpeed","value","pending"]},
    failures:[],status:"passed",artifacts};
}

test("a local matrix becomes one offline motion viewer",async t=>{
  await mkdir(base,{recursive:true});
  const dir=await mkdtemp(join(base,"session-"));
  t.after(()=>rm(dir,{force:true,recursive:true}));
  const report=await fixture(dir), input=join(dir,"report.json"), output=join(dir,"view.html");
  const render=async (data,path=output)=>{
    await writeFile(input,JSON.stringify(data));
    await renderMotion(input,path);
  };
  await t.test("rejects stale, malformed, mixed and redirected inputs",async ()=>{
    for (const edit of [
      r=>{r.phase="preview";},r=>{r.artifacts.pop();},r=>{r.artifacts[0]=r.artifacts[1];},
      r=>{r.artifacts[0].sha256="0".repeat(64);},r=>{r.artifacts[0].width=10;},
      r=>{r.artifacts[0].path="../frame.png";},r=>{r.session="session-other";},
      r=>{r.observations.trajectory[3][0]=100;},r=>{r.observations.trajectory[0][1]="</script>";},
      r=>{r.observations.backgrounds[1].background="light";},r=>{r.observations.columns.reverse();},
      r=>{r.observations.backgrounds[0].settleMs=null;}
    ]) {
      const changed=structuredClone(report);
      edit(changed);
      await assert.rejects(render(changed));
    }
    await assert.rejects(render(report,join(dir,"not-html.json")));
    await assert.rejects(render(report,join(root,"target","outside.html")));
    const alias=join(dir,"alias.json");
    await symlink(input,alias);
    await assert.rejects(renderMotion(alias,output));
    const file=join(root,report.artifacts[0].path);
    const png=await readFile(file);
    await writeFile(join(dir,"redirect.png"),png);
    await rm(file);
    await symlink(join(dir,"redirect.png"),file);
    await assert.rejects(render(report));
    await rm(file);
    await writeFile(file,png);
  });
  const secret='</script><img src="https://example.invalid/private">';
  await render({...report,unrelated:secret});
  await assert.rejects(render(report),{code:"EEXIST"});
  const html=await readFile(output,"utf8");
  assert.equal((await stat(output)).mode&0o777,0o600);
  assert(!html.includes(secret) && !html.includes(report.session) && !html.includes(input));
  const failed=join(dir,"failed.html");
  const ref=report.observations.trajectory[1];
  const changed=[...ref];
  changed[6]+=3;
  const broken=structuredClone(report);
  broken.status="failed";
  broken.failures=[{name:"detail.trajectory",actual:{first:{ms:ref[0],fields:["lensX"],reference:ref,observed:changed}}},
    {name:"detail.settled",actual:false}];
  broken.observations.backgrounds[2].settleMs=null;
  broken.observations.backgrounds[2].measuredCadence={intervals:0,p50Ms:null,p95Ms:null};
  await render(broken,failed);
  const final=join(dir,"final.html");
  await render({...report,settings:{...report.settings,capture:"always"},
    artifacts:report.artifacts.filter(a=>a.stage.endsWith("-final"))},final);
  for (const engine of [chromium,firefox,webkit]) await t.test(engine.name()+" offline",async t=>{
    const browser=await engine.launch();
    t.after(()=>browser.close());
    const page=await browser.newPage({offline:true,viewport:{width:1160,height:960}});
    const requests=[], errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",m=>{if(m.type()==="error") errors.push(m.text());});
    page.on("request",r=>requests.push(r.url()));
    const urls=[output,failed,final].map(file=>pathToFileURL(file).href);
    await page.goto(urls[0]);
    const dimensions=()=>page.evaluate(async ()=>{
      await Promise.all([...document.images].map(img=>img.decode()));
      return [...document.images].map(img=>[img.naturalWidth,img.naturalHeight]);
    });
    assert.deepEqual(await dimensions(),Array(3).fill([320,360]));
    assert.equal(await page.locator("#time").textContent(),"633.333 ms");
    assert.equal(await page.locator("#capture").textContent(),"Capture");
    assert.equal(await page.locator("#face").textContent(),"57 px");
    assert.equal(await page.locator("#metrics tr").count(),3);
    await page.locator("#tick").press("ArrowRight");
    assert.equal(await page.locator("#capture").textContent(),"Nearest capture");
    await page.selectOption("#stage","2");
    assert.equal(await page.locator("#tick").inputValue(),"132");
    const hashes=await page.evaluate(()=>[...document.images].map(i=>i.src.split(",")[1]));
    assert.deepEqual(hashes.map(bytes=>sha(Buffer.from(bytes,"base64"))),
      report.artifacts.filter(a=>a.stage.endsWith("-final")).map(a=>a.sha256));
    await page.selectOption("#metric","4");
    assert.equal(await page.locator("#face").textContent(),"24 px");
    await page.check("#full");
    for (const width of [1160,720,320]) {
      await page.setViewportSize({width,height:820});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await page.goto(urls[1]);
    const detail=page.locator("#metrics tr").last();
    assert.equal(await detail.locator("td").nth(4).textContent(),"Unsettled");
    assert.equal(await detail.locator("td").nth(7).textContent(),"Unavailable");
    assert.equal(await page.locator("#time").textContent(),"33.333 ms");
    await page.locator("#tick").press("End");
    await page.locator("#issues button").click();
    assert.equal(await page.locator("#metric").inputValue(),"1");
    assert.equal(await page.locator("#tick").inputValue(),"2");
    assert.match(await page.locator("#issues").textContent(),/Light 160 → Detail 163/);
    await page.goto(urls[2]);
    await page.locator("#tick").press("Home");
    assert.equal(await page.locator("#capture").textContent(),"Final capture");
    assert.equal(await page.locator("#stage option").count(),1);
    // Firefox does not emit Playwright request events for file navigations.
    assert.equal(page.url(),urls[2]);
    assert.deepEqual(requests.filter(url=>!urls.includes(url)),[]);
    assert.deepEqual(errors,[]);
  });
});
