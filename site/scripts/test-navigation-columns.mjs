import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

const cases = JSON.parse(await readFile(new URL("../../crates/glassloom/tests/navigation-columns.json",import.meta.url)));

// Use the built package, actual CSS tracks and ResizeObserver deliveries.
// The shared cases are also exercised by Rust's external API tests.
export async function checkNavigationColumns(page,src) {
  const result = await page.evaluate(async ([src,cases]) => {
    const {mountNavigationColumns} = await import(src);
    const root = document.body.appendChild(document.createElement("section"));
    root.style.cssText = "position:fixed;left:0;top:0;width:800px;height:248px;z-index:99";
    root.innerHTML = '<nav data-gl-column="sidebar"><button data-gl-initial>Archive</button></nav>'+
      '<div data-gl-column="content"><button data-gl-initial>Record</button></div>'+
      '<main data-gl-column="detail"><input data-gl-initial></main>';
    const [sidebar,content,detail] = root.children;
    const settle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const size = async width => { root.style.width = width+"px"; await settle(); };
    const lower = key => key[0].toLowerCase()+key.slice(1);
    const measured = [];
    for (const triple of [true,false]) {
      if (!triple) content.remove();
      const nav = mountNavigationColumns(root);
      for (const [width,visibility,preferred,three,expected] of cases) {
        if (three !== triple) continue;
        await size(width);
        nav.update({visibility:lower(visibility),preferred:lower(preferred)});
        const visible = [...root.querySelectorAll("[data-gl-column]")].filter(p => p.getClientRects().length);
        const names = visible.map(el => el.dataset.glColumn);
        const rects = visible.map(el => el.getBoundingClientRect());
        const span = rects.at(-1).right - rects[0].left;
        if (names.join() !== expected.map(lower).join() || Math.abs(span-width) > .1 ||
            rects.some((rect,i) => i && Math.abs(rect.left-rects[i-1].right-1) > .1)) {
          throw new Error(JSON.stringify({width,visibility,preferred,expected,names,span}));
        }
        measured.push(names.length);
      }
      nav.destroy();
    }
    sidebar.after(content);
    await size(800);
    const changes = [], resized = [];
    const nav = mountNavigationColumns(root,{onChange(value, resize) {
      changes.push(value);
      if (resize) {
        const {column,paneWidth} = resize;
        const pane = root.querySelector('[data-gl-column="'+column+'"]');
        resized.push([column,paneWidth,pane.offsetWidth,value[column+"Width"]]);
      }
    }});
    const dividers = [...root.querySelectorAll("[role=separator]")];
    const widths = () => [sidebar,content,detail].map(el => el.offsetWidth);
    const range = el => ["min","now","max"].map(k => +el.getAttribute("aria-value"+k));
    const initial = dividers.map(range);
    const editor = detail.firstElementChild;
    editor.value = "Blue hour";
    editor.focus();
    editor.setSelectionRange(2,6);
    const send = (type,x,pointerType="pen") => dividers[0].dispatchEvent(new PointerEvent(type,
      {pointerType,pointerId:7,isPrimary:true,bubbles:true,cancelable:true,clientX:x,clientY:32}));
    const key = (el,key) => el.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
    send("pointerdown",176);
    send("pointermove",236);
    const preview = [sidebar.offsetWidth,nav.value.sidebarWidth];
    await size(320);
    send("pointerup",236);
    const afterCollapse = [nav.columns.join(),document.activeElement===editor,editor.selectionStart,
      editor.selectionEnd,changes.length];
    nav.show("sidebar");
    const compact = [nav.columns.join(),document.activeElement===sidebar.firstElementChild];
    // Change the selection without moving focus. A disabled selection must
    // yield to the initial target and an enabled one must beat the old row.
    const picked = sidebar.appendChild(document.createElement("button"));
    picked.textContent = "Highlands";
    picked.setAttribute("data-gl-focus-target","");
    nav.show("sidebar");
    compact.push(document.activeElement === picked);
    picked.disabled = true;
    nav.show("sidebar");
    compact.push(document.activeElement === sidebar.firstElementChild);
    picked.remove();
    nav.show("content");
    content.firstElementChild.disabled = true;
    nav.show("detail");
    nav.show("content");
    const recovered = document.activeElement===content;
    await size(800);
    const restored = widths();
    root.dir = "rtl";
    dividers[0].focus();
    key(dividers[0],"ArrowLeft");
    const rtl = [sidebar.offsetLeft,...widths(),dividers[0].getAttribute("aria-controls")===sidebar.id];
    dividers[1].focus();
    key(dividers[1],"End");
    key(dividers[1],"End");
    const limits = [content.offsetWidth,detail.offsetWidth,range(dividers[1])];
    send("pointerdown",600,"touch");
    send("pointermove",560,"touch");
    send("pointerup",560,"touch");
    const touch = widths();
    const saved = nav.value;
    send("pointerdown",560);
    send("pointermove",530);
    nav.update({sidebarWidth:254,contentWidth:220});
    send("pointerup",480);
    const reset = widths();
    const invalid = nav.update({sidebarWidth:NaN,visibility:"detailOnly"});
    const untouched = widths();
    nav.update(saved);
    const external = document.body.appendChild(document.createElement("button"));
    external.focus();
    await size(305);
    const outside = document.activeElement === external;
    nav.destroy();
    const cleanup = [sidebar.hasAttribute("id"),detail.hasAttribute("tabindex"),root.childElementCount,
      root.querySelectorAll("[hidden]").length,root.hasAttribute("data-gl-columns")];
    root.remove();
    external.remove();
    return {cases:measured.length,initial,resized,preview,afterCollapse,compact,recovered,restored,rtl,limits,touch,reset,
      invalid,untouched,outside,cleanup,commits:changes.map(s=>[s.preferred,s.sidebarWidth,s.contentWidth])};
  },[src,cases]);
  assert.deepEqual(result,{cases:cases.length,initial:[[143,175,379],[179,223,383]],
    resized:[["sidebar",183,183,184],["content",375,375,376],["sidebar",223,223,224]],
    preview:[235,176],afterCollapse:["detail",true,2,6,0],
    compact:["sidebar",true,true,true],recovered:true,restored:[175,223,400],rtl:[617,183,223,392,true],
    limits:[375,240,[179,375,375]],touch:[223,335,240],reset:[253,219,326],invalid:false,untouched:[253,219,326],
    outside:true,cleanup:[false,false,3,0,false],commits:[
      ["sidebar",176,224],["content",176,224],["detail",176,224],["content",176,224],
      ["content",184,224],["content",184,376],["content",224,376],
    ]});
  return result;
}
