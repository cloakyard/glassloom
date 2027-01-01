import "@cloakyard/glassloom/layout.css";
import "@cloakyard/glassloom/editor.css";
import {createTextDocument, editorLayer, loadShader, mountGlassButton, mountMediaSlider,
  mountPicker, mountSurface, mountSwitch, mountTabDock, mountTextEditor, tabDockLayers} from "@cloakyard/glassloom";
import coast from "../../crates/glassloom/examples/fieldwork/coast.jpg";
import river from "../../crates/glassloom/examples/fieldwork/river.jpg";
import prism from "../../crates/glassloom/examples/aperture/prism.jpg";
import "./style.css";

const get = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];
const names = {pdf:"CloakPDF", img:"CloakIMG", resume:"CloakResume"};
const images = {};
for (const [key,src] of Object.entries({pdf:coast,img:river,resume:prism})) {
  images[key] = new Image();
  images[key].src = src;
}
const renderer = new URLSearchParams(location.search).get("renderer");
function currentApp() {
  const key = location.hash.slice(1).toLowerCase().replace(/^cloak/,"");
  return Object.hasOwn(names,key) ? key : "pdf";
}
let active = currentApp(), surface;
const invalidate = () => surface?.invalidateLayout();
const adaptive = {container:document.documentElement, invalidate, showTogether:false};
const optics = {plateInset:0, selectionOutset:0};
const dock = mountTabDock(get("#apps"), {selection:active, adaptive:{...adaptive, outsideRelease:"select"}, onChange:show});
const layers = tabDockLayers(dock, optics);
for (const button of all(".action")) layers.push(mountGlassButton(button,{invalidate}).layer);

function picker(panel, render) {
  const group = get(panel+" [role=radiogroup]");
  const control = mountPicker(group, select, {...optics, dock:adaptive});
  layers.push(...control.layers);
  function select(index) {
    control.update(index);
    render(index);
    invalidate();
  }
  select(0);
  return select;
}

// The preview and any text the visitor enters stay outside the backdrop.
function show(key) {
  active = key;
  get("#brand").textContent = names[key];
  document.title = names[key]+" · Glassloom";
  history.replaceState(null,"","#cloak"+key);
  surface?.invalidate();
}
window.addEventListener("hashchange",()=>{
  const selection = currentApp();
  dock.update({selection});
  show(selection);
});
// Use the unscaled paper width. WebKit applies an ancestor's CSS zoom
// twice to type sized in container units. Print uses its own page width.
const sheets = new ResizeObserver(entries=>{
  for (const {target,contentRect:{width}} of entries) {
    if (width) target.style.setProperty("--screen-unit",width/100+"px");
  }
});
all(".paper").forEach(sheet=>sheets.observe(sheet));
const pages = all("#stack .paper");
let order = [...pages], selected;
function arrange() {
  for (const page of pages) {
    const depth = page === selected ? 0 : 1 + order.filter(p=>p!==selected).indexOf(page);
    page.style.setProperty("--depth",depth);
    page.style.order = order.indexOf(page);
    page.inert = depth !== 0;
  }
  get("#first").disabled = order[0] === selected;
  get("#pages figcaption").textContent = "Page "+(order.indexOf(selected)+1)+" of 3";
}
const page = picker("#pages", index=>{ selected = pages[index]; arrange(); });
get("#first").onclick = () => { order = [selected,...order.filter(p=>p!==selected)]; arrange(); };
get("#rotate").onclick = () => {
  const turns = (Number(selected.dataset.turns)||0)+1;
  selected.dataset.turns = turns;
  selected.toggleAttribute("data-landscape",turns%2===1);
  selected.style.setProperty("--turns",turns);
};
for (const button of all(".print")) button.onclick = () => window.print();

