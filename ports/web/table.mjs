import {mountLazyCollection, mountForEach} from "./collections.mjs";
import {bindDivider} from "./panes.mjs";
import {bindTableBody, rowMenu, topInset, bottomInset} from "./table-input.mjs";
import {columnsFor, fit, limits, project, remember, resize, toggle} from "./table-model.mjs";
export {moveTableRow} from "./table-model.mjs";

let serial = 0;

export function mountTable(root, {label, columns: specs, items, selection = [], multiple = false,
  expanded = [], sort = null, density = "auto", branchLabel, actions, onMove, onChange = () => {}}) {
  if (root.childElementCount || !label) throw new TypeError("Expected an empty table host and a label");
  const columns = columnsFor(specs);
  if (!columns.some(c => !c.hidden)) throw new RangeError("Expected a visible column");
  const events = new AbortController();
  const {signal} = events;
  const doc = root.ownerDocument;
  const coarse = doc.defaultView.matchMedia("(any-pointer: coarse)");
  function cellSize(value) {
    if (value === "auto") return coarse.matches ? 44 : 24;
    if (value === "comfortable") return 44;
    if (value === "compact") return 24;
    throw new RangeError("Expected auto, comfortable or compact table density");
  }
  const initialSize = cellSize(density);
  const element = (name, role, tag = "div") => {
    const node = doc.createElement(tag);
    node.className = "gl-table-" + name;
    if (role) node.setAttribute("role", role);
    if (tag === "button") node.type = "button";
    return node;
  };
  const grid = element("grid", "treegrid"), header = element("header", "row"), body = element("body", "rowgroup");
  const line = element("line"), thumb = element("thumb");
  grid.setAttribute("aria-label", label);
  grid.setAttribute("aria-multiselectable", String(multiple));
  grid.tabIndex = 0;
  grid.toggleAttribute("data-comfortable",initialSize === 44);
  header.setAttribute("aria-rowindex", "1");
  thumb.hidden = line.hidden = true;
  grid.append(header, body, line, thumb);

  let open = new Set(expanded), selected = new Set(selection);
  let cursor = [...selected].at(-1), anchor = cursor;
  let model, slots, reader, input, menu, grips;
  const labelFor = item => String(item.label ?? columns[0].value(item) ?? item.id);
  function snapshot(next, order) {
    const column = order && columns.find(c => c.id === order.id && c.sortable !== false);
    if (order && !column) throw new RangeError("Invalid sort column");
    return project(next, open, column, order?.descending);
  }
  function prune() {
    for (const id of open) if (!model.byId.get(id)?.branch) open.delete(id);
    for (const id of selected) if (!model.byId.has(id)) selected.delete(id);
    if (!model.byId.has(cursor)) cursor = [...selected].at(-1);
    if (!multiple) selected = new Set(cursor ? [cursor] : []);
    if (!model.byId.has(anchor)) anchor = cursor;
  }
  function value() {
    return {selection: [...selected], cursor, expanded: [...open], sort: sort && {...sort},
      columns: slots.map(({id, width}) => ({id, width}))};
  }
  const changed = () => onChange(value());
  function syncSelection() {
    if (!reader) return;
    for (const row of body.firstElementChild.children) {
      const value = String(selected.has(row.dataset.key));
      if (row.getAttribute("aria-selected") !== value) row.setAttribute("aria-selected", value);
    }
    const active = reader.get(cursor);
    if (!active) grid.removeAttribute("aria-activedescendant");
    else if (grid.getAttribute("aria-activedescendant") !== active.id) grid.setAttribute("aria-activedescendant", active.id);
    input?.sync();
  }
  function pick(id, event) {
    select(id, {toggle: event.ctrlKey || event.metaKey, extend: event.shiftKey});
  }
  // Row actions can use the same anchor and ID checks as modified clicks.
  function select(id, {toggle = false, extend = false} = {}) {
    if (signal.aborted) return false;
    const index = reader.indexOf(id), from = reader.indexOf(anchor);
    if (index < 0) return false;
    if (!multiple || !toggle) selected.clear();
    if (multiple && extend && from >= 0) {
      for (let i = Math.min(from, index); i <= Math.max(from, index); i++) selected.add(reader.itemAt(i).id);
    } else {
      if (!selected.delete(id)) selected.add(id);
      anchor = id;
    }
    cursor = id;
    syncSelection();
    changed();
    return true;
  }
  function reveal(id) {
    const i = reader.indexOf(id);
    if (i < 0) return;
    const rowHeight = reader.cellSize;
    const top = topInset + i * rowHeight;
    if (!i || top < body.scrollTop) input.scroll(i ? top : 0);
    else if (i === reader.count - 1) input.scroll(body.scrollHeight);
    else if (top + rowHeight > body.scrollTop + body.clientHeight) input.scroll(top + rowHeight - body.clientHeight);
  }
  const dividers = [];
  function stopResizing() {
    for (const cancel of dividers) cancel();
  }
  function display() {
    stopResizing();
    input.cancel();
    menu?.close();
    prune();
    for (const cell of header.children) {
      const sorted = cell.dataset.key === sort?.id;
      if (sorted) cell.setAttribute("aria-sort", sort.descending ? "descending" : "ascending");
      else cell.removeAttribute("aria-sort");
    }
    grid.setAttribute("aria-rowcount", model.rows.length + 1);
    reader.update(model.rows, {preserveOffset: true});
    syncSelection();
  }
  function update(next, {sort: order = sort} = {}) {
    if (signal.aborted) return;
    model = snapshot(next, order);
    items = next;
    sort = order && {...order};
    display();
  }
  function disclose(id) {
    if (!model.byId.get(id)?.branch) return;
    if (!open.delete(id)) open.add(id);
    update(items);
    changed();
  }
  function adjacentMove(id, direction) {
    const row = model.byId.get(id);
    if (!row || row.start < 0 || sort || !onMove || ![-1, 1].includes(direction)) return;
    const {index, group, parent} = row;
    if (!group[index + direction]) return;
    return {row: id, parent, before: group[index + (direction < 0 ? -1 : 2)]?.id ?? null};
  }
  function move(request) {
    if (signal.aborted) return;
    onMove(request);
    reveal(request.row);
  }
  function moveBy(id, direction) {
    if (signal.aborted) return false;
    const request = adjacentMove(id, direction);
    if (!request) return false;
    move(request);
    return true;
  }

  // A row renderer lives only while its key intersects the viewport. Keep
  // arbitrary controls in retained cells across updates and column changes.
  const renderers = new WeakMap();
  function createRow(entry) {
    const row = element("row", "row");
    row.id = "gl-table-row-" + ++serial;
    row.dataset.key = entry.id;
    const cells = mountForEach(row, ({column, item}) => {
      const cell = element("cell", "gridcell");
      const content = column.create?.(item) ?? element("text");
      cell.append(content);
      return cell;
    }, (cell, {column, item, first, depth, branch, movable}) => {
      cell.toggleAttribute("data-trailing", !!column.trailing);
      const content = cell.lastElementChild;
      if (!column.create) {
        const text = String(column.value(item) ?? "");
        if (content.textContent !== text) content.textContent = text;
      }
      column.patch?.(content, item);
      // Keep the user's content as the last child. A cell can stay mounted
      // when sorting, hiding a column or changing its sibling group.
      const handle = cell.querySelector(":scope > .gl-table-move");
      if (!movable) handle?.remove();
      else if (!handle) {
        const grip = element("move", null, "span");
        grip.setAttribute("aria-hidden", "true");
        cell.prepend(grip);
      }
      let button = cell.querySelector(":scope > .gl-table-disclosure");
      if (first && branch) {
        if (!button) {
          button = element("disclosure", null, "button");
          button.tabIndex = -1;
          cell.prepend(button);
        }
        const expanded = open.has(item.id);
        // Keep expansion on the disclosure control. An expanded-state event
        // on the row or cell makes Orca recenter it in Firefox, which can
        // scroll a virtual row out of the viewport and remove it from AT-SPI.
        button.setAttribute("aria-expanded", String(expanded));
        button.setAttribute("aria-label", (expanded ? "Collapse " : "Expand ") + labelFor(item));
      } else button?.remove();
      cell.style.paddingInlineStart = first
        ? (branch ? depth*13+"px" : "calc("+depth*13+"px + var(--gl-disclosure-width))") : "";
    });
    renderers.set(row, cells);
    return row;
  }
  function patchRow(row, entry, index) {
    const {item, depth, branch, group} = entry;
    row.toggleAttribute("data-stripe", index % 2 === 1);
    row.setAttribute("aria-rowindex", index + 2);
    row.setAttribute("aria-level", depth + 1);
    row.setAttribute("aria-posinset", entry.index + 1);
    row.setAttribute("aria-setsize", group.length);
    const name = labelFor(item);
    const accessible = branch && branchLabel
      ? branchLabel({id: item.id, name, expanded: open.has(item.id), count: item.children.length})
      : name;
    if (row.getAttribute("aria-label") !== accessible) row.setAttribute("aria-label", accessible);
    renderers.get(row).update(slots.map((column, i) => ({id: column.id, column, first: !i, item, depth, branch,
      movable: onMove && !sort && group.length > 1 && i === slots.length - 1})));
  }
  const available = () => grid.clientWidth - 37;
  function layout() {
    // Leave room for a value beside the 44px grip.
    grid.toggleAttribute("data-grip-space", slots.at(-1).width >= 84);
    grid.style.setProperty("--gl-table-columns", slots.map(c => c.width + "px").join(" "));
    for (const [i, cell] of [...header.children].entries()) {
      const grip = cell.querySelector(".gl-table-grip");
      if (!grip) continue;
      const {min, limit} = limits(slots, i);
      grip.setAttribute("aria-valuemin", min);
      grip.setAttribute("aria-valuemax", limit);
      grip.setAttribute("aria-valuenow", slots[i].width);
      grip.setAttribute("aria-valuetext", slots[i].width + " pixels");
    }
    input?.sync();
  }
  function buildHeader() {
    grips?.abort();
    dividers.length = 0;
    grips = new AbortController();
    const {signal} = grips;
    header.replaceChildren();
    const visible = columns.filter(c => !c.hidden);
    grid.setAttribute("aria-colcount", visible.length);
    grid.style.minWidth = visible.reduce((total, c) => total + c.min, 37) + "px";
    slots = fit(columns, available());
    for (const [i, column] of slots.entries()) {
      const cell = element("heading", "columnheader");
      cell.dataset.key = column.id;
      cell.id = "gl-table-column-" + ++serial;
      cell.setAttribute("aria-label", column.label);
      const button = element("title", null, column.sortable === false ? "span" : "button");
      button.textContent = column.label;
      button.toggleAttribute("data-trailing", !!column.trailing);
      if (column.sortable !== false) button.onclick = () => {
        const descending = sort?.id === column.id && !sort.descending;
        update(items, {sort: {id: column.id, descending}});
        grid.focus({preventScroll: true});
        changed();
      };
      cell.append(button);
      if (i < slots.length - 1) {
        const grip = element("grip");
        grip.setAttribute("aria-label", "Resize " + column.label);
        cell.append(grip);
        let start;
        dividers.push(bindDivider(grip, {pane: cell, min: column.min, step: 8, signal,
          begin() { start = slots; },
          range: () => ({...limits(slots, i), current: slots[i].width, preferred: slots[i].width}),
          resize(width) {
            const {min, limit} = limits(start, i);
            slots = resize(start, i, Math.max(min, Math.min(limit, width)));
            layout();
          },
          commit() { remember(columns, slots); changed(); }}));
      }
      header.append(cell);
    }
    layout();
  }
  function toggleColumn(id) {
    if (signal.aborted) return false;
    // Never persist temporary widths when rebuilding a header mid-drag.
    stopResizing();
    if (!toggle(columns, slots, id)) return false;
    const focused = header.contains(grid.getRootNode().activeElement);
    buildHeader();
    display();
    if (focused) grid.focus({preventScroll: true});
    changed();
    return true;
  }

  function keydown(event) {
    if (event.target !== grid || event.defaultPrevented || event.isComposing || !reader.count) return;
    const {key} = event;
    let current = model.byId.get(cursor);
    while (current?.start < 0) current = model.byId.get(current.parent);
    if (event.altKey) {
      if (selected.size !== 1 || !selected.has(cursor)) return;
      if (key === "ArrowUp" || key === "ArrowDown") {
        if (moveBy(cursor, key === "ArrowUp" ? -1 : 1)) event.preventDefault();
      }
      return;
    }
    if (event.metaKey || event.ctrlKey) return;
    const page = Math.max(1, Math.floor(body.clientHeight / reader.cellSize));
    const rtl = grid.matches(":dir(rtl)");
    const last = reader.count - 1;
    let index;
    switch (key) {
      case "ContextMenu": case "F10": {
        if (!menu || !current || (key === "F10" && !event.shiftKey)) return;
        reveal(current.id);
        const box = reader.get(current.id).getBoundingClientRect();
        if (menu.open(current, box.left + box.width / 2, box.top + box.height / 2)) event.preventDefault();
        return;
      }
      case "Home": index = 0; break;
      case "End": index = last; break;
      case "ArrowDown": case "PageDown":
        index = current ? Math.min(last, current.start + (key === "PageDown" ? page : 1)) : 0;
        break;
      case "ArrowUp": case "PageUp":
        index = current ? Math.max(0, current.start - (key === "PageUp" ? page : 1)) : last;
        break;
      case "ArrowLeft": case "ArrowRight": {
        if (!current) return;
        const forward = (key === "ArrowRight") !== rtl;
        if (current.id !== cursor) index = current.start;
        else if (current.branch && open.has(cursor) !== forward) {
          disclose(cursor);
          reveal(cursor);
          event.preventDefault();
          return;
        } else if (!forward && current.parent) index = reader.indexOf(current.parent);
        else return;
        break;
      }
      default: return;
    }
    event.preventDefault();
    const id = reader.itemAt(index).id;
    reveal(id);
    pick(id, event);
  }

  function setDensity(next) {
    if (signal.aborted) return;
    const size = cellSize(next);
    density = next;
    if (size === reader.cellSize) return;
    stopResizing();
    input.cancel();
    menu?.close();
    const keepCursor = grid.getRootNode().activeElement === grid && reader.get(cursor);
    grid.toggleAttribute("data-comfortable",size === 44);
    reader.setCellSize(size);
    if (keepCursor) reveal(cursor);
    input.sync();
  }

  sort = sort && {...sort};
  model = snapshot(items, sort);
  root.append(grid);
  buildHeader();
  reader = mountLazyCollection(body, {items: [], cellHeight: initialSize, cellWidth: "fill", gap: 0,
    paddingStart: topInset, paddingEnd: bottomInset, create: createRow, patch: patchRow, onRangeChange: syncSelection});
  if (actions) {
    menu = rowMenu(grid, actions, signal);
    // A long touch may synthesize a mouse press on release. Its default
    // focus transfer would immediately dismiss the menu. A new pointerdown
    // outside the menu already dismisses it during capture.
    body.addEventListener("mousedown", event => {
      if (grid.hasAttribute("data-popup")) event.preventDefault();
    }, {signal});
    body.addEventListener("contextmenu", event => {
      const row = event.target.closest(".gl-table-row");
      if (!row) return;
      if (grid.hasAttribute("data-popup") ||
          menu.open(model.byId.get(row.dataset.key), event.clientX, event.clientY, event.pointerType === "touch")) {
        event.preventDefault();
      }
    }, {signal});
  }
  input = bindTableBody(grid, body, thumb, line, {signal, reader, pick, move, open: menu?.open,
    movable: () => onMove && !sort && model.rows});
  body.tabIndex = -1;
  body.addEventListener("focus", () => grid.focus({preventScroll: true}), {signal});
  body.addEventListener("click", event => {
    if (event.target.closest(".gl-table-disclosure")) {
      grid.focus({preventScroll: true});
      disclose(event.target.closest(".gl-table-row").dataset.key);
    }
  }, {signal});
  grid.addEventListener("keydown", keydown, {signal});
  let lastWidth = available();
  const observer = new ResizeObserver(() => {
    if (lastWidth === available()) return;
    stopResizing();
    input.cancel();
    lastWidth = available();
    slots = fit(columns, lastWidth);
    layout();
  });
  observer.observe(grid);
  coarse.addEventListener("change",() => setDensity(density),{signal});
  display();
  return {
    update, select, toggleColumn, adjacentMove, moveBy, setDensity,
    get value() { return value(); },
    get ids() { return model.rows.map(row => row.id); },
    destroy() {
      input.cancel();
      events.abort();
      grips.abort();
      observer.disconnect();
      menu?.destroy();
      reader.destroy();
      grid.remove();
    }
  };
}
