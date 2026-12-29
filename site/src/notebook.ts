import {mountCommands, placeCommandGroup, textEditingCommands} from "../../ports/web/commands.mjs";
import {createTextDocument} from "../../ports/web/text-document.mjs";
import {mountTextEditor} from "../../ports/web/text-editor.mjs";
import {mountInspector} from "../../ports/web/navigation.mjs";
import {documentScene} from "./document-scene";

export function mountNotebook(root: HTMLElement) {
  const get = (id: string) => root.querySelector<HTMLElement>("#"+id)!;
  const input = (id: string) => get(id) as HTMLInputElement;
  const title = input("title"), location = input("location");
  const shelf = get("shelf"), tools = get("tools"), custom = get("custom");
  const pin = get("pin"), details = get("details"), bar = get("commands");
  const tune = input("tune"), strength = input("strength");
  let pinned = false, focused: HTMLElement = title, previous = title;
  const copies: string[][] = [];
  function preview() {
    get("heading").textContent = title.value || "Untitled";
    get("subtitle").textContent = (pinned ? "Pinned" : "Draft") + " · " + location.value;
    get("card").toggleAttribute("data-pinned",pinned);
    pin.textContent = pinned ? "Unpin" : "Pin Note";
  }
  const fields = [title,location].map(element => {
    const model = createTextDocument(element.value);
    const editor = mountTextEditor(element, model, {onChange: preview});
    element.addEventListener("focus", () => { if (focused !== element) element.select(); });
    return {element,model,editor};
  });
  root.addEventListener("focusin", e => {
    const node = e.target as HTMLElement;
    if (bar.contains(node) || node.closest('[role="menu"]')) return;
    if ([title,location].includes(node as HTMLInputElement)) previous = node as HTMLInputElement;
    // Remember every non-menu target. Leaving a text field for an option
    // outside the inspector must retire its editing commands as well.
    focused = node;
  });
  const inspector = mountInspector(get("desk"), {opener:details, panel:get("inspector"), divider:get("divider"),
    done:get("done"), min:160, width:185, max:240, contentMin:450, initialFocus:tune, restoreFocus:() => previous});
  function togglePin() { pinned = !pinned; preview(); }
  function customize() {
    custom.hidden = !custom.hidden;
    previous.focus({preventScroll:true});
  }
  const file = placeCommandGroup(placeCommandGroup([
    {id:"new",items:[]}, {id:"print",items:[{id:"print",label:"Print…",run:() => window.print()}]},
  ], "new", "after", {id:"draft",items:[{id:"draft",label:"Mark Draft",run() { pinned = false; preview(); }}]}),
  "print", "replace", {id:"snapshot",items:[{
    id:"snapshot",label:"Save Snapshot",shortcut:"Ctrl+P",run() {
      get("snapshot").textContent = ["Snapshot",title.value,location.value].join(" · ");
    },
  }]});
  const menus = [
    {label:"File",groups:file},
    {label:"Edit",groups:textEditingCommands()},
    {label:"View",groups:[
      {id:"sidebar",items:[{id:"sidebar",label:"Toggle Sidebar",shortcut:"Ctrl+Shift+S",apple:"Ctrl+Meta+S",
        run() {
          if (shelf.contains(document.activeElement)) title.focus();
          shelf.hidden = !shelf.hidden;
        }}]},
      {id:"inspector",items:[{id:"inspector",label:"Toggle Inspector",shortcut:"Ctrl+Shift+I",apple:"Ctrl+Meta+I",
        run:() => inspector.shown ? inspector.dismiss() : inspector.open()}]},
      {id:"tools",items:[
        {id:"toolbar",label:"Toggle Toolbar",shortcut:"Ctrl+Shift+T",apple:"Meta+Alt+T",run() {
          tools.hidden = !tools.hidden;
          custom.hidden = true;
          if (tools.hidden && ![title,location].includes(focused as HTMLInputElement)) title.focus();
        }},
        {id:"custom",label:"Customize Toolbar…",enabled:() => !tools.hidden,run:customize},
      ]},
    ]},
    {label:"Notebook",groups:[{id:"note",items:[
      {id:"pin",label:"Pin Note",shortcut:"Ctrl+Shift+P",run:togglePin},
      {id:"archive",label:"Archive Copy",shortcut:"Ctrl+Shift+K",enabled:() => pinned,run() {
        copies.push([title.value,location.value]);
        get("archive").textContent = "Archive · " + copies.length;
      }},
    ]}]},
  ];
  const commands = mountCommands(root,{bar,menus,touchPlacement:"avoid-overlap",
    context:() => fields.find(item => item.element === focused) ?? {element:focused}});
  for (const button of bar.querySelectorAll("button")) button.setAttribute("data-gl-lens","");
  pin.onclick = () => commands.invoke("pin");
  get("entry").onclick = () => title.focus();
  get("finish").onclick = () => commands.invoke("custom");
  get("change").onclick = () => {
    pin.hidden = !pin.hidden;
    get("change").textContent = pin.hidden ? "Add Pin Note" : "Remove Pin Note";
    previous.focus({preventScroll:true});
  };
  root.hidden = false;
  const glass = documentScene(root);
  tune.oninput = () => {
    strength.value = tune.value;
    strength.dispatchEvent(new Event("input"));
  };
  strength.addEventListener("input", () => {
    tune.value = strength.value;
    get("amount").textContent = strength.value+"%";
  });
  const observer = new MutationObserver(() => {
    get("pending").hidden = !strength.disabled;
  });
  observer.observe(strength,{attributes:true,attributeFilter:["disabled"]});
  const layout = new MutationObserver(() => glass.invalidate());
  for (const element of [tools,pin,custom,shelf,get("inspector"),get("desk")]) {
    layout.observe(element,{attributes:true,attributeFilter:["hidden","data-stacked"]});
  }
  title.focus({preventScroll:true});
  title.select();
  window.addEventListener("pagehide", event => {
    if (event.persisted) return;
    observer.disconnect();
    layout.disconnect();
    commands.destroy();
    inspector.destroy();
    for (const {editor} of fields) editor.destroy();
  });
}
