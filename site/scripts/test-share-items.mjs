// Reuse the desktop payload fixtures. Only local spies receive the accepted strings.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder=process.argv[2];
assert(folder,"Supply a Web build folder or an extracted glassloom-web package");
const modules=(await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(modules.length,1);
const root=join(folder,modules[0]);
const files=new Set(await readdir(root));
const samples=JSON.parse(await readFile(new URL("../../crates/glassloom/tests/share-items.json",import.meta.url),"utf8"));

async function review(samples) {
  const {mountShareLink}=await import("/share.mjs");
  const opener=document.querySelector("button"),dialog=document.querySelector("dialog");
  let draft;
  const results=[],copies=[],requests=[];
  const control=mountShareLink(opener,{dialog,item:()=>draft,copy:text=>copies.push(text),
    share:data=>requests.push(data),onResult:value=>results.push(value)});
  const rows=[];
  for (const input of samples) {
    for (const mode of ["copy","share"]) {
      draft={...input};
      opener.focus();
      opener.click();
      const shown=dialog.querySelector(".gl-share-preview div > div")?.textContent;
      const title=dialog.querySelector(".gl-share-preview strong")?.textContent;
      // A subsequent editor change must not replace the approved snapshot.
      draft.text=draft.url=draft.title="edited";
      if (dialog.open) dialog.querySelectorAll("button")[mode==="copy"?1:2].click();
      await new Promise(requestAnimationFrame);
      rows.push({shown,title,results:results.splice(0),copies:copies.splice(0),requests:requests.splice(0),
        clean:!control.busy && !dialog.open && document.activeElement===opener &&
          !opener.hasAttribute("aria-busy") && !dialog.querySelector(".gl-share-preview").textContent});
    }
  }
  control.destroy();
  return rows;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage();
    await page.route("**/*",route=>{
      const url=new URL(route.request().url());
      if (url.origin!=="http://localhost") return route.abort();
      if (url.pathname==="/") return route.fulfill({contentType:"text/html",
        body:'<!doctype html><button>Share route</button><dialog aria-label="Review"></dialog>'});
      const file=url.pathname.slice(1);
      return files.has(file)?route.fulfill({path:join(root,file)}):route.abort();
    });
    await page.goto("http://localhost/");
    const cases=[...samples,{}, {text:"Route",url:"https://lagoon.invalid/"},{text:"\ud800"},{url:"https://lagoon.invalid/\udfff"}];
    const rows=await page.evaluate(review,cases.map(({value,caption,...draft})=>draft));
    for (const [i,{text,caption,url,value}] of cases.entries()) {
      const payload={...(text?{text:value}:{url:value}),...(caption?{title:caption}:{})};
      for (const action of [0,1]) {
        const row=rows[2*i+action];
        assert(row.clean);
        assert.equal(row.shown,value);
        assert.equal(row.title,caption || (value && url ? new URL(value).hostname : undefined));
        assert.deepEqual(row.requests,value && action?[payload]:[]);
        assert.deepEqual(row.copies,value && !action?[value]:[]);
        assert.deepEqual(row.results,[value?(action?"HandedOff":"Copied"):"Failed"]);
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
    console.log(engine.name(),browser.version(),modules[0],rows.length,"share and copy checks passed");
  } finally { await browser.close(); }
}
