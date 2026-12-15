// A renderer owns the element children of one container. Keys survive
// reordering. Keep user-edited fields on the node, not in the mount callback.
function validate(items, seen = new Set()) {
  for (const {id} of items) {
    if (typeof id !== "string" || !id || seen.has(id)) throw new TypeError("Expected unique, nonempty string ids");
    seen.add(id);
  }
}

export function mountForEach(root, create, patch = () => {}) {
  const nodes = new Map();
  function update(items) {
    validate(items);
    const keep = new Set(items.map(item => item.id));
    const active = root.getRootNode().activeElement;
    const restore = active && root.contains(active);
    for (const [id, node] of nodes) {
      if (keep.has(id)) continue;
      node.remove();
      nodes.delete(id);
    }
    let next = root.firstElementChild;
    for (const item of items) {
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
      next = node.nextElementSibling;
    }
    if (restore && root.contains(active) && root.getRootNode().activeElement !== active) {
      active.focus({preventScroll: true});
    }
  }
  return {update, get: id => nodes.get(id), destroy: () => update([])};
}

// Bind the selection to the item ID. The keyboard cursor may be on a visible
// ancestor while the selected row is inside a collapsed or filtered branch.
export function mountTree(root, {sections, selection, expanded = [], branchLabel, onChange = () => {}}) {
  const events = new AbortController();
  const lists = new WeakMap();
  let query = "", cursor, selected = selection;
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
  function patchRow(node, row) {
    const {id, name, badge, level, position, size, branch, shown} = row;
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
    const value = badge == null || badge === 0 ? "" : String(badge);
    const label = branch && branchLabel
      ? branchLabel({id, name, expanded: row.expanded, count: row.children.filter(child => child.matches).length})
      : name;
    const accessible = value ? label + " " + value : label;
    if (node.getAttribute("aria-label") !== accessible) node.setAttribute("aria-label", accessible);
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

  function render() {
    const focused = root.contains(root.getRootNode().activeElement);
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
        if (row.shown) visible.push(row);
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
    if (focused) focusCursor();
  }
  function focusCursor() {
    (cursor?.node ?? root).focus({preventScroll: true});
  }
  function value() {
    return {selection: selected, expanded: [...open], visible: visible.map(row => row.id)};
  }
  function update(next, state = {}) {
    const seen = new Set(), branches = new Set();
    const term = (state.filter ?? query).trim().toLowerCase();
    function index(items) {
      validate(items, seen);
      return items.map(item => {
        const children = index(item.children ?? []);
        if (children.length) branches.add(item.id);
        const matches = item.name.toLowerCase().includes(term) || children.some(child => child.matches);
        return {...item, children, matches};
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
  function reveal() {
    if (!cursor) return;
    const box = cursor.node.getBoundingClientRect(), area = root.getBoundingClientRect();
    if (box.top < area.top) root.scrollTop += box.top - area.top;
    else if (box.bottom > area.bottom) root.scrollTop += box.bottom - area.bottom;
  }
  function choose(row) {
    if (!row) return;
    selected = row.id;
    render();
    reveal();
    onChange(value());
  }
  function toggle(row) {
    if (query || !row.branch) return;
    if (open.has(row.id)) open.delete(row.id);
    else open.add(row.id);
    render();
    onChange(value());
  }
  update(sections);
  root.setAttribute("role", "tree");
  root.classList.add("gl-tree");
  const {signal} = events;
  root.addEventListener("focus", focusCursor, {signal});
  root.addEventListener("click", event => {
    const node = event.target.closest(".gl-item");
    const row = rows.get(node?.dataset.key);
    if (!row?.shown) return;
    if (row.branch && event.target.closest(".gl-disclosure") && !query) toggle(row);
    else choose(row);
    focusCursor();
  }, {signal});
  root.addEventListener("keydown", event => {
    if (!cursor || event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return;
    const index = visible.indexOf(cursor);
    const rtl = getComputedStyle(root).direction === "rtl";
    switch (event.key) {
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
      events.abort();
      groups.destroy();
      root.removeAttribute("tabindex");
      root.removeAttribute("role");
      root.classList.remove("gl-tree");
    },
  };
}
