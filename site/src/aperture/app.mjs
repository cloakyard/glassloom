import {editorLayer, mountSurface, setAdaptiveMaterial} from "../../../ports/web/surface.mjs";
import {controlFocus,trackComposition} from "../../../ports/web/contact.mjs";
import {mountGlassButton} from "../../../ports/web/button.mjs";
import {tabDockLayers} from "../../../ports/web/dock-lens.mjs";
import {mountTabDock} from "../../../ports/web/navigation.mjs";
import {mountPopover} from "../../../ports/web/popover.mjs";
import {GlassProfiles} from "../../../ports/web/profiles.mjs";
import {mountPicker} from "../../../ports/web/picker.mjs";
import {mountMediaSlider} from "../../../ports/web/media-slider.mjs";
import {mountSwitch} from "../../../ports/web/switch.mjs";
import {createGlassMorph, createSpring} from "../../../ports/web/spring.mjs";
import shader from "../../../shaders/glass.wgsl?raw";
import coast from "../../../crates/glassloom/examples/fieldwork/coast.jpg?url";
import river from "../../../crates/glassloom/examples/fieldwork/river.jpg?url";
import prism from "../../../crates/glassloom/examples/aperture/prism.jpg?url";

// One path per destination, shared by the DOM fallback and the refracting tab lens.
const scenes = [
  ["Whitewater", coast, "M2 6q2.5 3 5 0 2.5-3 5 0t5 0q2.5-3 5 0M2 12q2.5 3 5 0 2.5-3 5 0t5 0q2.5-3 5 0M2 18q2.5 3 5 0 2.5-3 5 0t5 0q2.5-3 5 0"],
  ["Blue hour", river, "M10 2A10 10 0 1 0 22 14A9.7 9.7 0 0 1 10 2ZM17 0Q17.5 4 21 4.5Q17.5 5 17 9Q16.5 5 13 4.5Q16.5 4 17 0ZM21 7L21.7 9L24 9.7L21.7 10.4L21 12.5L20.3 10.4L18 9.7L20.3 9Z", 0],
  ["Spectrum", prism, [11,8.75,6.5,4.25,2].map(r => `M${12-r} 17a${r} ${r} 0 0 1 ${2*r} 0`).join(""), 1.25],
];

const materials = ["Clear", "Regular", "Frosted"];
const shapes = ["Circle", "Tile", "Capsule"];
const formPaths = [
  "M3.5 12a8.5 8.5 0 1 0 17 0 8.5 8.5 0 1 0-17 0Z",
  "M8 3.5h8a4.5 4.5 0 0 1 4.5 4.5v8a4.5 4.5 0 0 1-4.5 4.5H8A4.5 4.5 0 0 1 3.5 16V8A4.5 4.5 0 0 1 8 3.5Z",
  "M7.5 6h9a6 6 0 0 1 0 12h-9a6 6 0 0 1 0-12Z",
];
const marks = {
  Aperture: '<circle cx="12" cy="12" r="10"/>' + Array.from({length:6}, (_, i) =>
    '<path transform="rotate('+i*60+' 12 12)" d="M3.34 7H14.9" />').join(""),
  Reset: '<path d="M4 11a8.4 8.4 0 1 1 1.7 6.4M4 4.5V11h6.5"/>',
  Adjust: '<path d="M2 6h4m4 0h12M2 12h12m4 0h4M2 18h6m4 0h10"/><circle cx="8" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="10" cy="18" r="2"/>',
  Expand: '<path d="M9 4H4v5M4 4l6 6m5 10h5v-5m0 5-6-6"/>',
  Reduce: '<path d="M4 10h6V4M4 4l6 6m10 4h-6v6m0-6 6 6"/>',
  Play: '<path d="M6 4q0-2 2-1l13 8q1.5 1 0 2L8 21q-2 1-2-1z" stroke="none" fill="currentColor"/>',
  Pause: '<path d="M7.5 4v16M16.5 4v16" stroke-width="5"/>',
  Center: '<path d="M12 4v16M4 12h16"/>',
  Close: '<path d="M4 4l16 16M20 4 4 20"/>',
};
const icon = name => '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">'+marks[name]+'</svg>';
const button = (id, label, mark, attrs = "") =>
  '<button id="'+id+'" aria-label="'+label+'" title="'+label+'" '+attrs+'><span>'+icon(mark)+'</span></button>';
const toggle = (id,label,checked) =>
  '<label class="row">'+label+'<span><input id="'+id+'" type="checkbox" role="switch" '+(checked?"checked":"")+'></span></label>';
