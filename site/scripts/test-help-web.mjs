// Real browser navigation to a second origin. Only the test server on the
// loopback interface accepts requests. Serve the package in the page route.
import assert from "node:assert/strict";
import {guidePresses} from "./help-press.mjs";
import {helpSize} from "./help-geometry.mjs";
import {readdir,writeFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {platform,release} from "node:os";
import {createServer} from "node:http";
import {once} from "node:events";
import {chromium,firefox,webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";
import {launch} from "./inspect/adapter.mjs";

const root=resolve(process.argv[2]);
const versions=(await readdir(root)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const version=versions[0],dir=join(root,version),files=new Set(await readdir(dir));
const visits=[];
const server=createServer((req,res)=>{
  if (req.url!=="/calendar?term=winter") {res.writeHead(404);res.end();return}
  visits.push(req.url);
  res.writeHead(200,{"Content-Type":"text/html","Cache-Control":"no-store"});
  res.end('<!doctype html><h1 id="arrival">Choose your arrival</h1>');
});
server.listen(0,"127.0.0.1");
await once(server,"listening");
server.unref();
const app="http://127.0.0.1", guide="http://127.0.0.1:"+server.address().port;
const destination=guide+"/calendar?term=winter#arrival";
const report={platform:platform()+" "+release(),version,runs:[]};
const html=`<!doctype html><html><head><link rel="stylesheet" href="/layout.css">
<style>:root{color-scheme:light dark} body{margin:32px;font:14px system-ui} form{display:flex;gap:8px} #before{min-height:56px} canvas{position:absolute;inset:0;width:100%;height:100%;z-index:-1}</style></head>
<body><canvas></canvas><canvas hidden></canvas><form><input id="before" size="5" aria-label="Filter">
<a id="guide" target="_blank" rel="noopener" href="${destination}" tabindex="0" aria-label="Help" aria-labelledby="old"><strong>Guide</strong></a>
<button id="local">Local</button><input id="after" size="5" aria-label="Notes"></form>
<span id="old" hidden>Guide</span><dialog id="panel"><p>Choose a date</p><button>Done</button></dialog></body></html>`;
for (const engine of [chromium,webkit,firefox]) {
  const browser=engine===chromium ? await launch() : await engine.launch();
  try {
    for (const touch of [false,true]) {
      const context=await browser.newContext({hasTouch:touch,viewport:touch?{width:390,height:844}:{width:688,height:484},
        colorScheme:touch?"dark":"light",reducedMotion:touch?"reduce":"no-preference"});
      visits.length=0;
      await context.route("**/*",route=>{
        const url=new URL(route.request().url()),name=url.pathname.slice(1);
        if (url.origin===guide) return route.continue();
        if (url.origin!==app) return route.abort();
        if (!name) return route.fulfill({contentType:"text/html",body:html});
        if (!files.has(name)) return route.abort();
        return route.fulfill({path:join(dir,name),contentType:name.endsWith(".css")?"text/css":"text/javascript"});
      });
      const page=await context.newPage(),tab=await tabKey(page);
      page.setDefaultTimeout(8000);
      await page.goto(app);
      const backend=engine===chromium?(touch?"WebGL 2":"WebGPU"):"Opaque";
      await page.evaluate(async backend=>{
        const {setLinkDestination,mountHelpLink,mountSurface,loadShader}=await import("/index.mjs");
        const opener=document.querySelector("#guide"),button=document.querySelector("#local"),dialog=document.querySelector("dialog");
        const original=opener.firstElementChild;
        window.change=href=>setLinkDestination(opener,href);
        window.submits=0;
        document.querySelector("form").onsubmit=e=>{e.preventDefault();window.submits++};
        let surface;
        const invalidate=()=>surface?.invalidate();
        const link=mountHelpLink({opener,label:"Calendar guide",invalidate});
        const local=mountHelpLink({opener:button,label:"Calendar help",dialog,done:dialog.querySelector("button"),invalidate});
        if (backend!=="Opaque") {
          const [art,canvas]=document.querySelectorAll("canvas");
          surface=mountSurface({art,canvas,shader:loadShader,layers:[link.layer,local.layer],
            webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",
            paintBackdrop(el,dark) {
              const ctx=el.getContext("2d");
              ctx.fillStyle=dark?"#142130":"#d4efff";
              ctx.fillRect(0,0,el.width,el.height);
              ctx.fillStyle=dark?"#33445d":"#f4fcff";
              for(let x=0;x<el.width;x+=18) ctx.fillRect(x,0,9,el.height);
            },
            onState:s=>window.backend=s.backend});
        }
        window.faces=()=>[link,local].map(({layer})=>{
          const box=layer.target.getBoundingClientRect();
          const {radius,role}=layer.material(box,1,false);
          return {radius,role};
        });
        window.unmount=()=>{
          surface?.destroy();
          link.destroy(); local.destroy();
          return original===opener.firstElementChild && !button.hasAttribute("type") &&
            !opener.matches(".gl-button,.gl-help-link") && !button.matches(".gl-button,.gl-help-link");
        };
      },backend);
      if (backend!=="Opaque") await page.waitForFunction(backend=>window.backend===backend,backend);
      assert.equal(await page.locator(".gl-help-link > span[data-gl-live]").count(),backend==="Opaque"?0:2);
      const anchor=page.getByRole("link",{name:"Calendar guide",exact:true});
      const button=page.getByRole("button",{name:"Calendar help",exact:true});
      const before=page.locator("#before");
      const active=()=>page.evaluate(()=>document.activeElement.id);
      const act=locator=>touch?locator.tap():locator.click();
      const width=touch?44:24;
      // A taller neighbor must not stretch the hit area or the glass face.
      assert.ok((await before.boundingBox()).height >= 56);
      for (const item of [anchor,button]) {
        await helpSize(item,width);
        await helpSize(item.locator(":scope > span"),width);
      }
      const faces=await page.evaluate(()=>window.faces());
      assert.deepEqual(faces,Array(2).fill({radius:width/2,role:"button"}));
      assert.equal(await anchor.getAttribute("aria-haspopup"),null);
      assert.equal(await anchor.getAttribute("aria-controls"),null);
      const name=(await anchor.ariaSnapshot()).replace(guide,"[local help]");
      assert.match(name,/link "Calendar guide"/);
      await before.press(tab);
      assert.equal(await active(),"guide");
      const actions=[];
      // Chromium exposes its own accessibility tree in addition to the
      // cross-engine snapshots. Confirm what a platform client can query.
      const ax=engine===chromium ? await context.newCDPSession(page) : null;
      const accessibility=[];
      async function checkAX(disabled) {
        if (!ax) return;
        const {nodes}=await ax.send("Accessibility.getFullAXTree");
        const found=nodes.filter(n=>n.name?.value==="Calendar guide" && !n.ignored);
        assert.equal(found.length,1);
        const [node]=found;
        const prop=key=>node.properties?.find(p=>p.name===key)?.value.value;
        const seen={role:node.role.value,name:node.name.value,
          disabled:!!prop("disabled"),focused:!!prop("focused")};
        assert.deepEqual(seen,{role:"link",name:"Calendar guide",disabled,focused:!disabled});
        accessibility.push(seen);
      }
      await checkAX(false);
      async function visit(action,start) {
        const expected=visits.length+1;
        const [child]=await Promise.all([context.waitForEvent("page",{timeout:8000}),start()]);
        await child.bringToFront();
        await child.getByRole("heading",{name:"Choose your arrival"}).waitFor({timeout:8000});
        assert.equal(child.url(),destination);
        assert.equal(await child.evaluate(()=>window.opener===null),true);
        assert.equal(visits.length,expected);
        assert.equal(visits.at(-1),"/calendar?term=winter");
        await child.close();
        await page.bringToFront();
        assert.equal(page.url(),app+"/");
        assert.equal(await active(),"guide");
        actions.push(action);
      }
      await visit("Enter",()=>page.keyboard.press("Enter"));
      await page.keyboard.press("Space");
      assert.equal(visits.length,1);
      await page.evaluate(()=>window.change(null));
      assert.notEqual(await active(),"guide");
      assert.equal(await anchor.getAttribute("href"),null);
      assert.equal(await anchor.getAttribute("tabindex"),null);
      const disabled=await anchor.ariaSnapshot();
      assert.match(disabled,/disabled/);
      await checkAX(true);
      await before.press(tab);
      assert.equal(await active(),"local");
      const box=await anchor.boundingBox(),point=[box.x+box.width/2,box.y+box.height/2];
      if (touch) await page.touchscreen.tap(...point);
      else await page.mouse.click(...point);
      await page.evaluate(url=>window.change(url),destination);
      assert.equal(await anchor.getAttribute("tabindex"),"0");
      assert.equal(await anchor.getAttribute("href"),destination);
      assert.equal(visits.length,1);
      // A panel can disable and restore a destination before the mouse
      // lifts. The original press still belongs to the revoked state.
      await page.mouse.move(...point);
      await page.mouse.down();
      await page.waitForFunction(()=>Number(document.querySelector("#guide span").style.getPropertyValue("--gl-pressure"))>.9);
      await page.evaluate(url=>{window.change(null);window.change(url)},destination);
      await page.mouse.up();
      await page.waitForFunction(()=>!document.querySelector("#guide span").style.getPropertyValue("--gl-pressure"));
      assert.equal(context.pages().length,1);
      assert.equal(visits.length,1);
      await before.focus();
      await visit(touch?"tap":"mouse",()=>act(anchor));
      await checkAX(false);
      if (!touch) {
        await anchor.evaluate(a=>a.removeAttribute("target"));
        if (engine===webkit) await visit("modified",()=>anchor.click({modifiers:["ControlOrMeta"]}));
        else await visit("middle",()=>anchor.click({button:"middle"}));
      }
      await button.evaluate(b=>b.disabled=true);
      const local=await button.boundingBox();
      await page.mouse.click(local.x+local.width/2,local.y+local.height/2);
      assert.equal(await button.getAttribute("aria-expanded"),"false");
      await button.evaluate(b=>b.disabled=false);
      await act(button);
      await page.getByRole("dialog",{name:"Calendar help"}).waitFor();
      await page.keyboard.press("Escape");
      assert.equal(await active(),"local");
      assert.equal(await page.evaluate(()=>window.submits),0);
      const interrupted=await guidePresses(page,touch,process.argv.includes("--before"));
      assert.equal(await page.evaluate(()=>window.unmount()),true);
      assert.equal(await page.getByRole("link",{name:"Guide",exact:true}).count(),1);
      assert.equal(context.pages().length,1);
      assert.deepEqual(await page.pageErrors(),[]);
      const result={engine:engine.name(),build:browser.version(),touch,width,backend,faces,actions,visits:[...visits],name,disabled,accessibility,interrupted};
      report.runs.push(result);
      console.log(result.engine,touch,actions);
      await context.close();
    }
  } finally {await browser.close()}
}
server.close();
await writeFile(process.argv[3],JSON.stringify(report,null,2)+"\n");
