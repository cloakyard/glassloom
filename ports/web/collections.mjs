import {badgeNotice, badgeText} from "./badge.mjs";
import {rowMenu, rowTouch} from "./row-input.mjs";
import {bindContact, disabledRegion, exposedAt, preventReturnRepeat, sameBox, trackComposition} from "./contact.mjs";
import {verticalScale} from "./editing-viewport.mjs";
import {createSpring} from "./spring.mjs";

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

const readerSpring = createSpring();

// Fixed tracks use arithmetic. For a single lane with known variable sizes,
// build prefix offsets alongside the ID map so jumps never measure DOM rows.
export function mountLazyCollection(root, {items, create, patch = () => {}, axis = "vertical",
  cellWidth, cellHeight, gap = 8, lanes = 1, itemSize, startBar, endBar, paddingStart = 0, paddingEnd = 0, onRangeChange = () => {}}) {
  const horizontal = axis === "horizontal";
  let size = horizontal ? cellWidth : cellHeight;
  let cross = horizontal ? cellHeight : cellWidth;
  const valid = n => Number.isFinite(n) && n > 0;
  if ((!horizontal && axis !== "vertical") || !valid(size) || !(valid(cross) || (cross === "fill" && lanes === 1))
      || ![gap, paddingStart, paddingEnd].every(n => Number.isFinite(n) && n >= 0) || (lanes !== "auto" && !(Number.isSafeInteger(lanes) && lanes > 0))) {
    throw new RangeError("Invalid collection axis, cell dimensions, spacing or lane count");
  }
  if (root.childElementCount || typeof create !== "function") throw new TypeError("Expected an empty viewport and a cell factory");
  if (itemSize !== undefined && (typeof itemSize !== "function" || lanes !== 1)) {
    throw new TypeError("Expected an item size function for a single lane");
  }
  let stride = size + gap;
  const content = root.ownerDocument.createElement("div");
  const events = new AbortController();
  let data = [], byId = new Map(), range = {start: 0, end: 0, lanes: 1};
  let pending, offsets, motion, extent = 0, inset = 0, available = 0;
  const trackStart = (i, tracks) => offsets ? offsets[i] : Math.floor(i / tracks) * stride;
  const trackLength = i => offsets ? offsets[i + 1] - offsets[i] - gap : size;
  // First cell whose trailing edge is strictly past pos, or the first
  // whose leading edge reaches pos. The gap belongs to neither cell.
  function boundary(pos, first) {
    let lo = 0, hi = offsets.length - 1;
    while (lo < hi) {
      const mid = Math.floor((lo + hi) / 2);
      if (first ? offsets[mid + 1] - gap <= pos : offsets[mid] < pos) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }
  const rowAt = index => ({id: data[index].id, item: data[index], index});
  function position(node, index) {
    const track = inset + trackStart(index, range.lanes);
    if (offsets) node.style[horizontal ? "width" : "height"] = trackLength(index) + "px";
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
  // A classic scrollbar is already outside the client box. For overlay
  // indicators reserve only the cross axis, leaving scroll targets intact.
  // Read styles on mount and resize, never on the per-scroll path.
  let clearance = 0, reclaimable = 0, applied = 0;
  function measureIndicator() {
    const style = root.ownerDocument.defaultView.getComputedStyle(root);
    const occupied = horizontal
      ? root.offsetHeight - root.clientHeight - parseFloat(style.borderTopWidth) - parseFloat(style.borderBottomWidth)
      : root.offsetWidth - root.clientWidth - parseFloat(style.borderLeftWidth) - parseFloat(style.borderRightWidth);
    // After filtering a classic scrollbar can disappear, freeing a lane.
    // A stable gutter or an always-on scrollbar stays in the layout.
    reclaimable = occupied > 1 && (horizontal ? style.overflowX : style.overflowY) === "auto"
      && !style.scrollbarGutter?.includes("stable") ? Math.round(occupied) : 0;
    clearance = style.scrollbarWidth === "none" || occupied > 1 ? 0 :
      Math.max(0, parseFloat(style.getPropertyValue("--gl-scroll-inset")) || 0);
  }
  const offset = () => horizontal ? Math.abs(root.scrollLeft) : Math.max(0, root.scrollTop);
  // Hiding an ancestor can reset the browser's scroll offset before
  // ResizeObserver runs. Remember the last visible track, including the
  // fraction scrolled within it, even when the mounted rows did not change.
  let lastOffset = 0, suspended;
  function leading() {
    if (suspended) return {...suspended};
    const visible = root.clientWidth && root.clientHeight;
    const pos = (visible ? offset() : lastOffset) - paddingStart;
    if (offsets) {
      const i = boundary(pos - gap, true);
      return {id: data[i]?.id, inset: pos - offsets[i]};
    }
    const track = Math.max(0, Math.floor(pos / stride));
    return {id: data[track * range.lanes]?.id, inset: pos - track * stride};
  }

  function scroll(value) {
    if (horizontal) root.scrollLeft = root.matches(":dir(rtl)") ? -value : value;
    else root.scrollTop = value;
    return offset();
  }

  // Use the same no-bounce response as SwiftUI .smooth(duration: 0.35).
  // A new request or a direct manipulation owns the next frame.
  function stop() {
    motion?.abort();
    motion = undefined;
  }
  function animate(from, target) {
    const win = root.ownerDocument.defaultView;
    const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
    if (reduced.matches || from === target) return scroll(target);
    motion = new AbortController();
    const {signal} = motion;
    const start = win.performance.now();
    let expected = from, frame;
    function advance(time) {
      if (signal.aborted) return;
      if (expected !== offset() || !root.isConnected) return stop();
      const {value} = readerSpring.sample(from, target, 0, Math.max(0, time - start));
      const done = reduced.matches || Math.abs(target - value) < 0.25;
      if (done) stop();
      expected = scroll(done ? target : value);
      render();
      if (!signal.aborted) frame = win.requestAnimationFrame(advance);
    }
    for (const event of ["wheel", "pointerdown", "keydown"]) {
      root.addEventListener(event, stop, {signal, passive:true, capture:true});
    }
    signal.addEventListener("abort", () => win.cancelAnimationFrame(frame), {once:true});
    frame = win.requestAnimationFrame(advance);
    return from;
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

  function render(changed = false, origin, resized = false, edited) {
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
    let tracks = lanes === "auto" ? Math.max(1, Math.floor((breadth + reclaimable + gap) / (cross + gap))) : lanes;
    // The inset travels with the content. Cells behind the pinned bars
    // remain painted, but scroll targets align inside the unobstructed area.
    const dimension = horizontal ? "offsetWidth" : "offsetHeight";
    const startInset = Math.min(lengthPx, startBar?.[dimension] ?? 0);
    const endInset = Math.min(lengthPx - startInset, endBar?.[dimension] ?? 0);
    const nextAvailable = lengthPx - startInset - endInset;
    let trackExtent = offsets ? offsets[data.length] : Math.ceil(data.length / tracks) * stride;
    // Measure overflow before reserving space. A short grid must not
    // create its own scrollbar. Fixed-size lanes keep their full hit boxes.
    let edge = 0;
    if ((clearance || reclaimable) && paddingStart + paddingEnd + Math.max(0, trackExtent - gap) > nextAvailable) {
      if (lanes === "auto") {
        tracks = Math.max(1, Math.floor((breadth - clearance + gap) / (cross + gap)));
        trackExtent = Math.ceil(data.length / tracks) * stride;
      } else if (cross === "fill") edge = Math.min(clearance, Math.max(0, breadth - 44));
    }
    if (edge !== applied) {
      content.style[horizontal ? "height" : "width"] = edge ? "calc(100% - "+edge+"px)" : "";
      applied = edge;
    }
    if (tracks !== range.lanes && !origin) origin = leading();
    // Preserve the leading key whenever possible. On a narrower viewport
    // also keep the editor in view, even when it moved several tracks away.
    // An explicit jump or a normal pan is free to scroll it out of view.
    const reflow = !changed && !pending && visible && nextAvailable > 0 &&
      (tracks !== range.lanes || nextAvailable < available);
    const focused = reflow ? focusedItem() : edited?.id;
    if (focused && !origin) origin = leading();
    if (motion && nextAvailable !== available) stop();
    available = nextAvailable;
    resized ||= tracks !== range.lanes || inset !== startInset + paddingStart;
    inset = startInset + paddingStart;
    if (motion && (changed || resized || !visible || pending || origin)) stop();
    const total = inset + paddingEnd + Math.max(0, trackExtent - gap) + endInset;
    // SwiftUI keeps the leading edge pinned at rest. Once scrolled,
    // a bar resize preserves the physical offset from the left. In RTL
    // that changes scrollLeft by the change in extent. Read before the
    // browser clamps a shrinking track and defer to explicit anchors.
    const compensate = horizontal && (startBar || endBar) && total !== extent &&
      visible && !pending && !origin && !changed && root.matches(":dir(rtl)");
    const oldPosition = compensate ? offset() : 0;
    const shift = total - extent;
    if (extent !== total) {
      extent = total;
      content.style[horizontal ? "width" : "height"] = total + "px";
    }
    const limit = Math.max(0, total - lengthPx);
    let pos = oldPosition > 0
      ? scroll(Math.max(0, Math.min(limit, oldPosition + shift)))
      : Math.min(limit, offset());
    if (visible && origin?.preserveOffset && !pending) {
      pos = scroll(Math.min(limit, lastOffset));
    } else if (available && breadth && (pending || origin)) {
      const request = pending || origin;
      pending = undefined;
      const index = byId.get(request.id);
      let target = pos;
      if (index !== undefined) {
        const start = paddingStart + trackStart(index, tracks);
        const end = start + trackLength(index) - available;
        target = request.anchor === "nearest" ? nearestOffset(pos, start, end)
          : request.anchor === "center" ? (start + end) / 2
          : request.anchor === "end" ? end : start + (request.inset ?? 0);
      }
      if (focused && byId.has(focused)) {
        const i = byId.get(focused);
        const first = paddingStart + trackStart(i, tracks);
        // A data refresh must not undo a manual pan that left an unchanged
        // editor partly visible. Reveal it when its relative position changes.
        if (!edited || edited.relative !== first - target || edited.size !== trackLength(i)) {
          target = nearestOffset(target, first, first + trackLength(i) - available);
        }
      }
      if (index !== undefined || focused) {
        target = Math.max(0, Math.min(limit, target));
        pos = request.animated ? animate(pos, target) : scroll(target);
      }
    }
    // Half-open intersections exclude a cell whose trailing edge touches
    // the viewport and include even a sliver of the last track.
    if (visible) lastOffset = pos;
    const start = !visible ? 0 : offsets ? boundary(pos - inset, true)
      : Math.min(data.length, Math.max(0, Math.floor((pos - inset + gap) / stride)) * tracks);
    const end = !visible ? 0 : offsets ? boundary(pos - inset + lengthPx, false)
      : Math.min(data.length, Math.max(0, Math.ceil((pos - inset + lengthPx) / stride)) * tracks);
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
    const starts = itemSize && new Float64Array(next.length + 1);
    for (const item of next) {
      const {id} = item;
      validateId(id, index);
      if (starts) {
        const i = index.size;
        const value = itemSize(item, i);
        if (!valid(value)) throw new RangeError("Invalid collection item size");
        starts[i + 1] = starts[i] + value + gap;
        if (!Number.isFinite(starts[i + 1])) throw new RangeError("Collection is too large");
      }
      index.set(id, index.size);
    }
    // Sorting a table may explicitly preserve the absolute offset instead
    // of following a key to its new position.
    const origin = preserveOffset
      ? (suspended || !root.clientWidth || !root.clientHeight ? {preserveOffset:true} : undefined)
      : leading();
    if (pending && !index.has(pending.id)) pending = undefined;
    let edited;
    if (!preserveOffset && !pending && content.contains(root.getRootNode().activeElement)) {
      const id = focusedItem();
      if (id && index.has(id)) {
        const i = byId.get(id);
        edited = {id, size:trackLength(i), relative:paddingStart + trackStart(i, range.lanes) - offset()};
      }
    }
    data = next.slice();
    offsets = starts;
    byId = index;
    if (!content.parentNode) {
      root.dataset.glScroll = axis;
      root.append(content);
      measureIndicator();
    }
    render(true, origin, false, edited);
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
    if (origin.inset > 0 && !offsets) origin.inset *= (next + gap) / stride;
    size = next;
    cross = across;
    stride = size + gap;
    content.style.setProperty(horizontal ? "--gl-cell-width" : "--gl-cell-height",size+"px");
    content.style.setProperty(horizontal ? "--gl-cell-height" : "--gl-cell-width",cross === "fill" ? "100%" : cross+"px");
    // A focused embedded control takes precedence over a scroll anchor.
    if (focused && !pending) pending = {id:focused,anchor:"nearest"};
    render(false, origin, true);
  }
  function scrollTo(id, anchor = "nearest", {animated = false} = {}) {
    if (!["start", "center", "end", "nearest"].includes(anchor)) throw new RangeError("Unknown scroll anchor");
    if (events.signal.aborted || !byId.has(id)) return false;
    pending = {id, anchor, animated};
    render();
    return true;
  }
  function pageIndex(index, direction) {
    if (offsets && index >= 0 && index < data.length) {
      const edge = offsets[index] + direction * available;
      return direction > 0 ? Math.max(index + 1, boundary(edge - gap, true))
        : Math.min(index - 1, boundary(edge, false));
    }
    return index + direction * Math.max(1, Math.floor(available / stride)) * range.lanes;
  }
  content.className = "gl-tracks";
  content.style.setProperty("--gl-cell-width", cellWidth === "fill" ? "100%" : cellWidth + "px");
  content.style.setProperty("--gl-cell-height", cellHeight === "fill" ? "100%" : cellHeight + "px");
  update(items);
  const refresh = () => render();
  const observer = new ResizeObserver(() => { measureIndicator(); refresh(); });
  observer.observe(root);
  if (startBar) observer.observe(startBar, {box: "border-box"});
  if (endBar) observer.observe(endBar, {box: "border-box"});
  root.addEventListener("scroll", refresh, {signal: events.signal, passive: true});
  return {update, scrollTo, refresh, setCellSize, pageIndex, get cellSize() { return size; }, get viewportSize() { return available; },
    get: cells.get, get visibleRange() { return {...range}; },
    itemAt: index => data[index], indexOf: id => byId.get(id) ?? -1, get count() { return data.length; },
    destroy() {
      if (events.signal.aborted) return;
      events.abort();
      stop();
      observer.disconnect();
      data = [];
      offsets = undefined;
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
  touchTarget = 44, cellWidth, cellHeight, itemSize, ...options}) {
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
    itemSize: typeof itemSize === "function" ? (item, i) => dimension(itemSize(item, i)) : itemSize,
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
  if (touchTarget && (itemSize || cellWidth < touchTarget || cellHeight < touchTarget)) {
    coarse.addEventListener("change",() => {
      const width = dimension(cellWidth), height = dimension(cellHeight);
      reader.setCellSize(horizontal ? width : height, horizontal ? height : width);
      if (itemSize) reader.update(Array.from({length:reader.count}, (_, i) => reader.itemAt(i)));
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
        exposedAt(node,event.clientX,event.clientY);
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
    let target;
    switch (event.key) {
      case "Home": target = 0; break;
      case "End": target = reader.count - 1; break;
      case "PageDown": target = reader.pageIndex(index, 1); break;
      case "PageUp": target = reader.pageIndex(index, -1); break;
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

// A standalone DisclosureGroup uses a real button and a stable content
// container. Keeping the children mounted preserves drafts and selection.
let disclosureId = 0;
const disclosureSpring = createSpring({duration:500});
export function mountDisclosure(button, panel, {
  expanded = !panel.hidden, animated = true, onChange = () => {},
} = {}) {
  const doc = button.ownerDocument, win = doc.defaultView, scope = button.getRootNode();
  if (button.localName !== "button" || panel.getRootNode() !== scope ||
      panel.contains(button) || button.contains(panel)) {
    throw new TypeError("Expected a disclosure button and separate panel in the same tree");
  }
  const restore = [];
  function remember(node, ...names) {
    for (const name of names) {
      const previous = node.getAttribute(name);
      restore.push(() => previous === null ? node.removeAttribute(name) : node.setAttribute(name, previous));
    }
  }
  remember(button, "type", "aria-controls", "aria-expanded");
  remember(panel, "id", "hidden", "inert");
  if (!panel.id) {
    let id;
    do { id = "gl-disclosure-" + ++disclosureId; } while (scope.getElementById?.(id));
    panel.id = id;
  }
  button.type = "button";
  button.setAttribute("aria-controls", panel.id);
  for (const [node, name] of [[button,"gl-disclosure-button"],[panel,"gl-disclosure-panel"]]) {
    if (!node.classList.contains(name)) {
      node.classList.add(name);
      restore.push(() => node.classList.remove(name));
    }
  }
  const events = new AbortController(), {signal} = events;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const inert = panel.inert;
  let open = Boolean(expanded), motion;
  function settle() {
    if (motion) {
      win.cancelAnimationFrame(motion.frame);
      motion = null;
      panel.style.removeProperty("--gl-disclosure-height");
      panel.removeAttribute("data-gl-revealing");
    }
    panel.hidden = !open;
    panel.inert = inert;
  }
  button.setAttribute("aria-expanded", String(open));
  settle();
  function at(run, now) {
    return disclosureSpring.sample(run.from, run.to, run.velocity, Math.max(0, now - (run.start ?? now)));
  }
  function paint(run, now) {
    if (motion !== run) return;
    run.start ??= now;
    const {value, velocity} = at(run, now);
    if (!panel.isConnected || (Math.abs(value - run.to) < .25 && Math.abs(velocity) < 3)) {
      settle();
      return;
    }
    panel.style.setProperty("--gl-disclosure-height", Math.max(0,value) + "px");
    run.frame = win.requestAnimationFrame(time => paint(run,time));
  }
  function setExpanded(value) {
    if (signal.aborted || Boolean(value) === open) return;
    const retake = motion && at(motion,win.performance.now());
    settle();
    open = Boolean(value);
    button.setAttribute("aria-expanded", String(open));
    if (!open && panel.contains(panel.getRootNode().activeElement)) {
      button.focus({preventScroll:true});
      if (signal.aborted || open) return;
    }
    if (!animated || reduced.matches || doc.hidden || !panel.isConnected) return settle();
    panel.hidden = false;
    const full = panel.offsetHeight;
    if (!full) return settle();
    // The first presentation after reversal continues from the current
    // displacement and velocity. Measure layout only on a state change.
    const run = motion = {
      from:retake?.value ?? (open ? 0 : full), to:open ? full : 0, velocity:retake?.velocity ?? 0,
    };
    panel.inert = inert || !open;
    panel.style.setProperty("--gl-disclosure-height", run.from + "px");
    panel.setAttribute("data-gl-revealing", "");
    run.frame = win.requestAnimationFrame(time => paint(run,time));
  }
  button.addEventListener("keydown", preventReturnRepeat, {signal});
  button.addEventListener("click", event => {
    if (event.defaultPrevented || disabledRegion(button) || button.matches(":disabled")) return;
    setExpanded(!open);
    if (!signal.aborted) onChange(open);
  }, {signal});
  if (animated) {
    const finish = () => { if (motion) settle(); };
    // Tabbing to newly opened content must never leave focus clipped.
    panel.addEventListener("focusin",finish,{signal});
    reduced.addEventListener("change",finish,{signal});
    doc.addEventListener("visibilitychange",finish,{signal});
    win.addEventListener("pagehide",finish,{signal});
    win.addEventListener("resize",finish,{signal});
  }
  return {setExpanded, get expanded() { return open; }, destroy() {
    if (signal.aborted) return;
    events.abort();
    settle();
    for (const reset of restore) reset();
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
    const value = badgeText(badge);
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
    if (title.textContent !== name) title.textContent = name;
    paintBadge(node, row, count);
  }
  function paintBadge(node, row, count) {
    const value = patchLabel(node, row);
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
        const row = {...item, source: item, parent, level, branch, shown: shown && item.matches,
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
      case " ": case "Enter":
        if (!event.repeat) choose(cursor);
        break;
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
    setBadge(id, badge, notice) {
      const row = rows.get(id);
      if (!row || badgeText(row.badge) === badgeText(badge)) return false;
      const announce = badgeNotice(notice);
      // Patch the private snapshot too. Reopening a branch must preserve
      // a live count without mutating the caller's item or dropping focus.
      row.badge = row.source.badge = badge;
      paintBadge(row.node, row, row.node.lastElementChild);
      announce?.();
      return true;
    },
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
