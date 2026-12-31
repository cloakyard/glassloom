import assert from "node:assert/strict";

export async function checkDocumentConsumer(page, src) {
  const result = await page.evaluate(async src => {
    const {createDocumentLibrary, createDocumentGroup, createTextDocument, mountTextEditor} = await import(src);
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

    // These literal matches span multiple styles. A replacement that
    // normalizes to the query must leave both history stacks intact.
    const unchanged = ["x\n","x\r\n","x\r"].map(value=>{
      const doc = createTextDocument("x\nx\n");
      doc.select(0,1);
      doc.format("bold");
      doc.select(1,3);
      doc.format("italic");
      doc.save();
      doc.select(1,3,"backward");
      doc.replace("🌊");
      doc.undo();
      const state = () => [doc.text,doc.runs(),doc.selection,doc.dirty,doc.canUndo,doc.canRedo];
      const before = state(), count = doc.replaceAll("x\n",value), after = state();
      doc.redo();
      const redo = doc.text;
      doc.undo();
      doc.undo();
      return {before,count,after,redo,undo:doc.runs()};
    });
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
    // Retarget the same DOM control while an IME owns the selection.
    // Some engines end composition inside blur, others can deliver it later.
    const switched = [], resumed = [];
    for (const tag of ["input","textarea"]) {
      for (const synchronous of [false,true]) {
        const node = document.body.appendChild(document.createElement("div"));
        const field = node.appendChild(document.createElement(tag));
        const a = group.open(tag+synchronous+"A","Old");
        const b = group.open(tag+synchronous+"B","Blue trail");
        b.select(0,4);
        const control = mountTextEditor(field,a);
        field.focus();
        field.dispatchEvent(new CompositionEvent("compositionstart"));
        field.setRangeText("に",0,3,"end");
        field.dispatchEvent(new InputEvent("input",{isComposing:true,inputType:"insertCompositionText"}));
        const finish = () => field.dispatchEvent(new CompositionEvent("compositionend",{data:"に"}));
        if (synchronous) field.addEventListener("blur",finish,{once:true});
        control.setDocument(b);
        control.run(doc => doc.replace("Green"));
        const first = field.value;
        if (!synchronous) finish();
        control.run(doc => doc.undo());
        switched.push([tag,synchronous,a.text,a.dirty,first,b.text,field.selectionStart,field.selectionEnd]);
        control.destroy();
        node.remove();
      }
    }
    for (const mode of ["input","textarea","open","closed"]) {
      // Reinsert the same field while the IME owns it. Its final native
      // value should be one undoable edit even without compositionend.
      const node = document.body.appendChild(document.createElement("div"));
      const root = mode==="open" || mode==="closed" ? node.attachShadow({mode}) : node;
      const field = root.appendChild(document.createElement(mode==="textarea" ? mode : "input"));
      const next = root.appendChild(document.createElement("input"));
      if (mode!=="textarea") node.dataset.formatted="host";
      const doc = createTextDocument("Old"), control = mountTextEditor(field,doc);
      field.focus();
      field.dispatchEvent(new CompositionEvent("compositionstart"));
      field.value = "港";
      field.remove();
      root.append(field);
      field.focus();
      const undo = () => field.dispatchEvent(new KeyboardEvent("keydown",
        {key:"z",ctrlKey:true,bubbles:true,cancelable:true}));
      field.readOnly = true;
      undo();
      field.dispatchEvent(new InputEvent("beforeinput",{inputType:"historyUndo",cancelable:true}));
      const locked = doc.text;
      field.readOnly = false;
      root.addEventListener("keydown",()=>next.focus(),{capture:true,once:true});
      undo();
      const handoff = field.getRootNode().activeElement===next && doc.text===locked && field.value===locked;
      field.focus();
      undo();
      control.destroy();
      resumed.push([mode,locked,handoff,field.value,doc.canRedo,node.dataset.formatted]);
      node.remove();
    }
    return {rejected, files:library.files.map(file => [file.path, file.text]), refused, clean, same, replaced, redo, restored, caret, switched, resumed, unchanged};
  }, src);
  assert.deepEqual(result.rejected, ["normalized conflict","traversal","batch collision","size","cancel","move collision"]);
  assert.deepEqual(result.files, [["Shelf/Café.txt","North"],["Archive/Lake.txt","South"],["Shelf/Lake.txt","North"]]);
  assert(result.refused && result.clean && result.same);
  assert.equal(result.replaced.text, "Gold leaf 🌊 Gold leaf");
  assert.equal(result.redo, result.replaced.text);
  assert.deepEqual(result.replaced.spans, [{start:0,end:9,bold:true,italic:false,underline:false}]);
  assert.deepEqual(result.restored, ["Blue 🌊 Blue",false,4,false]);
  assert.deepEqual(result.caret, [0, 0]);
  for (const {before,count,after,redo,undo} of result.unchanged) {
    assert.equal(count,0);
    assert.deepEqual(after,before,"Unchanged replacement modified the document or selection");
    assert.equal(redo,"x🌊\n");
    assert.deepEqual(undo,[{start:0,end:1,bold:true,italic:false,underline:false}]);
  }
  for (const [tag, synchronous, ...actual] of result.switched) {
    assert.deepEqual(actual, ["Old", false, "Green trail", "Blue trail", 0, 4], tag+" blur completion "+synchronous);
  }
  for (const [mode,...actual] of result.resumed) {
    assert.deepEqual(actual,["港",true,"Old",true,mode==="textarea" ? undefined : "host"],mode+" refocus");
  }
  return {rejected:result.rejected, independentHistory:true, restoredFormatting:true,
    unchangedReplacements:result.unchanged.length,
    interruptedComposition:result.switched.length, insertionPoints:await checkTextDirection(page, src)};
}

