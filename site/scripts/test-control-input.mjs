// Exercise the shipped Web controls without a site build or a GPU.
import assert from "node:assert/strict";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium, firefox, webkit} from "playwright";

const {outputFiles} = await build({
  stdin:{resolveDir:fileURLToPath(new URL("../../ports/web/",import.meta.url)),contents:`
    export {mountTabDock} from "./navigation.mjs";
    export {mountTabSearch} from "./tab-search.mjs";
    export {mountPicker} from "./picker.mjs";
    export {mountSearch} from "./search.mjs";
    export {mountConfirmation} from "./controls.mjs";
    export {mountPopover} from "./popover.mjs";
  `},
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"},
});

async function search(page) {
  await page.setContent(`
    <div id="places">
      <input role="combobox" value="La">
      <div data-scopes hidden>
        <label><input type="radio" name="scope" checked>All</label>
        <label><input type="radio" name="scope" disabled>Private</label>
        <label aria-disabled="TRUE"><input type="radio" name="scope">Archives</label>
        <label inert><input type="radio" name="scope">Drafts</label>
        <label hidden><input type="radio" name="scope">Shared</label>
        <fieldset disabled><label><input type="radio" name="scope">Work</label></fieldset>
        <label><input type="radio" name="scope">Saved</label>
      </div>
      <div role="listbox" id="matches"></div>
      <button data-clear>Clear</button>
    </div>`);
  const trace = await page.evaluate(() => {
    const root = document.querySelector("#places"), input = root.querySelector("input");
    const scopes = [...root.querySelectorAll("[name=scope]")];
    const list = root.querySelector("[role=listbox]");
    const changes = [], submits = [];
    const control = controls.mountSearch(root,{
      matches:() => [{name:"Lake"}, {name:"Lagoon"}],
      onChange:({scope}) => changes.push(scope), onSubmit:({query}) => submits.push(query),
    });
    input.focus();
    // Control+PageUp/Down can be reserved by the browser.
    const step = key => input.dispatchEvent(new KeyboardEvent("keydown",{key,ctrlKey:true,cancelable:true}));
    step("PageDown");
    step("PageUp");
    step("PageUp");
    step("PageDown");
    scopes.at(-1).disabled = true;
    step("PageDown");
    scopes.at(-1).disabled = false;
    scopes.at(-1).remove();
    step("PageDown");
    scopes[2].click();
    const checked = scopes.findIndex(node => node.checked);
    const veto = event => event.preventDefault();
    root.addEventListener("click",veto,true);
    list.firstElementChild.click();
    root.querySelector("button").click();
    root.removeEventListener("click",veto,true);
    root.setAttribute("aria-disabled","true");
    const editable = input.dispatchEvent(new InputEvent("beforeinput",{inputType:"insertText",data:"x",cancelable:true}));
    input.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",cancelable:true}));
    root.querySelector("button").click();
    root.removeAttribute("aria-disabled");
    const before = {changes:changes.splice(0),submits:submits.splice(0),query:input.value,checked};
    const old = list.firstElementChild;
    const observer = new MutationObserver(() => {});
    observer.observe(root,{subtree:true,childList:true,attributes:true,attributeFilter:["hidden","aria-expanded"]});
    control.refresh();
    const mutations = observer.takeRecords().map(record => record.type);
    observer.disconnect();
    old.click();
    list.lastElementChild.click();
    control.destroy();
    return {before,submits,editable,mutations};
  });
  assert.deepEqual(trace,{before:{changes:[0,6,0,6,0],submits:[],query:"La",checked:0},
    submits:["Lagoon"],editable:false,mutations:["childList"]});
}

