// An app-owned file collection. A path here never refers to the user's disk.
// Blob data is immutable. Keep the original bytes (including any UTF-8 BOM)
// for downloads while exposing decoded text for preview and editing.
const limit = 64 * 1024;
const types = /\.(md|txt)$/i;
const identity = path => path.normalize("NFC").toLowerCase();

function filename(name) {
  if (typeof name !== "string" || name.trim() !== name || !name ||
      /^[.]/.test(name) || /[\\/:*?"<>|\u0000-\u001f\u007f]/.test(name) ||
      new TextEncoder().encode(name).length > 255) {
    throw new RangeError("Enter a valid file name");
  }
  return name;
}

function checkType(name) {
  if (!types.test(filename(name))) throw new RangeError("Choose only .txt or .md files");
}

function note(folder, name, text, blob = new Blob([text], {type: "text/plain;charset=utf-8"})) {
  filename(name);
  if (blob.size > limit) throw new RangeError("Choose a UTF-8 file up to 64 KiB");
  const path = folder ? folder + "/" + name : null;
  return Object.freeze({folder, name, text, blob, path});
}

// Blob.arrayBuffer() cannot be interrupted. Let the caller return on abort
// and discard the eventual read, including a late provider failure.
async function readSelection(pending, signal) {
  const batch = [];
  const decoder = new TextDecoder("utf-8", {fatal: true});
  for (const file of pending) {
    signal?.throwIfAborted();
    const bytes = await file.arrayBuffer();
    signal?.throwIfAborted();
    let text;
    try { text = decoder.decode(bytes); }
    catch { throw new Error("Choose a valid UTF-8 file"); }
    // A disk-backed File can become unreadable after a successful read.
    // Keep the bytes we decoded, including any UTF-8 signature.
    batch.push(note("Inbox", file.name, text, new Blob([bytes], {type:file.type})));
  }
  return batch;
}

export function createDocumentLibrary({inbox = []} = {}) {
  const files = new Map();
  let recents = [];
  function available(keys) {
    if (new Set(keys).size !== keys.length || keys.some(key => files.has(key))) {
      throw new Error("A file with that name already exists");
    }
  }
  function add(batch) {
    const keys = batch.map(item => identity(item.path));
    available(keys);
    batch.forEach((file, index) => files.set(keys[index], file));
  }
  function lookup(path) {
    const file = files.get(identity(path));
    if (!file) throw new Error("File is no longer available");
    return file;
  }
  function remember(batch) {
    const paths = batch.map(item => item.path);
    recents = [...paths, ...recents.filter(path => !paths.includes(path))];
    return batch;
  }
  function relocate(path, folder, name) {
    const file = lookup(path);
    if (file.folder === "Inbox") throw new Error("Export a copy before moving this file");
    const next = note(folder, name, file.text, file.blob);
    if (identity(next.path) !== identity(file.path)) {
      add([next]); // Validate the destination before removing the old key.
      files.delete(identity(file.path));
    } else files.set(identity(next.path), next);
    recents = recents.filter(key => key !== file.path);
    remember([next]);
    return next;
  }
  add(inbox.map(({name, text}) => note("Inbox", name, text)));
  return {
    get files() { return [...files.values()]; },
    get recents() { return recents.map(lookup); },
    lookup,
    draft(name, text) {
      checkType(name);
      return note(null, name, text);
    },
    open(paths) {
      const batch = [...new Set(paths.map(lookup))];
      for (const item of batch) checkType(item.name);
      return remember(batch);
    },
    async importFiles(selection, {signal} = {}) {
      // Validate and decode the entire selection before changing any state.
      signal?.throwIfAborted();
      const pending = Array.from(selection);
      for (const file of pending) {
        checkType(file.name);
        if (file.size > limit) throw new RangeError("Choose a UTF-8 file up to 64 KiB");
      }
      // Reject known conflicts before reading. Check again on commit in
      // case another import completed while the provider was busy.
      available(pending.map(file => identity("Inbox/" + file.name)));
      let batch;
      if (signal) {
        let abort;
        const cancelled = new Promise((_,reject) => {
          abort = () => reject(signal.reason);
          signal.addEventListener("abort", abort, {once:true});
        });
        try { batch = await Promise.race([readSelection(pending, signal), cancelled]); }
        finally { signal.removeEventListener("abort", abort); }
        signal.throwIfAborted();
      } else batch = await readSelection(pending);
      add(batch);
      return remember(batch);
    },
    exportCopy(source, name = source.name) {
      checkType(name);
      const saved = note("Shelf", name, source.text, source.blob);
      add([saved]);
      remember([saved]);
      return saved;
    },
    rename(path, stem) {
      const file = lookup(path);
      return relocate(path, file.folder, filename(stem) + file.name.slice(file.name.lastIndexOf(".")));
    },
    move(path, folder) {
      if (!["Archive", "Shelf"].includes(folder)) throw new RangeError("Unknown folder");
      return relocate(path, folder, lookup(path).name);
    },
    forget(paths) {
      const removed = new Set(Array.from(paths, identity));
      recents = recents.filter(path => !removed.has(identity(path)));
    },
  };
}

export function downloadDocument({name, blob}) {
  const link = document.createElement("a");
  link.download = filename(name);
  link.href = URL.createObjectURL(blob);
  try { link.click(); }
  finally { setTimeout(() => URL.revokeObjectURL(link.href), 30000); }
}
