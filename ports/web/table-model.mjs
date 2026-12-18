// The host owns the source order. View sorting and disclosure never mutate it.
export function moveTableRow(items, {row, parent, before}) {
  return moveTableRows(items, {rows: [row], parent, before});
}

// Apply the whole request or none of it. Preserve source order even if
// the user added the rows to their selection in a different order.
export function moveTableRows(items, {rows, parent = null, before = null}) {
  if (!Array.isArray(rows) || !rows.length) return items;
  const selected = new Set(rows);
  if (selected.size !== rows.length || selected.has(before)) return items;
  function move(group, owner) {
    if (owner === parent) {
      const moving = [], rest = [];
      for (const item of group) (selected.has(item.id) ? moving : rest).push(item);
      if (moving.length !== rows.length) return group;
      const to = before === null ? rest.length : rest.findIndex(item => item.id === before);
      if (to < 0 || moving.every((item, i) => group[to + i] === item)) return group;
      return rest.slice(0, to).concat(moving, rest.slice(to));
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

// Cache one plan per selection. A held pointer can cross thousands of
// virtualized rows. Resolve each gap without rescanning the selection.
export function movePlan(model, ids) {
  if (!ids.length) return;
  const entries = ids.map(id => model.byId.get(id));
  if (entries.some(row => !row || row.start < 0 || row.parent !== entries[0].parent)) return;
  const {group, parent} = entries[0];
  if (entries.length >= group.length) return;
  entries.sort((a, b) => a.index - b.index);
  const first = entries[0], last = entries.at(-1);
  const current = last.index - first.index + 1 === entries.length ? first.index + 1 : null;
  const count = group.length - entries.length + 1;
  const rows = entries.map(row => row.id);
  // Skip selected neighbours when translating a gap to a stable anchor.
  const next = new Map();
  for (let i = entries.length - 1; i >= 0; i--) {
    const {id, index} = entries[i];
    const after = group[index + 1]?.id ?? null;
    next.set(id, next.has(after) ? next.get(after) : after);
  }
  function request(before) {
    if (current && before === next.get(last.id)) return;
    return rows.length === 1 ? {row:first.id, parent, before} : {rows, parent, before};
  }
  return {
    range: {current, count, parent},
    at(position) {
      if (!Number.isInteger(position) || position < 1 || position > count) return;
      let index = position - 1;
      for (const row of entries) {
        if (row.index > index) break;
        index++;
      }
      return request(group[index]?.id ?? null);
    },
    drop(target, after) {
      if (!target || target.parent !== parent) return;
      const id = group[target.index + Number(after)]?.id ?? null;
      const move = request(next.has(id) ? next.get(id) : id);
      if (move) return {line: after ? target.end : target.start, request: move};
    }
  };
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
export function fit(columns, width, order) {
  const slots = columns.filter(c => !c.hidden).map(c => ({...c}));
  let extra = width - sum(slots, "width");
  for (let i = slots.length - 1; i >= 0 && extra; i--) extra -= adjust(slots[i], extra);
  if (!order) return slots;
  // Fit in declaration order so surplus width stays with its column.
  const byKey = new Map(slots.map(slot => [slot.id, slot]));
  return order.map(id => byKey.get(id)).filter(Boolean);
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

// Store the full order by key. Resolve old preferences against the new schema
// without letting stale keys, duplicates or a translated title affect identity.
export function columnOrder(columns, keys) {
  const remaining = new Set(columns.map(c => c.id));
  const order = [];
  for (const key of keys) if (remaining.delete(key)) order.push(key);
  return order.concat([...remaining]);
}

export function movedColumns(order, slots, id, position) {
  const keys = slots.map(c => c.id);
  const at = keys.indexOf(id);
  if (at < 0 || !Number.isInteger(position) || position < 1 || position > keys.length || at + 1 === position) {
    return null;
  }
  keys.splice(at, 1);
  keys.splice(position - 1, 0, id);
  const visible = new Set(keys);
  let next = 0;
  return order.map(key => visible.has(key) ? keys[next++] : key);
}
