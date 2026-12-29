import {mountCommands, placeCommandGroup, textEditingCommands} from "../../ports/web/commands.mjs";
import {createTextDocument} from "../../ports/web/text-document.mjs";
import {mountTextEditor} from "../../ports/web/text-editor.mjs";
import {mountInspector} from "../../ports/web/navigation.mjs";
import {documentScene} from "./document-scene";

const layoutKey = "glassloom.notebook.toolbar";
type Layout = {pin: boolean; leading: boolean; hidden: boolean; detail: "label" | "system"};
const defaults: Layout = {pin:true, leading:false, hidden:false, detail:"label"};

function loadLayout(): Layout {
  try {
    const value = JSON.parse(localStorage.getItem(layoutKey) ?? "null");
    if (typeof value?.pin === "boolean" && typeof value.leading === "boolean" &&
        typeof value.hidden === "boolean" && ["label","system"].includes(value.detail)) {
      const {pin, leading, hidden, detail} = value;
      return {pin, leading, hidden, detail};
    }
  } catch { /* Storage can be denied or contain a truncated value. */ }
  return defaults;
}

export function mountNotebook(root: HTMLElement) {
  const get = (id: string) => root.querySelector<HTMLElement>("#"+id)!;
  const input = (id: string) => get(id) as HTMLInputElement;
  const title = input("title"), location = input("location");
  const shelf = get("shelf"), tools = get("tools"), custom = get("custom");
  const pin = get("pin"), details = get("details"), bar = get("commands");
  const tune = input("tune"), strength = input("strength");
  let pinned = false, focused: HTMLElement = title, previous = title;
  const copies: string[][] = [];
  // Editor selection and blur also publish an update. Replacing the Pin
  // label between mouse-down and mouse-up can cancel the browser's click.
  function label(element: HTMLElement, value: string) {
    if (element.textContent !== value) element.textContent = value;
  }
  function preview() {
    label(get("heading"), title.value || "Untitled");
    label(get("subtitle"), (pinned ? "Pinned" : "Draft") + " · " + location.value);
    get("card").toggleAttribute("data-pinned",pinned);
    label(pin, pinned ? "Unpin" : "Pin Note");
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
    done:get("done"), replaceOnCompact:get("main-note"), min:160, width:185, max:240, contentMin:450, initialFocus:tune, restoreFocus:() => previous});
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
      {id:"sidebar",items:[{id:"sidebar",get label() { return shelf.hidden ? "Show Sidebar" : "Hide Sidebar"; },shortcut:"Ctrl+Shift+S",apple:"Ctrl+Meta+S",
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
  // Keep one inspector opener and one command binding through every
  // placement. Moving the real button keeps keyboard and visual order aligned.
  let choices = loadLayout();
  const move = get("move") as HTMLButtonElement;
  function applyLayout() {
    if (choices.leading && tools.firstElementChild !== details) tools.prepend(details);
    if (!choices.leading && tools.lastElementChild !== details) tools.append(details);
    details.textContent = choices.detail === "system" ? "Inspector" : "Details";
    details.hidden = choices.hidden;
    pin.hidden = !choices.pin;
    move.disabled = choices.hidden;
    move.title = choices.leading ? "Move inspector to end" : "Move inspector to start";
    get("visibility").textContent = choices.hidden ? "Show" : "Hide";
    get("visibility").title = choices.hidden ? "Show inspector button" : "Hide inspector button";
    get("change").textContent = choices.pin ? "Remove Pin Note" : "Add Pin Note";
    get("system").title = "Use the default Inspector button";
  }
  function change(patch: Partial<Layout>) {
    choices = {...choices,...patch};
    applyLayout();
    previous.focus({preventScroll:true});
    try { localStorage.setItem(layoutKey, JSON.stringify(choices)); }
    catch { /* Keep the in-memory choices for this session. */ }
  }
  move.onclick = () => change({leading:!choices.leading});
  get("visibility").onclick = () => change({hidden:!choices.hidden});
  get("change").onclick = () => change({pin:!choices.pin});
  get("system").onclick = () => change({detail:"system",hidden:false});
  get("reset").onclick = () => change(defaults);
  applyLayout();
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
  for (const element of [tools,pin,details,custom,shelf,get("inspector"),get("desk")]) {
    layout.observe(element,{attributes:true,childList:true,attributeFilter:["hidden","data-gl-inspector-only"]});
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
