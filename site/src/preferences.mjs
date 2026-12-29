import {mountTouchSlider} from "../../ports/web/slider.mjs";
import {mountPicker} from "../../ports/web/picker.mjs";
import {mountSwitch} from "../../ports/web/switch.mjs";

// Native controls keep browser editing, zoom, label association and tab traversal.
export function mountPreferences(form, changed) {
  const group = form.querySelector('[role="radiogroup"]');
  const {previews, repeats, volume} = form.elements;
  const sound = form.querySelector("output[name=sound]");
  const choices = Array.from(group.querySelectorAll('[role="radio"]'));
  const events = new AbortController();
  const options = {signal: events.signal};
  let selected = choices.findIndex(button => button.getAttribute("aria-checked") === "true");
  const locked = {};
  const toggle = previews.parentElement.matches("[data-gl-switch]") ? mountSwitch(previews) : null;
  const picker = mountPicker(group, index => {
    selected = index;
    refresh();
    sound.value = choices[index].textContent;
    changed?.(selected);
  });
  function refresh() {
    const stops = [previews, repeats, group, volume];
    const disabled = [locked.previews || locked.section, locked.section, locked.sound, false];
    const current = stops.findIndex(stop => stop.contains(document.activeElement));
    // Transfer focus before the browser blurs a newly disabled control.
    if (disabled[current]) {
      const next = stops.findIndex((_, i) => i > current && !disabled[i]);
      if (next === 2) picker.focus();
      else stops[next].focus();
    }
    previews.disabled = !!disabled[0];
    if (previews.disabled) toggle?.cancel();
    repeats.disabled = !!disabled[1];
    picker.update(selected, locked.sound ? choices.map((_, i) => i) : locked.drop ? [1] : []);
  }
  function lock(key, value) {
    locked[key] = value;
    refresh();
  }
  form.addEventListener("submit", e => e.preventDefault(), options);
  form.addEventListener("keydown", e => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.isComposing || e.repeat) return;
    const key = e.key.toLowerCase();
    const flag = {v: "previews", d: "drop", a: "sound", b: "section"}[key];
    if (!flag) return;
    e.preventDefault();
    lock(flag, !locked[flag]);
    form.dispatchEvent(new CustomEvent("availability", {detail: {key: flag, locked: locked[flag]}}));
  }, options);
  const slider = mountTouchSlider(volume);
  const percent = form.querySelector("output[name=percent]");
  const display = () => {
    percent.value = Math.round(volume.valueAsNumber * 100) + "%";
    volume.setAttribute("aria-valuetext", percent.value);
  };
  volume.addEventListener("input", display, options);
  display();
  refresh();
  return {lock, focusSound: picker.focus, destroy() {
    toggle?.destroy(); slider.destroy(); picker.destroy(); events.abort();
  }};
}
