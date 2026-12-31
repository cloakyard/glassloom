// Replay changes to a live result list, including in closed shadow roots.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {isDeepStrictEqual} from "node:util";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass an extracted Web package or a Web build directory");
const versions = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(versions.length,1);
const root = join(folder,versions[0]);

async function setup({mode,scenario}) {
  const {mountSearch} = await import("/search.mjs");
  window.test?.destroy();
  const host = document.body.appendChild(document.createElement("article"));
  const scope = mode==="light" ? host : host.attachShadow({mode});
  scope.innerHTML = '<form><input role="combobox" value="La"><button data-clear>Clear</button>'+
    '<div role="listbox" id="places"></div></form><input aria-label="Next editor">';
  const form = scope.querySelector("form"), next = scope.querySelector("[aria-label]");
  const [input,clear,list] = form.children;
  let data = ["Lake","Lagoon","Larch"].map((name,id)=>({name,id}));
  const results = [], previews = [];
  let submits = 0;
  form.onsubmit = event=>{ event.preventDefault(); submits++; };
  // A host may reuse the field during a callback, or edit the query before
  // a provider, suggestion renderer or completion returns.
  if (scenario.startsWith("during-")) {
    const cause = scenario.slice(7), changes = [];
    let ready = false, replacement;
    function replace() {
      control.destroy();
      replacement = mountSearch(form,{matches:()=>[data[1]]});
    }
    function edit() {
      input.value = "Lag";
      input.dispatchEvent(new InputEvent("input",{bubbles:true}));
    }
    const control = mountSearch(form,{
      matches(query) {
        if (ready && cause==="provider" && query==="La") edit();
        return [query==="Lag" ? data[1] : data[0]];
      },
      renderSuggestion(item) {
        if (ready && cause==="renderer" && !item.id) edit();
      },
      onHighlight(item) { if (!item && cause==="preview") replace(); },
      onChange({query,results}) {
        if (ready) changes.push([query,results[0].id]);
        if (cause==="completion" && query==="Lake") edit();
      },
      onSubmit:({item})=>results.push(item?.id),
    });
    input.focus();
    ready = true;
    if (cause==="refresh" || cause==="destroy") { replace(); control[cause](); }
    if (cause==="provider" || cause==="renderer") control.refresh();
    window.test = {
      destroy() { (replacement ?? control).destroy(); host.remove(); },
      state:()=>({changes,results,visible:list.hidden ? "" : list.textContent,
        expanded:input.getAttribute("aria-expanded")}),
    };
    return;
  }
  const reset = scenario.startsWith("reset");
  if (reset) form.insertAdjacentHTML("beforeend",'<div data-scopes><input type="radio" name="scope"><input type="radio" name="scope"></div>');
  const control = mountSearch(form,{matches:()=>data,
    onHighlight:item=>previews.push(item?.id ?? null),
    onSubmit:({item,query,scope})=>results.push(reset ? [query,scope,form.elements.scope[scope].checked] : item?.id ?? query),
    onChange({query}) {
      if (query==="Lake" && scenario==="submitDestroy") {
        control.destroy();
        next.focus();
      }
      if (query) return;
      if (scenario==="clearRedirect") next.focus();
      if (scenario==="clearDestroy") { control.destroy(); next.focus(); }
      if (scenario==="clearHide") clear.hidden = true;
    }});
  const focus = () => input.getRootNode().activeElement;
  input.focus();
  if (reset) form.elements.scope[1].click();
  const [first,second,last] = list.children;
  window.test = {
    destroy() { control.destroy(); host.remove(); },
    state() {
      return {query:input.value,results,previews,submits,
        focus:focus()===input?"search":focus()===next?"next":"other",text:next.value,
        selected:[...list.querySelectorAll('[aria-selected="true"]')].map(el=>el.textContent),
        active:input.hasAttribute("aria-activedescendant")};
    },
    change() {
      if (reset) {
        if (scenario==="resetVeto") form.onreset = event=>event.preventDefault();
        form.reset();
      }
      if (scenario==="enterMove") form.addEventListener("keydown",()=>next.focus(),{capture:true,once:true});
      if (scenario==="remove") first.remove();
      if (scenario==="revoke") first.setAttribute("aria-disabled","true");
      if (scenario==="lockList") list.inert = true;
      if (scenario==="replace") first.replaceWith(first.cloneNode(true));
    },
    point() {
      const {x,y,width,height} = (scenario==="caret" ? input : second).getBoundingClientRect();
      return [x+width/2,y+height/2];
    },
  };
  if (scenario==="skip") {
    first.setAttribute("aria-disabled","TRUE");
    second.inert = true;
  }
  if (scenario==="reverse") { last.hidden = true; second.style.display = "none"; }
  if (scenario==="allDisabled") list.setAttribute("aria-disabled","true");
  if (scenario==="reorder" || scenario==="touch") list.prepend(second);
  if (scenario==="holdDisabled") second.setAttribute("aria-disabled","true");
  // Mutate after the initial contact, before the browser resolves its
  // compatibility click. The original suggestion must own the whole tap.
  if (scenario.startsWith("hold")) list.addEventListener(scenario==="holdLift" ? "pointerup" : "touchstart",()=>{
    if (scenario==="holdDisabled") second.removeAttribute("aria-disabled");
    else if (scenario==="holdMove") list.prepend(second);
    else if (scenario==="holdHide") second.hidden = true;
    else { data.shift(); control.refresh(); }
  },{once:true});
  if (scenario==="reorder") second.click();
  if (scenario==="movedData") { data.reverse(); first.click(); }
  if (scenario==="stale") {
    data = [{id:9,name:"Lakeside"}];
    control.refresh();
    list.prepend(first);
    first.click();
  }
  if (scenario==="disabledClick") { first.setAttribute("aria-disabled","true"); first.click(); }
  if (scenario==="hiddenClick") { first.hidden = true; first.click(); }
  if (scenario==="nested") {
    const label = document.createElement("span");
    label.textContent = second.textContent;
    second.replaceChildren(label);
    label.click();
  }
  if (scenario.startsWith("clear")) { clear.focus(); clear.click(); }
  if (scenario==="imeCancel" || scenario==="imeResume") {
    input.dispatchEvent(new CompositionEvent("compositionstart"));
    if (scenario==="imeCancel") input.dispatchEvent(new CompositionEvent("compositionend"));
    else {
      // Reusing a field mid-composition can drop the final IME event.
      input.value = "Laに";
      input.remove();
      form.prepend(input);
      input.focus();
    }
  }
}

