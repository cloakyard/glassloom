// Replay the SwiftUI places sequence using the public module from an extracted ZIP.
// Supply SITE_URL to also compare the full built example with the desktop recordings.
import assert from "node:assert/strict";
import {mkdir,readFile,readdir,writeFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {checkSearch} from "./test-search.mjs";

const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const output=resolve(process.argv[2] ?? "target/search-parity");
const names=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(names.length,1);
const steps=(await readFile(new URL("../../reference/interaction/search.steps",import.meta.url),"utf8"))
  .trim().split("\n");
const keys={up:"ArrowUp",down:"ArrowDown",enter:"Enter",escape:"Escape",backspace:"Backspace"};
const html=`<!doctype html><meta charset="utf-8"><section>
  <input role="combobox" aria-label="Find places">
  <button data-clear>Clear</button>
  <div data-scopes><label><input type="radio" name="scope" checked>All</label>
    <label><input type="radio" name="scope">Water</label></div>
  <div role="listbox" aria-label="Completions" id="matches"></div>
  <div data-unavailable>No results for <span data-query></span></div>
</section><script type="module">
  import {mountSearch} from "/search.mjs";
  const submissions=[];
  window.receipts=submissions;
  const items=["Lake","Lagoon","Larch","Pine"].map((name,id)=>({id,name}));
  window.editor=mountSearch(document.querySelector("section"),{
    matches:(query,scope)=>items.filter(item=>(!scope || item.id<2) &&
      item.name.toLowerCase().includes(query.toLowerCase())),
    onChange:({query,scope,results})=>window.place={query,scope,count:results.length},
    onSubmit:({query,scope,item})=>submissions.push({query,scope,completion:item?.name ?? null})
  });
</script>`;

async function replay(browser) {
  const page=await browser.newPage({viewport:{width:402,height:874},hasTouch:true});
  page.setDefaultTimeout(5000);
  await page.route("http://localhost/**",route=>{
    const file=new URL(route.request().url()).pathname;
    if (file==="/") return route.fulfill({contentType:"text/html",body:html});
    return route.fulfill({path:join(folder,names[0],file)});
  });
  await page.goto("http://localhost/");
  await page.waitForFunction(()=>window.editor);
  const field=page.getByRole("combobox",{name:"Find places"});
  const states=[];
  for (const line of steps) {
    const [name,key]=line.split(" ");
    if (name==="focus" || name==="refocus") await field.tap();
    else if (name==="water") await page.getByText("Water",{exact:true}).tap();
    else if (name==="clear") await page.getByRole("button",{name:"Clear"}).tap();
    else if (key==="enter") {
      await page.keyboard.down("Enter");
      await page.keyboard.down("Enter"); // held Return must not submit again
      await page.keyboard.up("Enter");
    } else if (key) await page.keyboard.press(keys[key] ?? key);
    const state=await field.evaluate((node,name)=>{
      const highlight=node.getAttribute("aria-activedescendant");
      const options=[...document.querySelectorAll("[role=option]")];
      return {name,...window.place,submits:window.receipts.length,
        presented:document.activeElement===node,expanded:node.ariaExpanded==="true",
        options:options.map(row=>row.textContent),
        highlight:highlight?document.getElementById(highlight).textContent:null,
        selected:options.filter(row=>row.ariaSelected==="true").map(row=>row.textContent)};
    },name);
    states.push(state);
  }
  const receipts=await page.evaluate(()=>window.receipts);
  assert.deepEqual(receipts,[{query:"Lagoon",scope:0,completion:"Lagoon"},{query:"la",scope:1,completion:null}]);
  await field.tap();
  await page.keyboard.insertText("l");
  const stale=await page.getByRole("option",{name:"Lagoon"}).elementHandle();
  await page.keyboard.insertText("a");
  await stale.evaluate(node=>node.click());
  await field.dispatchEvent("compositionstart");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  assert.equal(await field.inputValue(),"la");
  assert.equal(await page.getByRole("option").count(),0);
  await field.dispatchEvent("compositionend");
  await field.evaluate(node=>node.setAttribute("aria-disabled","true"));
  await page.keyboard.press("Enter");
  await field.evaluate(node=>node.removeAttribute("aria-disabled"));
  assert.deepEqual(await page.evaluate(()=>window.receipts),receipts);
  await page.keyboard.press("ArrowDown");
  await page.getByRole("option",{name:"Lake",exact:true}).tap();
  await page.evaluate(()=>window.editor.destroy());
  await page.keyboard.press("Enter");
  const final=await page.evaluate(()=>window.receipts);
  assert.deepEqual(final,[...receipts,{query:"Lake",scope:1,completion:"Lake"}]);
  assert.deepEqual(await page.pageErrors(),[]);
  await page.close();
  return {version:browser.version(),states,final};
}

await mkdir(output,{recursive:true});
const site={}, reports={};
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    reports[engine.name()]=await replay(browser);
    if (process.env.SITE_URL) site[engine.name()]=await checkSearch(browser,false);
  } finally {await browser.close()}
  console.log(engine.name(),"passed submission and recovery checks");
}
await writeFile(join(output,"submission.json"),JSON.stringify({package:names[0],reports},null,2)+"\n");
if (process.env.SITE_URL) await writeFile(join(output,"browser.json"),JSON.stringify(site,null,2)+"\n");