async function tabs(page) {
  await page.setContent(`
    <div id="rail">
      <div data-gl-tab-rail><div id="dock">
        <div data-gl-section="main" role="tablist">
          <button id="guide" role="tab" aria-controls="p1">Guide</button>
          <button id="map" role="tab" aria-controls="p2">Map</button>
          <button id="places" role="tab" aria-controls="p4">Places</button>
        </div>
        <div data-gl-section="extra" role="tablist">
          <button id="saved" role="tab" aria-controls="p3">Saved</button>
        </div>
      </div></div>
      <button type="button" data-gl-search-back><span>Back</span></button>
      <div data-gl-search-field><button type="button"><span>Search</span></button><input></div>
      <button type="button" data-gl-search-close><span>Close</span></button>
    </div>
    <div id="p1"></div><div id="p2"></div><div id="p3"></div><div id="p4"></div>`);
  const trace = await page.evaluate(() => {
    const root = document.querySelector("#rail"), bar = root.querySelector("#dock");
    const changes = [];
    const dock = controls.mountTabDock(bar,{selection:"saved",hiddenSections:["extra"],
      adaptive:{container:document.documentElement},onChange:key => changes.push(key)});
    const search = controls.mountTabSearch(root,dock);
    search.select();
    const guide = bar.querySelector("#guide");
    const veto = event => event.preventDefault();
    bar.addEventListener("click",veto,true);
    guide.click(); // A rejected click on the fallback must preserve the hidden key.
    bar.querySelector("#map").click();
    bar.removeEventListener("click",veto,true);
    bar.setAttribute("aria-disabled","true");
    guide.click();
    bar.removeAttribute("aria-disabled");
    const before = [dock.selection,dock.value,search.stage];
    guide.focus();
    let scans = 0;
    const query = bar.querySelectorAll;
    bar.querySelectorAll = function(...args) { scans++; return query.apply(this,args); };
    const key = key => document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
    for (let i=0;i<100;i++) key("x");
    delete bar.querySelectorAll;
    bar.dir = "rtl";
    key("ArrowLeft");
    const after = [dock.selection,dock.value,search.stage,document.activeElement.id];
    bar.setAttribute("aria-orientation","vertical");
    key("ArrowRight");
    key("ArrowUp");
    key("End");
    key("Home");
    search.select();
    guide.click();
    const stage = search.stage;
    search.destroy();
    dock.destroy();
    return {before,after,scans,changes,stage};
  });
  assert.deepEqual(trace,{before:["saved","guide","selected"],after:["map","map","tabs","map"],
    scans:0,changes:["map","guide","places","guide"],stage:"tabs"});
}

async function picker(page) {
  await page.setContent(`<div role="radiogroup" class="gl-segmented">
    <button role="radio">A</button><button role="radio">B</button><button role="radio">C</button>
  </div>`);
  const trace = await page.evaluate(() => {
    const group = document.querySelector("[role=radiogroup]");
    const choices = [...group.children], changes = [];
    const picker = controls.mountPicker(group,i => { changes.push(i); picker.update(i,[2]); });
    picker.update(0,[2]);
    picker.focus();
    const observer = new MutationObserver(() => {});
    observer.observe(group,{attributes:true,subtree:true});
    for (let i=0;i<100;i++) picker.update(0,[2]);
    const writes = observer.takeRecords().length;
    observer.disconnect();
    const key = (key,extra) => document.activeElement.dispatchEvent(
      new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true,...extra}));
    choices[0].dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
    const ignored = [key("ArrowRight"), key("Enter")];
    choices[0].dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
    ignored.push(key("ArrowRight",{isComposing:true}));
    group.addEventListener("keydown",event => event.preventDefault(),{capture:true,once:true});
    key("ArrowRight");
    group.addEventListener("click",event => event.preventDefault(),{capture:true,once:true});
    choices[1].click();
    group.parentElement.setAttribute("aria-disabled","true");
    choices[1].click();
    group.parentElement.removeAttribute("aria-disabled");
    const before = choices.indexOf(document.activeElement);
    key("ArrowLeft");
    key("Enter");
    const after = choices.indexOf(document.activeElement);
    picker.destroy();
    return {writes,ignored,before,after,changes};
  });
  assert.deepEqual(trace,{writes:0,ignored:[true,true,true],before:0,after:1,changes:[1]});
}

