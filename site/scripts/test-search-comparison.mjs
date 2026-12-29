// Pair the two independent SwiftUI launch states with the public search module.
// Position the editor, toolbar row and popup at the recorded content origins.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, firefox, webkit} from "playwright";
import sharp from "sharp";
import {tabKey} from "./tab-key.mjs";

const baseline = process.argv.includes("--baseline");
const [moduleDir] = process.argv.slice(2).filter(x=>x!=="--baseline");
const local = name => fileURLToPath(new URL("../../"+name, import.meta.url));
const root = moduleDir ? resolve(moduleDir) : local("ports/web");
const native = local("evidence/verification/search-comparison/native");
const steps = (await readFile(local("reference/interaction/search.steps"), "utf8")).trim().split("\n");
const css = await readFile(join(root,"layout.css"),"utf8");
const keys={up:"ArrowUp",down:"ArrowDown",escape:"Escape",backspace:"Backspace",enter:"Enter"};

const png = async input => {
  const {data,info} = await sharp(input).removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.equal(info.width,1200);
  return (x,y)=>[...data.subarray((2*y*info.width+2*x)*3,(2*y*info.width+2*x)*3+3)];
};
const difference=(a,b)=>Math.max(...a.map((value,i)=>Math.abs(value-b[i])));
function span(start,end,match) {
  const ink=[];
  for(let v=start;v<end;v+=.5) if(match(v)) ink.push(v);
  return ink.length ? [ink[0],ink.at(-1)+.5] : [];
}
function scopePixels(pixels,water) {
  // At the ends of each segment these strips contain no label ink.
  const bg=pixels(160,70);
  const vertical=x=>span(53,87,y=>difference(bg,pixels(x,y))>14);
  const all=vertical(13),second=vertical(87);
  return {all,water:second,fill:pixels(water?87:13,70),bg};
}
function suggestion(pixels) {
  const accent=([r,g,b])=>b-r>100 && b-g>50;
  const edges=span(48,132,y=>accent(pixels(510,y)));
  if (!edges.length) return null;
  const y=(edges[0]+edges[1])/2;
  const x=span(300,600,x=>accent(pixels(x,y)));
  return {edges,x,center:y,fill:pixels(510,y)};
}
async function reference(theme,custom) {
  const folder=join(native,theme,custom?"water":"swiftui");
  const load=name=>readFile(join(folder,name),"utf8");
  const info=JSON.parse(await load("conditions.json"));
  assert(info.keyWindow && info.scale===2 && !info.reduceMotion && !info.reduceTransparency);
  const states=(await load("states.txt")).trim().split("\n");
  assert.equal(states.length,custom?8:19);
  const motion=JSON.parse(await load("motion.json"));
  for(const phase of custom?["focus"]:["focus","cancel","refocus","dismiss"]) {
    const seq=motion.filter(r=>r.step===phase);
    assert.equal(seq.length,40);
    const open=phase==="focus" || phase==="refocus";
    assert(seq.every((r,i)=>r.presented===open && r.height===(open?448:412) && (!i||r.ms>seq[i-1].ms)));
  }
  const focus=scopePixels(await png(join(folder,"focus.png")),custom);
  const switched=custom?null:scopePixels(await png(join(folder,"water.png")),true);
  const highlights=await Promise.all(["next","second"].map(async k=>suggestion(await png(join(folder,k+".png")))));
  return {states,focus,switched,highlights};
}
async function mount(page,{custom=false,compact=false,rtl=false,backdrop,move=false}) {
  await page.setContent(`<!DOCTYPE html><style>html{color-scheme:light dark;font:16px system-ui}
    *{box-sizing:border-box}body{margin:0;background:rgb(${backdrop.join(" ")})}
    header{height:52px}#hits{position:absolute;right:1px;top:47px;width:294px}
    ${baseline?`[data-scopes]:not([hidden]){display:flex;gap:6px;margin-top:8px}
    label{display:flex;align-items:center;justify-content:center;gap:6px;flex:1;min-width:0;padding:6px 4px;border-radius:16px}
    label:has(:checked){background:Canvas;color:CanvasText}`:""}
    ${compact?`html{font-size:200%}#hits{position:static;width:100%}header{height:auto}input{max-width:100%}`:""}
    </style><main dir="${rtl?"rtl":"ltr"}">
    <header><input role="combobox" aria-label="Places"><button data-clear>Clear</button></header>
    <div class="gl-search-scopes" hidden data-scopes role="radiogroup" aria-label="Scope">
    <label><input type=radio name=kind ${custom?"":"checked"}>All</label>
    <label><input type=radio name=kind ${custom?"checked":""}>Water</label></div>
    <div id=hits role=listbox aria-label="Suggestions" class="gl-suggestions" hidden></div></main>
    <input aria-label="Next" id="next">`);
  await page.addStyleTag({content:css});
  await page.evaluate(async ({custom,move})=>{
    const {mountSearch}=await import("/search.mjs");
    const items=["Lake","Lagoon","Larch","Pine"].map((name,id)=>({id,name}));
    const receipts=window.receipts=[];
    window.control=mountSearch(document.querySelector("main"),{
      matches:(q,s)=>items.filter(r=>(!s||r.id<2)&&r.name.toLowerCase().includes(q.toLowerCase())),
      renderSuggestion:custom?(item,doc)=>{
        const line=doc.createElement("span");
        const symbol=doc.createElement("span");
        symbol.setAttribute("aria-hidden","true");
        symbol.textContent="◊ ";
        const title=doc.createElement("bdi");
        title.textContent=item.name;
        line.append(symbol,title);
        return line;
      }:undefined,
      onChange({query,scope,results}) {
        window.model={query,scope,count:results.length};
        if (move && scope===1) document.getElementById("next").focus();
      },
      onSubmit:({query,item})=>receipts.push([query,item?.id??null]),
    });
  },{custom,move});
}
async function desktop(page,theme,custom,ref) {
  await mount(page,{custom,backdrop:ref.focus.bg});
  const input=page.getByRole("combobox");
  const results={states:0,switchPaintDiffers:false,highlight:[],customRows:0};
  for (const [i,expected] of ref.states.entries()) {
    const [name,key]=steps[i].split(" ");
    if (name==="focus"||name==="refocus") await input.click();
    else if(name==="water") await page.getByRole("radio",{name:"Water"}).click();
    else if(name==="clear") await page.locator("[data-clear]").click();
    else if(key) await page.keyboard.press(keys[key]??key);
    const state=await page.evaluate(()=>{
      const group=document.querySelector("[data-scopes]"),list=document.querySelector("#hits");
      const field=document.querySelector("[role=combobox]");
      const active=field.getAttribute("aria-activedescendant");
      const selected=list.querySelector("[aria-selected=true]");
      const checked=group.querySelector("input:checked");
      return {...model,focused:field===document.activeElement,shown:!group.hidden,
        radio:[...group.querySelectorAll("input")].indexOf(checked),expanded:field.getAttribute("aria-expanded"),
        option:selected?.getAttribute("aria-label")??selected?.textContent??null,
        rowCenter:selected ? selected.getBoundingClientRect().top+selected.getBoundingClientRect().height/2 : null,
        linked:active===(selected?.id??null),box:group.getBoundingClientRect().height,
        decorated:list.querySelectorAll("[role=option] bdi").length};
    });
    const {query,scope,count,focused,shown,radio,option,linked,expanded,box,decorated}=state;
    assert.equal(`${name} query=${query} scope=${scope} count=${count} presented=${shown}`,expected.replace(/ submits=\d+/,""));
    assert.equal(focused,shown);
    assert.equal(radio,scope);
    assert(linked);
    if(!baseline) assert(Math.abs(box-(shown?36:0))<.1,"Scope row "+name+" "+box);
    const options=query&&count&&!["complete","submit"].includes(name)?count:0;
    assert.equal(expanded,String(options>0));
    if(custom&&!baseline) assert.equal(decorated,options);
    results.customRows+=decorated;
    if(shown) assert.equal(await page.getByRole("radio",{name:scope?"Water":"All",checked:true,exact:true}).count(),1);
    if(["focus","water"].includes(name)) {
      const shot=scopePixels(await png(await page.screenshot()),!!scope);
      results[name]=shot;
      if(!baseline) {
        assert.deepEqual(scope?shot.all:shot.water,[]);
        assert.deepEqual(scope?shot.water:shot.all,[60,80]);
        if(name==="focus") assert(difference(shot.fill,ref.focus.fill)<=3);
      }
      if(name==="water"&&ref.switched.all.length) results.switchPaintDiffers=true;
    }
    const row=["next","previous"].includes(name)?0:["second","again"].includes(name)?1:null;
    assert.equal(option,row==null?null:["Lake","Lagoon"][row]);
    if(row!=null) {
      const actual=suggestion(await png(await page.screenshot()));
      const target=ref.highlights[row];
      if(!baseline) {
        assert(actual&&target,name);
        assert(difference(actual.edges,target.edges)<=1,JSON.stringify({actual,target}));
        assert(difference(actual.x,target.x)<=1,JSON.stringify({actual,target}));
      }
      results.highlight.push({actual,rowCenter:+state.rowCenter.toFixed(3),target:target.center});
    }
    results.states++;
  }
  if(!custom) assert.deepEqual(await page.evaluate(()=>receipts),[["Lagoon",1],["la",null]]);
  return results;
}

async function mobile(page,rtl) {
  await mount(page,{custom:true,compact:true,rtl,backdrop:[255,255,255]});
  const field=page.getByRole("combobox");
  await field.tap();
  await field.fill("la");
  const result=await page.evaluate(()=>{
    const sizes=[...document.querySelectorAll("[data-scopes] label, [role=option]")].map(el=>el.getBoundingClientRect());
    return {minimum:Math.min(...sizes.map(r=>Math.min(r.width,r.height))),overflow:document.documentElement.scrollWidth-innerWidth};
  });
  if(!baseline) {
    assert(result.minimum>=44,JSON.stringify(result));
    assert.equal(result.overflow,0);
  }
  const row=page.getByRole("option",{name:"Lagoon",exact:true});
  if(!baseline) {
    await row.locator("bdi").tap();
    assert.deepEqual(await page.evaluate(()=>receipts),[["Lagoon",1]]);
    assert.equal(await field.inputValue(),"Lagoon");
    await field.fill("la");
    const stale=await row.locator("bdi").elementHandle();
    await page.evaluate(()=>control.refresh());
    await stale.evaluate(node=>node.click());
    assert.deepEqual(await page.evaluate(()=>receipts),[["Lagoon",1]]);
    await page.getByRole("radio",{name:"All"}).tap();
    await field.fill("la");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Control+PageDown");
    assert.equal(await field.getAttribute("aria-activedescendant"),null);
    assert.equal(await page.evaluate(()=>model.scope),1);
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowUp");
    await page.keyboard.press("Enter");
    assert.deepEqual(await page.evaluate(()=>receipts),[["Lagoon",1],["Lake",0]]);
    await page.getByRole("radio",{name:"All"}).tap();
    assert(await field.evaluate(node=>node===document.activeElement));
    await field.fill("la");
    const old=await row.locator("bdi").elementHandle();
    await page.evaluate(()=>control.destroy());
    await old.evaluate(node=>node.click());
    assert.deepEqual(await page.evaluate(()=>receipts),[["Lagoon",1],["Lake",0]]);
  }
  return result;
}
async function handoff(page) {
  const tab=await tabKey(page);
  await mount(page,{backdrop:[255,255,255]});
  const input=page.getByRole("combobox");
  await input.click();
  await input.fill("la");
  // Isolate native radio traversal from the optional Clear button.
  await page.locator("[data-clear]").evaluate(button=>button.hidden=true);
  await page.keyboard.press(tab);
  await page.keyboard.press("ArrowRight");
  assert(await page.getByRole("radio",{name:"Water",checked:true}).evaluate(r=>r===document.activeElement));
  await page.keyboard.press("ArrowLeft");
  assert(await page.getByRole("radio",{name:"All",checked:true}).evaluate(r=>r===document.activeElement));
  await input.click();
  await page.getByRole("radio",{name:"Water"}).evaluate(r=>r.disabled=true);
  await page.keyboard.press("Control+PageDown");
  assert.equal(await page.evaluate(()=>model.scope),0);
  await mount(page,{backdrop:[255,255,255],move:true});
  await input.click();
  // Exercise an actual label hit separate from the full-size radio.
  await page.addStyleTag({content:"label input{pointer-events:none}label{padding:10px}"});
  await page.locator("label").last().click();
  const honored=await page.evaluate(()=>document.activeElement===document.getElementById("next"));
  if(!baseline) assert(honored,"The old search regained focus after the host moved it");
  if(!baseline){
    const closed=await page.evaluate(async ()=>{
      const {mountSearch}=await import("/search.mjs");
      control.destroy();
      const input=document.querySelector("[role=combobox]");
      const list=document.querySelector("#hits");
      input.value="la";
      const editor=mountSearch(document.querySelector("main"),{
        matches:()=>[{name:"Lake"},{name:"Lagoon"}],
        renderSuggestion(item) {
          if(item.name==="Lagoon") editor.destroy();
          return item.name;
        }
      });
      input.focus();
      return list.hidden && !list.childElementCount && input.getAttribute("aria-expanded")==="false";
    });
    assert(closed,"Unmount from renderSuggestion must not leave options");
  }
  return honored;
}

const reports=[];
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try{
    for (const theme of ["light","dark"]) {
      const faults=[];
      async function open(viewport,hasTouch=false) {
        const page=await browser.newPage({viewport,hasTouch,deviceScaleFactor:2,
          colorScheme:theme,reducedMotion:theme==="dark"?"reduce":"no-preference"});
        page.on("pageerror",e=>faults.push(e.message));
        page.setDefaultTimeout(5000);
        await page.route("http://localhost/**",route=>{
          const name=new URL(route.request().url()).pathname;
          return route.fulfill(name==="/"?{body:"<!doctype html>",contentType:"text/html"}:{path:join(root,name)});
        });
        await page.goto("http://localhost/");
        return page;
      }
      const page=await open({width:600,height:448});
      const report={browser:engine.name(),version:browser.version(),theme};
      for(const custom of [false,true]){
        const ref=await reference(theme,custom);
        const value=await desktop(page,theme,custom,ref);
        report[custom?"decorated":"plain"]=value;
      }
      report.honored=await handoff(page);
      assert.deepEqual(faults,[]);
      await page.close();
      const touch=await open({width:320,height:824},true);
      report.mobile=await mobile(touch,theme==="dark");
      assert.deepEqual(faults,[]);
      await touch.close();
      reports.push(report);
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(reports,null,2));
