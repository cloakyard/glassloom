import {mountTouchSlider} from "./slider.mjs";
import {mountPicker} from "./picker.mjs";
import {mountSwitch} from "./switch.mjs";
import {disabledRegion,dialogNavigation,dialogTabTarget,preventReturnRepeat,trackComposition} from "./contact.mjs";

const initial = {profile: "Home", previews: true, size: "Medium", strength: 50};
const sizes = ["Small", "Medium", "Large"];
const valid = {
  profile: value => typeof value === "string" && value.length <= 40,
  previews: value => typeof value === "boolean",
  size: value => sizes.includes(value),
  strength: value => Number.isInteger(value) && value >= 0 && value <= 100,
};

// Only open tabs keep state. A new or restored tab asks its peers for edits.
// Order each field independently so a delayed reply can't undo a newer edit
// or replace a simultaneous change to another field.
function share(channelName, apply, signal) {
  const edits = new Map();
  let channel, clock = 0;
  const id = Array.from(crypto.getRandomValues(new Uint32Array(3))).join("-");
  function connect() {
    if (!channelName || channel || !window.BroadcastChannel) return;
    try { channel = new BroadcastChannel(channelName); }
    catch { return; } // Some embedded contexts block cross-tab messaging.
    channel.onmessage = ({data}) => {
      if (!Array.isArray(data)) return;
      if (!data.length) {
        if (edits.size) channel.postMessage([...edits.values()]);
        return;
      }
      for (const entry of data) {
        if (!entry) continue;
        const {key, value, version, author} = entry;
        if (!Object.hasOwn(valid, key) || !valid[key](value) || typeof author !== "string"
          || !Number.isSafeInteger(version) || version <= 0) continue;
        const last = edits.get(key);
        if (last && (version < last.version || (version === last.version && author <= last.author))) continue;
        clock = Math.max(clock, version);
        edits.set(key, entry);
        apply(key, value);
      }
    };
    channel.postMessage([]);
  }
  function close() {
    channel?.close();
    channel = null;
  }
  signal.addEventListener("abort", close, {once: true});
  window.addEventListener("pagehide", close, {signal});
  window.addEventListener("pageshow", connect, {signal});
  connect();
  return (key, value) => {
    if (!valid[key](value)) return;
    const edit = {key, value, version: ++clock, author: id};
    edits.set(key, edit);
    channel?.postMessage([edit]);
    apply(key, value);
  };
}

