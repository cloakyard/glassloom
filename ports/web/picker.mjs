import {bindContact} from "./contact.mjs";

// Controlled selection. The host supplies the committed index and availability on each update.
export function mountPicker(group, onChange) {
  const choices = Array.from(group.querySelectorAll('button[role="radio"]'));
  const controller = new AbortController();
  const options = {signal: controller.signal};
  let selected = -1;
  let preview = null;
  let drag = null;
  const active = () => choices.indexOf(document.activeElement);
  const available = i => !!choices[i] && !choices[i].disabled;
  function cursor() {
    if (available(preview)) return preview;
    return available(selected) ? selected : choices.findIndex(choice => !choice.disabled);
  }
  function paint(focus = false) {
    const position = cursor();
    choices.forEach((button, i) => {
      button.tabIndex = i === position ? 0 : -1;
      button.setAttribute("aria-checked", String(i === selected));
      button.toggleAttribute("data-pressed", i === drag?.over);
    });
    if (focus) choices[position]?.focus();
  }
  function cancel() {
    cancelContact();
    drag = null;
    preview = null;
  }
  function select(i) {
    cancel();
    if (available(i) && i !== selected) onChange(i);
    paint(true);
  }
  function hit(e) {
    const i = choices.indexOf(document.elementFromPoint(e.clientX, e.clientY)?.closest("button"));
    return available(i) ? i : -1;
  }
  group.addEventListener("keydown", e => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const current = cursor();
    if (current < 0) return;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      const rtl = getComputedStyle(group).direction === "rtl";
      const step = (e.key === "ArrowRight") !== rtl ? 1 : -1;
      cancel();
      let i = current;
      do { i = (i + choices.length + step) % choices.length; } while (!available(i));
      preview = i;
      paint(true);
    } else if (e.key === " " || e.key === "Enter") {
      if (!e.repeat) select(current);
    } else if (e.key === "Escape" && (drag || preview !== null)) {
      cancel();
      paint(true);
    } else return;
    e.preventDefault();
    e.stopPropagation();
  }, options);

  const cancelContact = bindContact(group, {
    signal: controller.signal,
    begin(e) {
      // A disabled option must leave keyboard focus on the current choice.
      e.preventDefault();
      const origin = hit(e);
      if (origin < 0) return false;
      drag = {origin, over: origin, touch: e.pointerType === "touch"};
      preview = null;
      paint(true);
    },
    move({axis}, e) {
      const i = hit(e);
      // A finger taps one option. Mouse and pen can track across the strip.
      const over = drag.touch && (axis || i !== drag.origin) ? -1 : i;
      if (over === drag.over) return;
      drag.over = over;
      paint();
    },
    end() {
      select(drag.over);
      return false;
    },
    cancel() {
      drag = null;
      paint();
    },
  });
  function reset() {
    cancel();
    paint();
  }
  // Assistive activation has no pointer sequence. A pointer-generated click
  // following a cancelled press must never commit a second time.
  group.addEventListener("click", e => {
    const i = choices.indexOf(e.target.closest("button"));
    if (!e.detail && available(i)) select(i);
  }, options);
  group.addEventListener("focusout", e => {
    if (!group.contains(e.relatedTarget)) reset();
  }, options);
  window.addEventListener("blur", reset, options);
  return {
    update(value, unavailable = []) {
      const focused = active() >= 0;
      const blocked = new Set(unavailable);
      if (value !== selected || blocked.has(preview) ||
          (drag && (blocked.has(drag.origin) || blocked.has(drag.over)))) cancel();
      selected = value;
      choices.forEach((button, i) => { button.disabled = blocked.has(i); });
      group.setAttribute("aria-disabled", String(cursor() < 0));
      paint(focused);
    },
    focus() { paint(true); },
    destroy() { reset(); controller.abort(); },
  };
}
