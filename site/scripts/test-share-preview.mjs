// Run against an extracted Glassloom Web archive. All adapters are local fakes.
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";

const folder = process.argv[2];
assert(folder,"Supply a Web build folder or extracted glassloom-web package");
const entries = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(entries.length,1);
const root = join(folder,entries[0]);
const css = (await Promise.all(["layout","documents","share"].map(name=>readFile(join(root,name+".css"),"utf8")))).join("\n");
const screens = {iPhone:[402,874,3],iPad:[820,1180,2]};
const cases = [
  ["image","Blue inlet","image"],
  ["icon","West jetty","icon"],
  ["both","Evening on the bay","icon"],
  ["text",null,"text"],
  ["url",null,"url"],
  ["brokenIcon","West jetty","image"],
  ["brokenBoth",null,"text"],
  ["brokenImage",null,"url"],
  ["missing",null,"text"],
  ["denied",null,"text"],
  ["retry",null,"text"],
  ["rtl",null,"text"],
];

async function install(css) {
  const {mountShareLink} = await import("/share.mjs");
  document.head.appendChild(document.createElement("style")).textContent = css;
  const opener = document.querySelector("button"), dialog = document.querySelector("dialog");
  const image = color => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 96;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = color;
    ctx.fillRect(0,0,96,96);
    return canvas.toDataURL();
  };
  const picture = image("#0a75d1"), badge = image("#e33b1c"), broken = "data:image/png;base64,AA==";
  const calls = [], results = [];
  let item;
  const localShare = async data=>{
    calls.push(["share",data]);
    if (window.mode==="denied") throw new DOMException("No access","NotAllowedError");
    if (window.mode==="icon") throw new DOMException("Cancelled","AbortError");
  };
  const copy = async text=>calls.push(["copy",text]);
  Object.defineProperties(navigator,{
    share:{get:()=>mode==="missing" ? undefined : localShare},
    canShare:{value:()=>mode!=="brokenBoth"},
    clipboard:{get:()=>mode==="missing" ? undefined : {writeText:copy}},
  });
  const control = mountShareLink(opener,{dialog,item:()=>item,onResult:value=>results.push(value)});
  // Capture the reveal after the opener runs, before a slow tap round trip
  // or image decode can outlive the dialog animation.
  opener.addEventListener("click",()=>{ window.reveal = dialog.getAnimations().map(a=>a.finished); });
  window.prepare = ([scenario,title])=>{
    window.reveal = null;
    window.mode = scenario;
    document.documentElement.dir = mode==="rtl" ? "rtl" : "ltr";
    document.documentElement.style.fontSize = mode==="rtl" ? "200%" : "";
    calls.length = results.length = 0;
    const url = mode==="url" || mode==="brokenImage";
    const text = mode==="rtl" ? "مسار  الرحلة\nطريق طويل مع محطتين" : "Lagoon";
    item = url ? {url:"https://lagoon.invalid/trips"} : {text};
    if (title) item.title = title;
    const approved = {...item};
    if (["image","both","brokenIcon"].includes(mode)) item.image = picture;
    if (["icon","both"].includes(mode)) item.icon = badge;
    if (["brokenBoth","brokenImage"].includes(mode)) item.image = broken;
    if (["brokenIcon","brokenBoth"].includes(mode)) item.icon = broken;
    return approved;
  };
  window.readback = ()=>({calls,results,busy:control.busy,open:dialog.open,
    privateText:dialog.querySelector(".gl-share-preview").textContent,returned:document.activeElement===opener});
}

