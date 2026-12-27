import {mountIconRail} from "./glassloom/icon-rail.mjs";
import {mountEditorLayout, mountPrecisionField} from "./glassloom/editor.mjs";
import {mountTabDock} from "./glassloom/navigation.mjs";
import {tabDockLayers} from "./glassloom/dock-lens.mjs";
import {mountSurface, editorLayer} from "./glassloom/surface.mjs";
import {loadShader} from "./glassloom/shader.mjs";
import {createAsyncImage} from "./glassloom/async-image.mjs";
import {createSpring} from "./glassloom/spring.mjs";

const get = id => document.getElementById(id);
const main = document.querySelector("main");
// Sample the same fitted switch response as the desktop thumb once.
// The native checkbox still owns toggling, labels, keyboard and focus.
const omega = Math.hypot(8.4,9.2);
const toggle = createSpring({duration:2000*Math.PI/omega,bounce:1-8.4/omega});
const stops = Array.from({length:49},(_,i) => {
  const u = Math.max(0,(480-i*10)/140);
  const finish = u >= 1 ? 1 : u*u*(3-2*u);
  return (1+finish*(toggle.sample(0,1,0,i*10).value-1)).toFixed(5);
});
main.style.setProperty("--switch-response","linear("+stops.join(",")+")");
const output = document.querySelector("output");
const heading = document.querySelector("article h1");
const body = document.querySelector("article p");
const paths = {
  Search:"M15 15l6 6 M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0",
  X:"M6 6l12 12M18 6 6 18",
  title:"M4 7V4h16v3 M12 4v16 M8 20h8",
  note:"M4 5h16M4 10h16M4 15h10M4 20h13",
  type:"M2 18 8 5l6 13 M5 13h6 M14 10h8 M18 10v8",
  background:"M4 4h16v16H4z M4 16l5-5 4 4 3-3 4 4 M16 8.5a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
  edit:"M4.5 15.5 16 4q1.5-1.5 3 0l1 1q1.5 1.5 0 3L8.5 19.5l-5 1z M14 6l4 4",
  preview:"M1.5 12Q12-3 22.5 12 12 27 1.5 12Z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
};
const selectedPaths = {
  edit:"M3.5 15.5 13 6l5 5-9.5 9.5-6 1z M14 5l2-2q1.5-1.5 3 0l2 2q1.5 1.5 0 3l-2 2z",
  preview:"M.5 12Q12-5 23.5 12 12 29 .5 12Z M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
};
function icon(key) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 24 24");
  svg.setAttribute("aria-hidden","true");
  const path = document.createElementNS(svg.namespaceURI,"path");
  path.setAttribute("stroke","currentColor");
  path.setAttribute("stroke-linecap","round");
  path.setAttribute("stroke-linejoin","round");
  path.setAttribute("fill","none");
  path.setAttribute("d",paths[key]);
  svg.append(path);
  if (selectedPaths[key]) {
    path.classList.add("outline");
    const filled = document.createElementNS(svg.namespaceURI,"path");
    filled.classList.add("filled");
    filled.setAttribute("fill","currentColor");
    filled.setAttribute("fill-rule","evenodd");
    filled.setAttribute("d",selectedPaths[key]);
    svg.append(filled);
  }
  return svg;
}
for (const id of ["edit","preview","background"]) get(id).prepend(icon(id));
const symbols = new Map(["edit","preview"].map(id=>[id,[new Path2D(paths[id]),new Path2D(selectedPaths[id])]]));

let surface;
const invalidate = () => surface?.invalidate();
const layoutChanged = () => surface?.invalidateLayout();
mountEditorLayout(main,{writing:true,onChange:layoutChanged});
const dock = mountTabDock(get("dock"),{adaptive:{container:main,showTogether:true,
  fallbackFocus:get("title"),invalidate() {
    // Sliding the DOM highlight alone needs no GPU frame.
    if (get("lens").checked && !get("solid").checked) layoutChanged();
  }}, onChange:layoutChanged});
const undo = [];
let size = 36;
const scale = n => heading.style.fontSize = n+"px";
const field = mountPrecisionField(get("type"),{label:"Title size",unit:"px",min:20,max:60,step:1,value:size,
  onPreview:scale,onCancel:scale,onCommit(n) {
    undo.push(size);
    get("undo").disabled = false;
    scale(size = n);
  }});
get("undo").onclick = () => {
  if (!undo.length) return;
  field.update(size = undo.pop());
  scale(size);
  get("undo").disabled = !undo.length;
};
const tools = mountIconRail(main,{container:main,section:true,selected:"title",icon,
  items:["Title","Note","Type","Background"].map(label => ({label,id:label.toLowerCase(),icon:label.toLowerCase()})),
  strings:{title:"Sections",browse:"All sections",close:"Close",search:"Find a section",
    count:(n,total) => n+" of "+total+" sections"},
  onChoose(id) {
    dock.update({selection:"edit"});
    tools.update(id);
    (id === "type" ? field.text : get(id)).focus();
  }});
