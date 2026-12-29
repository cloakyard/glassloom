import {createDocumentGroup} from "../../ports/web/text-document.mjs";
import {trackComposition} from "../../ports/web/contact.mjs";
import {mountTextEditor} from "../../ports/web/text-editor.mjs";
import {downloadDocument} from "../../ports/web/documents.mjs";
import {documentScene} from "./document-scene";

export function mountQuill(root: HTMLElement) {
  root.hidden = false;
  const get = <T extends HTMLElement = HTMLButtonElement>(id: string) => root.querySelector<T>("#" + id)!;
  const field = get<HTMLTextAreaElement>("editor"), picker = get<HTMLSelectElement>("draft");
  const query = get<HTMLInputElement>("query"), replacement = get<HTMLInputElement>("with");
  const status = get("status"), workspace = get("workspace"), dialog = root.querySelector("dialog")!;
  const shapes = root.querySelectorAll<HTMLButtonElement>("[data-border]");
  const styles = root.querySelectorAll<HTMLButtonElement>("[data-style]");
  const alignment = root.querySelectorAll<HTMLButtonElement>("[data-align]");
  const docs = createDocumentGroup();
  const events = new AbortController();
  const composing = trackComposition(root,events.signal);
  const first = docs.open("North pier", field.dataset.note);
  type DocumentModel = typeof first;
  let drafts = 0, clipboard = "";
  function update(doc: DocumentModel) {
    if (doc !== docs.current) return;
    const {start, end} = doc.selection;
    get("undo").disabled = !doc.canUndo;
    get("redo").disabled = !doc.canRedo;
    get("cut").disabled = start === end;
    get("paste").disabled = !clipboard;
    get("save").disabled = !doc.dirty;
    for (const button of styles) {
      button.disabled = start === end;
      if (button.dataset.style !== "plain") button.setAttribute("aria-pressed", String(doc.marked(button.dataset.style)));
    }
    for (const button of alignment) button.setAttribute("aria-pressed", String(doc.alignment === button.dataset.align));
    const words = doc.text.match(/\S+/gu)?.length ?? 0;
    get("count").textContent = words + (words === 1 ? " word" : " words") + (doc.dirty ? " · Unsaved" : "");
  }
  const editor = mountTextEditor(field, first, {onChange: update});
  const surface = documentScene(root);
  function open() {
    const doc = docs.current;
    workspace.hidden = !doc;
    get("empty").hidden = !!doc;
    get("close").disabled = get("download").disabled = get("save").disabled = !doc;
    picker.replaceChildren();
    if (!doc) picker.add(new Option("Choose a document", ""));
    for (const key of docs.keys) picker.add(new Option(key, key));
    picker.value = docs.active ?? "";
    status.textContent = "";
    if (doc) editor.setDocument(doc);
    else get("new").focus();
    surface.invalidate();
  }
  get("new").onclick = () => { docs.open("Draft " + ++drafts); open(); };
  picker.onchange = () => { if (picker.value) { docs.open(picker.value); open(); } };
  get("save").onclick = () => {
    editor.run(doc => doc.save());
    status.textContent = "Saved in this tab";
  };
  get("download").onclick = () => downloadDocument({
    name: docs.active + ".txt", blob: new Blob([docs.current.text], {type: "text/plain;charset=utf-8"}),
  });

  function discard() {
    if (dialog.dataset.action === "close") { docs.close(docs.active, {discard: true}); open(); }
    else {
      editor.run(doc => doc.reset());
      status.textContent = "Saved version restored";
    }
  }
  function request(action: string) {
    dialog.dataset.action = action;
    if (!docs.current.dirty) return discard();
    dialog.showModal();
    get("cancel").focus();
  }
  get("reset").onclick = () => request("revert");
  get("close").onclick = () => request("close");
  get("cancel").onclick = () => { dialog.close(); field.focus(); };
  get("discard").onclick = () => { dialog.close(); discard(); };

  for (const button of styles) button.onclick = () => editor.run(doc => doc.format(button.dataset.style));
  for (const button of alignment) button.onclick = () => editor.run(doc => doc.align(button.dataset.align));
  get("undo").onclick = () => editor.run(doc => doc.undo());
  get("redo").onclick = () => editor.run(doc => doc.redo());
  get("cut").onclick = () => editor.run(doc => {
    const {start, end} = doc.selection;
    clipboard = doc.text.slice(start, end);
    doc.replace("");
  });
  get("paste").onclick = () => editor.run(doc => doc.replace(clipboard));

  function find(previous: boolean) {
    editor.run(doc => {
      status.textContent = doc.find(query.value, previous) ? "Match selected" : "No matches";
    });
  }
  get("previous").onclick = () => find(true);
  get("next").onclick = () => find(false);
  get("replace").onclick = () => editor.run(doc => {
    const count = doc.replaceAll(query.value, replacement.value);
    status.textContent = count ? "Replaced " + count :
      query.value && doc.text.includes(query.value) ? "No changes" : "No matches";
  });
  for (const input of [query,replacement]) {
    input.onfocus = () => input.select();
    input.onkeydown = event => {
      if (event.key === "Enter" && !event.defaultPrevented && !composing(event)) {
        event.preventDefault();
        find(event.shiftKey);
      }
    };
  }
  function shape(name: string) {
    query.parentElement!.dataset.shape = name;
    for (const button of shapes) button.setAttribute("aria-pressed", String(button.dataset.border === name));
    surface.invalidate();
  }
  for (const button of shapes) button.onclick = () => shape(button.dataset.border!);
  shape("Round");
  picker.add(new Option("North pier", "North pier"));
  window.addEventListener("pagehide", event => {
    if (!event.persisted) {
      events.abort();
      editor.destroy();
    }
  });
}
