// Measure native DOM children. GPUI hands the same numeric cell records to
// collection/grid_layout.rs. Do not duplicate track sizing or baseline math here.
let pending;
export function loadIntrinsicGrid() {
  return pending ??= (async () => {
    const response = await fetch(new URL("./grid-core.wasm", import.meta.url));
    if (!response.ok) throw new Error("Grid core unavailable (" + response.status + ")");
    const {instance} = await WebAssembly.instantiate(await response.arrayBuffer());
    return (host, options) => mount(instance.exports, host, options);
  })().catch(error => { pending = undefined; throw error; });
}

const properties = ["--gl-cell-x", "--gl-cell-y", "--gl-fill-w", "--gl-fill-h"];
// A cell may move to a new grid before its old observer runs.
const owners = new WeakMap();
function mount(core, host, {columns, columnGap = 8, rowGap = 8, trailingColumns = [], bottom = false}) {
  if (!Number.isInteger(columns) || columns < 1 || columns > 65535 ||
      ![columnGap, rowGap].every(n => Number.isFinite(n) && n >= 0) ||
      trailingColumns.some(i => !Number.isInteger(i) || i < 0 || i >= columns)) {
    throw new RangeError("Invalid grid dimensions");
  }
  if (host.hasAttribute("data-gl-intrinsic")) throw new Error("Grid already mounted");
  const trailing = new Set(trailingColumns);
  const win = host.ownerDocument.defaultView;
  const current = new Set();
  const observer = new win.ResizeObserver(update);
  const changes = new win.MutationObserver(update);
  let active = true;
  function clear(cell) {
    if (owners.get(cell) !== host) return;
    owners.delete(cell);
    for (const key of properties) cell.style.removeProperty(key);
  }
  function update() {
    if (!active) return;
    const rows = Array.from(host.children).filter(row => !row.hidden);
    const cells = [];
    for (const [row, group] of rows.entries()) {
      let column = 0;
      for (const node of group.children) {
        if (node.hidden) continue;
        const span = Number(node.dataset.glSpan ?? 1);
        const guide = Number(node.dataset.glBaseline ?? 0);
        const fill = node.dataset.glFill;
        if (!Number.isInteger(span) || span < 1 || column + span > columns ||
            (fill === "height" && node.hasAttribute("data-gl-baseline")) ||
            !Number.isFinite(guide) || ![undefined,"width","height"].includes(fill)) {
          throw new RangeError("Invalid grid cell in row " + row);
        }
        const flags = (fill === "width" ? 1 : fill === "height" ? 2 : 0)
          | (trailing.has(column) ? 4 : 0) | (node.hasAttribute("data-gl-baseline") ? 8 : 0);
        cells.push({node,row,column,span,guide,flags});
        column += span;
      }
    }
    // Finish browser reads before publishing positions. Reuse the instance's
    // buffers and make one placement call for the entire grid.
    const width = host.clientWidth, height = host.clientHeight;
    const rtl = win.getComputedStyle(host).direction === "rtl";
    const address = core.prepare(cells.length, columns, rows.length);
    if (!address) throw new RangeError("Too many grid rows or cells");
    const words = new Uint32Array(core.memory.buffer, address, cells.length * 9);
    const values = new Float32Array(words.buffer, words.byteOffset, words.length);
    for (let i=0; i<cells.length; i++) {
      const {node,row,column,span,guide,flags} = cells[i], j = i * 9;
      words[j] = row; words[j+1] = column; words[j+2] = span; words[j+3] = flags;
      values[j+4] = node.offsetWidth; values[j+5] = node.offsetHeight; values[j+6] = guide;
    }
    if (!core.place(width, height, columnGap, rowGap, rtl, bottom)) throw new RangeError("Invalid grid layout");
    const next = new Set(cells.map(c => c.node));
    for (const node of current) if (!next.has(node)) {
      clear(node);
      observer.unobserve(node);
      current.delete(node);
    }
    for (let i=0; i<cells.length; i++) {
      const {node,flags} = cells[i], j = i * 9;
      owners.set(node, host);
      if (!current.has(node)) {
        current.add(node);
        observer.observe(node, {box:"border-box"});
      }
      const props = [values[j+7],values[j+8],flags & 1 ? values[j+4] : null,flags & 2 ? values[j+5] : null];
      for (let k=0; k<properties.length; k++) {
        const value = props[k] === null ? "" : props[k]+"px";
        if (node.style.getPropertyValue(properties[k]) !== value) node.style.setProperty(properties[k],value);
      }
    }
  }
  function destroy() {
    if (!active) return;
    active = false;
    changes.disconnect();
    observer.disconnect();
    host.removeAttribute("data-gl-intrinsic");
    for (const node of current) clear(node);
    current.clear();
  }
  host.setAttribute("data-gl-intrinsic", "");
  try {
    update();
    observer.observe(host);
    // Direction is inherited. A document language switch need not resize the grid.
    for (let parent = host.parentElement; parent; parent = parent.parentElement) {
      changes.observe(parent, {attributes:true, attributeFilter:["dir"]});
    }
    changes.observe(host,{subtree:true,childList:true,attributes:true,
      attributeFilter:["dir","hidden","data-gl-span","data-gl-baseline","data-gl-fill"]});
  } catch(error) { destroy(); throw error; }
  return {update, destroy};
}
