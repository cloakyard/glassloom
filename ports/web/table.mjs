import {mountLazyCollection, mountForEach} from "./collections.mjs";
import {bindActivation,disabledRegion} from "./contact.mjs";
import {bindDivider} from "./panes.mjs";
import {rowMenu} from "./row-input.mjs";
import {bindColumnMove, bindMoveForm, bindTableBody, topInset, bottomInset} from "./table-input.mjs";
import {columnOrder, columnsFor, fit, limits, movedColumns, movePlan, project, remember, resize, toggle} from "./table-model.mjs";
export {moveTableRow, moveTableRows} from "./table-model.mjs";

let serial = 0;

export function mountTable(root, {label, columns: specs, items, selection = [], multiple = false,
  expanded = [], sort = null, reorderableColumns = false, columnOrder: saved = [], density = "auto", branchLabel, actions, moveForm, onMove, onMoveRows, onChange = () => {}}) {
  if (root.childElementCount || !label) throw new TypeError("Expected an empty table host and a label");
  const columns = columnsFor(specs);
  let order = columnOrder(columns, saved);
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
  let model, slots, reader, input, menu, grips, primary;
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
      columnOrder: [...order], columns: slots.map(({id, width}) => ({id, width}))};
  }
  const changed = () => onChange(value());
  // Keep the selected ID through collapse. Expose the same visible ancestor
  // to assistive technology that keyboard navigation will start from.
  function visibleCursor() {
    let current = model?.byId.get(cursor);
    while (current?.start < 0) current = model.byId.get(current.parent);
    return current;
  }
  function syncSelection() {
    if (!reader) return;
    for (const row of body.firstElementChild.children) {
      const value = String(selected.has(row.dataset.key));
      if (row.getAttribute("aria-selected") !== value) row.setAttribute("aria-selected", value);
    }
    const active = reader.get(visibleCursor()?.id);
    if (!active) grid.removeAttribute("aria-activedescendant");
    else if (grid.getAttribute("aria-activedescendant") !== active.id) grid.setAttribute("aria-activedescendant", active.id);
  }
  function pick(id, event, beforeChange) {
    return changeSelection(id, {toggle:event.ctrlKey || event.metaKey, extend:event.shiftKey}, beforeChange);
  }
  // Row actions can use the same anchor and ID checks as modified clicks.
  function select(id, options) {
    return changeSelection(id, options);
  }
  function changeSelection(id, {toggle = false, extend = false} = {}, beforeChange) {
    if (signal.aborted) return false;
    const index = reader.indexOf(id), from = reader.indexOf(anchor);
    if (index < 0) return false;
    stopHeaderMoves();
    input.cancel();
    if (!multiple || !toggle) selected.clear();
    if (multiple && extend && from >= 0) {
      for (let i = Math.min(from, index); i <= Math.max(from, index); i++) selected.add(reader.itemAt(i).id);
    } else {
      if (!selected.delete(id)) selected.add(id);
      anchor = id;
    }
    cursor = id;
    syncSelection();
    syncMove();
    // Let a row press acquire its move before the app can redirect focus,
    // replace the snapshot or issue a move of its own in onChange.
    beforeChange?.();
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
  // A hidden column and the last visible column have no divider.
  // Keep their fields inactive between header rebuilds.
  for (const {sizeInput} of columns) {
    if (!sizeInput) continue;
    const {value, disabled} = sizeInput;
    sizeInput.value = "";
    sizeInput.disabled = true;
    events.signal.addEventListener("abort", () => {
      sizeInput.value = value;
      sizeInput.disabled = disabled;
    }, {once:true});
  }
  const dividers = [], headerDrags = [];
  function stopHeaderMoves() {
    for (const cancel of headerDrags) cancel();
  }
  function stopResizing() {
    stopHeaderMoves();
    for (const {cancel} of dividers) cancel();
  }
  let revision = 0;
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
    revision++;
    // Updating the collection already syncs selection through onRangeChange.
    // Only data and geometry changes need to remeasure the scroll thumb.
    reader.update(model.rows, {preserveOffset: true});
    input.sync();
    syncMove();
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
  const canMove = () => !signal.aborted && !sort && (onMove || onMoveRows);
  let selectionPlan;
  function single(id) {
    if (canMove()) return movePlan(model, [id]);
  }
  function rowPosition(id) {
    return single(id)?.range;
  }
  function selectionPosition() {
    if (!signal.aborted && selectionPlan) return {...selectionPlan.range};
  }
  function adjacentMove(id, direction) {
    const plan = single(id);
    if (plan && (direction === -1 || direction === 1)) return plan.at(plan.range.current + direction);
  }
  function move(request) {
    if (!canMove() || !request) return false;
    // The host can defer its next snapshot or decline a move altogether.
    // Either way a captured pointer no longer owns the request.
    input.cancel();
    const {row, parent, before} = request;
    const revealId = row ?? (selected.has(cursor) ? cursor : request.rows[0]);
    if (row && onMove) onMove(request);
    else onMoveRows({rows: row ? [row] : [...request.rows], parent, before});
    if (!signal.aborted) reveal(revealId);
    return true;
  }
  function moveBy(id, direction) {
    return move(adjacentMove(id, direction));
  }
  function moveTo(id, position) {
    return move(single(id)?.at(position));
  }
  function moveSelectionTo(position) {
    return move(selectionPlan?.at(position));
  }
  function syncMove() {
    selectionPlan = undefined;
    if (canMove() && selected.has(cursor) && (selected.size === 1 || onMoveRows)) {
      selectionPlan = movePlan(model, [...selected]);
    }
    moveEditor?.sync(selectionPlan?.range);
  }
  function dragPlan(id) {
    if (!canMove()) return;
    if (onMoveRows && selected.size > 1 && selected.has(id)) return selectionPlan;
    return single(id);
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
    renderers.set(row, {cells});
    return row;
  }
  function patchRow(row, entry, index) {
    // A range shift only introduces new rows. Repatching retained
    // editors on every scroll can overwrite a draft mid-keystroke.
    // Every data, sort, disclosure or column update advances revision.
    const renderer = renderers.get(row);
    if (renderer.revision === revision) return;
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
    renderer.cells.update(slots.map((column, i) => ({id: column.id, column, first: column.id === primary, item, depth, branch,
      movable: canMove() && group.length > 1 && i === slots.length - 1})));
    renderer.revision = revision;
  }
  const available = () => grid.clientWidth - 37;
  function layout() {
    // Leave room for a value beside the 44px grip.
    grid.toggleAttribute("data-grip-space", slots.at(-1).width >= 84);
    grid.style.setProperty("--gl-table-columns", slots.map(c => c.width + "px").join(" "));
    for (const [i, cell] of [...header.children].entries()) {
      const grip = cell.querySelector(".gl-table-grip");
      if (!grip) continue;
      const {width, widthText} = slots[i];
      dividers[i].sync({...limits(slots, i), current:width});
      grip.setAttribute("aria-valuetext", widthText?.(width) ?? width + " pixels");
    }
    input?.sync();
  }
  function buildHeader() {
    grips?.abort();
    dividers.length = headerDrags.length = 0;
    grips = new AbortController();
    const {signal} = grips;
    header.replaceChildren();
    const visible = columns.filter(c => !c.hidden);
    grid.setAttribute("aria-colcount", visible.length);
    grid.style.minWidth = visible.reduce((total, c) => total + c.min, 37) + "px";
    primary = visible[0].id;
    slots = fit(columns, available(), order);
    for (const [i, column] of slots.entries()) {
      const cell = element("heading", "columnheader");
      cell.dataset.key = column.id;
      cell.toggleAttribute("data-primary", column.id === primary);
      cell.setAttribute("aria-colindex", i + 1);
      cell.id = "gl-table-column-" + ++serial;
      cell.setAttribute("aria-label", column.label);
      const button = element("title", null, column.sortable === false ? "span" : "button");
      button.textContent = column.label;
      button.toggleAttribute("data-trailing", !!column.trailing);
      if (column.sortable !== false) button.onclick = event => {
        if (disabledRegion(button)) return;
        const descending = sort?.id === column.id && !sort.descending;
        update(items, {sort: {id: column.id, descending}});
        if (!reorderableColumns || event.detail) grid.focus({preventScroll: true});
        changed();
      };
      cell.append(button);
      if (reorderableColumns) {
        button.tabIndex = 0;
        button.setAttribute("aria-keyshortcuts", "Alt+ArrowLeft Alt+ArrowRight Alt+Home Alt+End");
        headerDrags.push(bindColumnMove(button, header, i, to => moveColumn(column.id, to), signal));
      } else if (column.sortable!==false) bindActivation(button,signal);
      if (i < slots.length - 1) {
        const grip = element("grip");
        grip.setAttribute("aria-label", column.resizeLabel ?? "Resize " + column.label);
        cell.append(grip);
        let start;
        dividers.push(bindDivider(grip, {pane: cell, container: grid, sizeInput: column.sizeInput, min: column.min, step: 8, signal,
          begin() { start = slots; },
          range: () => ({...limits(slots, i), current: slots[i].width, preferred: slots[i].width}),
          resize(width) {
            const {min, limit} = limits(start, i);
            slots = resize(start, i, Math.max(min, Math.min(limit, width)));
            layout();
          },
          commit() {
            remember(columns, slots);
            if (grip.hasAttribute("data-keyboard")) revealHeader(grip);
            changed();
          }}));
      }
      header.append(cell);
    }
    layout();
  }
  function restoreColumnOrder(keys) {
    if (signal.aborted) return false;
    const next = columnOrder(columns, keys);
    if (next.every((key, i) => key === order[i])) return false;
    stopResizing();
    order = next;
    return refreshColumns();
  }
  function moveColumn(id, position) {
    if (signal.aborted) return false;
    const next = movedColumns(order, slots, id, position);
    return next ? restoreColumnOrder(next) : false;
  }
  function toggleColumn(id) {
    if (signal.aborted) return false;
    // Never persist temporary widths when rebuilding a header mid-drag.
    stopResizing();
    if (!toggle(columns, slots, id)) return false;
    return refreshColumns();
  }
  function refreshColumns() {
    const active = grid.getRootNode().activeElement;
    const focused = header.contains(active) && active.closest(".gl-table-heading");
    buildHeader();
    display();
    if (focused) {
      const cell = header.children[slots.findIndex(c => c.id === focused.dataset.key)];
      const grip = active.matches(".gl-table-grip") && cell?.querySelector(".gl-table-grip");
      const title = cell?.firstElementChild;
      if (grip || title?.tabIndex === 0) focusHeader(grip || title);
      else grid.focus({preventScroll:true});
    }
    changed();
    return true;
  }

  // A table can be wider than its scrolling host. Restoring focus to
  // the same column after a move may put the entire ring offscreen.
  function revealHeader(control) {
    if (grid.getRootNode().activeElement === control)
      control.scrollIntoView({block:"nearest", inline:"nearest", behavior:"instant"});
  }
  function focusHeader(control) {
    control.focus({preventScroll:true});
    revealHeader(control);
  }

  function headerKey(event) {
    if (event.shiftKey || event.ctrlKey || event.metaKey) return;
    const {key, altKey, target} = event;
    if (target === grid && key === "F6" && !altKey) {
      event.preventDefault();
      const sorted = slots.findIndex(c => c.id === sort?.id);
      stopHeaderMoves();
      if (!event.repeat) focusHeader(header.children[Math.max(0, sorted)].firstElementChild);
      return;
    }
    if (!target.matches(".gl-table-title") || !header.contains(target)) return;
    if (!altKey && ["Escape", "F6", "ArrowDown"].includes(key)) {
      event.preventDefault();
      stopHeaderMoves();
      if (!event.repeat) grid.focus({preventScroll: true});
      return;
    }
    const index = [...header.children].indexOf(target.parentElement);
    const direction = header.matches(":dir(rtl)") ? -1 : 1;
    const to = {Home: 0, End: slots.length - 1, ArrowLeft: index - direction, ArrowRight: index + direction}[key];
    if (!Number.isInteger(to)) return;
    event.preventDefault();
    // A key at a boundary can leave both the order and focus unchanged.
    stopHeaderMoves();
    if (altKey) moveColumn(slots[index].id, to + 1);
    else if (header.children[to]) focusHeader(header.children[to].firstElementChild);
  }

  function keydown(event) {
    if (event.defaultPrevented || event.isComposing || disabledRegion(event.target)) return;
    if (reorderableColumns) headerKey(event);
    if (event.defaultPrevented || event.target !== grid || !reader.count) return;
    const {key} = event;
    const current = visibleCursor();
    if (event.altKey) {
      const position = selectionPlan?.range.current;
      if (!position) return;
      if (key === "ArrowUp" || key === "ArrowDown") {
        if (moveSelectionTo(position + (key === "ArrowUp" ? -1 : 1))) event.preventDefault();
      }
      return;
    }
    if (event.metaKey || event.ctrlKey) return;
    if (key === "Enter" && !event.shiftKey && moveEditor?.focus()) {
      event.preventDefault();
      return;
    }
    const page = Math.max(1, Math.floor(body.clientHeight / reader.cellSize));
    const rtl = grid.matches(":dir(rtl)");
    const last = reader.count - 1;
    let index;
    switch (key) {
      case "ContextMenu": case "F10": {
        if (!menu || !current || (key === "F10" && !event.shiftKey)) return;
        reveal(current.id);
        if (menu.at(reader.get(current.id))) event.preventDefault();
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

  // CSS sizes the header from the current body line height. Compact
  // headers have 4px more padding than rows. Read one track, never cells.
  function trackHeight() {
    const comfortable = grid.hasAttribute("data-comfortable");
    return Math.max(comfortable ? 44 : 24, header.offsetHeight - (comfortable ? 0 : 4));
  }
  function resizeTracks() {
    stopResizing();
    input.cancel();
    menu?.close();
    const keepCursor = grid.getRootNode().activeElement === grid && reader.get(cursor);
    reader.setCellSize(trackHeight());
    if (keepCursor) reveal(cursor);
    input.sync();
  }
  function setDensity(next) {
    if (signal.aborted) return;
    const comfortable = cellSize(next) === 44;
    density = next;
    if (grid.hasAttribute("data-comfortable") === comfortable) return;
    grid.toggleAttribute("data-comfortable",comfortable);
    resizeTracks();
  }

  sort = sort && {...sort};
  model = snapshot(items, sort);
  const moveEditor = moveForm && bindMoveForm(moveForm, grid, signal, position => {
    moveSelectionTo(position);
    if (!signal.aborted) syncMove();
  });
  root.append(grid);
  buildHeader();
  // Run before the collection's own resize callback. A growing header
  // must not evict the focused editor before setCellSize can anchor it.
  const observer = new ResizeObserver(resized);
  observer.observe(grid);
  observer.observe(body);
  observer.observe(header);
  reader = mountLazyCollection(body, {items: [], cellHeight: trackHeight(), cellWidth: "fill", gap: 0,
    paddingStart: topInset, paddingEnd: bottomInset, create: createRow, patch: patchRow, onRangeChange: syncSelection});
  if (actions) {
    menu = rowMenu(grid, {body, selector: ".gl-table-row", itemFor: key => model.byId.get(key)?.item,
      actions, signal});
  }
  input = bindTableBody(grid, body, thumb, line, {signal, reader, pick, move, open: menu?.hold,
    dragPlan, deferPick: id => canMove() && onMoveRows && selected.size > 1 && selected.has(id)});
  body.tabIndex = -1;
  body.addEventListener("focus", () => grid.focus({preventScroll: true}), {signal});
  body.addEventListener("click", event => {
    if (event.target.closest(".gl-table-disclosure") && !disabledRegion(event.target)) {
      grid.focus({preventScroll: true});
      disclose(event.target.closest(".gl-table-row").dataset.key);
    }
  }, {signal});
  grid.addEventListener("keydown", keydown, {signal});
  let lastWidth = available(), lastHeight = body.clientHeight;
  function resized() {
    if (signal.aborted) return;
    if (grid.clientHeight && trackHeight() !== reader.cellSize) resizeTracks();
    const width = available(), height = body.clientHeight;
    if (lastWidth === width && lastHeight === height) return;
    input.cancel();
    lastHeight = height;
    if (lastWidth === width) return input.sync();
    stopResizing();
    lastWidth = width;
    slots = fit(columns, lastWidth, order);
    layout();
  }
  coarse.addEventListener("change",() => setDensity(density),{signal});
  display();
  return {
    update, select, toggleColumn, moveColumn, restoreColumnOrder, rowPosition, adjacentMove, moveBy, moveTo, selectionPosition, moveSelectionTo, setDensity,
    get value() { return value(); },
    get ids() { return model.rows.map(row => row.id); },
    destroy() {
      if (signal.aborted) return;
      input.cancel();
      grips.abort();
      events.abort();
      observer.disconnect();
      menu?.destroy();
      reader.destroy();
      // The projection and a pending move can both retain entire sibling
      // groups, even when no row is mounted in the viewport.
      items = [];
      model = project(items, open);
      selectionPlan = cursor = anchor = undefined;
      open.clear();
      selected.clear();
      grid.remove();
    }
  };
}