const root = document.querySelector("#aperture");
const get = id => document.getElementById(id);
root.dataset.glInspect = "aperture";
root.setAttribute("aria-busy","true");
root.innerHTML = `
  <canvas id="art" aria-hidden="true"></canvas>
  <canvas id="lens" aria-hidden="true" hidden></canvas>
  <header>
    <div id="brand" class="plate">${icon("Aperture")}Aperture</div>
    <div id="tools" class="plate" role="group" aria-label="View">
      ${button("reset","Reset view","Reset")}
      ${button("adjust","Lens settings","Adjust",'aria-controls="panel" aria-expanded="false"')}
      ${button("expand","Full screen","Expand")}
    </div>
  </header>
  <div id="sample" tabindex="0" role="group" aria-label="Movable glass lens" aria-describedby="describe">
    <i></i><i></i><i></i><i></i>${icon("Center")}
  </div>
  <div id="describe">Drag or use the arrow keys to move the lens. Shift moves farther. Space starts or pauses motion.</div>
  <div id="caption" aria-live="polite" aria-atomic="true">
    ${scenes.map(([name,url],i) => `<section id="view-${i+1}" role="tabpanel" aria-labelledby="scene-${i+1}" ${i?"hidden":""}>
      <img alt="" hidden src="${url}">
      <div class="count"><span>0${i+1}</span><b></b><span>03</span></div>
      <h1>${name}</h1>
    </section>`).join("")}
  </div>
  <footer>
    <div id="film">
      <div id="scenes" data-gl-section="scenes" role="tablist" aria-label="Scene">
        ${scenes.map(([name,,path,width=1.8],i) => `<button id="scene-${i+1}" role="tab" aria-controls="view-${i+1}">
          <svg viewBox="0 0 24 24" aria-hidden="true" fill="${width?"none":"currentColor"}" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round"><path stroke-width="${width}" d="${path}"/></svg>
          <span>${name}</span>
        </button>`).join("")}
      </div>
    </div>
    <div id="optics">
      <div id="finish">
        <div id="materials" data-gl-section="material" role="radiogroup" aria-label="Material">
          ${materials.map(name => '<button role="radio" id="'+name.toLowerCase()+'"><span>'+name+'</span></button>').join("")}
        </div>
      </div>
      <div id="shapes">
        <div id="forms" data-gl-section="shape" role="radiogroup" aria-label="Lens shape">
          ${shapes.map((name,i) => `<button role="radio" id="${name.toLowerCase()}" aria-label="${name}" title="${name}">
            <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor"><path d="${formPaths[i]}"/></svg>
          </button>`).join("")}
        </div>
      </div>
    </div>
    <button id="play" aria-pressed="false" title="Play motion" aria-label="Play motion"><span>${icon("Play")}<span>Play</span></span></button>
  </footer>
  <dialog id="panel" class="plate" aria-labelledby="heading">
    <div class="row"><h2 id="heading">Lens settings</h2>${button("close","Close settings","Close")}</div>
    <div class="row size"><label for="diameter">Lens size</label><output for="diameter" id="value"></output></div>
    <div id="size"><input id="diameter" type="range" min="140" max="380" value="270" step="5"></div>
    ${toggle("bend","Refraction",true)}
    ${toggle("grid","Show grid",false)}
    ${toggle("marks","Crosshair",true)}
    ${toggle("match","Adaptive glass",false)}
    <hr>
    <p>Drag the lens or use the arrow keys. Press M for material, S for shape, or 1–3 to change scenes.</p>
    <div class="row"><span id="engine">Glassloom 0.3</span><button id="retry" hidden><span>Retry</span></button></div>
  </dialog>
  <div role="status" id="fallback" hidden></div>
`;
for (const element of root.querySelectorAll("button, input, #sample, #panel, #caption, #materials, #film, #scenes, #shapes, #forms, #tools")) {
  element.dataset.glInspect = "aperture." + element.id;
}
const lens = get("sample"), panel = get("panel"), diameter = get("diameter");
const pictures = Array.from(root.querySelectorAll("#caption img"));
// The optional film build embeds one local clip. Keep the normal offline
// file, inspector and website free of video requests and decoding work.
const surf = get("whitewater");
const touch = matchMedia("(pointer:coarse)");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const morph = createGlassMorph(), pickup = createSpring({duration:340, bounce:.21});
// A large viewing surface shows the same scene across its entire span.
// Calibrate it once for every size, shape and backdrop. Leave the control
// profiles alone so their smaller raised lenses retain their magnification.
const optics = new GlassProfiles();
optics.set("frost.active.clear",1.2);
optics.set("frost.active.regular",15);
const finish = createSpring({duration:290,bounce:0});
let strength = 0, finishVelocity = 0;
const clamp = (v, min, max) => Math.min(max, Math.max(min,v));
let surface, scene = 0, material = 0, shape = 0, grip, playing, view, frame, lastFrame, shown;
let lift = 0, velocity = 0, position = {x:.54,y:.42}, revision = 0;
const invalidate = () => surface?.invalidate();
const composing = trackComposition(root);
const destinations = Array.from(get("scenes").children);
// One optical plate, contact model and selection geometry for navigation
// and both value pickers. The latter retain radio and preview semantics.
const adaptive = {container:document.documentElement, invalidate, breakpoints:{tablet:760,shortHeight:500}};
const rail = {plateInset:0, selectionOutset:0};
const symbols = group => {
  const paths = new Map(Array.from(group.children, button => {
    const shape = button.querySelector("path");
    return [button,{path:new Path2D(shape.getAttribute("d")), width:Number(shape.getAttribute("stroke-width") ?? 1.8)}];
  }));
  return (ctx,button,selected) => {
    const {path,width} = paths.get(button);
    if (!width) return ctx.fill(path);
    ctx.lineWidth = selected ? width + .3 : width;
    ctx.stroke(path);
  };
};
const dock = mountTabDock(get("film"), {
  adaptive, onChange:id => selectScene(destinations.indexOf(get(id))),
});
const sceneLayers = tabDockLayers(dock, {...rail,paintIcon:symbols(get("scenes"))});
const playback = mountGlassButton(get("play"),{invalidate});
const close = mountGlassButton(get("close"),{invalidate,navigation:true});
// Grouped actions share their parent glass. Only the inner faces lift.
for (const action of root.querySelectorAll("#tools button, #retry")) {
  mountGlassButton(action,{navigation:true});
}
const shapePicker = mountPicker(get("forms"), setShape, {...rail, dock:adaptive, paintIcon:symbols(get("forms"))});
const picker = mountPicker(get("materials"), setMaterial, {...rail, dock:adaptive});
const size = mountMediaSlider(diameter, {invalidate});
const toggles = {bend:true,grid:false,marks:true,match:false};
const switches = Object.keys(toggles).map(id => mountSwitch(get(id),{invalidate}));
const photos = pictures.map(img => img.decode().then(() => true, () => false));

