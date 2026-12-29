import {rowMenu, rowTouch} from "./row-input.mjs";
import {bindContact, disabledRegion, sameBox, trackComposition} from "./contact.mjs";
import {verticalScale} from "./editing-viewport.mjs";

// A renderer owns the element children of one container. Keys survive
// reordering. Keep user-edited fields on the node, not in the mount callback.
function validateId(id, seen) {
  if (typeof id !== "string" || !id || seen.has(id)) throw new TypeError("Expected unique, nonempty string ids");
}
function validate(items, seen = new Set()) {
  for (const {id} of items) {
    validateId(id, seen);
    seen.add(id);
  }
  return seen;
}

export function mountForEach(root, create, patch = () => {}) {
  const {update, get, destroy} = keyedChildren(root, create, patch);
  return {update, get, destroy};
}

function keyedChildren(root, create, patch) {
  const nodes = new Map();
  function remove(id) {
    nodes.get(id).remove();
    nodes.delete(id);
  }
  function place(item, next) {
    let node = nodes.get(item.id);
    if (!node) {
      node = create(item);
      nodes.set(item.id, node);
    }
    patch(node, item);
    if (node !== next) {
      if (root.moveBefore && root.isConnected && node.parentNode === root) root.moveBefore(node, next);
      else root.insertBefore(node, next);
    }
    return node;
  }
  function update(items) {
    const keep = validate(items);
    const active = root.getRootNode().activeElement;
    const restore = active && root.contains(active);
    for (const id of nodes.keys()) if (!keep.has(id)) remove(id);
    let next = root.firstElementChild;
    for (const item of items) next = place(item, next).nextElementSibling;
    if (restore && root.contains(active) && root.getRootNode().activeElement !== active) {
      active.focus({preventScroll: true});
    }
  }
  return {update, get: id => nodes.get(id), destroy: () => update([]), place, remove};
}

