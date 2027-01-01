// Run against the example's bundled npm consumer. Browser touch input in
// Chromium, real taps and mouse drags in WebKit and Firefox.
import {chromium,firefox,webkit} from "playwright";
import assert from "node:assert/strict";
import sharp from "sharp";

const base = process.argv[2] ?? "http://127.0.0.1:5173/";
const painted = page=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));

// A contrast fill can cover GPU text even when the accessible label is
// correct. Sample only the center of each slot to exclude both outlines.
async function visibleInk(page) {
  await painted(page);
  const frame=sharp(await page.screenshot({scale:"css"}));
  const slots=page.locator("#apps button, section:visible [role=radio]");
  for (const slot of await slots.all()) {
    const {x,y,width,height}=await slot.boundingBox();
    const pixels=await frame.clone().extract({
      left:Math.ceil(x+width*.2),top:Math.ceil(y+height*.25),
      width:Math.floor(width*.6),height:Math.floor(height*.5)
    }).greyscale().raw().toBuffer();
    assert.ok(pixels.filter(value=>value>170).length>=24,"Dim or obscured "+await slot.textContent());
  }
}

// The caption moves across the photo as the viewport changes. Check the
// brightest pixel behind its white text, without counting the text shadow.
async function captions(page) {
  let minimum=Infinity;
  for (const [width,height] of [[390,844],[844,390],[1024,768],[1280,1000]]) {
    await page.setViewportSize({width,height});
    for (const app of ["pdf","resume","img"]) {
      await page.evaluate(app=>location.hash="cloak"+app,app);
      await page.waitForFunction(app=>document.getElementById(app).ariaSelected==="true",app);
      const caption=page.locator("figcaption:visible");
      await caption.scrollIntoViewIfNeeded();
      await painted(page);
      const ratio=await caption.evaluate(el=>{
        const art=document.getElementById("art"), box=art.getBoundingClientRect(), r=el.getBoundingClientRect();
        if (!el.textContent || getComputedStyle(el).color!=="rgb(255, 255, 255)" ||
            r.top<box.top || r.bottom>box.bottom) return 0;
        const x=art.width/box.width, y=art.height/box.height;
        const {data}=art.getContext("2d").getImageData((r.left-box.left)*x,(r.top-box.top)*y,r.width*x,r.height*y);
        const channel=v=>v<=10 ? v/3294.6 : ((v/255+.055)/1.055)**2.4;
        let peak=0;
        for (let i=0;i<data.length;i+=4)
          peak=Math.max(peak,.2126*channel(data[i])+.7152*channel(data[i+1])+.0722*channel(data[i+2]));
        return 1.05/(peak+.05);
      });
      assert.ok(ratio>=4.5,[app,width,height,"caption contrast",ratio].join(" "));
      minimum=Math.min(minimum,ratio);
    }
  }
  return minimum;
}

async function layouts(page) {
  for (const dir of ["ltr","rtl"]) for (const width of [320,390,820,1280]) {
    await page.setViewportSize({width,height:844});
    for (const zoom of ["normal","text","panel"]) {
      await page.evaluate(({dir,zoom})=>{
        document.body.dir=dir;
        document.documentElement.style.fontSize=zoom==="text" ? "200%" : "";
        document.body.style.zoom=zoom==="panel" ? "2" : "";
      },{dir,zoom});
      for (const app of ["img","resume","pdf"]) {
        await page.evaluate(app=>location.hash="cloak"+app,app);
        await page.waitForFunction(app=>document.getElementById(app).ariaSelected==="true",app);
        await painted(page);
        const errors=await page.evaluate(()=>{
          const problems=[];
          if (document.documentElement.scrollWidth>innerWidth+1) problems.push("horizontal scroll");
          for (const el of document.querySelectorAll("button,input,.paper article")) {
            if (!el.getClientRects().length) continue;
            const box=el.getBoundingClientRect();
            const clipped=el.scrollWidth>el.clientWidth+1 || el.scrollHeight>el.clientHeight+1;
            const missed=box.width<44 || box.height<44 || box.left<-.1 || box.right>innerWidth+.1;
            if (el.matches("article") ? clipped : missed || (el.matches("button") && clipped))
              problems.push(el.id || el.textContent);
          }
          return problems;
        });
        assert.deepEqual(errors,[],[dir,width,zoom,app,errors].join(" "));
      }
    }
  }
}