const invalid = ["remove","revoke","lockList","replace","enterMove","submitDestroy"];
const editing = ["caret","Home","End","Meta+a","Escape","reset","resetVeto"];
const scenarios = [...invalid,"skip","reverse","allDisabled","reorder","touch","movedData",
  ...editing,"holdMove","holdHide","holdDisabled","holdRefresh","holdLift",
  "stale","disabledClick","hiddenClick","nested","clearRedirect","clearDestroy","clearHide","plain","imeCancel","imeResume",
  "during-refresh","during-destroy","during-preview","during-provider","during-renderer","during-completion"];
function expected(scenario) {
  if (scenario.startsWith("during-")) {
    const changes = [];
    if (scenario==="during-completion") changes.push(["Lake",0]);
    if (["during-provider","during-renderer","during-completion"].includes(scenario)) changes.push(["Lag",1]);
    return {changes,results:[],visible:"Lagoon",expanded:"true"};
  }
  const state = {query:"La",results:[],previews:[],submits:0,focus:"search",text:"",selected:[],active:false};
  if (scenario==="imeResume") { state.query = "Laに"; state.results = [state.query]; }
  if (editing.includes(scenario)) {
    state.previews = [0,null];
    if (scenario==="resetVeto") {
      state.query = "Lake";
      state.results = [["Lake",1,true]];
    } else if (scenario==="reset") {
      state.results = [["La",0,true]];
    } else if (scenario!=="Escape") state.results = ["La"];
  }
  if (invalid.includes(scenario)) state.previews = [0,null];
  if (["enterMove","submitDestroy"].includes(scenario)) {
    state.focus = "next";
    state.text = "Q";
    if (scenario==="submitDestroy") state.query = "Lake";
  }
  if (scenario.startsWith("clear")) {
    state.query = "";
    if (scenario!=="clearHide") { state.focus = "next"; state.text = "Q"; }
  }
  const id = {skip:2,reverse:0,reorder:1,touch:1,movedData:0,nested:1,plain:0}[scenario];
  if (id!=null) {
    state.results = [id];
    state.query = ["Lake","Lagoon","Larch"][id];
    if (["skip","reverse","plain"].includes(scenario)) state.previews = [id,null];
  }
  return state;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844},hasTouch:true});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"}) :
        route.fulfill({path:join(root,path)});
    });
    await page.goto("http://localhost/");
    for (const mode of ["light","open","closed"]) for (const scenario of scenarios) {
      await page.evaluate(setup,{mode,scenario});
      // After cancelling a candidate Escape dismisses the restored list,
      // and after a remount Return completes Search, not the native form.
      if (scenario==="imeCancel") await page.keyboard.press("Escape");
      if (scenario==="imeResume") await page.keyboard.press("Enter");
      if (scenario==="during-preview" || scenario==="during-completion") {
        await page.keyboard.press("ArrowDown");
        await page.keyboard.press(scenario==="during-preview" ? "Escape" : "Enter");
      }
      if (invalid.includes(scenario) || ["skip","reverse","allDisabled","plain"].includes(scenario)) {
        await page.keyboard.press(scenario==="reverse"?"ArrowUp":"ArrowDown");
        await page.evaluate(()=>test.change());
        if (scenario!=="allDisabled") await page.keyboard.press("Enter");
      }
      if (scenario==="touch" || scenario.startsWith("hold"))
        await page.touchscreen.tap(...await page.evaluate(()=>test.point()));
      if (editing.includes(scenario)) {
        if (scenario.startsWith("reset")) await page.keyboard.type("g");
        await page.keyboard.press("ArrowDown");
        if (scenario.startsWith("reset")) await page.evaluate(()=>test.change());
        else if (scenario==="caret") await page.mouse.click(...await page.evaluate(()=>test.point()));
        else if (scenario==="Escape") {
          await page.keyboard.down("Escape");
          await page.keyboard.down("Escape");
          await page.keyboard.up("Escape");
        } else await page.keyboard.press(scenario);
        if (scenario!=="Escape") await page.keyboard.press("Enter");
      }
      if (["clearRedirect","clearDestroy","enterMove","submitDestroy"].includes(scenario)) await page.keyboard.type("Q");
      const state = await page.evaluate(()=>test.state());
      const target = expected(scenario);
      const pass = isDeepStrictEqual(state,target);
      console.log(JSON.stringify({module:versions[0],engine:engine.name(),version:browser.version(),
        mode,scenario,pass,...state}));
      if (!baseline) assert.deepEqual(state,target,scenario);
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