// This controller owns the settings dialog, never the Library's query or selection.
export function mountLibrarySettings(root, {channelName, onChange} = {}) {
  const dialog = root.querySelector("[data-settings]");
  const triggers = root.querySelectorAll("[data-open-settings]");
  const {profile, previews, strength} = dialog.querySelector("form").elements;
  const events = new AbortController();
  const {signal} = events;
  const composing = trackComposition(root,signal);
  const state = {...initial};
  let beforeComposition;
  // The first Escape belongs to the drag, including a mouse press on
  // the exposed rail. Keep its preview local until the pointer lifts.
  const slider = mountTouchSlider(strength,{mouse:true,previewOnPress:true});
  const toggle = previews.parentElement.matches("[data-gl-switch]") ? mountSwitch(previews) : null;
  slider.setValue(state.strength);
  const change = share(channelName, (key, value) => {
    if (key === "strength") slider.setValue(value);
    apply(key, value);
  }, signal);
  const picker = mountPicker(dialog.querySelector('[role="radiogroup"]'), i => change("size", sizes[i]));
  function apply(key, value) {
    if (key === "strength" && state.strength === value) return;
    state[key] = value;
    if (beforeComposition === undefined && profile.value !== state.profile) profile.value = state.profile;
    if (previews.checked !== state.previews) {
      previews.checked = state.previews;
      toggle?.refresh();
    }
    if (key === "size") picker.update(sizes.indexOf(state.size));
    const percent = state.strength + "%";
    strength.setAttribute("aria-valuetext", percent);
    dialog.querySelector("[data-percent]").textContent = percent;
    const summary = [state.profile.trim() || "Untitled", state.previews ? "Previews on" : "Previews off",
      state.size, percent].join(" · ");
    for (const el of root.querySelectorAll("[data-summary]")) el.textContent = summary;
    root.dataset.size = state.size;
    root.toggleAttribute("data-hide-previews", !state.previews);
    onChange?.({...state});
  }
  function cancelPreviews() {
    // Some input methods drop compositionend when the field leaves the
    // active window. Do not carry marked text or its input guard forward.
    if (beforeComposition !== undefined) {
      beforeComposition = undefined;
      profile.value = state.profile;
    }
    slider.cancel();
    toggle?.cancel();
  }
  function open() {
    if (signal.aborted || !dialog.isConnected || disabledRegion(root) || dialog.open || root.querySelector("dialog[open], [role=menu]:not([hidden])")) return;
    // close() releases the modal synchronously but queues its close event.
    // Retire the previous presentation before a new one can start editing.
    cancelPreviews();
    // A shortcut from Find ends text entry. Give the native modal the
    // linked list as its return target before it saves the active element.
    // A key typed immediately after dismissal must not edit the filter.
    const active = root.getRootNode().activeElement;
    if (active?.matches('input[type="search"]') && root.contains(active)) {
      const list = root.querySelector('[role="listbox"]');
      if (list?.id && active.getAttribute("aria-controls")?.split(/\s+/).includes(list.id)) {
        list.focus({preventScroll:true});
      }
    }
    dialog.showModal();
    profile.focus();
    profile.select();
  }

  dialog.addEventListener("keydown", event => {
    if (event.target.closest("dialog") !== dialog || composing(event) || !dialogNavigation(event)) return;
    preventReturnRepeat(event);
    if (event.key !== "Tab") return;
    event.preventDefault();
    event.stopPropagation();
    dialogTabTarget(dialog,event.shiftKey)?.focus();
  }, {signal});
  for (const trigger of triggers) {
    trigger.addEventListener("keydown",preventReturnRepeat,{signal});
    trigger.addEventListener("click",event=>{
      if (event.defaultPrevented) return;
      event.preventDefault();
      if (!root.contains(trigger) || disabledRegion(trigger) || trigger.matches(":disabled") ||
          !trigger.getClientRects().length || getComputedStyle(trigger).visibility!=="visible") return;
      // Tapping a button does not focus it in every browser. Give the
      // modal the actual requester as the native return target.
      trigger.focus({preventScroll:true});
      open();
    },{signal});
  }
  dialog.addEventListener("close", () => {
    if (dialog.open) return;
    cancelPreviews();
    // A responsive toolbar can unmount the original link during an edit.
    // Leave a host-directed handoff intact, otherwise recover at the list.
    const current = root.getRootNode().activeElement;
    if (!current || dialog.contains(current) || current===root.ownerDocument.body)
      root.querySelector('[role="listbox"]')?.focus({preventScroll:true});
  }, {signal});
  root.addEventListener("keydown", event => {
    if (event.key !== "," || !(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey ||
        composing(event) || event.defaultPrevented || event.repeat || disabledRegion(event.target)) return;
    event.preventDefault();
    open();
  }, {signal});
  profile.addEventListener("compositionstart", () => { beforeComposition = profile.value; }, {signal});
  profile.addEventListener("compositionend", () => {
    if (beforeComposition === undefined) return;
    const unchanged = profile.value === beforeComposition;
    beforeComposition = undefined;
    if (profile.value === state.profile) return;
    // Cancelling can restore text that a peer replaced during composition.
    // Reconcile locally before the browser delivers its final input event.
    if (unchanged) profile.value = state.profile;
    else change("profile", profile.value);
  }, {signal});
  profile.addEventListener("input", event => {
    if (beforeComposition === undefined && !event.isComposing && state.profile !== profile.value) {
      change("profile", profile.value);
    }
  }, {signal});
  previews.addEventListener("change", () => change("previews", previews.checked), {signal});
  // Paint each preview locally. Peers and newly opened tabs receive only
  // committed edits, never a temporary value or the rollback on cancellation.
  strength.addEventListener("input", () => apply("strength", strength.valueAsNumber), {signal});
  strength.addEventListener("change", () => change("strength", strength.valueAsNumber), {signal});
  apply("size", state.size);
  return {open, destroy() {
    events.abort();
    if (dialog.open) dialog.close();
    slider.destroy();
    toggle?.destroy();
    picker.destroy();
  }};
}
