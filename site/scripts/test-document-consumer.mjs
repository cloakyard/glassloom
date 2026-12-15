import assert from "node:assert/strict";

export async function checkDocumentConsumer(page, src) {
  const result = await page.evaluate(async src => {
    const {createDocumentLibrary, createDocumentGroup, mountTextEditor} = await import(src);
    const library = createDocumentLibrary();
    const saved = library.exportCopy(library.draft("Café.txt","North"));
    const other = library.exportCopy(library.draft("Lake.txt","South"));
    const rejected = [];
    async function rejects(label, action) {
      try { await action(); }
      catch { rejected.push(label); }
    }
    await rejects("normalized conflict", () => library.rename(other.path, "Cafe\u0301"));
    await rejects("traversal", () => library.rename(saved.path, "../escape"));
    await rejects("batch collision", () => library.importFiles([
      new File(["North"], "Good.txt"), new File(["South"], "GOOD.txt"),
    ]));
    await rejects("size", () => library.importFiles([new File([new Uint8Array(65537)], "big.txt")]));
    const controller = new AbortController();
    const pending = library.importFiles([new File(["late"], "late.txt")], {signal: controller.signal});
    controller.abort();
    await rejects("cancel", () => pending);
    library.move(other.path, "Archive");
    const copy = library.exportCopy(saved, "Lake.txt");
    await rejects("move collision", () => library.move(copy.path, "Archive"));

    const group = createDocumentGroup(), note = group.open("A", "Blue 🌊 Blue");
    const host = document.body.appendChild(document.createElement("div"));
    const input = host.appendChild(document.createElement("textarea"));
    const editor = mountTextEditor(input, note);
    input.setSelectionRange(0, 4);
    editor.run(doc => doc.format("bold"));
    const refused = !group.close("A");
    editor.run(doc => doc.save());
    editor.run(doc => doc.replaceAll("Blue", "Gold leaf"));
    const replaced = {text:input.value, spans:note.runs()};
    editor.run(doc => doc.undo());
    const clean = !note.dirty;
    editor.setDocument(group.open("B", "Separate"));
    const same = group.open("A") === note;
    editor.setDocument(note);
    editor.run(doc => doc.redo());
    const redo = input.value;
    group.close("A", {discard:true});
    const reopened = group.open("A");
    editor.setDocument(reopened);
    const restored = [input.value, reopened.marked("bold"), reopened.runs()[0]?.end, reopened.canUndo];
    // Closing a clean document with selected text must not carry the
    // selection into the next visit, even when its text never changed.
    input.setSelectionRange(0, 4);
    editor.run(() => {});
    group.close("A");
    editor.setDocument(group.current);
    editor.setDocument(group.open("A"));
    const caret = [input.selectionStart, input.selectionEnd];
    editor.destroy();
    host.remove();
    return {rejected, files:library.files.map(file => [file.path, file.text]), refused, clean, same, replaced, redo, restored, caret};
  }, src);
  assert.deepEqual(result.rejected, ["normalized conflict","traversal","batch collision","size","cancel","move collision"]);
  assert.deepEqual(result.files, [["Shelf/Café.txt","North"],["Archive/Lake.txt","South"],["Shelf/Lake.txt","North"]]);
  assert(result.refused && result.clean && result.same);
  assert.equal(result.replaced.text, "Gold leaf 🌊 Gold leaf");
  assert.equal(result.redo, result.replaced.text);
  assert.deepEqual(result.replaced.spans, [{start:0,end:9,bold:true,italic:false,underline:false}]);
  assert.deepEqual(result.restored, ["Blue 🌊 Blue",false,4,false]);
  assert.deepEqual(result.caret, [0, 0]);
  return {rejected:result.rejected, independentHistory:true, restoredFormatting:true};
}