for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    for (const [width,renderer] of [[390,"webgl"],[820,"opaque"]]) {
      const page = await browser.newPage({hasTouch:true,viewport:{width,height:width===390 ? 844 : 1180},
        reducedMotion:renderer==="opaque" ? "reduce" : "no-preference"});
      const errors = [];
      page.on("pageerror",e=>errors.push(e.message));
      page.setDefaultTimeout(10000);
      await page.goto(base+"?renderer="+renderer);
      await page.waitForFunction(()=>document.body.dataset.renderer);
      const ui = page.locator.bind(page);
      const touch = engine===chromium && await page.context().newCDPSession(page);
      const center = async el=>{
        const {x,y,width,height} = await el.boundingBox();
        assert.ok(width>=44 && height>=44);
        return {x:x+width/2,y:y+height/2};
      };
      async function hold(from,to,check,cancel=false) {
        await from.scrollIntoViewIfNeeded();
        const a = await center(from), b = typeof to==="number" ? {...a,x:a.x+to} : await center(to);
        const send = (type,pt)=>touch.send("Input.dispatchTouchEvent",{type,touchPoints:pt ? [pt] : []});
        if (touch) await send("touchStart",a);
        else { await page.mouse.move(a.x,a.y); await page.mouse.down(); }
        await page.waitForTimeout(550);
        await check?.();
        for (let i=1;i<=8;i++) {
          const point = {x:a.x+(b.x-a.x)*i/8,y:a.y+(b.y-a.y)*i/8};
          if (touch) await send("touchMove",point);
          else await page.mouse.move(point.x,point.y);
        }
        await check?.();
        if (touch) await send(cancel ? "touchCancel" : "touchEnd");
        else await page.mouse.up();
      }
      const selected = async el=>assert.equal(await el.getAttribute("aria-selected"),"true");
      const check = async el=>assert.equal(await el.getAttribute("aria-checked"),"true");
      const tabs = ui("#apps button"), radios = ui("section:visible [role=radio]");
      const first = radios.first(), last = radios.last();
      async function pick() {
        await check(first);
        if (touch) { await hold(first,last,()=>check(first),true); await check(first); }
        await hold(first,last,()=>check(first));
        await check(last);
        await hold(last,first,()=>check(last));
        await check(first);
        await radios.nth(1).tap();
        await check(radios.nth(1));
      }
      await pick();
      await ui("#first").tap();
      assert.ok(await ui("#first").isDisabled());
      assert.equal(await ui("#pages figcaption").textContent(),"Page 1 of 3");
      const essay = ui("#essay").locator("..");
      const unturned = async()=>assert.equal(await essay.getAttribute("data-turns"),null);
      await hold(ui("#rotate"),ui("#first"),unturned);
      await unturned();
      await hold(ui("#rotate"),ui("#rotate"),unturned);
      assert.equal(await essay.getAttribute("data-turns"),"1");
      await hold(tabs.first(),tabs.last(),()=>selected(tabs.first()));
      await selected(tabs.last());
      await pick();
      await ui("#name").fill("Avery Lee");
      await page.keyboard.press("Tab");
      assert.equal(await ui("#cv h2").textContent(),"Avery Lee");
      await ui("#img").tap();
      await pick();
      assert.ok(await ui("#crop").evaluate(el=>el.width===el.height));
      await ui("#mono").tap();
      assert.ok(await ui("#mono").isChecked());
      await ui("#light").focus();
      await page.keyboard.press("ArrowRight");
      assert.equal(await ui("output").textContent(),"101%");
      await hold(ui("#light"),90);
      assert.ok(Number(await ui("#light").inputValue())>120);
      await hold(ui("#mono"),-25,async()=>assert.ok(await ui("#mono").isChecked()));
      assert.ok(!await ui("#mono").isChecked());
      await ui("#mono").tap();
      await ui("#reset").tap();
      assert.equal(await ui("#light").inputValue(),"100");
      assert.ok(!await ui("#mono").isChecked());
      await ui("#resume").tap();
      assert.equal(await ui("#name").inputValue(),"Avery Lee");
      await ui("#reset").tap();
      assert.equal(await ui("#name").inputValue(),"");
      assert.equal(await page.evaluate(()=>document.activeElement.id),"reset");
      await hold(tabs.last(),tabs.first(),()=>selected(tabs.last()));
      await selected(tabs.first());
      assert.equal(await essay.getAttribute("data-turns"),"1");
      await ui("#reset").tap();
      await unturned();
      await check(first);
      if (renderer==="opaque") {
        if (touch) {
          await ui("#resume").tap();
          await page.evaluate(()=>document.body.style.zoom="2");
          await ui("#name").tap();
          await touch.send("Input.imeSetComposition",{text:"りん",selectionStart:2,selectionEnd:2});
          await ui("#reset").tap();
          assert.equal(await ui("#name").inputValue(),"");
        }
        await layouts(page);
      } else {
        await page.emulateMedia({contrast:"more"});
        await visibleInk(page);
        await hold(first,last,()=>visibleInk(page));
        await hold(tabs.first(),tabs.nth(1),()=>visibleInk(page));
        await selected(tabs.nth(1));
        await page.emulateMedia({contrast:"no-preference"});
        console.log(engine.name(),"minimum caption contrast",await captions(page));
        await ui("#img").tap();
        await painted(page);
        // Reproject the selected lens at fractional zoom without a
        // ResizeObserver delivery loop on the derived face in WebKit.
        await ui("#image .copy").evaluate(el=>el.style.zoom="1.25");
        await painted(page);
        const slot=await first.boundingBox(), lens=await ui("#image .gl-selection").boundingBox();
        assert.ok(Math.abs(slot.x-lens.x)<1 && Math.abs(slot.width-lens.width)<1);
      }
      assert.deepEqual(errors,[]);
      const backend = await page.evaluate(()=>document.body.dataset.renderer);
      assert.equal(backend,renderer==="opaque" ? "Opaque" : "WebGL 2");
      console.log(engine.name(),width,backend,"passed");
      await page.close();
    }
  } finally { await browser.close(); }
}