// Let the browser generate the actual clicks from a held Return. A repeat
// can reach Cancel before the opening spring, or the opener after dismissal.
async function dialogs(page) {
  for (const reducedMotion of ["no-preference","reduce"]) {
    await page.emulateMedia({reducedMotion});
    for (const kind of ["confirmation","default","popover"]) await exercise(kind);
  }
  async function exercise(kind) {
    await page.setContent(`<div><button id="show">Show</button></div>
      <dialog><form method="dialog"><button id="accept">Accept</button></form>
        <button id="cancel">Cancel</button><textarea hidden></textarea></dialog>`);
    const panel = await page.evaluateHandle(kind => {
      const [opener,confirm,cancel] = document.querySelectorAll("button");
      const dialog = document.querySelector("dialog");
      const results = [];
      const onClose = value => results.push(value);
      const popup = kind==="popover";
      const control = popup ? controls.mountPopover({opener,dialog,initial:cancel,onClose})
        : controls.mountConfirmation({opener,dialog,confirm,cancel,onClose,defaultReturn:kind==="default"});
      if (popup) cancel.onclick = () => control.dismiss("cancel");
      opener.parentNode.setAttribute("aria-disabled","TRUE");
      opener.click();
      opener.parentNode.removeAttribute("aria-disabled");
      opener.addEventListener("click",e => e.preventDefault(),{capture:true,once:true});
      opener.click();
      opener.focus();
      return {control,confirm,cancel,read:()=>[dialog.open,document.activeElement.id,results]};
    },kind);
    const read = () => panel.evaluate(p => p.read());
    const open = [true,"cancel",[]];
    assert.deepEqual(await read(),[false,"show",[]]);
    for (let i=0;i<3;i++) {
      await page.keyboard.down("Enter");
      assert.deepEqual(await read(),open,kind+" dismissed by the opening key");
    }
    await page.keyboard.up("Enter");
    if (kind==="default") {
      await panel.evaluate(({confirm,cancel}) => {
        confirm.parentNode.setAttribute("aria-disabled","TRUE");
        confirm.click();
        cancel.focus();
      });
      await page.keyboard.press("Tab");
      await page.keyboard.press("Enter");
      assert.deepEqual(await read(),open);
      await panel.evaluate(({confirm,cancel}) => {
        confirm.parentNode.removeAttribute("aria-disabled");
        const key = (key,extra) => document.activeElement.dispatchEvent(
          new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true,...extra}));
        cancel.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
        key("Enter");
        cancel.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
        key("Enter",{keyCode:229});
        if (/^Mac/.test(navigator.platform)) {
          if (key("Tab",{altKey:true}) || document.activeElement!==confirm) throw Error("Option-Tab missed Accept");
          if (key("Tab",{altKey:true,shiftKey:true}) || document.activeElement!==cancel) throw Error("Lost Cancel");
        }
        cancel.addEventListener("keydown",event => event.preventDefault(),{once:true});
      });
      await page.keyboard.press("Enter");
      assert.deepEqual(await read(),open,"A reserved Return activated the default");
    } else if (kind==="popover") {
      const text = page.locator("textarea");
      await text.evaluate(el => { el.hidden=false; el.focus(); });
      await page.keyboard.down("Enter");
      await page.keyboard.down("Enter");
      await page.keyboard.up("Enter");
      assert.equal(await text.inputValue(),"\n\n");
      await panel.evaluate(p => p.cancel.focus());
    }
    await page.keyboard.down("Enter");
    await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
    assert.deepEqual(await read(),[false,"show",[kind==="popover" ? "cancel" : kind==="default"]],
      kind+" reopened on focus return");
    await page.keyboard.press("Space");
    assert.deepEqual((await read()).slice(0,2),[true,"cancel"]);
    if (kind!=="popover") {
      for (const key of ["Tab","Shift+Tab"]) {
        await page.keyboard.press(key);
        assert.equal((await read())[1],"accept");
        await page.keyboard.press(key);
        assert.equal((await read())[1],"cancel");
      }
      await page.keyboard.press("Space");
      assert.deepEqual(await read(),[false,"show",[kind==="default",false]]);
    }
    await panel.evaluate(p => p.control.destroy());
    await panel.dispose();
  }
}

for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:1024,height:768},reducedMotion:"reduce"});
    const errors = [];
    page.on("pageerror",error => errors.push(error.message));
    await page.addScriptTag({content:outputFiles[0].text});
    for (const check of [search,tabs,picker,dialogs]) {
      await check(page);
      assert.deepEqual(errors,[]);
      console.log(engine.name(),browser.version(),check.name,"passed");
    }
  } finally { await browser.close(); }
}
