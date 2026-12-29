// Called by the extracted document launcher replay. Run the SwiftUI shortcut
// sequences against the real command groups and two independent text editors.
import assert from "node:assert/strict";

export async function editCommands(page) {
  await page.evaluate(async ()=>{
    const {mountCommands,textEditingCommands,mountTextEditor,createTextDocument} = await import("/index.mjs");
    view.destroy();
    editor.destroy();
    const host = document.querySelector(".gl-doc-board");
    host.innerHTML = `<nav></nav>
      <div><input type="text" aria-label="Name"></div>
      <div class="gl-text-editor"><textarea aria-label="Content"></textarea></div>
      <button type="button">Done</button>`;
    const [name,content] = host.querySelectorAll("input,textarea");
    const mounted = (element,initial)=>{
      const model = createTextDocument(initial);
      return {element,model,editor:mountTextEditor(element,model)};
    };
    window.fields = [mounted(name,"Shore"),mounted(content,"")];
    window.commands = mountCommands(host,{bar:host.querySelector("nav"),apple:true,
      menus:[{label:"Edit",groups:textEditingCommands()}],
      context:()=>fields.find(item=>item.element===document.activeElement)});
    host.querySelector(":scope > button").onclick = ()=>document.activeElement.blur();
  });
  const name = page.getByRole("textbox",{name:"Name"});
  const content = page.getByRole("textbox",{name:"Content"});
  const press = key=>page.keyboard.press(key);
  const history = ()=>page.evaluate(()=>[fields[0].model.text,commands.enabled("undo"),commands.enabled("redo")]);
  assert.deepEqual(await history(),["Shore",false,false]);
  await name.tap();
  await name.evaluate(el=>el.setSelectionRange(el.value.length,el.value.length));
  await page.keyboard.insertText("X");
  assert.deepEqual(await history(),["ShoreX",true,false]);
  await press("Meta+z");
  assert.deepEqual(await history(),["Shore",false,true]);
  await press("Meta+Shift+z");
  assert.deepEqual(await history(),["ShoreX",true,false]);
  await page.getByRole("button",{name:"Done"}).tap();
  assert.deepEqual(await history(),["ShoreX",false,false]);
  assert(await name.evaluate(el=>el!==document.activeElement && el.value==="ShoreX"));

  const state = ()=>content.evaluate(el=>{
    const model = fields[1].model;
    const mirror = el.previousElementSibling;
    return [el.value,model.text,el.selectionStart,el.selectionEnd,model.marked("underline"),
      [...mirror.querySelectorAll("span")].filter(span=>span.style.textDecoration==="underline").map(span=>span.textContent)];
  });
  await content.tap();
  await page.keyboard.insertText("Shore");
  await press("Meta+a");
  const plain = ["Shore","Shore",0,5,false,[]];
  assert.deepEqual(await state(),plain);
  await press("Meta+u");
  assert.deepEqual(await state(),["Shore","Shore",0,5,true,["Shore"]]);
  await press("Meta+u");
  assert.deepEqual(await state(),plain);
  await page.keyboard.insertText("Hill");
  assert.deepEqual(await state(),["Hill","Hill",4,4,false,[]]);

  // The private app clipboard uses explicit command dispatch. Never send
  // a copy/paste shortcut that could operate on the computer's clipboard.
  assert(await page.evaluate(()=>{
    const invoke = id=>commands.invoke(id);
    if (!invoke("select") || !invoke("cut") || fields[1].model.text) return false;
    fields[0].element.focus();
    if (!invoke("select") || !invoke("paste") || fields[0].model.text!=="Hill") return false;
    if (!invoke("undo") || fields[0].model.text!=="ShoreX" || fields[1].model.text) return false;
    fields[1].element.focus();
    return invoke("undo") && fields[1].model.text==="Hill";
  }));
  await content.evaluate(el=>el.setSelectionRange(0,2));
  await press("Meta+u");
  await press("Meta+a");
  assert.deepEqual(await state(),["Hill","Hill",0,4,false,["Hi"]]);
  await press("Meta+u");
  assert.deepEqual(await state(),["Hill","Hill",0,4,true,["Hill"]]);
  await press("Meta+z");
  assert.deepEqual(await state(),["Hill","Hill",0,4,false,["Hi"]]);
  return page.evaluate(()=>{
    const result = {name:fields[0].model.text,content:fields[1].model.text,mixed:fields[1].model.runs()};
    commands.destroy();
    for (const field of fields) field.editor.destroy();
    return result;
  });
}