function setMaterial(i) {
  material = i;
  picker.update(i);
  lens.dataset.material = materials[i];
  schedule();
}
function setShape(i) {
  shape = i;
  shapePicker.update(i);
  lens.dataset.shape = shapes[i];
  schedule();
}
function selectScene(i) {
  scene = i;
  syncSurf();
  if (dock.selection!==destinations[i].id) dock.update({selection:destinations[i].id});
  revision++;
  invalidate();
}

function syncSurf() {
  if (!surf) return;
  if (scene || document.hidden || reduced.matches) {
    surf.pause();
  } else if (surf.paused) {
    // Autoplay policy and unsupported codecs leave the photograph available.
    surf.play().catch(() => {});
  }
}

if (surf) {
  const changed = () => {
    if (scene || document.hidden) return;
    revision++;
    invalidate();
  };
  if (surf.requestVideoFrameCallback) {
    const decoded = () => {
      changed();
      surf.requestVideoFrameCallback(decoded);
    };
    surf.requestVideoFrameCallback(decoded);
  } else {
    surf.addEventListener("timeupdate", changed);
  }
  // A paused seek can notify the frame callback before the decoder has
  // current pixels. Refresh the backdrop when the requested frame is ready.
  surf.addEventListener("seeked", changed);
  surf.addEventListener("error", changed);
  document.addEventListener("visibilitychange", syncSurf);
  reduced.addEventListener("change", () => { syncSurf(); changed(); });
}

