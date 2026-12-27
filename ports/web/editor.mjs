import {mountTouchSlider} from "./slider.mjs";
import {commandAvailable,openingPopoverFrom} from "./popover.mjs";
import {editorBreakpoints, watchEditorSpace} from "./editor-space.mjs";
import {availableArea, followEditingViewport} from "./editing-viewport.mjs";

const textInputs = new Set(["text","search","email","url","tel","password","number"]);

// CSS changes the composition without reparenting the field, replacing the
// active panel or touching the document model. Leave pinch zoom to the UA.
export function mountEditorLayout(root, {writing = false, breakpoints, onChange} = {}) {
  const sizes = editorBreakpoints(breakpoints);
  const events = new AbortController(), {signal} = events;
  const win = root.ownerDocument.defaultView;
  const viewport = win.visualViewport, keyboard = win.navigator.virtualKeyboard;
  const original = root.style.getPropertyValue("--gl-visible");
  let space, followed, tracking, padding, base, inset = 0;
  function offset(next) {
    if (next === inset) return;
    if (!inset) {
      padding = root.style.paddingBlockStart;
      base = parseFloat(win.getComputedStyle(root).paddingBlockStart);
    }
    // A browser may pan the visual viewport during editing without
    // resizing it. Reserve that strip in addition to the host's safe area.
    root.style.paddingBlockStart = next ? base+next+"px" : padding;
    inset = next;
  }
  function fit() {
    const active = root.getRootNode().activeElement;
    const inside = root.contains(active);
    // Scrolling a range into view after pointerdown displaces its track
    // and cancels a valid drag. Only follow controls that edit text.
    const field = inside && (active.isContentEditable || active.matches("textarea") ||
      (active.matches("input") && textInputs.has(active.type))) ? active : null;
    let height = original, top = 0;
    // WebKit can blur the field to the document body while Apply is
    // pressed. Keep the target under the contact through mouseup even
    // when the button never takes keyboard focus.
    if ((inside || root.matches(":active")) && (!viewport || viewport.scale === 1) &&
        (keyboard?.boundingRect?.height || viewport?.height < win.innerHeight - 1)) {
      // Use the full lower limit, not the previous keyboard-constrained
      // height. Otherwise the inspector cannot expand as the keyboard moves.
      const rect = root.getBoundingClientRect();
      const area = availableArea(win,{left:rect.left,right:rect.right,top:rect.top,bottom:win.innerHeight});
      if (area.bottom > area.top) {
        top = area.top - rect.top;
        if (area.bottom < win.innerHeight - 1) height = area.bottom-rect.top+"px";
      }
    }
    if (followed !== field) {
      tracking?.abort();
      followed = field;
      if (field) {
        tracking = new AbortController();
        followEditingViewport(field,tracking.signal,undefined,root);
      }
    }
    if (top !== inset || root.style.getPropertyValue("--gl-visible") !== height) {
      offset(top);
      root.style.setProperty("--gl-visible",height);
      if (space) onChange?.(space);
    }
  }
  root.toggleAttribute("data-gl-writing",writing);
  watchEditorSpace(root,signal,sizes,next => {
    space = next;
    root.dataset.glEditor = space;
    onChange?.(space);
  });
  viewport?.addEventListener("resize",fit,{signal});
  viewport?.addEventListener("scroll",fit,{signal});
  win.addEventListener("resize",fit,{signal});
  keyboard?.addEventListener("geometrychange",fit,{signal});
  root.addEventListener("focusin",fit,{signal});
  root.addEventListener("focusout",() => win.queueMicrotask(() => { if (!signal.aborted) fit(); }),{signal});
  fit();
  return {get space() { return space; }, destroy() {
    events.abort();
    tracking?.abort();
    offset(0);
    root.removeAttribute("data-gl-editor");
    root.removeAttribute("data-gl-writing");
    root.style.setProperty("--gl-visible",original);
  }};
}

