import {mountTouchSlider} from "../../ports/web/slider.mjs";
import {trackComposition} from "../../ports/web/contact.mjs";
import {createWindowGroup, showAlert} from "../../ports/web/windows.mjs";
import {createTextDocument} from "../../ports/web/text-document.mjs";
import {mountTextEditor} from "../../ports/web/text-editor.mjs";
import {textEditingCommands} from "../../ports/web/commands.mjs";
import {documentScene} from "./document-scene";
import styles from "./studio.css?raw";

export function mountStudio(root: HTMLElement) {
  const get = (id: string) => root.querySelector<HTMLElement>("#" + id)!;
  const strength = get("strength") as HTMLInputElement;
  const detached = get("detached") as HTMLInputElement;
  const all = get("all") as HTMLSelectElement;
  const saved: string[] = [];
  const edits = textEditingCommands().flatMap(group => group.items);
  let reviews = 0, cancelled = 0;
  const desk = () => { window.focus(); get("new").focus(); };
  detached.checked = matchMedia("(min-width: 760px) and (pointer: fine)").matches;
  strength.value = "50";
  const windows = createWindowGroup(get("windows"), {
    styles, detached: () => detached.checked, returnFocus: get("new"), onChange: refresh,
  });
  function refresh() {
    get("status").textContent = `Reviewed ${reviews} · Cancelled ${cancelled} · Glass ${strength.value}%`;
    all.disabled = !saved.length;
    all.replaceChildren(new Option("All Drafts",""));
    saved.forEach((text, index) => {
      const id = index + 1;
      const name = (text || "Untitled") + (windows.isOpen(id) ? " · Open" : "");
      all.add(new Option(id + "   " + name, String(id)));
      if (id <= 2) {
        get("saved"+id).textContent = name;
        (get("open"+id) as HTMLButtonElement).disabled = false;
      }
    });
  }
  function panel(element: HTMLElement, title: string, label: string) {
    const doc = element.ownerDocument;
    const heading = doc.createElement("h2"), caption = doc.createElement("label");
    const input = doc.createElement("input"), output = doc.createElement("output");
    heading.textContent = title;
    caption.append(label, input);
    input.setAttribute("aria-label", label);
    element.append(heading,caption);
    function button(name: string, action: () => void) {
      const control = doc.createElement("button");
      control.textContent = name;
      control.onclick = action;
      element.append(control);
    }
    return {input,output,button};
  }
  function shortcut(event: KeyboardEvent, close?: () => void) {
    if (event.defaultPrevented || event.isComposing || event.keyCode === 229 || event.altKey || event.shiftKey ||
      !(event.ctrlKey || event.metaKey)) return;
    const commands: Record<string, (() => void) | undefined> = {
      "1": () => draft(1), "2": () => draft(2), n: create, l: desk, w: close,
      u: tools, t: () => windows.toggle("tools", utility), r: () => alert(false), d: () => alert(true),
    };
    const action = commands[event.key.toLowerCase()];
    if (action) { event.preventDefault(); action(); }
  }
  function draft(id: number) {
    if (saved[id-1] === undefined) return;
    const title = "Draft " + id;
    windows.show(id, {title, mount({element, close, signal}) {
      const {input,button,output} = panel(element, title, "Title");
      const composing = trackComposition(element,signal);
      const model = createTextDocument(saved[id-1]);
      const editor = mountTextEditor(input, model, {onChange: () => {
        output.textContent = model.text === saved[id-1] ? "Saved" : "Unsaved changes";
      }});
      const target = {model, editor};
      function save() {
        saved[id-1] = model.text;
        output.textContent = "Saved";
        refresh();
        input.focus();
      }
      button("Save",save);
      button("Writing desk",desk);
      button("Tools",tools);
      button("Close",close);
      element.append(element.ownerDocument.createElement("br"));
      for (const edit of edits) button(edit.label, () => { if (edit.enabled(target)) edit.run(target); });
      element.append(output);
      element.addEventListener("keydown", (event: KeyboardEvent) => {
        if (event.defaultPrevented || composing(event) || event.altKey) return;
        if ((event.ctrlKey || event.metaKey) && !event.shiftKey) {
          const key = event.key.toUpperCase();
          const edit = edits.find(item => item.shortcut === "Ctrl+" + key);
          if (key === "S") { event.preventDefault(); save(); }
          else if (edit && event.target === input) {
            event.preventDefault();
            if (edit.enabled(target)) edit.run(target);
          }
        }
        shortcut(event,close);
      });
      return {focus() { input.focus(); input.select(); }, destroy: editor.destroy};
    }});
  }
  function create() {
    const id = saved.length + 1;
    saved.push(id === 1 ? "North" : id === 2 ? "Lake" : "Draft " + id);
    draft(id);
  }
  const utility = {title: "Desk Tools", width: 360, height: 222, mount({element, close, signal}) {
    const {input,button,output} = panel(element,utility.title,"Glass strength");
    input.type = "range";
    input.min = "0"; input.max = "1"; input.step = "0.05";
    function sync() {
      input.valueAsNumber = strength.valueAsNumber / 100;
      output.textContent = strength.value + "%";
    }
    const slider = mountTouchSlider(input);
    input.oninput = () => {
      strength.valueAsNumber = Math.round(input.valueAsNumber * 100);
      strength.dispatchEvent(new Event("input"));
    };
    strength.addEventListener("input",sync,{signal});
    sync();
    button("Done",close);
    element.append(output);
    element.addEventListener("keydown", (e: KeyboardEvent) => shortcut(e,close));
    return {focus: () => input.focus(), destroy:slider.destroy};
  }};
  function tools() { windows.show("tools",utility); }
  function alert(destructive: boolean) {
    const scene = showAlert(windows, destructive ? "clear" : "review", {
      title: destructive ? "Clear reviews" : "Review drafts",
      message: destructive ? "Remove the review count?" : "Add a review to this workspace?",
      accept: destructive ? "Clear" : "Review", destructive,
      onResult(ok: boolean) {
        if (!ok) cancelled++;
        else reviews = destructive ? 0 : reviews + 1;
        refresh();
      },
    });
    scene.element.onkeydown = (event: KeyboardEvent) => shortcut(event,scene.close);
  }

  get("new").onclick = create;
  get("open1").onclick = () => draft(1);
  get("open2").onclick = () => draft(2);
  get("review").onclick = () => alert(false);
  get("clear").onclick = () => alert(true);
  windows.bindVisibility(get("tools"),"tools",utility,{open:"Show Tools",close:"Hide Tools"});
  all.onchange = () => { const id = Number(all.value); all.value = ""; draft(id); };
  // Inline and detached scenes own their shortcuts. Do not handle a key
  // again when the draft left it to the input method.
  root.addEventListener("keydown", e => {
    if (!(e.target as HTMLElement).closest(".gl-window")) shortcut(e);
  });
  strength.addEventListener("input",refresh);
  root.hidden = false;
  refresh();
  documentScene(root);
}
