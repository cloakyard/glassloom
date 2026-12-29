// Exercise native field selection through the packaged editor and Edit menu.
// The clipboard belongs to this command set. No system clipboard is involved.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {isDeepStrictEqual} from "node:util";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2];
assert(folder,"Pass an extracted Web package or the output of ports/web/build.mjs");
const [version] = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert(version,"Missing Web package");

async function mount({kind,closed,mode}) {
  const {createTextDocument,mountTextEditor,mountCommands,textEditingCommands} = await import("/index.mjs");
  const host = document.createElement("article");
  document.body.replaceChildren(host);
  const scope = closed ? host.attachShadow({mode:"closed"}) : host;
  scope.innerHTML = '<link rel="stylesheet" href="/commands.css"><section><nav></nav><div></div></section>';
  const root = scope.querySelector("section"), field = document.createElement(kind);
  root.querySelector("div").append(field);
  const initial = kind==="input" ? "North Lake Shore" : "North\nLake Shore";
  const model = createTextDocument(initial), editor = mountTextEditor(field,model);
  const selected = mode==="cut-all" ? [0,initial.length] : [6,10];
  const [id,test] = mode.split("-"), revoke = test==="revoke";
  const groups = textEditingCommands();
  const item = groups.flatMap(g=>g.items).find(i=>i.id===id);
  let allowed = true, runs = 0, restore;
  const {enabled,run} = item;
  item.enabled = target=>allowed && enabled(target);
  item.run = target=>{ runs++; run(target); };
  const bar = root.querySelector("nav");
  const menu = mountCommands(root,{bar,context:()=>({element:field,editor,model}),
    menus:[{label:"Edit",groups}]});
  const panel = root.querySelector('[role="menu"]');
  const focus = ()=>field.getRootNode().activeElement;
  const range = ()=>[field.selectionStart,field.selectionEnd];
  const snapshot = ()=>({text:field.value,range:range(),model:[model.selection.start,model.selection.end],
    same:model.text===field.value,focused:focus()===field,closed:!panel.matches(":popover-open"),undo:model.canUndo,runs});
  field.focus();
  field.setSelectionRange(selected[1],selected[1]);
  const button = menu.triggers[0].getBoundingClientRect();
  window.trial = {
    arm() {
      const active = focus();
      if (!panel.matches(":popover-open") || !panel.contains(active) || active.disabled ||
          active.getAttribute("aria-label")!==item.label) throw Error("Wrong menu selection");
      field.addEventListener("focus",()=>{
        restore = [...range(),model.selection.start,model.selection.end];
        if (revoke) allowed = false;
      },{once:true});
    },
    result:()=>({restore,state:snapshot()}),
    paste() {
      field.setSelectionRange(initial.length,initial.length);
      menu.invoke("paste");
      return snapshot();
    },
    clear() {
      menu.destroy();
      editor.destroy();
      delete window.trial;
    },
  };
  return {center:[button.x+button.width/2,button.y+button.height/2],initial,selected,revoke,id};
}

async function replay(page,params) {
  const {center,initial,selected,revoke,id} = await page.evaluate(mount,params);
  const expected = (text,range,undo)=>({text,range,model:range,same:true,focused:true,closed:true,
    undo,runs:revoke?0:1});
  let restoredRange;
  try {
    if (params.mode==="cut-all") await page.keyboard.press("ControlOrMeta+a");
    else for (let i=selected[0];i<selected[1];i++) await page.keyboard.press("Shift+ArrowLeft");
    const start = (await page.evaluate(()=>trial.result())).state;
    assert.deepEqual(start,{...expected(initial,selected,false),runs:0},"starting selection");
    await page.mouse.click(...center);
    await page.keyboard.press("Home");
    if (id==="copy") await page.keyboard.press("ArrowDown");
    await page.evaluate(()=>trial.arm());
    await page.keyboard.press("Enter");
    const {restore,state} = await page.evaluate(()=>trial.result());
    if (!restore) throw Error("Missing editor focus");
    restoredRange = restore;
    const [a,b] = selected, cut = !revoke && id==="cut";
    const removed = initial.slice(0,a)+initial.slice(b);
    if (cut) await page.keyboard.press("ControlOrMeta+z");
    const restored = (await page.evaluate(()=>trial.result())).state;
    const pasted = await page.evaluate(()=>trial.paste());
    const appended = revoke ? initial : initial+initial.slice(a,b);
    if (!revoke) await page.keyboard.press("ControlOrMeta+z");
    const final = (await page.evaluate(()=>trial.result())).state;
    assert.deepEqual(state,cut ? expected(removed,[a,a],true) : expected(initial,selected,false),"dispatch");
    assert.deepEqual(restored,expected(initial,selected,false),"restore original selection");
    assert.deepEqual(pasted,expected(appended,[appended.length,appended.length],!revoke),"private clipboard");
    assert.deepEqual(final,expected(initial,[initial.length,initial.length],false),"undo paste");
    return restore;
  } catch(error) {
    if (!(error instanceof assert.AssertionError)) throw error;
    return {failure:error.message.split("\n")[0],restore:restoredRange,actual:error.actual};
  } finally { await page.evaluate(()=>trial.clear()); }
}

