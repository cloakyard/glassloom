import {bindContact} from "./contact.mjs";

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
  let opened = 0, offset = 0, armed = false, rtl = false;
  const actions = sign => (sign > 0) !== rtl ? leading : trailing;
  const span = sign => Math.min(root.clientWidth * .8, actions(sign).length * actionWidth);
  function perform(action) {
    close();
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
    const key = !length ? "" : [sign,rtl,armed,size,!!opened].join("/");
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
      item.style.flex = "0 0 " + (armed ? "100%" : size / choices.length + "px");
      item.onclick = () => perform(action);
      area.append(item);
    }
  }
  function reveal(side) {
    // An explicit reveal or close supersedes the current pull, including
    // when another row opens or the host resets the list.
    cancel();
    rtl = getComputedStyle(root).direction === "rtl";
    const sign = side === "leading" ? (rtl ? -1 : 1) : side === "trailing" ? (rtl ? 1 : -1) : 0;
    opened = sign && span(sign) ? sign : 0;
    if (opened) onReveal(side);
    button.setAttribute("aria-expanded",String(!!opened));
    draw(opened*span(opened));
  }
  function close() { reveal(null); }
  function settle(sign) { reveal(sign ? (sign > 0) !== rtl ? "leading" : "trailing" : null); }
  function run() {
    if (opened) perform(actions(opened)[0]);
    else activate();
  }
  const cancel = bindContact(button, {
    signal,
    begin() {
      rtl = getComputedStyle(root).direction === "rtl";
      button.focus({preventScroll:true});
    },
    move({axis,dx}) {
      if (axis !== "x") return;
      const x = opened*span(opened) + dx;
      draw(opened*x < 0 ? 0 : x);
    },
    end({axis}, event) {
      const box = root.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX >= box.right ||
          event.clientY < box.top || event.clientY >= box.bottom) {
        close();
        return false;
      }
      if (axis !== "x") return;
      const sign = Math.sign(offset);
      if (armed) perform(actions(sign)[0]);
      else settle(Math.abs(offset) >= span(sign)*.4 ? sign : 0);
    },
    cancel:() => draw(opened*span(opened)),
  });
  // Leaving a fully swiped row must never invoke its action on a late lift.
  button.addEventListener("blur",cancel,{signal});
  button.addEventListener("click",() => opened ? close() : run(),{signal});
  root.addEventListener("keydown",event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    const key = event.key;
    if (event.target === button && (key === "Enter" || key === " ")) cancel();
    if (key === "Escape" && opened) {
      close();
      button.focus();
    } else if (event.target !== button) return;
    else if (key === "ArrowLeft" || key === "ArrowRight") {
      rtl = getComputedStyle(root).direction === "rtl";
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
  const observer = new ResizeObserver(() => { if (opened) settle(opened); });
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
