import {bindActivation,bindContact} from "./contact.mjs";

// Action zero is the outside action on either edge. An opened row can
// slide shut without arming an action on the opposite edge.
export function mountSwipeActions(root, {button, leading = [], trailing = [], activate,
  actionWidth = 88, fullThreshold = .65, onReveal = () => {}}) {
  if (!(actionWidth > 0 && Number.isFinite(actionWidth) && fullThreshold > 0 && fullThreshold <= 1)) {
    throw new RangeError("Invalid swipe dimensions");
  }
  const events = new AbortController();
  const {signal} = events;
  const area = document.createElement("div");
  area.className = "gl-swipe-actions";
  root.append(area);
  const original = button.getAttribute("aria-expanded");
  let drag, opened = 0, offset = 0, armed = false, rtl = false;
  const actions = sign => (sign > 0) !== rtl ? leading : trailing;
  const span = sign => Math.min(root.clientWidth * .8, actions(sign).length * actionWidth);
  const mirrored = () => getComputedStyle(root).direction === "rtl";
  const available = () => root.isConnected && root.contains(button) && !button.matches(":disabled");
  function perform(action) {
    close();
    if (!available()) return;
    button.focus({preventScroll:true});
    action.run();
  }
  function draw(x) {
    const width = root.clientWidth, sign = Math.sign(x);
    const choices = actions(sign), size = span(sign);
    const full = !opened && choices[0]?.fullSwipe;
    const length = size ? Math.min(Math.abs(x), full ? width : size) : 0;
    offset = sign * length;
    armed = !!full && length > 0 && length >= Math.max(size,width*fullThreshold);
    button.style.transform = "translateX(" + offset + "px)";
    area.style.width = length + "px";
    area.style.left = sign > 0 ? "0" : "auto";
    area.style.right = sign > 0 ? "auto" : "0";
    area.style.flexDirection = sign > 0 ? "row" : "row-reverse";
    // Resizing an exposed row must not destroy a focused action button.
    const key = !length ? "" : [sign,rtl,armed,!!opened].join("/");
    if (length) area.style.setProperty("--gl-action-width",armed ? "100%" : size / choices.length + "px");
    if (area.dataset.state === key) return;
    area.dataset.state = key;
    area.replaceChildren();
    area.hidden = !length;
    area.inert = !opened;
    if (!length) return;
    area.style.backgroundColor = choices[0].color;
    for (const action of armed ? choices.slice(0,1) : choices) {
      const item = document.createElement("button");
      item.type = "button";
      item.dir = "auto";
      item.textContent = typeof action.label === "function" ? action.label() : action.label;
      item.style.backgroundColor = action.color;
      item.style.flex = "0 0 var(--gl-action-width)";
      item.onclick = () => perform(action);
      area.append(item);
    }
  }
  function reveal(side) {
    // An explicit reveal or close supersedes the current pull, including
    // when another row opens or the host resets the list.
    cancel();
    rtl = mirrored();
    const sign = side === "leading" ? (rtl ? -1 : 1) : side === "trailing" ? (rtl ? 1 : -1) : 0;
    opened = sign && span(sign) ? sign : 0;
    if (opened) onReveal(side);
    button.setAttribute("aria-expanded",String(!!opened));
    draw(opened*span(opened));
  }
  function close() { reveal(null); }
  function settle(sign) { reveal(sign ? (sign > 0) !== rtl ? "leading" : "trailing" : null); }
  function run() {
    if (opened && rtl !== mirrored()) close();
    else if (opened) perform(actions(opened)[0]);
    else activate();
  }
  function valid(box) {
    return drag && available() && rtl === mirrored() && box.width === drag.width &&
      box.height === drag.height && box.left === drag.left && box.top === drag.top;
  }
  function reset() {
    drag = null;
    draw(opened*span(opened));
  }
  // On macOS WebKit the native mouse press can move focus to an
  // ancestor after pointerdown, cancelling the pull or closing the tray.
  root.addEventListener("mousedown",event => {
    if (event.button !== 0 || event.defaultPrevented) return;
    if (button.contains(event.target)) {
      if (drag) event.preventDefault();
    } else if (opened && area.contains(event.target)) {
      const action = event.target.closest("button");
      if (action) {
        event.preventDefault();
        action.focus({preventScroll:true});
      }
    }
  },{signal});
  const releaseContact = bindContact(button, {
    signal,
    begin() {
      if (!available()) return false;
      button.focus({preventScroll:true});
      if (!available()) return false;
      if (opened && rtl !== mirrored()) close();
      rtl = mirrored();
      drag = root.getBoundingClientRect();
    },
    move({axis,dx},event) {
      if (axis !== "x") return;
      // end() validates the drop bounds on release.
      if (event.type !== "pointerup" && !valid(root.getBoundingClientRect())) return cancel();
      const x = opened*span(opened) + dx;
      draw(opened*x < 0 ? 0 : x);
    },
    end({axis}, event) {
      const box = root.getBoundingClientRect();
      const current = valid(box);
      drag = null;
      if (!current || event.clientX < box.left || event.clientX >= box.right ||
          event.clientY < box.top || event.clientY >= box.bottom) {
        close();
        return false;
      }
      if (axis !== "x") return;
      const sign = Math.sign(offset);
      if (armed) perform(actions(sign)[0]);
      else settle(Math.abs(offset) >= span(sign)*.4 ? sign : 0);
    },
    cancel:reset,
  });
  const cancel = bindActivation(button,signal,releaseContact);
  // Leaving a fully swiped row must never invoke its action on a late lift.
  button.addEventListener("blur",cancel,{signal});
  button.addEventListener("click",() => opened ? close() : run(),{signal});
  root.addEventListener("keydown",event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    const key = event.key;
    if (key === "Escape" && opened) {
      close();
      button.focus();
    } else if (event.target !== button) return;
    else if (key === "ArrowLeft" || key === "ArrowRight") {
      rtl = mirrored();
      settle(key === "ArrowLeft" ? 1 : -1);
    } else if (opened && (key === "Enter" || key === " ")) {
      if (!event.repeat) run();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  },{signal});
  root.addEventListener("focusout",event => {
    if (opened && event.relatedTarget && !root.contains(event.relatedTarget)) close();
  },{signal});
  const observer = new ResizeObserver(() => {
    if (drag && !valid(root.getBoundingClientRect())) cancel();
    if (!drag && opened) {
      if (!available() || !span(opened) || rtl !== mirrored()) close();
      else draw(opened*span(opened));
    }
  });
  observer.observe(root);
  close();
  return {reveal,close, get open() { return !!opened; }, destroy() {
    observer.disconnect();
    cancel();
    events.abort();
    area.remove();
    button.style.removeProperty("transform");
    if (original == null) button.removeAttribute("aria-expanded");
    else button.setAttribute("aria-expanded",original);
  }};
}
