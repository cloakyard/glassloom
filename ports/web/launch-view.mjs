import {disabledRegion,preventReturnRepeat} from "./contact.mjs";
import {mountPresentation} from "./presentation.mjs";
import {downloadDocument} from "./documents.mjs";

// Keep the launcher mounted while dialogs own input. Dynamic text, including
// filenames, is always inserted as text. The host supplies an empty root.
export function mountDocumentLaunchView(root, {library, templates, prepareDraft, onOpen}) {
  if (root.childElementCount) throw new Error("Give the launcher an empty root");
  const drafts = templates.map(({name, text}) => library.draft(name, text));
  if (!drafts.length) throw new RangeError("Supply at least one template");
  let current = drafts[0], clipboard = null, editing = false, active, destroyed = false;
  let preparing;
  const document = root.ownerDocument;
  const selection = new Set();
  const recentButtons = new Map();
  function available(el) {
    return !destroyed && root.contains(el) && el.isConnected && !el.matches(":disabled") &&
      !disabledRegion(el) && el.getClientRects().length && getComputedStyle(el).visibility === "visible";
  }
  function element(tag, parent, text = "", cls = "") {
    const el = document.createElement(tag);
    el.textContent = text;
    if (cls) el.className = cls;
    parent.append(el);
    return el;
  }
  function button(parent, text, action) {
    const el = element("button", parent, text);
    el.type = "button";
    el.onkeydown = preventReturnRepeat;
    if (action) el.onclick = event => {
      // A retained button, or the launcher behind a modal, cannot act
      // on a different selection after this presentation has ended.
      if (event.defaultPrevented || !available(el)) return;
      if (active?.dialog.open && !active.dialog.contains(el)) return;
      action(el);
    };
    return el;
  }
  function toggle(parent, title, key, selected, changed) {
    const el = button(parent, title, () => {
      if (selected.has(key)) selected.delete(key);
      else selected.add(key);
      el.setAttribute("aria-pressed", String(selected.has(key)));
      changed();
    });
    el.setAttribute("aria-pressed", String(selected.has(key)));
    return el;
  }
  const bar = element("div", root, "", "gl-launch-bar");
  const edit = button(bar, "Edit", () => {
    if (preparing) {
      const {controller, opener} = preparing;
      ready();
      message("Cancelled");
      opener.focus({preventScroll:true});
      controller.abort();
      return;
    }
    editing = !editing;
    selection.clear();
    update();
    message(editing ? "Select recent items to forget. Files stay in the library." : "Finished editing");
    edit.focus();
  });
  bar.onkeydown = event => {
    if (preparing && event.key === "Escape" && !event.defaultPrevented && !event.isComposing) {
      event.preventDefault();
      edit.click();
    }
  };
  const choices = drafts.map(draft => button(bar, draft.name.replace(/\.[^.]+$/, ""), opener => {
    // A fresh identity for each editor, sharing the immutable template bytes.
    const file = Object.freeze({...draft});
    if (prepareDraft) prepare(file, opener);
    else show(file, "New draft", opener);
  }));
  const pick = button(bar, "Import", source => prompt("import", source));
  const body = element("div", root, "", "gl-launch-body");
  const recent = element("section", body, "", "gl-recent");
  element("h3", recent, "Recent");
  const list = element("div", recent);
  const main = element("div", body, "", "gl-current");
  const paper = element("div", main, "", "gl-paper");
  const location = element("small", paper);
  const name = element("strong", paper);
  const excerpt = element("p", paper);
  const actions = element("div", main, "", "gl-launch-actions");
  const read = button(actions, "Read", source => prompt("reader", source));
  const rename = button(actions, "Rename", source => prompt("rename", source));
  const move = button(actions, "Move", source => prompt("move", source));
  button(actions, "Copy", () => {
    clipboard = current.text;
    paste.disabled = false;
    message("Copied to the app clipboard");
  });
  const paste = button(actions, "Paste", opener =>
    show(library.draft("Clipping.txt", clipboard), "Pasted into a new draft", opener));
  button(actions, "Export", source => prompt("export", source));
  const forget = button(main, "Forget selected", () => {
    const files = [...selection];
    if (!files.every(unchanged)) return changed();
    library.forget(files.map(file => file.path));
    selection.clear();
    update();
    message("Removed from Recent. Files are unchanged.");
    edit.focus();
  });
  const status = element("div", root, "", "gl-file-status");
  status.setAttribute("role", "status");
  const shelf = element("details", root, "", "gl-library");
  element("summary", shelf, "Files in this session");
  const inventory = element("div", shelf);
  for (const el of [...bar.children, ...actions.children]) el.setAttribute("data-gl-lens", "");

  function message(text, kind = "info") {
    status.textContent = text;
    status.dataset.kind = kind;
  }
  function ready() {
    preparing = null;
    edit.textContent = "Edit";
    for (const el of [...choices, pick]) el.disabled = false;
    body.inert = shelf.inert = false;
    body.removeAttribute("aria-busy");
  }
  async function prepare(file, opener) {
    const controller = new AbortController();
    preparing = {controller, opener};
    edit.textContent = "Cancel";
    for (const el of [...choices, pick]) el.disabled = true;
    body.inert = shelf.inert = true;
    body.setAttribute("aria-busy", "true");
    message("Preparing " + file.name);
    edit.focus({preventScroll:true});
    if (controller.signal.aborted) return;
    let accepted, failure;
    try { accepted = await prepareDraft(file, {signal:controller.signal}); }
    catch (error) {
      accepted = false;
      if (error?.name !== "AbortError") failure = error?.message || "Unable to prepare document";
    }
    if (controller.signal.aborted) return;
    ready();
    if (!available(opener)) {
      message("Cancelled");
      return;
    }
    if (accepted === false) {
      message(failure || "Cancelled", failure ? "error" : "info");
      opener.focus({preventScroll:true});
    } else show(file, "New draft", opener);
  }
  function unchanged(file) {
    // A host can move a file and reuse its path before the next activation.
    try { return library.lookup(file.path) === file; }
    catch { return false; }
  }
  function changed() {
    selection.clear();
    update();
    message("The file changed. Open it again.", "error");
    edit.focus({preventScroll:true});
  }
  function openSaved(file, opener) {
    if (!unchanged(file)) return changed();
    show(file, "Opened", opener);
  }
  function update() {
    edit.textContent = editing ? "Done" : "Edit";
    for (const el of [...choices, pick]) el.disabled = editing;
    actions.hidden = editing;
    shelf.hidden = editing;
    forget.hidden = !editing;
    forget.disabled = !selection.size;
    list.replaceChildren();
    recentButtons.clear();
    const recents = library.recents;
    if (!recents.length) element("p", list, "No recent files");
    for (const file of recents) {
      const open = editing ? toggle(list, file.name, file, selection, () => {
        forget.disabled = !selection.size;
      }) : button(list, file.name, opener => openSaved(file, opener));
      open.title = file.path;
      if (!editing) recentButtons.set(file, open);
    }
    preview();
    inventory.replaceChildren();
    for (const file of library.files) {
      const row = element("div", inventory);
      const open = button(row, file.path, opener => openSaved(file, opener));
      open.disabled = !/\.(txt|md)$/i.test(file.name);
      const download = button(row, "Download", () => {
        if (!unchanged(file)) return changed();
        downloadDocument(file);
      });
      download.setAttribute("aria-label", "Download " + file.path);
    }
  }
  function preview() {
    recentButtons.get(current)?.setAttribute("aria-current", "true");
    location.textContent = current.folder ?? "Draft";
    name.textContent = current.name;
    excerpt.textContent = current.text.split(/\r?\n/, 1)[0];
    paper.dataset.saved = String(!!current.path);
    read.disabled = !current.path;
    rename.disabled = !current.path || current.folder === "Inbox";
    move.disabled = current.folder !== "Shelf";
    paste.disabled = clipboard === null;
  }
  function show(file, text, focus, mode) {
    recentButtons.get(current)?.removeAttribute("aria-current");
    current = file;
    // Selecting an existing file or a template leaves both lists intact,
    // preserving focus and scroll position even in large libraries.
    if (mode) update();
    else preview();
    message(text + " · " + file.name, "success");
    focus.focus({preventScroll: true});
    if (!destroyed && current === file && (!mode || mode === "import")) onOpen?.(file);
  }

  function prompt(mode, opener) {
    // A host may close the native dialog and open another in the same task.
    // Settle the previous picker before constructing any new actions.
    if (active?.dialog.open) return;
    active?.modal.dismiss();
    if (active || destroyed) return;
    const dialog = element("dialog", root, "", "gl-file-dialog");
    const source = current;
    let request, completed = false;
    function live() {
      return !destroyed && active?.dialog === dialog && dialog.matches(":modal");
    }
    async function commit(operation, text) {
      if (request || !live()) return;
      request = new AbortController();
      let file;
      try { file = await operation(request.signal); }
      catch (error) {
        if (!live()) return;
        completed = true;
        modal.dismiss();
        if (!destroyed && !active) message(error.message, "error");
        return;
      }
      if (!live()) return;
      completed = true;
      modal.dismiss();
      if (!destroyed && !active) show(file, text, mode === "move" ? read : opener, mode);
    }

    const titles = {import: "Import files", rename: "Rename file", export: "Export a copy",
      move: "Move to Archive", reader: "Folio Reader"};
    const title = titles[mode];
    dialog.dataset.mode = mode;
    dialog.setAttribute("aria-label", title);
    element("h3", dialog, mode === "reader" ? current.name : title);
    let focus, close;
    if (mode === "reader") {
      element("pre", dialog, current.text);
      focus = close = button(dialog, "Close");
    } else {
      const files = new Set();
      const footer = document.createElement("div");
      footer.className = "gl-file-footer";
      const labels = {import: "Import files", rename: "Rename", export: "Save to Shelf", move: "Move file"};
      const confirm = button(footer, labels[mode], () => commit(() => {
        if (mode === "import") return library.open([...files])[0];
        if (mode === "export") return library.exportCopy(source, field.value);
        if (!unchanged(source)) throw new Error("The file changed. Open it again.");
        if (mode === "rename") return library.rename(source.path, field.value);
        return library.move(source.path, "Archive");
      }, mode === "import" ? "Imported " + files.size : {rename:"Renamed", move:"Moved", export:"Exported"}[mode]));
      focus = close = button(footer, "Cancel");
      let field;
      if (mode === "import") {
        element("p", dialog, "Choose UTF-8 text or Markdown files up to 64 KiB each.");
        const options = element("div", dialog, "", "gl-file-options");
        confirm.disabled = true;
        for (const file of library.files.filter(f => f.folder === "Inbox")) {
          toggle(options, file.name, file.path, files, () => { confirm.disabled = !files.size; });
        }
        const picker = element("input", dialog);
        picker.type = "file";
        picker.accept = ".txt,.md";
        picker.multiple = true;
        picker.hidden = true;
        const choose = button(dialog, "Choose from device", () => picker.click());
        picker.oncancel = () => { if (live() && !request) modal.dismiss(); };
        picker.onchange = () => {
          if (!live() || request) return;
          const batch = Array.from(picker.files);
          if (!batch.length) return modal.dismiss();
          dialog.setAttribute("aria-busy","true");
          choose.disabled = confirm.disabled = true;
          for (const option of options.children) option.disabled = true;
          close.focus();
          // The native close event is queued. Stop a pending read as soon
          // as dialog.close() removes the open attribute.
          const observer = new MutationObserver(() => { if (!dialog.open) request.abort(); });
          observer.observe(dialog, {attributes:true, attributeFilter:["open"]});
          commit(async signal => (await library.importFiles(batch,{signal}))[0],
            "Imported " + batch.length).finally(() => observer.disconnect());
        };
      } else if (mode === "move") {
        element("p", dialog, current.path + " → Archive/" + current.name);
      } else {
        const label = element("label", dialog, "File name");
        field = element("input", label);
        const dot = current.name.lastIndexOf(".");
        field.value = mode === "rename" ? current.name.slice(0,dot) : current.name;
        field.onkeydown = e => {
          if (e.defaultPrevented || e.key !== "Enter" || e.isComposing || e.keyCode === 229) return;
          e.preventDefault();
          if (!e.repeat) confirm.click();
        };
        if (mode === "rename") {
          element("small", dialog, "Extension stays " + current.name.slice(dot));
          focus = field;
        } else element("small", dialog, "Shelf keeps existing files. Choose a new name to save another copy.");
      }
      dialog.append(footer);
    }
    const modal = mountPresentation(dialog, {
      initial:focus, closeButton:close,
      onDismiss() {
        request?.abort();
        modal.destroy();
        dialog.remove();
        if (active?.dialog !== dialog) return;
        active = null;
        if (!completed && !destroyed && mode !== "reader") message("Cancelled");
      },
    });
    active = {dialog,modal};
    modal.open(opener);
    if (mode === "rename") focus.select();
  }
  update();
  message("Choose a template or import a file");
  return {get current() { return current; }, destroy() {
    if (destroyed) return;
    destroyed = true;
    preparing?.controller.abort();
    active?.modal.destroy();
    recentButtons.clear();
    selection.clear();
    root.replaceChildren();
  }};
}
