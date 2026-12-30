// Record activation at the anchor. Native navigation to a second origin is
// exercised separately, so a stale click here cannot escape the fixture.
import assert from "node:assert/strict";

export async function guidePresses(page,touch,before) {
  const first = "/calendar?term=winter#arrival", second = "/calendar?term=spring#departure";
  await page.evaluate(async()=>{
    const {mountGlassButton,setLinkDestination}=await import("/index.mjs");
    const text=document.createElement("a");
    text.id="text";
    text.innerHTML="<span>Calendar guide</span>";
    text.style.cssText="display:inline-flex;margin-top:12px;padding:12px";
    document.body.append(text);
    const glass=mountGlassButton(text);
    const controller=new AbortController();
    const options={signal:controller.signal};
    window.guideTest={
      visits:[],
      update(anchor,url) { setLinkDestination(anchor,url); },
      finish(){controller.abort();glass.destroy();text.remove();delete window.guideTest;}
    };
    for (const anchor of [document.querySelector("#guide"),text]) {
      for (const type of ["click","auxclick"]) anchor.addEventListener(type,event=>{
        event.preventDefault();
        const url=new URL(anchor.href);
        guideTest.visits.push(url.pathname+url.search+url.hash);
      },options);
    }
  });
  const report={};
  for (const id of ["guide","text"]) {
    const link=page.locator("#"+id);
    const route=url=>link.evaluate((a,url)=>guideTest.update(a,url),url);
    const results=report[id]={};
    async function record(label,expected) {
      const seen=await page.evaluate(()=>guideTest.visits.splice(0));
      results[label]=seen;
      if (before) {
        if (["replace","middle","release","tapReplace"].includes(label)) expected=[second];
        if (["restore","middleRestore","target"].includes(label)) expected=[first];
        if (["keyboard","programmatic"].includes(label)) expected=[first,first];
      }
      assert.deepEqual(seen,expected,id+" "+label+" "+seen);
    }
    const position=async()=>{
      const {x,y,width,height}=await link.boundingBox();
      await page.mouse.move(x+width/2,y+height/2);
    };
    for (const [name,urls] of Object.entries({
      replace:[second],restore:[second,first],disable:[null,first],repaint:[first],
      absolute:[new URL(first,page.url()).href],middle:[second],middleRestore:[second,first],
      target:[],release:[second],keyboard:[],programmatic:[]
    })) {
      await route(first);
      await link.focus();
      await position();
      const button=name.startsWith("middle")?"middle":"left";
      await page.mouse.down({button});
      if (name==="replace")
        await page.waitForFunction(id=>Number(document.querySelector("#"+id+" span").style.getPropertyValue("--gl-pressure"))>.9,id);
      if (name==="keyboard") { await link.focus(); await page.keyboard.press("Enter"); }
      if (name==="programmatic") await link.evaluate(a=>a.click());
      if (name==="target") await link.evaluate(a=>{
        const original=a.target;
        a.target="replacement";
        a.target=original;
      });
      if (name==="release") {
        await link.evaluate((a,url)=>a.addEventListener("pointerup",()=>guideTest.update(a,url),{once:true}),second);
      } else if (urls.length) {
        await link.evaluate((a,urls)=>urls.forEach(url=>guideTest.update(a,url)),urls);
      }
      if (name==="replace") {
        const pressure=id=>Number(document.querySelector("#"+id+" span").style.getPropertyValue("--gl-pressure"));
        if (!before) await page.waitForFunction(id=>!document.querySelector("#"+id+" span").style.getPropertyValue("--gl-pressure"),id);
        results.retainedPressure=(await page.evaluate(pressure,id))>.9;
        assert.equal(results.retainedPressure,before);
      }
      await page.mouse.up({button});
      await record(name,["repaint","absolute","keyboard","programmatic"].includes(name)?[first]:[]);
    }
    if (touch) {
      await route(first);
      await link.evaluate((a,url)=>a.addEventListener("pointerdown",()=>guideTest.update(a,url),{once:true}),second);
      await link.tap();
      await record("tapReplace",[]);
    }
    await route(first);
    await link.focus();
    await page.keyboard.down("Enter");
    await route(second);
    for (let i=0;i<3;i++) await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
    await record("heldEnter",[first]);
    await page.keyboard.press("Enter");
    await record("freshEnter",[second]);
    await page.keyboard.press("Space");
    await record("space",[]);
    if (touch) await link.tap();
    else await link.click();
    await record("freshPress",[second]);
    await page.waitForFunction(id=>!document.querySelector("#"+id+" span").style.getPropertyValue("--gl-pressure"),id);
  }
  await page.evaluate(()=>guideTest.finish());
  return report;
}