// Hit the visible text in the formatting layer through the native textarea.
// Each paragraph starts with a different strong direction. Reuse the field
// so a change to dir must also work without another edit or a remount.
async function checkTextDirection(page, src) {
  const fixture = await page.evaluateHandle(async src => {
    const {createTextDocument, mountTextEditor} = await import(src);
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = new URL("documents.css", new URL(src, location.href)).href;
    await new Promise((resolve, reject) => {
      css.onload = resolve;
      css.onerror = reject;
      document.head.append(css);
    });
    const host = document.body.appendChild(document.createElement("div"));
    host.className = "gl-text-editor";
    host.style.cssText = "position:fixed;inset:0 0 auto;z-index:10;background:white";
    const field = host.appendChild(document.createElement("textarea"));
    const doc = createTextDocument("אבג ABC\nABC אבג");
    doc.select(0, doc.text.length);
    doc.format("underline");
    const editor = mountTextEditor(field, doc);
    return {host, field, editor, css};
  }, src);
  const offsets = [1, 5, 9, 13];
  const results = {};
  try {
    for (const dir of ["rtl", "auto", "ltr"]) {
      const points = await fixture.evaluate(async ({host, field}, {dir, offsets}) => {
        field.dir = dir;
        await new Promise(requestAnimationFrame);
        const node = host.querySelector(".gl-text-runs span").firstChild;
        return offsets.map(i => {
          const range = document.createRange();
          range.setStart(node, i);
          range.collapse(true);
          const {x,y,height} = range.getBoundingClientRect();
          return [x, y + height / 2];
        });
      }, {dir, offsets});
      const actual = [];
      for (const [x, y] of points) {
        await page.mouse.click(x, y);
        actual.push(await fixture.evaluate(({field}) => field.selectionStart));
      }
      assert.deepEqual(actual, offsets, dir + " formatted text and native insertion points");
      results[dir] = actual;
    }
    return results;
  } finally {
    await fixture.evaluate(({css, host, editor}) => {
      editor.destroy();
      host.remove();
      css.remove();
    });
    await fixture.dispose();
  }
}
