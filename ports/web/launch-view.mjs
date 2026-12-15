import {downloadDocument} from "./documents.mjs";

// Keep the launcher mounted while dialogs own input. Dynamic text, including
// filenames, is always inserted as text. The host supplies an empty root.
export function mountDocumentLaunchView(root, {library, templates}) {
  const drafts = templates.map(({name, text}) => library.draft(name, text));
  if (!drafts.length) throw new RangeError("Supply at least one template");
  let current = drafts[0], clipboard = null, editing = false, job;
  const selection = new Set();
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
    el.onclick = action;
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
    editing = !editing;
    selection.clear();
    update();
    message(editing ? "Select recent items to forget. Files stay in the library." : "Finished editing");
    (editing ? edit : first).focus();
  });
  const choices = drafts.map(draft => button(bar, draft.name.replace(/\.[^.]+$/, ""), () => {
    show(draft, "New draft");
  }));
  const first = choices[0];
  const pick = button(bar, "Import", () => prompt("import"));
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
  const read = button(actions, "Read", () => prompt("reader"));
  const rename = button(actions, "Rename", () => prompt("rename"));
  const move = button(actions, "Move", () => prompt("move"));
  const copy = button(actions, "Copy", () => {
    clipboard = current.text;
    paste.disabled = false;
    message("Copied to the app clipboard");
  });
  const paste = button(actions, "Paste", () => show(library.draft("Clipping.txt", clipboard), "Pasted into a new draft"));
  button(actions, "Export", () => prompt("export"));
  const forget = button(main, "Forget selected", () => {
    library.forget(selection);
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
  const dialog = element("dialog", root, "", "gl-file-dialog");
  const picker = element("input", root);
  picker.type = "file";
  picker.accept = ".txt,.md";
  picker.multiple = true;
  picker.hidden = true;
  for (const el of [...bar.children, ...actions.children]) el.setAttribute("data-gl-lens", "");

  function message(text, kind = "info") {
    status.textContent = text;
    status.dataset.kind = kind;
  }
  function update() {
    edit.textContent = editing ? "Done" : "Edit";
    for (const el of [...choices, pick]) el.disabled = editing;
    actions.hidden = editing;
    shelf.hidden = editing;
    forget.hidden = !editing;
    forget.disabled = !selection.size;
    list.replaceChildren();
    const recents = library.recents;
    if (!recents.length) element("p", list, "No recent files");
    for (const file of recents) {
      const open = editing ? toggle(list, file.name, file.path, selection, () => {
        forget.disabled = !selection.size;
      }) : button(list, file.name, () => show(file, "Opened"));
      open.title = file.path;
      if (!editing && file.path === current.path) open.setAttribute("aria-current", "true");
    }
    location.textContent = current.folder ?? "Draft";
    name.textContent = current.name;
    excerpt.textContent = current.text.split(/\r?\n/, 1)[0];
    paper.dataset.saved = String(!!current.path);
    read.disabled = !current.path;
    rename.disabled = !current.path || current.folder === "Inbox";
    move.disabled = current.folder !== "Shelf";
    paste.disabled = clipboard === null;
    inventory.replaceChildren();
    for (const file of library.files) {
      const row = element("div", inventory);
      const open = button(row, file.path, () => show(file, "Opened"));
      open.disabled = !/\.(txt|md)$/i.test(file.name);
      const download = button(row, "Download", () => downloadDocument(file));
      download.setAttribute("aria-label", "Download " + file.path);
    }
  }
  function show(file, text) {
    current = file;
    update();
    message(text + " · " + file.name, "success");
    first.focus({preventScroll: true});
  }
  function close() {
    job?.abort();
    job = null;
    const mode = dialog.dataset.mode;
    dialog.close();
    (mode === "rename" ? rename : mode === "reader" ? read : first).focus({preventScroll: true});
  }
  function cancel() {
    close();
    message("Cancelled");
  }
  dialog.oncancel = event => { event.preventDefault(); cancel(); };

  // Only commit results belonging to this dialog. Escape can cancel a read
  // even after the platform file chooser has returned.
  async function commit(operation, text) {
    if (job) return;
    const request = job = new AbortController();
    try {
      const file = await operation(request.signal);
      if (job !== request) return;
      const renamed = dialog.dataset.mode === "rename";
      close();
      show(file, text);
      if (renamed) rename.focus();
    } catch (error) {
      if (job !== request) return;
      close();
      message(error.message, "error");
    }
  }
  picker.onchange = () => {
    const files = Array.from(picker.files);
    picker.value = "";
    if (files.length && dialog.open && dialog.dataset.mode === "import") {
      commit(async signal => (await library.importFiles(files, {signal}))[0], "Imported " + files.length);
    }
  };

  function prompt(mode) {
    const titles = {import: "Import files", rename: "Rename file", export: "Export a copy",
      move: "Move to Archive", reader: "Folio Reader"};
    const title = titles[mode];
    dialog.replaceChildren();
    dialog.dataset.mode = mode;
    dialog.setAttribute("aria-label", title);
    element("h3", dialog, mode === "reader" ? current.name : title);
    let focus;
    if (mode === "reader") {
      element("pre", dialog, current.text);
      focus = button(dialog, "Close", close);
    } else {
      const files = new Set();
      const footer = document.createElement("div");
      footer.className = "gl-file-footer";
      const labels = {import: "Import files", rename: "Rename", export: "Save to Shelf", move: "Move file"};
      const confirm = button(footer, labels[mode], () => commit(() => {
        if (mode === "import") return library.open([...files])[0];
        if (mode === "rename") return library.rename(current.path, field.value);
        if (mode === "move") return library.move(current.path, "Archive");
        return library.exportCopy(current, field.value);
      }, mode === "import" ? "Imported " + files.size : {rename:"Renamed", move:"Moved", export:"Exported"}[mode]));
      focus = button(footer, "Cancel", cancel);
      let field;
      if (mode === "import") {
        element("p", dialog, "Choose UTF-8 text or Markdown files up to 64 KiB each.");
        const options = element("div", dialog, "", "gl-file-options");
        confirm.disabled = true;
        for (const file of library.files.filter(f => f.folder === "Inbox")) {
          toggle(options, file.name, file.path, files, () => { confirm.disabled = !files.size; });
        }
        button(dialog, "Choose from device", () => picker.click());
      } else if (mode === "move") {
        element("p", dialog, current.path + " → Archive/" + current.name);
      } else {
        const label = element("label", dialog, "File name");
        field = element("input", label);
        const dot = current.name.lastIndexOf(".");
        field.value = mode === "rename" ? current.name.slice(0,dot) : current.name;
        field.onkeydown = e => {
          if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); confirm.click(); }
        };
        if (mode === "rename") {
          element("small", dialog, "Extension stays " + current.name.slice(dot));
          focus = field;
        } else element("small", dialog, "Shelf keeps existing files. Choose a new name to save another copy.");
      }
      dialog.append(footer);
    }
    dialog.showModal();
    focus.focus();
    if (mode === "rename") focus.select();
  }
  update();
  message("Choose a template or import a file");
  return {get current() { return current; }, destroy() {
    if (dialog.open) close();
    root.replaceChildren();
  }};
}