// Only the shared image and optional lines are sampled. Labels and focus rings
// stay on the DOM side of the surface, even when a lens crosses a control.
function paintBackdrop(canvas) {
  const ctx = canvas.getContext("2d"), {width:w,height:h} = canvas;
  const live = !scene && surf && !surf.error && !reduced.matches &&
    surf.readyState >= 2 && surf.videoWidth && surf.videoHeight;
  const photo = live ? surf : pictures[scene];
  const width = live ? surf.videoWidth : photo.naturalWidth;
  const height = live ? surf.videoHeight : photo.naturalHeight;
  const scale = Math.max(w/width,h/height);
  const sw = w/scale, sh = h/scale;
  ctx.drawImage(photo,(width-sw)/2,(height-sh)/2,sw,sh,0,0,w,h);
  const shade = ctx.createLinearGradient(0,0,0,h);
  shade.addColorStop(0,"#00101e47");
  shade.addColorStop(.24,"#00101e00");
  shade.addColorStop(.54,"#00101e00");
  shade.addColorStop(1,"#010915ae");
  ctx.fillStyle = shade;
  ctx.fillRect(0,0,w,h);
  if (!get("grid").checked) return;
  ctx.beginPath();
  const step = 48*w/Math.max(view.w,1);
  for (let x=w/2%step;x<w;x+=step) {ctx.moveTo(x,0);ctx.lineTo(x,h);}
  for (let y=h/2%step;y<h;y+=step) {ctx.moveTo(0,y);ctx.lineTo(w,y);}
  ctx.lineWidth = Math.max(1,w/view.w);ctx.strokeStyle = "#ffffff94";ctx.stroke();
}

function schedule() {
  if (frame || document.hidden) return;
  // Book layout first and the glass pass in the same refresh. During a
  // spring, needsFrame renews the pass after this callback renews layout.
  frame = requestAnimationFrame(draw);
  surface?.invalidateLayout();
}
function target() {
  const limit = Math.min(view.w*.64, view.h*.41);
  const d = Math.min((diameter.valueAsNumber/270)*Math.min(limit,270),view.w/(shape===2?1.42:1)-36,view.h-56);
  const width = Math.max(1,shape===2?d*1.42:d);
  const height = Math.max(1,shape===2?d*.64:d);
  return {width,height,radius:height*(shape===1?.25:.5)};
}
function fit(v, length, extent) {
  const border = Math.min(length/2,extent/2+10);
  return clamp(v, border,length-border);
}
function move(x,y) {
  position = {x:fit(x,view.w,shown.width)/view.w, y:fit(y,view.h,shown.height)/view.h};
  schedule();
}
function draw(time) {
  frame = 0;
  const dt = lastFrame === undefined ? 0 : clamp(time-lastFrame,0,64);
  lastFrame = time;
  const goal = grip && !reduced.matches ? 8 : 0;
  const sample = pickup.sample(lift,goal,velocity,dt);
  const rising = !reduced.matches && (Math.abs(sample.value-goal)>.01 || Math.abs(sample.velocity)>.1);
  lift = rising ? sample.value : goal;
  velocity = rising ? sample.velocity : 0;
  const to = material/2;
  const blend = finish.sample(strength,to,finishVelocity,dt);
  const mixing = !reduced.matches && (Math.abs(blend.value-to)>.001 || Math.abs(blend.velocity)>.01);
  const previous = strength;
  strength = mixing ? clamp(blend.value,0,1) : to;
  finishVelocity = mixing ? blend.velocity : 0;
  if (strength!==previous) {
    optics.set("brightness",-10*Math.min(1,strength*2));
  }
  const face = morph.sample(target(),time,reduced.matches);
  if (playing) {
    playing.elapsed += dt;
    const t = playing.elapsed/1000, mix = Math.min(t/1.15,1);
    const easing = mix*mix*(3-2*mix);
    // Fit the orbit itself. Clamping each sample at the edge creates a
    // flat spot in the motion, especially with a large lens on a phone.
    const reach = clamp(.5-(face.width/2+12)/view.w,0,.29);
    const top = Math.max(.23,(view.top+face.height/2)/view.h);
    const bottom = Math.min(.65,(view.bottom-face.height/2)/view.h);
    const center = (top+bottom)/2, swing = Math.max(0,(bottom-top)/2);
    position.x = playing.x*(1-easing) + (.5+reach*Math.sin(.62*t))*easing;
    position.y = playing.y*(1-easing) + (center+swing*Math.sin(1.24*t))*easing;
  }
  const x = fit(view.w*position.x,view.w,face.width), y = fit(view.h*position.y,view.h,face.height);
  shown = {...face,x,y};
  Object.assign(lens.style,{
    width:(face.width+2*lift)+"px",height:(face.height+2*lift)+"px",
    left:(x-face.width/2-lift)+"px",top:(y-face.height/2-lift)+"px",
    borderRadius:(face.radius+lift)+"px",
  });
  if (playing || rising || mixing || face.active) schedule();
  else lastFrame = undefined;
}
function layout() {
  if (grip) release(false);
  const w = root.clientWidth, h = root.clientHeight;
  if (!w || !h) return;
  const header = root.querySelector("header"), caption = get("caption");
  const reserveCaption = h>500;
  view = {w,h, top:reserveCaption ? header.offsetTop+header.offsetHeight+12 : 12,
    bottom:reserveCaption && caption.offsetHeight>1 ? caption.offsetTop-12 : h-12};
  schedule();
}
function glide(on) {
  if (!on && !playing) return;
  playing = on ? {x:position.x,y:position.y,elapsed:0} : null;
  const play = get("play"), label = on ? "Pause" : "Play";
  play.setAttribute("aria-label",play.title = label+" motion");
  play.firstElementChild.innerHTML = icon(label)+"<span>"+label+"</span>";
  play.setAttribute("aria-pressed",String(on));
  schedule();
}
function release(commit) {
  if (!grip) return;
  const before = grip;
  grip = null;
  if (!commit) position = before.position;
  lens.removeAttribute("data-held");
  if (lens.hasPointerCapture(before.id)) lens.releasePointerCapture(before.id);
  schedule();
}
lens.onpointerdown = e => {
  if (grip || !shown || e.button!==0 || !e.isPrimary) return;
  e.preventDefault();
  glide(false);
  // Programmatic focus during pointer capture can inherit a keyboard ring.
  // Keep focus for arrow keys and restore its indicator on keyboard input.
  lens.toggleAttribute("data-gl-direct",true);
  lens.focus({preventScroll:true});
  lens.setPointerCapture(e.pointerId);
  grip = {id:e.pointerId,dx:e.clientX-shown.x,dy:e.clientY-shown.y,position:{...position}};
  lens.toggleAttribute("data-held",true);
  schedule();
};
lens.onpointermove = e => {
  if (grip?.id===e.pointerId) move(e.clientX-grip.dx,e.clientY-grip.dy);
};
lens.onpointerup = e => {
  if (grip?.id!==e.pointerId) return;
  lens.onpointermove(e);
  release(true);
};
lens.onpointercancel = lens.onlostpointercapture = e => {
  if (grip?.id===e.pointerId) release(false);
};
lens.onkeydown = () => lens.removeAttribute("data-gl-direct");
lens.onblur = () => {
  lens.removeAttribute("data-gl-direct");
  release(false);
};
window.addEventListener("blur", () => release(false));
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    release(false); cancelAnimationFrame(frame); frame = 0; lastFrame = undefined;
  } else schedule();
});
window.addEventListener("resize",layout);
reduced.addEventListener("change", () => { glide(false); schedule(); });

