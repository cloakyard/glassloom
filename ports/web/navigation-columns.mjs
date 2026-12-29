import {bindDivider} from "./panes.mjs";

let serial = 0;
const positive = n => Number.isFinite(n) && n >= 1;

// Match GlassNavigationSplitView::visible_columns, in reading order.
// A narrow view never overwrites the host's wide visibility or sizes.
function visible(width, state, minima) {
  const {visibility, preferred} = state;
  const {sidebar, content, detail} = minima;
  if (visibility === "detailOnly") return ["detail"];
  if (content) {
    if (visibility === "all") {
      if (width >= sidebar + content + detail) return ["sidebar","content","detail"];
      if (preferred === "sidebar") return width >= sidebar + content ? ["sidebar","content"] : ["sidebar"];
    }
    if (width >= content + detail) return ["content","detail"];
    return [preferred === "content" ? "content" : "detail"];
  }
  if (width >= sidebar + detail) return ["sidebar","detail"];
  return [preferred === "sidebar" ? "sidebar" : "detail"];
}

// Keep the caller's elements mounted. In particular, collapsing a column
// must preserve native input selection, scroll positions and undo history.
export function mountNavigationColumns(root, {
  sidebarWidth = 176, contentWidth = 224, sidebarMin = 144, contentMin = 180, detailMin = 240,
  sidebarLabel = "Resize sidebar", contentLabel = "Resize content", step = 8,
  sidebarSizeInput, contentSizeInput,
  visibility = "all", preferred = "detail", onChange = () => {},
} = {}) {
  const panes = [...root.children];
  const keys = panes.length === 3 ? ["sidebar","content","detail"] : ["sidebar","detail"];
  if (root.hasAttribute("data-gl-columns") || panes.length !== keys.length ||
      panes.some((el,i) => el.dataset.glColumn !== keys[i])) {
    throw new TypeError("Expected sidebar, optional content and detail columns in reading order");
  }
  const minima = {sidebar:sidebarMin, content:panes.length === 3 ? contentMin : 0, detail:detailMin};
  const labels = {sidebar:sidebarLabel, content:contentLabel};
  const valid = value => ["all","doubleColumn","detailOnly"].includes(value.visibility) &&
    ["sidebar","content","detail"].includes(value.preferred) && positive(value.sidebarWidth) && positive(value.contentWidth);
  let state = {visibility,preferred,sidebarWidth,contentWidth};
  if (!valid(state) || ![sidebarMin,contentMin,detailMin,step].every(positive) ||
      !sidebarLabel.trim() || !contentLabel.trim()) throw new RangeError("Invalid navigation column options");

  const dom = root.getRootNode();
  const events = new AbortController();
  const {signal} = events;
  const originals = panes.map(el => ({id:el.getAttribute("id"),tab:el.getAttribute("tabindex"),hidden:el.hidden}));
  const previousGrid = root.style.getPropertyValue("--gl-navigation-tracks");
  const remembered = new Map(), dividers = new Map(), ranges = new Map();
  const panel = key => panes[keys.indexOf(key)];
  const fields = {sidebar:sidebarSizeInput, content:contentSizeInput};
  const owner = el => keys.find(key => panel(key).contains(el) || dividers.get(key)?.element === el ||
    (el && fields[key] === el));
  const snapshot = () => ({...state});
  let width = root.clientWidth, columns = [], draft = snapshot();
  root.setAttribute("data-gl-columns","");
  // A host's focus handler can redirect to an editor, even back to the
  // previous one. Capture the arrival before that handler runs.
  let arrivals = 0;
  root.addEventListener("focus",()=>{ arrivals++; },{capture:true,signal});
  function focus(key) {
    const pane = panel(key);
    const last = remembered.get(key);
    // A host can change selection without moving focus (for example,
    // after switching journals). Never restore a stale row over that choice.
    const local = selector => [...pane.querySelectorAll(selector)].filter(el =>
      el.closest("[data-gl-columns]") === root);
    const targets = [...local("[data-gl-focus-target]"), last, ...local("[data-gl-initial]"), pane];
    for (const el of targets) {
      if (!el || !pane.contains(el) || el.closest("[inert],[hidden]") || el.matches(":disabled")) continue;
      const before = arrivals;
      el.focus({preventScroll:true});
      if (signal.aborted || arrivals !== before || dom.activeElement === el) break;
    }
  }
  function layout(destination) {
    const active = dom.activeElement;
    const from = owner(active);
    columns = visible(width,state,minima);
    const tracks = [];
    let remaining = width;
    for (const [i,key] of columns.slice(0,-1).entries()) {
      const rest = columns.slice(i+1).reduce((sum,k) => sum+minima[k],0);
      const limit = Math.max(minima[key],remaining-rest);
      const requested = draft[key+"Width"];
      const current = Math.min(limit,Math.max(minima[key],requested));
      // The persistent footprint includes the one-pixel rule. The separator
      // controls just the pane, as on the native accessibility bridges.
      const range = {current:current-1, preferred:requested-1, limit:limit-1};
      ranges.set(key,range);
      dividers.get(key).sync(range);
      tracks.push(range.current+"px","1px");
      remaining -= current;
    }
    tracks.push("minmax(0,1fr)");
    root.style.setProperty("--gl-navigation-tracks",tracks.join(" "));
    for (const key of keys) panel(key).hidden = !columns.includes(key);
    for (const [key,{element,sync}] of dividers) {
      element.hidden = !columns.slice(0,-1).includes(key);
      if (element.hidden) sync(null);
    }
    // A disappearing separator can leave its own column visible. Prefer
    // that pane, then the requested destination, then the nearest survivor.
    if (destination) focus(destination);
    else if (from && (!columns.includes(from) || active.hidden || (active === fields[from] && active.disabled))) {
      focus(columns.includes(from) ? from : columns.includes(state.preferred) ? state.preferred : columns[0]);
    }
  }
  for (const [i,el] of panes.entries()) {
    if (!el.hasAttribute("tabindex")) el.tabIndex = -1;
    const key = keys[i];
    if (key === "detail") continue;
    if (!el.id) {
      let id;
      do { id = "gl-navigation-" + ++serial; } while (dom.getElementById?.(id));
      el.id = id;
    }
    const element = root.ownerDocument.createElement("div");
    element.className = "gl-splitter";
    element.setAttribute("aria-label",labels[key]);
    el.after(element);
    const {cancel,sync} = bindDivider(element,{pane:el,container:root,sizeInput:fields[key],signal,min:minima[key]-1,step,
      range:() => ranges.get(key),
      resize(value) { draft[key+"Width"] = value+1; layout(); },
      commit(paneWidth) {
        state[key+"Width"] = paneWidth+1;
        onChange(snapshot(), {column:key, paneWidth});
      },
    });
    dividers.set(key,{element,cancel,sync});
  }
  root.addEventListener("focusin",event => {
    const key = owner(event.target);
    if (key && panel(key).contains(event.target) && panel(key) !== event.target) {
      remembered.set(key,event.target);
    }
  },{signal});
  function interrupt() {
    for (const {cancel} of dividers.values()) cancel();
    draft = snapshot();
  }
  function update(changes = {}) {
    if (signal.aborted) return false;
    const next = snapshot();
    for (const key of Object.keys(next)) if (Object.hasOwn(changes,key)) next[key] = changes[key];
    if (!valid(next)) return false;
    interrupt();
    state = next;
    draft = snapshot();
    layout();
    return true;
  }
  function show(key) {
    if (signal.aborted || !keys.includes(key)) return false;
    interrupt();
    const old = snapshot();
    state.preferred = key;
    if (key === "sidebar") state.visibility = "all";
    if (key === "content" && state.visibility === "detailOnly") state.visibility = "doubleColumn";
    layout(key);
    if (!signal.aborted && state.preferred === key &&
        (old.preferred !== key || old.visibility !== state.visibility)) onChange(snapshot());
    return true;
  }
  root.addEventListener("click",event => {
    const button = event.target.closest("button[data-gl-show]:enabled");
    if (button?.closest("[data-gl-columns]") === root) show(button.dataset.glShow);
  },{signal});
  const observer = new ResizeObserver(([entry]) => {
    const size = entry.contentRect.width;
    if (signal.aborted || !size || width === size) return;
    interrupt();
    width = size;
    layout();
  });
  observer.observe(root);
  layout();
  return {get value() { return snapshot(); }, get columns() { return [...columns]; }, show, update,
    destroy() {
      if (signal.aborted) return;
      observer.disconnect();
      interrupt();
      events.abort();
      for (const {element} of dividers.values()) element.remove();
      root.removeAttribute("data-gl-columns");
      root.style.setProperty("--gl-navigation-tracks",previousGrid);
      panes.forEach((el,i) => {
        const {id,tab,hidden} = originals[i];
        el.hidden = hidden;
        if (id === null) el.removeAttribute("id"); else el.id = id;
        if (tab === null) el.removeAttribute("tabindex"); else el.setAttribute("tabindex",tab);
      });
    }};
}
