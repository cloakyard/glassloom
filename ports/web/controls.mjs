import {presentationMotion} from "./presentation.mjs";
import {dialogNavigation,disabledRegion,preventReturnRepeat,trackComposition} from "./contact.mjs";

// Two-action confirmation sheet. The dialog owns the modal boundary and
// inert background. Space activates focus. Return defaults to focus too,
// unless the host explicitly assigns it to a safe, documented action.
export function mountConfirmation({opener, dialog, confirm, cancel, defaultReturn = false, onClose, spring, entryScale = 1.12}) {
  if (!Number.isFinite(entryScale) || entryScale <= 0) throw new RangeError("Invalid confirmation scale");
  const events = new AbortController();
  const options = {signal: events.signal};
  const motion = presentationMotion(dialog,events.signal,spring);
  const composing = trackComposition(dialog, events.signal);
  const available = button => button.isConnected && !button.matches(":disabled") &&
    !button.closest("[hidden]") && !disabledRegion(button);
  function open(event) {
    if (event?.defaultPrevented || events.signal.aborted || dialog.open || !available(opener)) return;
    opener.focus({preventScroll: true});
    if (events.signal.aborted || dialog.open || !available(opener)) return;
    dialog.showModal();
    cancel.focus();
    motion.enter(false,entryScale);
  }
  function finish(accepted) {
    if (!dialog.open) return;
    motion.stop();
    dialog.close(accepted ? "confirm" : "cancel");
    opener.focus({preventScroll: true});
    onClose?.(accepted);
  }
  opener.addEventListener("keydown", preventReturnRepeat, options);
  opener.addEventListener("click", open, options);
  dialog.addEventListener("close",() => { if (!dialog.open) motion.stop(); },options);
  function activate(event) {
    if (event.defaultPrevented) return;
    // A submit button in a method=dialog form would otherwise close
    // the sheet even when an ancestor disabled the action.
    if (!available(event.currentTarget)) return event.preventDefault();
    finish(event.currentTarget === confirm);
  }
  confirm.addEventListener("click", activate, options);
  cancel.addEventListener("click", activate, options);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    finish(false);
  }, options);
  dialog.addEventListener("pointerdown", event => {
    if (event.target === dialog) event.preventDefault();
  }, options);
  dialog.addEventListener("keydown", event => {
    if (composing(event) || !dialogNavigation(event)) return;
    preventReturnRepeat(event);
    if (event.key === "Tab") {
      event.preventDefault();
      const next = event.target === cancel ? confirm : cancel;
      if (available(next)) next.focus();
    } else if (event.key === "Enter" && defaultReturn) {
      event.preventDefault();
      if (!event.repeat && available(confirm)) finish(true);
    }
  }, options);
  return {open, destroy() {
    events.abort();
    if (dialog.open) dialog.close();
  }};
}

// Preserve the browser's native password editor, undo, IME and selection.
// The helper never reads the value or sends it to an application callback.
export function mountSecureField(input) {
  if (input.type !== "password") throw new TypeError("Expected a password input");
  const events = new AbortController();
  const options = {signal: events.signal};
  for (const type of ["copy", "cut", "dragstart"]) {
    input.addEventListener(type, event => event.preventDefault(), options);
  }
  input.addEventListener("beforeinput", event => {
    if (event.inputType === "deleteByCut" || event.inputType === "deleteByDrag") event.preventDefault();
  }, options);
  return {destroy: () => events.abort()};
}

// Native <progress> and <meter> keep the value and accessible range. The
// optional ring uses the normalized value after browser range clamping.
export function setIndicator(control, value) {
  if (!Number.isFinite(value)) throw new TypeError("Expected a finite indicator value");
  control.value = value;
  const min = control.min ?? 0;
  const ratio = control.max > min ? (control.value - min) / (control.max - min) : 0;
  const ring = control.closest(".gl-ring");
  if (ring) ring.style.setProperty("--gl-progress", ratio * 100 + "%");
}