async function replay(page,profile,motion) {
  const [scenario,title,kind] = profile;
  const data = await page.evaluate(p=>prepare(p),profile);
  const launch = page.getByRole("button",{name:"Share route"});
  if (motion==="reduce") await launch.press("Enter");
  else await launch.tap();
  const dialog = page.locator("dialog");
  await page.locator('[data-kind="'+kind+'"]').waitFor();
  const card = await dialog.evaluate(async el=>{
    const motion = window.reveal;
    await Promise.all(motion);
    const marker = el.querySelector("[data-kind]");
    if (marker.localName==="img") await marker.decode();
    const details = marker.nextElementSibling;
    const body = details.lastElementChild;
    const card = el.querySelector(".gl-share");
    const buttons = [...el.querySelectorAll("button")];
    const box = marker.getBoundingClientRect();
    return {
      kind:marker.dataset.kind,animated:motion.length>0,focus:card===document.activeElement,
      label:card.getAttribute("aria-label"),hidden:marker.getAttribute("aria-hidden"),side:box.width,
      gap:Math.round(getComputedStyle(details).direction==="rtl"
        ? box.left-details.getBoundingClientRect().right : details.getBoundingClientRect().left-box.right),
      title:details.querySelector("strong")?.textContent ?? null,value:body.innerText,
      disabled:buttons.map(button=>button.disabled),
      actions:buttons.map(button=>button.textContent),
      geometry:buttons.every(button=>button.offsetWidth>=44 && button.offsetHeight>=44 && button.matches(".gl-button")),
      overflow:el.scrollWidth>el.clientWidth+1 || el.getBoundingClientRect().width>innerWidth+1,
    };
  });
  const unavailable = scenario==="missing";
  assert.deepEqual(card,{kind,animated:motion!=="reduce",focus:true,label:"Share route",hidden:"true",side:64,
    gap:16,title:title ?? (data.url ? "lagoon.invalid" : null),
    value:data.text ?? data.url,disabled:[false,unavailable,unavailable || scenario==="brokenBoth"],
    actions:["Cancel","Copy","Choose…"],geometry:true,overflow:false},scenario);
  if (kind==="icon" || kind==="image") {
    const png = await dialog.locator("[data-kind]").screenshot();
    const [r,g,b] = await sharp(png).resize(1,1).removeAlpha().raw().toBuffer();
    assert.equal(kind==="icon" ? r-b>110 : b-r>110,true,scenario+" artwork");
  }
  if (["url","text"].includes(scenario) && await page.evaluate(()=>matchMedia("(prefers-color-scheme: dark)").matches)) {
    const png = await dialog.locator("[data-kind]").screenshot();
    // Measure the visible plate independently of its outer layout slot.
    const {data,info} = await sharp(png).removeAlpha().greyscale().raw().toBuffer({resolveWithObject:true});
    let first = info.width, last = 0;
    for (let i=0; i<data.length; ++i) if (data[i]>210) {
      const x = i % info.width;
      first = Math.min(x,first);
      last = Math.max(x,last);
    }
    const edge = 64*(last-first+1)/info.width;
    assert(Math.abs(edge-(kind==="url" ? 58 : 64))<=1,scenario+" white plate "+edge);
  }
  const choose = ["icon","denied","retry"].includes(scenario);
  const copy = scenario==="rtl" || scenario==="url";
  const calls = choose ? [["share",data]] : copy ? [["copy",data.text ?? data.url]] : [];
  const result = scenario==="denied" ? "Failed" : scenario==="retry" ? "HandedOff" : copy ? "Copied" : "Cancelled";
  const target = dialog.getByRole("button",{name:choose ? "Choose…" : copy ? "Copy" : "Cancel"});
  if (motion==="reduce") await target.press("Enter");
  else if (scenario==="text") await page.keyboard.press("Escape");
  else await target.tap();
  await page.waitForFunction(()=>readback().results.length===1);
  assert.deepEqual(await page.evaluate(()=>readback()),{calls,results:[result],busy:false,open:false,privateText:"",returned:true});
  return {scenario,kind,title:card.title,result};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const [family,[width,height,deviceScaleFactor]] of Object.entries(screens))
      for (const colorScheme of ["light","dark"]) for (const reducedMotion of ["no-preference","reduce"]) {
        const page = await browser.newPage({viewport:{width,height},deviceScaleFactor,colorScheme,reducedMotion,hasTouch:true});
        page.setDefaultTimeout(4000);
        await page.route("**/*",route=>{
          const url = new URL(route.request().url());
          if (url.origin!=="http://localhost") return route.abort();
          return url.pathname==="/" ? route.fulfill({contentType:"text/html",body:
            '<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="light dark"><button>Share route</button><dialog class="gl-file-dialog" aria-label="Share"></dialog>'}) :
            route.fulfill({path:join(root,url.pathname)});
        });
        await page.goto("http://localhost/");
        await page.evaluate(install,css);
        const checks = [];
        for (const profile of cases) checks.push(await replay(page,profile,reducedMotion));
        assert.deepEqual(await page.pageErrors(),[]);
        console.log(JSON.stringify({module:entries[0],engine:engine.name(),version:browser.version(),
          family,width,height,deviceScaleFactor,colorScheme,reducedMotion,checks}));
        await page.close();
      }
  } finally {await browser.close();}
}