// The app shares its clipboard across editors. A single-line destination
// must convert line breaks before the history entry and caret are stored.
async function checkMixedEditors(page,closed,apple) {
  const text = "North\r\n🌊\tShore";
  const fixture = await page.evaluateHandle(async ({closed,apple,text}) => {
    const {createTextDocument,mountTextEditor,mountCommands,textEditingCommands} = await import("/index.mjs");
    const host = document.createElement("article");
    document.body.replaceChildren(host);
    const scope = closed ? host.attachShadow({mode:"closed"}) : host;
    scope.innerHTML = "<section><nav></nav><div><textarea></textarea></div><div><input></div></section>";
    const root = scope.querySelector("section"), bar = root.querySelector("nav");
    function mount(tag,value) {
      const element = root.querySelector(tag), model = createTextDocument(value);
      return {element,model,editor:mountTextEditor(element,model)};
    }
    const note = mount("textarea",text), title = mount("input","a_b");
    const menu = mountCommands(root,{bar,apple,menus:[{label:"Edit",groups:textEditingCommands()}],
      context:()=>[note,title].find(({element})=>element.getRootNode().activeElement===element)});
    function state({element,model}) {
      return [element.value,model.text,element.selectionStart,element.selectionEnd,
        model.selection.start,model.selection.end,model.canUndo];
    }
    function key(field,init,cancel = false) {
      const event = new KeyboardEvent("keydown",{bubbles:true,cancelable:true,...init});
      if (cancel) event.preventDefault();
      return field.dispatchEvent(event);
    }
    return {
      marked() {
        const field = note.element;
        field.focus();
        menu.invoke("undo");
        menu.invoke("select");
        // At composition boundaries the only signal can be keyCode 229.
        // The field also owns formatting shortcuts outside the command set.
        const modifier = apple ? {metaKey:true} : {ctrlKey:true};
        const format = key(field,{key:"b",...modifier,keyCode:229});
        key(field,{key:"i",...modifier},true);
        const cut = key(field,{key:"x",...modifier,keyCode:229});
        field.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
        const during = key(field,{key:"v",...modifier});
        field.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
        const down = key(menu.triggers[0],{key:"ArrowDown",keyCode:229});
        return {format,cut,during,down,state:state(note),expanded:menu.triggers[0].getAttribute("aria-expanded")};
      },
      paste() {
        note.element.focus();
        menu.invoke("select");
        menu.invoke("copy");
        title.element.focus();
        title.element.setSelectionRange(1,2,"backward");
        menu.invoke("paste");
        return state(title);
      },
      title(id) {
        if (id) menu.invoke(id);
        return state(title);
      },
      append() {
        note.element.focus();
        note.element.setSelectionRange(note.model.text.length,note.model.text.length);
        menu.invoke("paste");
        return state(note);
      },
      clear() {
        menu.destroy();
        note.editor.destroy();
        title.editor.destroy();
        host.remove();
      },
    };
  },{closed,apple,text});
  const lines = text.replace("\r\n","\n"), flat = lines.replace(/[\n\t]/g," ");
  const expected = (value,start,end=start,undo=true) => [value,value,start,end,start,end,undo];
  const caret = flat.length+1, inserted = expected("a"+flat+"b",caret);
  try {
    const pasted = await fixture.evaluate(t=>t.paste());
    await page.keyboard.type("X");
    const result = await fixture.evaluate(t=>({typed:t.title(),undoTyping:t.title("undo"),
      undoPaste:t.title("undo"),redo:t.title("redo"),append:t.append(),ime:t.marked()}));
    const actual = {pasted,...result};
    const wanted = {pasted:inserted,typed:expected("a"+flat+"Xb",caret+1),undoTyping:inserted,
      undoPaste:expected("a_b",1,2,false),redo:inserted,append:expected(lines+lines,2*lines.length),
      ime:{format:true,cut:true,during:true,down:true,state:expected(lines,0,lines.length,false),expanded:"false"}};
    const failures = Object.keys(wanted).filter(key=>!isDeepStrictEqual(actual[key],wanted[key]));
    return {actual,failures};
  } finally {
    await fixture.evaluate(t=>t.clear());
    await fixture.dispose();
  }
}

let failures = 0;
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:900}});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      if(path==="/") return route.fulfill({contentType:"text/html",body:"<!doctype html><body>"});
      return route.fulfill({path:join(folder,version,path)});
    });
    await page.goto("http://localhost/");
    for (const closed of [false,true]) for (const apple of [false,true]) {
      const result = await checkMixedEditors(page,closed,apple);
      failures += result.failures.length;
      console.log(JSON.stringify({version,engine:engine.name(),browser:browser.version(),kind:"mixed",closed,apple,...result}));
    }
    for (const kind of ["input","textarea"]) for (const closed of [false,true]) {
      const results = {};
      for (const mode of ["cut-all","cut-range","copy-range","cut-revoke","copy-revoke"]) {
        results[mode] = await replay(page,{kind,closed,mode});
        if (results[mode].failure) failures++;
      }
      console.log(JSON.stringify({version,engine:engine.name(),browser:browser.version(),kind,closed,results}));
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally { await browser.close(); }
}
if (!process.argv.includes("--baseline")) assert.equal(failures,0,"Field selection trials failed");
