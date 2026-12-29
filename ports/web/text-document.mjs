// Like HTMLTextAreaElement, all ranges are half-open UTF-16 offsets. Each
// history entry owns a text revision and the selection to restore with it.
const alignments = ["left","right","center","start","end"];
const marks = {bold: 1, italic: 2, underline: 4};
const normalize = value => value.replace(/\r\n?/g, "\n");
const caret = at => ({start: at, end: at, direction: "none"});

export function createTextDocument(initial = "", {historyLimit = 80, alignment = "left"} = {}) {
  if (!Number.isSafeInteger(historyLimit) || historyLimit < 1) throw new RangeError("Invalid history limit");
  if (!alignments.includes(alignment)) throw new RangeError("Invalid alignment");
  const past = [], future = [];
  // Keep plain revisions free of per-character style storage. A formatted
  // revision owns its own immutable map, even when restored through undo.
  const plain = text => ({text, styles: null, alignment});
  let saved = plain(normalize(initial)), revision = saved;
  let selection = caret(0), typing = null;

  function select(start, end = start, direction = "none") {
    if (![start,end].every(Number.isSafeInteger) || start < 0 || end < start || end > revision.text.length) {
      throw new RangeError("Selection is outside the document");
    }
    if (selection.start !== start || selection.end !== end) typing = null;
    selection = {start, end, direction};
  }
  function record(next, after, group = false, undoSelection = selection) {
    const now = performance.now();
    if (!group || !typing || typing.end !== selection.start || now - typing.time > 1000) {
      past.push({revision, selection: undoSelection});
      if (past.length > historyLimit) past.shift();
    }
    future.length = 0;
    revision = next;
    selection = after;
    typing = group ? {time: now, end: after.end} : null;
  }
  function restore(from, to) {
    if (!from.length) return;
    to.push({revision, selection});
    ({revision, selection} = from.pop());
    typing = null;
  }
  function marked(style) {
    const bit = marks[style];
    if (!bit) throw new RangeError("Unknown text style");
    const {start, end} = selection;
    if (start === end || !revision.styles) return false;
    for (let i = start; i < end; i++) if (!(revision.styles[i] & bit)) return false;
    return true;
  }
  function format(style) {
    const {start, end} = selection;
    if (start === end || (style === "plain" && !revision.styles)) return;
    const styles = revision.styles?.slice() ?? new Uint8Array(revision.text.length);
    if (style === "plain") styles.fill(0, start, end);
    else {
      const remove = marked(style);
      for (let i = start; i < end; i++) {
        styles[i] = remove ? styles[i] & ~marks[style] : styles[i] | marks[style];
      }
    }
    record({...revision, styles}, selection);
  }
  function replace(value, group = false, restoreAtEnd = false) {
    const {start, end} = selection, {text, styles} = revision;
    const insert = normalize(value);
    if (start === end && !insert) return;
    const next = text.slice(0, start) + insert + text.slice(end);
    const after = start + insert.length;
    const colors = styles && new Uint8Array(next.length);
    if (colors) {
      colors.set(styles.subarray(0,start));
      colors.fill(styles[start === end ? Math.max(0,start-1) : start] ?? 0, start, after);
      colors.set(styles.subarray(end), after);
    }
    record({...revision, text: next, styles: colors}, caret(after),
      group && (start === end || restoreAtEnd) && !insert.includes("\n"),
      restoreAtEnd && start !== end ? caret(end) : selection);
  }
  function matches(query) {
    if (!query) return [];
    const hits = [];
    for (let at = 0; (at = revision.text.indexOf(query, at)) !== -1; at += query.length) hits.push(at);
    return hits;
  }
  function find(query, backwards = false) {
    const hits = matches(query);
    if (!hits.length) return false;
    const at = backwards ? hits.findLast(i => i + query.length <= selection.start) ?? hits.at(-1)
      : hits.find(i => i >= selection.end) ?? hits[0];
    select(at, at + query.length);
    return true;
  }
  function replaceAll(query, replacement) {
    // Recording an unchanged hit would collapse its individual styles
    // to the first character's style and discard the user's redo stack.
    const insert = normalize(replacement);
    if (query === insert) return 0;
    const hits = matches(query);
    if (!hits.length) return 0;
    const {text, styles} = revision;
    const next = text.replaceAll(query, () => insert);
    const colors = styles && new Uint8Array(next.length);
    if (colors) {
      let src = 0, dst = 0;
      for (const at of hits) {
        colors.set(styles.subarray(src, at), dst);
        dst += at - src;
        colors.fill(styles[at], dst, dst + insert.length);
        dst += insert.length;
        src = at + query.length;
      }
      colors.set(styles.subarray(src), dst);
    }
    const end = hits.at(-1) + query.length;
    select(hits[0], end);
    record({...revision, text: next, styles: colors}, caret(end + next.length - text.length));
    return hits.length;
  }
  function runs() {
    const {styles} = revision, result = [];
    if (!styles) return result;
    for (let start = 0, end; start < styles.length; start = end) {
      end = start + 1;
      while (end < styles.length && styles[end] === styles[start]) end++;
      if (styles[start]) result.push({start, end, bold: !!(styles[start]&1),
        italic: !!(styles[start]&2), underline: !!(styles[start]&4)});
    }
    return result;
  }
  return {
    get text() { return revision.text; },
    get alignment() { return revision.alignment; },
    get selection() { return {...selection}; },
    get dirty() { return revision !== saved; },
    get canUndo() { return past.length > 0; },
    get canRedo() { return future.length > 0; },
    select, replace, format, marked, find, replaceAll, runs,
    align(alignment) {
      if (!alignments.includes(alignment)) throw new RangeError("Invalid alignment");
      if (revision.alignment !== alignment) record({...revision, alignment}, selection);
    },
    undo() { restore(past, future); },
    redo() { restore(future, past); },
    save() { saved = revision; typing = null; },
    reset() {
      revision = saved;
      past.length = future.length = 0;
      selection = caret(0);
      typing = null;
    },
  };
}

// Keep each key's undo/redo stacks separate. Closing drops its working
// history. Opening a saved key again starts at the saved text and formatting.
export function createDocumentGroup() {
  const documents = new Map(), open = new Set();
  let active = null;
  return {
    get active() { return active; },
    get current() { return documents.get(active); },
    get keys() { return [...documents.keys()]; },
    get openKeys() { return [...open]; },
    open(key, initial = "") {
      if (typeof key !== "string" || !key.trim()) throw new RangeError("Supply a document key");
      if (!documents.has(key)) documents.set(key, createTextDocument(initial));
      open.add(key);
      active = key;
      return documents.get(key);
    },
    close(key, {discard = false} = {}) {
      const doc = documents.get(key);
      if (!open.has(key) || (doc.dirty && !discard)) return false;
      doc.reset();
      open.delete(key);
      if (active === key) active = open.size ? [...open].at(-1) : null;
      return true;
    },
  };
}