// A single native scroll axis and fixed cell dimensions keep jumps independent
// of the number of offscreen rows. Map keys only when the source changes.
export function mountLazyCollection(root, {items, create, patch = () => {}, axis = "vertical",
  cellWidth, cellHeight, gap = 8, lanes = 1, startBar, endBar, paddingStart = 0, paddingEnd = 0, onRangeChange = () => {}}) {
  const horizontal = axis === "horizontal";
  let size = horizontal ? cellWidth : cellHeight;
  let cross = horizontal ? cellHeight : cellWidth;
  const valid = n => Number.isFinite(n) && n > 0;
  if ((!horizontal && axis !== "vertical") || !valid(size) || !(valid(cross) || (cross === "fill" && lanes === 1))
      || ![gap, paddingStart, paddingEnd].every(n => Number.isFinite(n) && n >= 0) || (lanes !== "auto" && !(Number.isSafeInteger(lanes) && lanes > 0))) {
    throw new RangeError("Invalid collection axis, cell dimensions, spacing or lane count");
  }
  if (root.childElementCount || typeof create !== "function") throw new TypeError("Expected an empty viewport and a cell factory");
  let stride = size + gap;
  const content = root.ownerDocument.createElement("div");
  const events = new AbortController();
  let data = [], byId = new Map(), range = {start: 0, end: 0, lanes: 1};
  let pending, extent = 0, inset = 0, available = 0;
  const rowAt = index => ({id: data[index].id, item: data[index], index});
  function position(node, index) {
    const track = inset + Math.floor(index / range.lanes) * stride;
    const lane = range.lanes === 1 ? 0 : index % range.lanes * (cross + gap);
    node.style.insetInlineStart = (horizontal ? track : lane) + "px";
    node.style.top = (horizontal ? lane : track) + "px";
  }
  const cells = keyedChildren(content, row => create(row.item, row.index), (node, {item, index}) => {
    position(node, index);
    node.dataset.glIndex = index;
    patch(node, item, index);
  });
  const length = () => horizontal ? root.clientWidth : root.clientHeight;
  const offset = () => horizontal ? Math.abs(root.scrollLeft) : Math.max(0, root.scrollTop);
  // Hiding an ancestor can reset the browser's scroll offset before
  // ResizeObserver runs. Remember the last visible track, including the
  // fraction scrolled within it, even when the mounted rows did not change.
  let lastOffset = 0, suspended;
  function leading() {
    if (suspended) return {...suspended};
    const visible = root.clientWidth && root.clientHeight;
    const pos = (visible ? offset() : lastOffset) - paddingStart;
    const track = Math.max(0, Math.floor(pos / stride));
    return {id: data[track * range.lanes]?.id, inset: pos - track * stride};
  }

  function scroll(value) {
    if (horizontal) root.scrollLeft = root.matches(":dir(rtl)") ? -value : value;
    else root.scrollTop = value;
    return offset();
  }

  // Resolve focus against the old tracks before unmounting any of them.
  // Listboxes keep DOM focus on the viewport and point at their active cell.
  function focusedItem() {
    const tree = root.getRootNode();
    let node = tree.activeElement;
    if (node === root) {
      const id = root.getAttribute("aria-activedescendant");
      node = id && tree.getElementById?.(id);
    }
    if (!node || !content.contains(node) || node === content) return;
    while (node.parentElement !== content) node = node.parentElement;
    const item = data[node.dataset.glIndex];
    if (item && cells.get(item.id) === node) return item.id;
  }

  // A cell may be larger than the viewport. Clamp to either ordering of
  // the two endpoints so a cell covering the viewport stays in place.
  function nearestOffset(pos, start, end) {
    return Math.max(Math.min(start, end), Math.min(Math.max(start, end), pos));
  }

  function render(changed = false, origin, resized = false) {
    if (events.signal.aborted) return;
    const lengthPx = length();
    const breadth = horizontal ? root.clientHeight : root.clientWidth;
    const visible = lengthPx > 0 && breadth > 0;
    if (!visible) {
      suspended = origin ?? suspended ?? leading();
    } else if (suspended) {
      // An explicit scrollTo issued while hidden still wins below.
      origin ??= suspended;
      suspended = undefined;
    }
    const tracks = lanes === "auto" ? Math.max(1, Math.floor((breadth + gap) / (cross + gap))) : lanes;
    if (tracks !== range.lanes && !origin) origin = leading();
    // The inset travels with the content. Cells behind the pinned bars
    // remain painted, but scroll targets align inside the unobstructed area.
    const dimension = horizontal ? "offsetWidth" : "offsetHeight";
    const startInset = Math.min(lengthPx, startBar?.[dimension] ?? 0);
    const endInset = Math.min(lengthPx - startInset, endBar?.[dimension] ?? 0);
    const nextAvailable = lengthPx - startInset - endInset;
    // Preserve the leading key whenever possible. On a narrower viewport
    // also keep the editor in view, even when it moved several tracks away.
    // An explicit jump or a normal pan is free to scroll it out of view.
    const reflow = !changed && !pending && visible && nextAvailable > 0 &&
      (tracks !== range.lanes || nextAvailable < available);
    const focused = reflow ? focusedItem() : undefined;
    if (focused && !origin) origin = leading();
    available = nextAvailable;
    resized ||= tracks !== range.lanes || inset !== startInset + paddingStart;
    inset = startInset + paddingStart;
    const total = inset + paddingEnd + Math.max(0, Math.ceil(data.length / tracks) * stride - gap) + endInset;
    if (extent !== total) {
      extent = total;
      content.style[horizontal ? "width" : "height"] = total + "px";
    }
    const limit = Math.max(0, total - lengthPx);
    let pos = Math.min(limit, offset());
    if (visible && origin?.preserveOffset && !pending) {
      pos = scroll(Math.min(limit, lastOffset));
    } else if (available && breadth && (pending || origin)) {
      const request = pending || origin;
      pending = undefined;
      const index = byId.get(request.id);
      if (index !== undefined) {
        const start = paddingStart + Math.floor(index / tracks) * stride;
        const end = start + size - available;
        let target = request.anchor === "nearest" ? nearestOffset(pos, start, end)
          : request.anchor === "center" ? (start + end) / 2
          : request.anchor === "end" ? end : start + (request.inset ?? 0);
        if (focused) {
          const first = paddingStart + Math.floor(byId.get(focused) / tracks) * stride;
          target = nearestOffset(target, first, first + size - available);
        }
        pos = scroll(Math.max(0, Math.min(limit, target)));
      }
    }
    // Half-open intersections exclude a cell whose trailing edge touches
    // the viewport and include even a sliver of the last track.
    if (visible) lastOffset = pos;
    const start = visible ? Math.min(data.length, Math.max(0, Math.floor((pos - inset + gap) / stride)) * tracks) : 0;
    const end = visible ? Math.min(data.length, Math.max(0, Math.ceil((pos - inset + lengthPx) / stride)) * tracks) : 0;
    if (!changed && !resized && start === range.start && end === range.end) return;
    const previous = range;
    range = {start, end, lanes: tracks};
    const active = root.getRootNode().activeElement;
    const restore = content.contains(active);
    if (changed || start >= previous.end || end <= previous.start) {
      cells.update(Array.from({length: end - start}, (_, i) => rowAt(start + i)));
    } else {
      // The overlap is still the same ordered run. Reposition its cells
      // after a layout change without patching away uncommitted edits.
      for (let i = previous.start; i < start; i++) cells.remove(data[i].id);
      for (let i = end; i < previous.end; i++) cells.remove(data[i].id);
      if (resized) {
        for (let i = Math.max(start, previous.start); i < Math.min(end, previous.end); i++) {
          position(cells.get(data[i].id), i);
        }
      }
      const first = content.firstElementChild;
      for (let i = start; i < previous.start; i++) cells.place(rowAt(i), first);
      for (let i = previous.end; i < end; i++) cells.place(rowAt(i), null);
    }
    if (restore && !content.contains(active)) root.focus({preventScroll: true});
    onRangeChange({...range});
  }
  function update(next, {preserveOffset = false} = {}) {
    if (events.signal.aborted) return;
    // Build the lookup while validating. A bad key must leave the current
    // rows intact, without a second full-size Set or an array of pairs.
    const index = new Map();
    for (const {id} of next) {
      validateId(id, index);
      index.set(id, index.size);
    }
    // Sorting a table may explicitly preserve the absolute offset instead
    // of following a key to its new position.
    const origin = preserveOffset
      ? (suspended || !root.clientWidth || !root.clientHeight ? {preserveOffset:true} : undefined)
      : leading();
    data = next.slice();
    byId = index;
    if (!content.parentNode) {
      root.dataset.glScroll = axis;
      root.append(content);
    }
    render(true, origin);
  }
  // Resize tracks in place so retained rows keep their DOM, including
  // editors and selection. Preserve the leading key and fraction scrolled.
  function setCellSize(next, across = cross) {
    if (!valid(next) || !(valid(across) || (across === "fill" && lanes === 1))) {
      throw new RangeError("Invalid collection cell size");
    }
    if (events.signal.aborted || (next === size && across === cross)) return;
    const origin = leading();
    const focused = focusedItem();
    if (origin.inset > 0) origin.inset *= (next + gap) / stride;
    size = next;
    cross = across;
    stride = size + gap;
    content.style.setProperty(horizontal ? "--gl-cell-width" : "--gl-cell-height",size+"px");
    content.style.setProperty(horizontal ? "--gl-cell-height" : "--gl-cell-width",cross === "fill" ? "100%" : cross+"px");
    // A focused embedded control takes precedence over a scroll anchor.
    if (focused && !pending) pending = {id:focused,anchor:"nearest"};
    render(false, origin, true);
  }
  function scrollTo(id, anchor = "nearest") {
    if (!["start", "center", "end", "nearest"].includes(anchor)) throw new RangeError("Unknown scroll anchor");
    if (events.signal.aborted || !byId.has(id)) return false;
    pending = {id, anchor};
    render();
    return true;
  }
  content.className = "gl-tracks";
  content.style.setProperty("--gl-cell-width", cellWidth === "fill" ? "100%" : cellWidth + "px");
  content.style.setProperty("--gl-cell-height", cellHeight === "fill" ? "100%" : cellHeight + "px");
  update(items);
  const refresh = () => render();
  const observer = new ResizeObserver(refresh);
  observer.observe(root);
  if (startBar) observer.observe(startBar, {box: "border-box"});
  if (endBar) observer.observe(endBar, {box: "border-box"});
  root.addEventListener("scroll", refresh, {signal: events.signal, passive: true});
  return {update, scrollTo, refresh, setCellSize, get cellSize() { return size; }, get viewportSize() { return available; },
    get: cells.get, get visibleRange() { return {...range}; },
    itemAt: index => data[index], indexOf: id => byId.get(id) ?? -1, get count() { return data.length; },
    destroy() {
      if (events.signal.aborted) return;
      events.abort();
      observer.disconnect();
      data = [];
      byId.clear();
      pending = suspended = undefined;
      range = {start:0, end:0, lanes:range.lanes};
      cells.destroy();
      content.remove();
      delete root.dataset.glScroll;
    }};
}