tools.launcher.setAttribute("aria-keyshortcuts","Control+K Meta+K");
document.addEventListener("keydown", e => {
  if (e.defaultPrevented || e.isComposing || e.keyCode === 229 || e.repeat ||
      e.shiftKey || e.altKey || e.ctrlKey === e.metaKey || e.key.toLowerCase() !== "k" ||
      document.querySelector("dialog[open]")) return;
  e.preventDefault();
  tools.open();
});
get("panel").addEventListener("focusin",e => {
  if (e.target.id === "title" || e.target.id === "note") tools.update(e.target.id);
  else if (get("type").contains(e.target)) tools.update("type");
  else if (e.target.closest(".photo")) tools.update("background");
});
function preview() {
  heading.textContent = get("title").value;
  body.textContent = get("note").value;
}
preview();
get("title").oninput = get("note").oninput = preview;
get("copy").onclick = () => {
  const url = URL.createObjectURL(new Blob([heading.textContent,"\n\n",body.textContent],{type:"text/plain"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "Field Notes.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url),1000);
};

// Text and page content never enter the glass renderer.
function landscape(canvas,dark) {
  const ctx = canvas.getContext("2d"), w = canvas.width, h = canvas.height;
  const sky = ctx.createLinearGradient(0,0,0,h);
  sky.addColorStop(0,dark ? "#233057" : "#7fbed1");
  sky.addColorStop(.52,dark ? "#ba8583" : "#ffdbac");
  sky.addColorStop(1,dark ? "#163354" : "#508f96");
  ctx.fillStyle = sky;
  ctx.fillRect(0,0,w,h);
  ctx.fillStyle = "#fff4ce";
  ctx.beginPath();
  ctx.arc(.24*w,.29*h,.067*Math.min(w,h),0,2*Math.PI);
  ctx.fill();
  for (const [i,fill] of ["#637d92aa","#386579b8","#254e61","#103944"].entries()) {
    ctx.fillStyle = fill;
    ctx.beginPath();
    ctx.moveTo(0,h);
    for (let x=0;x<=w;x+=2) {
      const u = x/w;
      ctx.lineTo(x,h*(.47+i*.15+.14*Math.sin(u*5+i*2)+.035*Math.cos(u*15+i)+.01*Math.cos(u*44)));
    }
    ctx.lineTo(w,h);
    ctx.fill();
  }
}
const scenic = {paintBackdrop:landscape,backdropKey:() => true};
const retry = get("retry");
let backdrop = scenic;
function setBackdrop(source) {
  backdrop = source;
  surface.setBackdrop(source);
}
function mountEditorSurface(webgpu = true) {
  if (surface) {
    // The context type belongs to the canvas. Only replace the lens,
    // preserving the current draft, photo permission and editor controls.
    surface.destroy();
    const canvas = get("glass");
    canvas.replaceWith(canvas.cloneNode(false));
    output.value = "Checking…";
    output.title = "";
    retry.hidden = true;
  }
  surface = mountSurface({art:get("art"),canvas:get("glass"),shader:loadShader,webgpu,
    overlay:true,preferStandalone:true,scrollSource:main,opaque:() => get("solid").checked, ...backdrop,
    layers:[editorLayer(tools.rail),editorLayer(get("panel")),
      ...tabDockLayers(dock,{enabled:()=>get("lens").checked,paintIcon(ctx,tab,selected) {
        const [outline,filled] = symbols.get(tab.id);
        ctx.lineWidth = 1.8;
        if (selected) ctx.fill(filled,"evenodd");
        else ctx.stroke(outline);
      }})],
    onState({backend,detail,canRetry}) {
      const mode = backend ?? "Solid";
      if (output.value !== mode) output.value = mode;
      if (output.title !== detail) output.title = detail;
      if (retry.hidden === canRetry) retry.hidden = !canRetry;
    }});
  if (!backdrop) surface.setBackdrop(null);
}
mountEditorSurface();
retry.onclick = () => {
  if (surface.retry() && document.activeElement === retry) get("solid").focus({preventScroll:true});
};
get("solid").onchange = invalidate;
get("lens").onchange = invalidate;

// Revoke both the surface and the app's decoded preview before replacing
// a file. A late or failed decode must never restore the previous photo.
const picker = get("photo"), remove = get("remove"), notice = get("notice");
const hint = notice.textContent;
const photos = createAsyncImage(({phase,image}) => {
  if (phase === "loading") {
    remove.hidden = false;
    notice.textContent = "Opening photo…";
  } else if (phase === "failed") {
    restore("Could not open that photo. Try JPEG, PNG or WebP.");
  } else if (phase === "ready") {
    setBackdrop({backdropKey:() => image,paintBackdrop(canvas,dark) {
      const ctx = canvas.getContext("2d"), {width,height} = canvas;
      const scale = Math.max(width/image.naturalWidth,height/image.naturalHeight);
      const w = image.naturalWidth*scale, h = image.naturalHeight*scale;
      // Keep the overlay source opaque even for transparent PNGs.
      ctx.fillStyle = dark ? "#111820" : "#e9edf1";
      ctx.fillRect(0,0,width,height);
      ctx.drawImage(image,(width-w)/2,(height-h)/2,w,h);
    }});
    notice.textContent = "Local photo. Only text is saved.";
  }
});
function forgetPhoto() {
  setBackdrop(null);
  photos.clear();
}
function restore(message) {
  forgetPhoto();
  setBackdrop(scenic);
  if (document.activeElement === remove) get("background").focus();
  remove.hidden = true;
  notice.textContent = message;
}
get("background").onclick = () => picker.click();
picker.onchange = () => {
  const file = picker.files[0];
  if (!file) return;
  picker.value = "";
  if (!["image/jpeg","image/png","image/webp"].includes(file.type)) return restore("Choose a JPEG, PNG or WebP photo.");
  forgetPhoto();
  void photos.load("background",file);
};
remove.onclick = () => restore(hint);