// Keep the number as text until commit. A number input sanitizes intermediate
// signs and decimal separators before an app has a chance to retain the draft.
export function mountPrecisionField(root, {label,unit,min,max,step,value,resetValue = value,
  commitOnBlur = true,resetLabel = "Reset",invalidLabel = "Check the range and step",onPreview,onCommit,onCancel}) {
  const doc = root.ownerDocument;
  const events = new AbortController(), {signal} = events;
  function valid(n) {
    if (!Number.isFinite(n) || n < min || n > max) return false;
    const offset = (n-min)/step;
    return Number.isSafeInteger(Math.round(offset)) &&
      Math.abs(offset-Math.round(offset)) <= 8*Number.EPSILON*Math.max(1,Math.abs(offset),Math.abs(min/step));
  }
  if (![min,max,step].every(Number.isFinite) || !(max > min && step > 0) ||
      !valid(value) || !valid(resetValue) || !label?.trim() || !unit?.trim()) {
    throw new RangeError("Expected a label, unit and values on a finite range with a positive step");
  }
  const group = doc.createElement("div");
  group.className = "gl-precision";
  group.innerHTML = '<label><span></span><input type="text" inputmode="decimal" autocomplete="off"><span></span></label>' +
    '<input type="range"><button type="button"></button><small role="status"></small>';
  const [caption,suffix] = group.querySelectorAll("span");
  const [text,range] = group.querySelectorAll("input");
  const reset = group.querySelector("button"), error = group.querySelector("small");
  caption.textContent = label;
  suffix.textContent = unit;
  range.setAttribute("aria-label", label+" ("+unit+")");
  text.setAttribute("role","spinbutton");
  text.setAttribute("aria-valuemin",min);
  text.setAttribute("aria-valuemax",max);
  Object.assign(range,{min,max,step});
  reset.textContent = resetLabel;
  reset.setAttribute("aria-label",resetLabel+" · "+label);
  root.append(group);
  let composing = false, preview = value, draft;
  const slider = mountTouchSlider(range,{mouse:true,
    onBegin() {
      // Keep the exact spelling and caret separate from the numerical
      // preview. A drag can interrupt a decimal or even an invalid draft.
      draft = {text:text.value, preview, invalid:text.getAttribute("aria-invalid") === "true",
        start:text.selectionStart,end:text.selectionEnd,direction:text.selectionDirection};
    },
    onCancel() {
      if (signal.aborted || !draft) return;
      preview = draft.preview;
      text.value = draft.text;
      text.setSelectionRange(draft.start,draft.end,draft.direction);
      describe(preview);
      typed();
      if (draft.invalid) feedback(true);
      draft = undefined;
      onCancel?.(preview);
    },
  });
  function feedback(invalid) {
    text.setAttribute("aria-invalid",String(invalid));
    text.setCustomValidity(invalid ? invalidLabel : "");
    error.textContent = invalid ? invalidLabel : "";
    // A failed keyboard commit can leave the message below a pinned footer.
    // Keep the field in view first. Never move the host page or scroll on blur.
    if (!invalid || text.getRootNode().activeElement !== text) return;
    const win = doc.defaultView, body = text.closest(".gl-inspector > .gl-body");
    if (!body || (win.visualViewport && win.visualViewport.scale !== 1)) return;
    const port = win.getComputedStyle(body).overflowY === "visible" ? body.parentElement : body;
    if (port.scrollHeight <= port.clientHeight) return;
    const area = availableArea(win,port.getBoundingClientRect());
    const first = text.getBoundingClientRect().top, last = error.getBoundingClientRect().bottom;
    const margin = Math.min(6,(area.bottom-area.top - (last-first))/2);
    if (margin < 0) return;
    const delta = Math.ceil(last + margin - area.bottom);
    if (delta > 0) port.scrollBy({top:delta,behavior:"instant"});
  }
  function describe(n) {
    text.setAttribute("aria-valuenow",n);
    text.setAttribute("aria-valuetext",n+" "+unit);
    range.setAttribute("aria-valuetext",n+" "+unit);
  }
  function display(n) {
    preview = n;
    text.value = String(n);
    describe(n);
    feedback(false);
  }
  function update(n) {
    if (signal.aborted || !valid(n)) return false;
    draft = undefined;
    slider.setValue(n);
    value = n;
    display(n);
    return true;
  }
  function parse() {
    const draft = text.value.trim().replace(",",".");
    return /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(draft) ? Number(draft) : NaN;
  }
  function commit(n = parse()) {
    if (composing || signal.aborted) return false;
    if (!valid(n)) {
      feedback(true);
      return false;
    }
    const changed = value !== n;
    const restore = preview !== n;
    update(n);
    if (changed) onCommit?.(n);
    else if (restore) (onCancel ?? onPreview)?.(n);
    return true;
  }
  function cancel() {
    if (signal.aborted) return;
    const changed = text.value !== String(value) || preview !== value;
    update(value);
    if (changed) onCancel?.(value);
  }
  function typed() {
    if (composing) return;
    const n = parse();
    feedback(false);
    if (!valid(n)) {
      text.removeAttribute("aria-valuenow");
      text.setAttribute("aria-valuetext",text.value);
      return;
    }
    describe(n);
    if (preview === n) return;
    slider.setValue(n);
    preview = n;
    onPreview?.(n);
  }
  // ARIA-disabled panels can still receive keyboard and paste events.
  // Keep selection and navigation available without accepting a new edit.
  text.addEventListener("beforeinput",event => {
    if (!commandAvailable(text)) event.preventDefault();
  },{signal});
  text.addEventListener("compositionstart",() => composing = true,{signal});
  text.addEventListener("compositionend",() => { composing = false; typed(); },{signal});
  text.addEventListener("input",typed,{signal});
  text.addEventListener("keydown",e => {
    if (e.isComposing || composing || e.keyCode === 229) return;
    if (e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
    if (!commandAvailable(text)) {
      if (e.key === "ArrowUp" || e.key === "ArrowDown" || e.key === "Enter") e.preventDefault();
      return;
    }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      e.stopPropagation();
      const n = parse();
      if (!valid(n)) return feedback(true);
      // Let the native range do decimal stepping and clamping. Never
      // replace a partial draft or generate history for a clamped edit.
      slider.setValue(n);
      if (e.key === "ArrowUp") range.stepUp();
      else range.stepDown();
      commit(range.valueAsNumber);
      return;
    }
    if (e.key !== "Escape" && e.key !== "Enter") return;
    if (e.key === "Escape" && text.value === String(value)) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape") cancel();
    else commit();
  },{signal});
  text.addEventListener("blur",e => {
    // Pressing the paired slider continues this edit. Committing here
    // would revoke its new grip and add history before the first move.
    if (commitOnBlur && !slider.takingFocus && e.relatedTarget !== reset && !openingPopoverFrom(text) &&
        text.value !== String(value) && commandAvailable(text)) commit();
  },{signal});
  range.addEventListener("input",() => {
    display(range.valueAsNumber);
    onPreview?.(preview);
  },{signal});
  range.addEventListener("change",() => commit(range.valueAsNumber),{signal});
  // WebKit can blur the input to the body on a button press. Give Reset
  // focus explicitly so an intermediate draft never becomes a separate edit.
  reset.addEventListener("mousedown",e => {
    if (e.button === 0 && text.getRootNode().activeElement === text) reset.focus({preventScroll:true});
  },{signal});
  reset.addEventListener("click",() => { if (commandAvailable(reset)) commit(resetValue); },{signal});
  update(value);
  return {text,range,reset,get value() { return value; },update,commit:() => commit(),cancel,
    destroy() { events.abort(); slider.destroy(); group.remove(); }};
}