let nextOption = 0;

// A listbox keeps DOM focus while its options enter and leave the viewport.
// Selection belongs to the key. Only mounted options can be active descendants.
export function mountLazyPicker(root, {selection, onChange = () => {}, onRangeChange, create, patch, gap,
  touchTarget = 44, cellWidth, cellHeight, ...options}) {
  if (!Number.isFinite(touchTarget) || touchTarget < 0) throw new RangeError("Invalid picker touch target");
  const events = new AbortController();
  const horizontal = options.axis === "horizontal";
  const win = root.ownerDocument.defaultView;
  const coarse = win.matchMedia("(any-pointer: coarse)");
  const dimension = n => coarse.matches && Number.isFinite(n) && n>0 ? Math.max(touchTarget,n) : n;
  const before = ["role", "tabindex", "aria-orientation", "aria-activedescendant"]
    .map(name => [name, root.getAttribute(name)]);
  let selected = selection, reader, cancelPress;
  function attribute(node,name,value) {
    if (node.getAttribute(name) !== String(value)) node.setAttribute(name,value);
  }
  function sync(previous) {
    const active = reader.get(selected);
    if (active) attribute(root,"aria-activedescendant",active.id);
    else root.removeAttribute("aria-activedescendant");
    const old = reader.get(previous);
    if (old && old !== active) attribute(old,"aria-selected",false);
    if (active) attribute(active,"aria-selected",true);
  }
  // Long-lived callbacks must not close over options.items after update().
  const initialCount = options.items.length;
  reader = mountLazyCollection(root, {...options, gap, cellWidth:dimension(cellWidth), cellHeight:dimension(cellHeight),
    create(item, index) {
      const node = create(item, index);
      node.id ||= "gl-option-" + ++nextOption;
      node.setAttribute("role", "option");
      return node;
    },
    patch(node, item, index) {
      patch?.(node, item, index);
      // Position and count change only when an option enters or is laid out again.
      attribute(node,"aria-selected",item.id === selected);
      attribute(node,"aria-posinset",index + 1);
      attribute(node,"aria-setsize",reader?.count ?? initialCount);
    },
    onRangeChange(range) {
      cancelPress?.();
      if (reader) sync();
      onRangeChange?.(range);
    },
  });
  root.tabIndex = 0;
  root.setAttribute("role", "listbox");
  root.setAttribute("aria-orientation", horizontal ? "horizontal" : "vertical");
  if (reader.indexOf(selected) < 0) selected = reader.itemAt(0)?.id;
  if (selected) reader.scrollTo(selected);
  sync();
  if (touchTarget && (cellWidth < touchTarget || cellHeight < touchTarget)) {
    coarse.addEventListener("change",() => {
      const width = dimension(cellWidth), height = dimension(cellHeight);
      reader.setCellSize(horizontal ? width : height, horizontal ? height : width);
    },{signal:events.signal});
  }

  const focused = () => root.getRootNode().activeElement === root;
  let revision = 0;
  function choose(id, anchor, input) {
    cancelPress?.();
    // Revealing a distant cell calls onRangeChange synchronously. The host
    // can replace the data, issue another selection or remove the control.
    const request = ++revision;
    if (!reader.scrollTo(id, anchor)) return false;
    if (request !== revision || reader.indexOf(id) < 0) return false;
    if (input) {
      const node = reader.get(id);
      if (!focused() || !node) return false;
      if (disabledRegion(node)) {
        if (selected) reader.scrollTo(selected);
        return false;
      }
    }
    if (id === selected) return true;
    const previous = selected;
    selected = id;
    sync(previous);
    onChange(selected);
    return true;
  }
  const select = (id, anchor) => choose(id, anchor, false);
  // Native scrolling keeps ownership of a pan. Only a stationary contact
  // that still belongs to the original item can produce a selection click.
  const option = target => {
    const node = target.closest("[data-gl-index]");
    if (node?.parentElement !== root.firstElementChild) return;
    const id = reader.itemAt(Number(node.dataset.glIndex))?.id;
    if (id && reader.get(id) === node && !disabledRegion(node)) return {node,id};
  };
  let press;
  function clearPress() {
    press?.node.removeAttribute("data-gl-pressed");
    press = undefined;
  }
  cancelPress = bindContact(root,{signal:events.signal,capture:false,
    begin(event,lifetime) {
      if (event.pointerType !== "touch" && event.pointerType !== "pen") return false;
      const cell = option(event.target);
      if (!cell || event.defaultPrevented) return false;
      const {node,id} = cell;
      press = {node,id,box:node.getBoundingClientRect()};
      node.setAttribute("data-gl-pressed","");
      const scrolling = e => {
        if (e.target === win || e.target === root.ownerDocument || e.target.contains(root)) cancelPress();
      };
      // A transfer within one shadow tree can be invisible to the window.
      const transfer = () => { if (!focused()) cancelPress(); };
      const opts = {capture:true,passive:true,signal:lifetime};
      function watch(target) {
        target.addEventListener("focusin",transfer,opts);
        target.addEventListener("scroll",scrolling,opts);
      }
      watch(win);
      const tree = root.getRootNode();
      if (tree !== root.ownerDocument) watch(tree);
    },
    move({axis}) { if (axis) cancelPress(); },
    end(_,event) {
      const {node,id,box} = press;
      clearPress();
      return reader.get(id) === node && sameBox(box,node.getBoundingClientRect()) &&
        node.contains(root.getRootNode().elementFromPoint(event.clientX,event.clientY));
    },
    cancel:clearPress,
  });
  root.addEventListener("click", event => {
    if (event.defaultPrevented) return;
    const cell = option(event.target);
    if (!cell) return;
    const {node,id} = cell;
    const request = revision;
    root.focus({preventScroll: true,focusVisible:false});
    if (request === revision && focused() && reader.get(id) === node) choose(id, "nearest", true);
  }, {signal: events.signal});
  const composing = trackComposition(root,events.signal);
  const keys = new Set(["Home","End","PageDown","PageUp","ArrowDown","ArrowUp","ArrowRight","ArrowLeft"]);
  root.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.altKey || event.metaKey || event.ctrlKey || !reader.count ||
        !keys.has(event.key) || composing(event) || !focused()) return;
    // A disabled list can still own focus. Native navigation would scroll
    // its active option out of the mounted range after this handler exits.
    if (disabledRegion(root)) return event.preventDefault();
    const index = reader.indexOf(selected), {lanes} = reader.visibleRange;
    const page = reader.viewportSize;
    const stride = reader.cellSize + (gap ?? 8);
    const step = Math.max(1, Math.floor(page / stride)) * lanes;
    let target;
    switch (event.key) {
      case "Home": target = 0; break;
      case "End": target = reader.count - 1; break;
      case "PageDown": target = index + step; break;
      case "PageUp": target = index - step; break;
      case "ArrowDown": case "ArrowUp": case "ArrowRight": case "ArrowLeft": {
        const x = event.key === "ArrowRight" || event.key === "ArrowLeft";
        const across = x && root.matches(":dir(rtl)") ? -1 : 1;
        const delta = x ? (event.key === "ArrowRight" ? across : -across) : (event.key === "ArrowDown" ? 1 : -1);
        if (horizontal === x) target = index + delta * lanes;
        else {
          if (lanes === 1) return;
          const lane = index % lanes + delta;
          target = lane >= 0 && lane < lanes ? index + delta : index;
        }
        break;
      }
      default: return;
    }
    event.preventDefault();
    choose(reader.itemAt(Math.min(reader.count - 1, Math.max(0, target))).id, "nearest", true);
  }, {signal: events.signal});
  return {reader, select, get selection() { return selected; },
    update(items) {
      if (events.signal.aborted) return;
      const index = reader.indexOf(selected);
      const reveal = !!reader.get(selected);
      const request = revision;
      reader.update(items);
      if (events.signal.aborted || request !== revision) return;
      if (reader.indexOf(selected) < 0) {
        const next = reader.itemAt(Math.min(Math.max(0, index), reader.count - 1))?.id;
        if (selected !== next) {
          selected = next;
          sync();
          const fallback = ++revision;
          if (reveal && selected) reader.scrollTo(selected);
          if (!events.signal.aborted && fallback === revision) onChange(selected);
          return;
        }
      }
      if (reveal && selected) reader.scrollTo(selected);
    },
    destroy() {
      if (events.signal.aborted) return;
      events.abort();
      reader.destroy();
      for (const [name, value] of before) {
        if (value === null) root.removeAttribute(name);
        else root.setAttribute(name, value);
      }
    }};
}

