// The host owns the source order. View sorting and disclosure never mutate it.
export function moveTableRow(items, {row, parent = null, before = null}) {
  function move(group, owner) {
    if (owner === parent) {
      const from = group.findIndex(item => item.id === row);
      const to = before === null ? group.length : group.findIndex(item => item.id === before);
      if (from < 0 || to < 0 || from === to || from + 1 === to) return group;
      const next = group.slice();
      next.splice(from, 1);
      next.splice(to > from ? to - 1 : to, 0, group[from]);
      return next;
    }
    for (const [i, item] of group.entries()) {
      if (!item.children?.length) continue;
      const children = move(item.children, item.id);
      if (children === item.children) continue;
      const next = group.slice();
      next[i] = {...item, children};
      return next;
    }
    return group;
  }
  return move(items, null);
}

export function project(items, expanded, column, descending) {
  const rows = [], byId = new Map();
  function compare(a, b) {
    const x = column.value(a), y = column.value(b);
    if (x == null || y == null) return Number(x == null) - Number(y == null);
    const delta = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
    return descending ? -delta : delta;
  }
  function visit(siblings, parent, depth, visible) {
    const group = column && visible ? siblings.slice().sort(compare) : siblings;
    for (const [index, item] of group.entries()) {
      const {id, children = []} = item;
      if (typeof id !== "string" || !id || byId.has(id)) throw new TypeError("Expected unique, nonempty table row ids");
      const branch = children.length > 0;
      const entry = {id, item, branch, group, index, parent, depth, start: visible ? rows.length : -1};
      byId.set(id, entry);
      if (visible) rows.push(entry);
      if (branch) visit(children, id, depth + 1, visible && expanded.has(id));
      entry.end = rows.length;
    }
  }
  visit(items, null, 0, true);
  return {rows, byId};
}

// Resolve gaps from the current projection in constant time, even when a
// held pointer scrolls across an expanded branch with thousands of children.
export function destination(rows, source, target, after) {
  if (!target || target.parent !== source.parent) return;
  const line = after ? target.end : target.start;
  if (line >= source.start && line <= source.end) return;
  const parent = source.parent;
  const before = rows[line]?.parent === parent ? rows[line].id : null;
  return {line, request: {row: source.id, parent, before}};
}

export function columnsFor(columns) {
  const ids = new Set();
  if (!columns.length) throw new TypeError("Expected at least one column");
  return columns.map(column => {
    const {id, min = 48, max = 4096, width = 160, value = item => item[id]} = column;
    if (!id || typeof id !== "string" || ids.has(id)) throw new TypeError("Expected unique, nonempty column ids");
    if (![width, min, max].every(Number.isFinite) || min <= 0 || min > width || width > max) {
      throw new RangeError("Invalid column width or limits");
    }
    ids.add(id);
    return {...column, label: column.label ?? id, min, max, width, value};
  });
}

const sum = (slots, key) => slots.reduce((n, slot) => n + slot[key], 0);
function adjust(slot, delta) {
  const applied = Math.max(slot.min - slot.width, Math.min(slot.max - slot.width, delta));
  slot.width += applied;
  return applied;
}

// Fit and resize from the trailing edge. Hiding and restoring instead share
// the freed space between the remaining columns, respecting each limit.
export function fit(columns, width) {
  const slots = columns.filter(c => !c.hidden).map(c => ({...c}));
  let extra = width - sum(slots, "width");
  for (let i = slots.length - 1; i >= 0 && extra; i--) extra -= adjust(slots[i], extra);
  return slots;
}

export function limits(slots, i) {
  const {width, min, max} = slots[i];
  const rest = slots.slice(i + 1);
  const total = width + sum(rest, "width");
  return {min: Math.max(min, total - sum(rest, "max")), limit: Math.min(max, total - sum(rest, "min"))};
}

export function resize(slots, i, width) {
  const next = slots.map(c => ({...c}));
  let delta = slots[i].width - width;
  for (let j = next.length - 1; j > i && delta; j--) delta -= adjust(next[j], delta);
  next[i].width = width + delta;
  return next;
}

export function remember(columns, slots) {
  for (const slot of slots) columns.find(c => c.id === slot.id).width = slot.width;
}

export function toggle(columns, slots, id) {
  const column = columns.find(c => c.id === id);
  if (!column || (!column.hidden && slots.length === 1)) return false;
  remember(columns, slots);
  column.hidden = !column.hidden;
  let delta = column.hidden ? column.width : -column.width;
  while (Math.abs(delta) > 1e-6) {
    const eligible = columns.filter(c => !c.hidden && c !== column && (delta > 0 ? c.width < c.max : c.width > c.min));
    let count = eligible.length;
    if (!count) break;
    for (const slot of eligible) {
      const share = Math.min(Math.abs(delta), Math.ceil(Math.abs(delta) / count--));
      delta -= adjust(slot, Math.sign(delta) * share);
    }
  }
  return true;
}
