// Bundled from the versioned package. Measure real mounted controls, including
// the track heights chosen by the table's virtual collection.
import {mountDatePicker, mountMultiDatePicker} from "./calendar.mjs";
import {mountTable} from "./table.mjs";

const day = "2024-09-28";
const host = () => document.body.appendChild(document.createElement("section"));
const single = mountDatePicker(host(), {label:"Arrival", locale:"fr-FR", value:day, today:day}).element;
const multi = mountMultiDatePicker(host(), {label:"Days", locale:"ar-EG", dir:"rtl", size:"desktop",
  anchor:day, value:["2024-09-27",day], today:day}).element;
function grid(density) {
  const root = host();
  root.style.height = "320px";
  mountTable(root, {label:"List", density, columns:[{id:"label", label:"Map"}],
    items:Array.from({length:1000}, (_,i) => ({id:"id"+i, label:i ? "Map" : "東京"}))});
  return root.firstElementChild;
}
const comfortable = grid("comfortable"), compact = grid("compact");
const px = el => parseFloat(getComputedStyle(el).fontSize);
const box = el => el.getBoundingClientRect();
window.measure = () => {
  const overflow = [], short = [], mismatch = [];
  const sizes = {
    body:px(comfortable.querySelector(".gl-table-text")),
    header:px(comfortable.querySelector(".gl-table-title")),
    compact:px(compact.querySelector(".gl-table-text")),
    month:px(single.querySelector(".gl-calendar-heading")),
    calendar:px(single), multi:px(multi),
  };
  const tracks = {};
  for (const [name, root] of Object.entries({single,multi,comfortable,compact})) {
    if (box(root).left < -1 || box(root).right > innerWidth+1) overflow.push(name);
    for (const el of root.querySelectorAll(".gl-calendar-heading,.gl-calendar-marker,.gl-calendar-weekday,.gl-table-title,.gl-table-text")) {
      if (el.scrollWidth > el.clientWidth+1 || el.scrollHeight > el.clientHeight+1) {
        overflow.push(name+" "+el.className);
      }
    }
    const marker = root.querySelector('[aria-pressed=true] .gl-calendar-marker');
    if (root === single || root === multi) {
      if (!marker || !marker.parentNode.getAttribute("aria-label")) mismatch.push(name);
      tracks[name] = {number:px(marker), width:box(root).width, cell:box(marker.parentNode).width};
      if (root === single && [...root.querySelectorAll("button:not([hidden])")].some(el =>
        box(el).width < 44 || box(el).height < 44)) short.push(name);
    } else {
      const row = root.querySelector(".gl-table-row"), header = root.querySelector(".gl-table-header");
      tracks[name] = {row:box(row).height, header:box(header).height};
      for (const el of [row, header]) {
        const range = document.createRange();
        range.selectNodeContents(el.querySelector(el === row ? ".gl-table-text" : ".gl-table-title"));
        const text = range.getBoundingClientRect(), bounds = box(el);
        if (text.top < bounds.top-1 || text.bottom > bounds.bottom+1) short.push(name+" "+el.className);
      }
    }
  }
  return {sizes, tracks, overflow, short, mismatch, viewport:innerWidth};
};