// Bind the selection to the item ID. The keyboard cursor may be on a visible
// ancestor while the selected row is inside a collapsed or filtered branch.
export function mountTree(root, {sections, selection, expanded = [], branchLabel, actions, onChange = () => {}}) {
  const events = new AbortController();
  const lists = new WeakMap();
  let query = "", cursor, menu, touch, selected = selection;
  let open = new Set(expanded), data, rows = new Map(), visible = [];
  const element = (tag, cls) => {
    const node = root.ownerDocument.createElement(tag);
    node.className = cls;
    return node;
  };
  function createRow() {
    const node = element("div", "gl-item");
    node.setAttribute("role", "treeitem");
    const arrow = element("span", "gl-disclosure");
    arrow.setAttribute("aria-hidden", "true");
    node.append(arrow, element("span", "gl-name gl-text"), element("span", "gl-badge"));
    return node;
  }
  function patchLabel(node, row) {
    const {id, name, badge, branch} = row;
    const value = badge == null || badge === 0 ? "" : String(badge);
    const label = branch && branchLabel
      ? branchLabel({id, name, expanded: row.expanded, count: row.children.filter(child => child.matches).length})
      : name;
    const accessible = value ? label + " " + value : label;
    if (node.getAttribute("aria-label") !== accessible) node.setAttribute("aria-label", accessible);
    return value;
  }
  function patchRow(node, row) {
    const {id, name, level, position, size, branch, shown} = row;
    row.node = node;
    node.dataset.key = id;
    node.tabIndex = row === cursor ? 0 : -1;
    node.hidden = !shown;
    node.style.setProperty("--gl-level", level);
    node.setAttribute("aria-level", level);
    node.setAttribute("aria-posinset", position);
    node.setAttribute("aria-setsize", size);
    node.setAttribute("aria-selected", String(selected === id && shown));
    if (branch) node.setAttribute("aria-expanded", String(row.expanded));
    else node.removeAttribute("aria-expanded");
    const [, title, count] = node.children;
    const value = patchLabel(node, row);
    if (title.textContent !== name) title.textContent = name;
    if (count.textContent !== value) count.textContent = value;
    count.hidden = !value;
  }
  const groups = mountForEach(root, () => {
    const group = element("div", "gl-section");
    group.setAttribute("role", "group");
    const title = element("div", "gl-section-title");
    title.setAttribute("aria-hidden", "true");
    const body = element("div", "gl-rows");
    body.setAttribute("role", "none");
    group.append(title, body);
    lists.set(group, mountForEach(body, createRow, patchRow));
    return group;
  }, (group, section) => {
    group.hidden = !section.rows.some(row => row.shown);
    group.setAttribute("aria-label", section.name);
    const title = group.firstElementChild;
    if (title.textContent !== section.name) title.textContent = section.name;
    lists.get(group).update(section.rows);
  });

  function render(forceFocus = false) {
    touch?.cancel();
    menu?.close();
    const focused = forceFocus || root.contains(root.getRootNode().activeElement);
    const previous = cursor?.node;
    const previousTop = focused && previous?.offsetTop;
    rows = new Map();
    visible = [];
    function visit(items, parent, result, shown, level) {
      const siblings = items.filter(item => item.matches);
      let position = 0;
      for (const item of items) {
        const branch = !!item.children.length;
        const row = {...item, parent, level, branch, shown: shown && item.matches,
          position: item.matches ? ++position : 0, size: siblings.length,
          expanded: branch && (query ? item.children.some(child => child.matches) : open.has(item.id))};
        rows.set(row.id, row);
        result.push(row);
        if (row.shown) {
          row.index = visible.length;
          visible.push(row);
        }
        if (branch) visit(item.children, row, result, row.shown && row.expanded, level + 1);
      }
    }
    const views = data.map(section => {
      const result = [];
      visit(section.items, null, result, true, 1);
      return {...section, rows: result};
    });
    if (!rows.has(selected)) selected = visible[0]?.id ?? rows.keys().next().value;
    let active = rows.get(selected);
    while (active && !active.shown) active = active.parent;
    cursor = active ?? visible[0];
    // WebKitGTK can leave a tree's active descendant silent in Orca. Keep
    // one tab stop and move real focus, including after a filter or removal.
    root.tabIndex = cursor ? -1 : 0;
    groups.update(views);
    if (root.hasAttribute("data-gl-tree-inset")) checkInset();
    if (focused) {
      focusCursor();
      // Focus deliberately avoids scrolling the document. Keep a replacement
      // or moved row in view inside the tree, but respect a manual scroll on
      // a data refresh that leaves the focused row in place.
      if (previous !== cursor?.node || previousTop !== cursor?.node?.offsetTop) reveal();
    }
  }
  function focusCursor() {
    (cursor?.node ?? root).focus({preventScroll: true});
  }
  function value() {
    return {selection: selected, expanded: [...open], visible: visible.map(row => row.id)};
  }
  function update(next, state = {}) {
    if (events.signal.aborted) return;
    const seen = new Set(), branches = new Set();
    const term = (state.filter ?? query).trim().toLowerCase();
    function index(items) {
      validate(items, seen);
      return items.map(item => {
        const children = index(item.children ?? []);
        if (children.length) branches.add(item.id);
        const matches = item.name.toLowerCase().includes(term) || children.some(child => child.matches);
        return {...item, item, children, matches};
      });
    }
    validate(next);
    const updated = next.map(section => ({...section, items: index(section.items)}));
    data = updated;
    query = term;
    selected = state.selection ?? selected;
    open = new Set([...(state.expanded ?? open)].filter(id => branches.has(id)));
    render();
  }
  // Like GlassList, leave 10 points below the final row on an end reveal.
  // Only add scrollable space for an overflowing tree. A shorter filter or
  // larger viewport must not leave an unnecessary scrollbar behind.
  let resize;
  function checkInset() {
    const last = visible.at(-1)?.node;
    const area = root.getBoundingClientRect();
    const end = last && (last.getBoundingClientRect().bottom - area.top) / verticalScale(root, area);
    if (!last || end + root.scrollTop <= root.clientTop + root.clientHeight + .5) {
      root.removeAttribute("data-gl-tree-inset");
      resize?.disconnect();
    }
  }
  function reveal() {
    if (!cursor) return;
    const box = cursor.node.getBoundingClientRect(), area = root.getBoundingClientRect();
    // The viewport and rows share the host transform. Convert their
    // difference to the tree's own scroll units before applying insets.
    const scale = verticalScale(root, area);
    const top = (box.top - area.top) / scale - root.clientTop;
    const bottom = (box.bottom - area.top) / scale - root.clientTop - root.clientHeight;
    if (top < 0) root.scrollTop += Math.floor(top);
    else if (bottom > 0 && root.scrollHeight > root.clientHeight) {
      const last = cursor === visible.at(-1);
      const inset = last ? Math.min(10, Math.max(0, root.clientHeight - box.height/scale)) : 0;
      if (last && !root.hasAttribute("data-gl-tree-inset")) {
        root.setAttribute("data-gl-tree-inset", "");
        resize ??= new ResizeObserver(checkInset);
        resize.observe(root);
      }
      root.scrollTop += Math.ceil(bottom + inset);
    }
  }
  function choose(row, forceFocus = false) {
    if (!row) return;
    selected = row.id;
    touch?.cancel();
    menu?.close();
    const focused = forceFocus || root.contains(root.getRootNode().activeElement);
    // Selection leaves row order, visibility and disclosure intact. The
    // cursor can be an unselected ancestor of a hidden selection.
    if (cursor !== row) {
      cursor.node.tabIndex = -1;
      if (cursor.node.getAttribute("aria-selected") === "true") cursor.node.setAttribute("aria-selected", "false");
      cursor = row;
      cursor.node.tabIndex = 0;
    }
    if (row.node.getAttribute("aria-selected") !== "true") row.node.setAttribute("aria-selected", "true");
    // Host labels can depend on live state outside the tree.
    if (branchLabel) for (const item of rows.values()) {
      if (item.branch) patchLabel(item.node, item);
    }
    if (focused) focusCursor();
    reveal();
    onChange(value());
  }
  function toggle(row, forceFocus = false) {
    if (query || !row.branch) return;
    if (open.has(row.id)) open.delete(row.id);
    else open.add(row.id);
    render(forceFocus);
    onChange(value());
  }
  update(sections);
  root.setAttribute("role", "tree");
  root.classList.add("gl-tree");
  const {signal} = events;
  if (actions) {
    const exclude = "[aria-expanded] > .gl-disclosure";
    menu = rowMenu(root, {body: root, selector: ".gl-item", itemFor: key => rows.get(key)?.item,
      actions, signal, exclude});
    // Preserve the native click path for taps, mouse and assistive technology.
    touch = rowTouch(root, key => rows.get(key)?.node, null, menu.hold, signal);
    root.addEventListener("pointerdown", event => {
      if (event.pointerType !== "touch" || !event.isPrimary || event.button) return;
      const node = event.target.closest(".gl-item");
      if (node && !event.target.closest(exclude)) touch.start(event, node);
    }, {signal});
  }
  root.addEventListener("focus", focusCursor, {signal});
  root.addEventListener("click", event => {
    if (event.defaultPrevented || menu?.active()) return;
    const node = event.target.closest(".gl-item");
    const row = rows.get(node?.dataset.key);
    if (!row?.shown || row.node !== node || disabledRegion(node)) return;
    // Finish moving the cursor before notifying the host. A callback
    // may immediately start renaming the selected folder in another field.
    if (row.branch && event.target.closest(".gl-disclosure") && !query) toggle(row, true);
    else choose(row, true);
  }, {signal});
  const keys = new Set(["ContextMenu","F10","Home","End","ArrowUp","ArrowDown"," ","Enter","ArrowLeft","ArrowRight"]);
  root.addEventListener("keydown", event => {
    if (!cursor || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey ||
        event.isComposing || event.keyCode === 229 || !keys.has(event.key) ||
        !root.contains(root.getRootNode().activeElement) || disabledRegion(cursor.node)) return;
    const index = cursor.index;
    const rtl = (event.key === "ArrowLeft" || event.key === "ArrowRight") && getComputedStyle(root).direction === "rtl";
    switch (event.key) {
      case "ContextMenu": case "F10":
        if (!menu || (event.key === "F10" && !event.shiftKey)) return;
        reveal();
        if (menu.at(cursor.node)) event.preventDefault();
        return;
      case "Home": choose(visible[0]); break;
      case "End": choose(visible.at(-1)); break;
      case "ArrowUp": choose(visible[index - 1]); break;
      case "ArrowDown": choose(visible[index + 1]); break;
      case " ": case "Enter": choose(cursor); break;
      case rtl ? "ArrowLeft" : "ArrowRight":
        if (!cursor.expanded) toggle(cursor);
        break;
      case rtl ? "ArrowRight" : "ArrowLeft":
        if (cursor.expanded && !query) toggle(cursor);
        else choose(cursor.parent);
        break;
      default: return;
    }
    event.preventDefault();
  }, {signal});
  return {
    update, get value() { return value(); },
    destroy() {
      if (events.signal.aborted) return;
      events.abort();
      menu?.destroy();
      resize?.disconnect();
      root.removeAttribute("data-gl-tree-inset");
      groups.destroy();
      data = visible = [];
      rows.clear();
      open.clear();
      selected = cursor = undefined;
      root.removeAttribute("tabindex");
      root.removeAttribute("role");
      root.classList.remove("gl-tree");
    },
  };
}