// WebKit can restore a keyboard ring when a touch closes a modal. Track
// the input that actually dismissed it, including a switch to Escape.
const focusEvents = new AbortController();
const adjustFocus = controlFocus(get("adjust"),focusEvents.signal);
const closeFocus = controlFocus(get("close"),focusEvents.signal);
let panelPointer;
panel.addEventListener("pointerdown", e => { panelPointer = e.pointerType; },true);
panel.addEventListener("keydown", () => { panelPointer = undefined; },true);
const settings = mountPopover({
  opener:get("adjust"),dialog:panel,initial:get("close"),adaptive:true,
  edge:() => root.clientWidth<=600 ? "center" : "bottom",
  onShow() {
    panelPointer = panel.hasAttribute("data-gl-touch") ? "touch" : undefined;
    closeFocus(panelPointer);
    invalidate();
  },
  onClose() { adjustFocus(panelPointer); invalidate(); },
});
get("close").onclick = () => settings.dismiss();
panel.addEventListener("scroll", () => surface?.invalidateLayout());
// A text preference can change without a viewport resize. The popover
// repositions after the new text has been measured, moving its glass again.
new MutationObserver(() => surface?.invalidateLayout()).observe(panel,{attributes:true,attributeFilter:["style"]});
const typeLayout = new ResizeObserver(() => surface?.invalidateLayout());
for (const node of root.querySelectorAll("#heading, #scenes button span")) typeLayout.observe(node);
diameter.oninput = () => { get("value").value = Math.round(diameter.valueAsNumber/270*100)+"%"; schedule(); };
get("grid").onchange = () => {revision++; invalidate();};
get("bend").onchange = invalidate;
get("match").onchange = () => setAdaptiveMaterial(get("match").checked);
get("marks").onchange = () => root.toggleAttribute("data-clean",!get("marks").checked);
get("play").onclick = () => glide(!playing);
get("retry").onclick = () => surface?.retry();
const full = get("expand");
full.hidden = !document.fullscreenEnabled;
full.onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await root.requestFullscreen();
  } catch { full.hidden = true; }
};
document.addEventListener("fullscreenchange", () => {
  const active = !!document.fullscreenElement;
  full.firstElementChild.innerHTML = icon(active?"Reduce":"Expand");
  full.setAttribute("aria-label",full.title = active?"Exit full screen":"Full screen");
});
function reset() {
  release(false); glide(false); settings.dismiss();
  position = {x:.54,y:.42};
  size.setValue(270); diameter.oninput();
  switches.forEach((control,i) => {
    const id = Object.keys(toggles)[i];
    get(id).checked = toggles[id];
    control.refresh();
  });
  get("marks").onchange();
  get("match").onchange();
  setMaterial(0);setShape(0);selectScene(0);
}
get("reset").onclick = reset;
window.addEventListener("keydown", e => {
  if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || composing(e)) return;
  const key = e.key.toLowerCase();
  if (key==="escape") {
    if (grip) release(false);
    else if (panel.open) settings.dismiss();
    else if (playing) glide(false);
    return;
  }
  if (grip || !shown) return;
  if (key.startsWith("arrow") && (e.target===lens || e.target===document.body)) {
    const step = e.shiftKey ? 40 : 8;
    glide(false);
    move(shown.x+step*((key==="arrowright")-(key==="arrowleft")),shown.y+step*((key==="arrowdown")-(key==="arrowup")));
  } else if (e.repeat) return;
  else if (key==="m") setMaterial((material+1)%3);
  else if (key==="s") setShape((shape+1)%3);
  else if (key==="p" || (key===" " && !e.target.closest("button,input"))) glide(!playing);
  else if (key==="r") reset();
  else if (key==="a") panel.open ? settings.dismiss() : settings.open();
  else if (key==="g") get("grid").click();
  else if (/^[123]$/.test(key)) selectScene(Number(key)-1);
  else return;
  e.preventDefault();
});
layout();
reset();
Promise.all(photos).then(results => {
  if (results.includes(false)) {
    root.removeAttribute("aria-busy");
    get("fallback").textContent = "A photograph could not load. Reopen Aperture to retry.";
    get("fallback").hidden = false;
    return;
  }
  const renderer = new URLSearchParams(location.search).get("renderer");
  let lastReport;
  surface = mountSurface({
    art:get("art"),canvas:get("lens"),shader,preferStandalone:"controls",
    // The JPEG scene already fills the aligned canvas under the glass.
    // Keep the composited path for video, which can contain alpha.
    overlay:!surf,
    // Keep the moving, full-screen video upload near one megapixel on
    // touch devices. DOM labels and input stay at native resolution.
    maxBackdropPixels:surf && touch.matches ? 1024*1024 : undefined,
    appearance:()=>"dark",backdropKey:()=>revision,paintBackdrop,
    webgpu: renderer!=="webgl" && renderer!=="opaque", webgl:renderer!=="opaque",
    layers:[
      {...editorLayer(lens, () => ({strength, profiles:optics, refracts:get("bend").checked})),
        adaptiveMaterial:false, needsFrame:()=>!!frame},
      ...["brand","tools"].map(id=>editorLayer(get(id),()=>({strength:.48}))),
      ...sceneLayers,playback.layer,...shapePicker.layers,...picker.layers,
      editorLayer(panel,()=>({strength:.8})),close.layer,...size.layers,...switches.flatMap(toggle=>toggle.layers),
    ],
    onState({mode, canRetry, detail, backend}) {
      // The renderer also reports successful frames during drag and playback.
      // Avoid replacing the panel text and triggering layout on every frame.
      if (lastReport && lastReport.mode===mode && lastReport.canRetry===canRetry &&
          lastReport.detail===detail && lastReport.backend===backend) return;
      lastReport = {mode,canRetry,detail,backend};
      const status = mode.split(" · ")[0];
      root.dataset.renderer = backend ?? status;
      if (backend || status==="Opaque") {
        root.removeAttribute("aria-busy");
        document.body.dataset.glInspectReady = backend ?? "Solid";
      }
      get("engine").textContent = "Glassloom 0.3  ·  "+status;
      get("engine").title = detail ?? "";
      get("retry").hidden = !canRetry;
      get("fallback").hidden = status!=="Opaque";
      get("fallback").textContent = "Opaque fallback · Glass is unavailable";
    },
  });
});