const light = get("#light"), mono = get("#mono"), crop = get("#crop");
const slider = mountMediaSlider(light,{invalidate});
const toggle = mountSwitch(mono,{invalidate});
layers.push(...slider.layers, ...toggle.layers);
let ratio;
function drawImage() {
  get("output").value = light.value+"%";
  const photo = images.img;
  if (!photo.naturalWidth) return;
  const h = photo.naturalHeight, w = ratio ? Math.round(h * ratio) : photo.naturalWidth;
  if (crop.width!==w || crop.height!==h) { crop.width=w; crop.height=h; }
  crop.getContext("2d").drawImage(photo,(photo.naturalWidth-w)/2,(photo.naturalHeight-h)/2,w,h,0,0,w,h);
  get("#image figcaption").textContent = w+" × "+h+" px";
}
const aspect = picker("#image", index=>{ ratio = [null,1,.8][index]; drawImage(); });
function filter() {
  get("output").value = light.value+"%";
  crop.style.filter = "grayscale("+Number(mono.checked)+") brightness("+light.value+"%)";
}
light.oninput = mono.onchange = filter;
get("#save").onclick = () => {
  // Transform the source only at export. CSS handles the continuous preview.
  const ctx = crop.getContext("2d"), pixels = ctx.getImageData(0,0,crop.width,crop.height);
  const data = pixels.data, gain = Number(light.value)/100;
  for (let i=0;i<data.length;i+=4) {
    const y = data[i]*.2126 + data[i+1]*.7152 + data[i+2]*.0722;
    for (let c=i;c<i+3;c++) data[c] = (mono.checked ? y : data[c])*gain;
  }
  const output = document.createElement("canvas");
  output.width = crop.width;
  output.height = crop.height;
  output.getContext("2d").putImageData(pixels,0,0);
  output.toBlob(blob=>{
    if (!blob) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "river.png";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  });
};

const name = get("#name");
const editor = mountTextEditor(name,createTextDocument(),{onChange(model) {
  const title = get("#cv h2");
  title.textContent = model.text.trim() || "Maya Chen";
  title.style.setProperty("--size", Math.min(1, Math.sqrt(12/title.textContent.length)));
}});
layers.push(editorLayer(name,()=>({role:"button"})));
const template = picker("#profile", index=>{
  const label = ["Classic","Studio","Minimal"][index];
  get("#cv").dataset.style = label;
  get("#profile figcaption").textContent = label+" template";
});
const reset = get("#reset");
// Finish text composition before the browser scrolls a distant field
// back under the pointer and retargets the click.
reset.addEventListener("mousedown",event=>{
  if (event.button!==0 || document.activeElement!==name) return;
  const {scrollX:left,scrollY:top} = window;
  name.blur();
  window.scrollTo({left,top,behavior:"instant"});
});
reset.onclick = () => {
  if (active==="pdf") {
    order = [...pages];
    for (const p of pages) { delete p.dataset.turns; p.removeAttribute("data-landscape"); p.style.removeProperty("--turns"); }
    page(0);
  } else if (active==="img") {
    light.value = 100;
    mono.checked = false;
    slider.refresh();
    toggle.refresh();
    filter();
    aspect(0);
  } else {
    editor.setDocument(createTextDocument());
    reset.focus({preventScroll:true});
    get("#cv h2").textContent = "Maya Chen";
    get("#cv h2").style.removeProperty("--size");
    template(0);
  }
};

show(active);
surface = mountSurface({
  art:get("#art"), canvas:get("#glass"), shader:loadShader, layers,
  scrollSource:window, eager:true, overlay:true, appearance:()=>"dark",
  webgpu:renderer!=="webgl" && renderer!=="opaque", webgl:renderer!=="opaque",
  backdropKey:()=>active+images[active].naturalWidth,
  paintBackdrop(canvas) {
    const ctx = canvas.getContext("2d"), w = canvas.width, h = canvas.height;
    const image = images[active];
    ctx.fillStyle = "#101f2a";
    ctx.fillRect(0,0,w,h);
    if (!image.naturalWidth) return;
    const k = Math.max(w/image.naturalWidth,h/image.naturalHeight);
    const width = image.naturalWidth*k, height = image.naturalHeight*k;
    ctx.drawImage(image,(w-width)/2,(h-height)/2,width,height);
    const shade = ctx.createLinearGradient(0,0,w,h*.35);
    shade.addColorStop(0,"#06101edb");
    shade.addColorStop(.55,"#071426aa");
    // The caption can cross white foam as the viewport changes. Keep
    // 4.5:1 contrast for white text even at the light end of the shade.
    shade.addColorStop(1,"#0d122298");
    ctx.fillStyle = shade;
    ctx.fillRect(0,0,w,h);
  },
  onState({backend,mode}) { document.body.dataset.renderer = backend || mode; }
});
for (const [key,image] of Object.entries(images)) image.decode().then(()=>{
  if (key==="img") { drawImage(); get("#save").disabled = false; }
  if (key===active) surface.invalidate();
});
