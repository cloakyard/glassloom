// The host paints the artwork it owns. Native page scrolling moves it
// beneath the same controls without changing the document's appearance.
import {mountSurface,editorLayer,setAdaptiveMaterial} from "../../../ports/web/surface.mjs";
import {mountGlassButton} from "../../../ports/web/button.mjs";
import {mountPicker} from "../../../ports/web/picker.mjs";
import {mountSwitch} from "../../../ports/web/switch.mjs";
import shader from "../../../shaders/glass.wgsl?raw";
import river from "../../../crates/glassloom/examples/fieldwork/river.jpg?url";
import coast from "../../../crates/glassloom/examples/fieldwork/coast.jpg?url";

const get = id => document.getElementById(id);
const art = get("art"), hud = get("hud"), auto = get("automatic"), next = get("next");
const scenes = [
  ["Blue hour",river,"#07143372"],
  ["Morning light",river,"#fffaf1e0"],
  ["Whitewater",coast,"#00151ec9"],
  ["Sea mist",coast,"#e0f4f6cd"],
];
const images = new Map();
for (const [title,url] of scenes) {
  const section = document.createElement("section"), name = document.createElement("h1");
  name.textContent = title;
  section.append(name);
  art.parentElement.append(section);
  if (!images.has(url)) {
    const image = new Image();
    image.src = url;
    images.set(url,image);
  }
}

let surface, strength = .5;
const invalidate = () => surface?.invalidate();
const toggle = mountSwitch(auto,{invalidate});
const jump = mountGlassButton(next,{invalidate,navigation:true});
const picker = mountPicker(get("finishes"),index => {
  picker.update(index);
  strength = index/2;
  invalidate();
},{dock:{invalidate},plateInset:0,selectionOutset:0});
picker.update(1);
const reduce = matchMedia("(prefers-reduced-motion: reduce)");
const offset = () => scrollY / Math.max(1,art.clientHeight);
next.onclick = () => {
  const index = (Math.round(offset()) + 1) % scenes.length;
  scrollTo({top:index*art.clientHeight,behavior:reduce.matches?"instant":"smooth"});
};
const apply = () => setAdaptiveMaterial(auto.checked);
auto.onchange = apply;
apply();

function paintBackdrop(canvas) {
  const context = canvas.getContext("2d");
  const {width:w,height:h} = canvas, scale = w/canvas.clientWidth;
  const margin = Math.max(21*scale,Math.min(w,h)*.068);
  const t = offset();
  for (const [i,[title,url,tint]] of scenes.entries()) {
    const y = Math.round(h*(i-t));
    if (y>=h || y<=-h) continue;
    const image = images.get(url);
    const ratio = Math.max(w/image.width,h/image.height);
    const sw = w/ratio, sh = h/ratio;
    context.drawImage(image,(image.width-sw)/2,(image.height-sh)/2,sw,sh,0,y,w,h);
    context.fillStyle = tint;
    context.fillRect(0,y,w,h);
    context.fillStyle = i%2 ? "#102438" : "white";
    const font = pixels => { context.font = "600 "+pixels+"px system-ui"; };
    font(13*scale);
    context.fillText("GLASSLOOM   /   0.3",margin,y+margin+13*scale);
    context.textAlign = "right";
    context.fillText("0"+(i+1)+"   —   04",w-margin,y+margin+13*scale);
    context.textAlign = "left";
    if (h/scale > 460) {
      const size = Math.min(h*.089,w*.105,88*scale);
      font(size);
      context.fillText(title,margin,y+margin+size+26*scale,w-margin*2);
    }
    font(15*scale);
    context.fillText(i===3 ? "Use the arrow to return to Blue hour" : "Scroll to change the light",margin,y+h-margin,w-margin*2);
  }
}

Promise.all([...images.values()].map(image=>image.decode())).then(()=>{
  surface = mountSurface({
    art,canvas:get("glass"),shader,preferStandalone:"controls",scrollSource:window,
    appearance:()=>"dark",paintBackdrop,backdropKey:offset,maxBackdropPixels:2500000,
    webgpu:new URLSearchParams(location.search).get("renderer")!=="webgl",
    layers:[editorLayer(hud,()=>({strength})),jump.layer,...picker.layers,...toggle.layers],
    onState({backend,mode}) {
      const tone = hud.dataset.glTone;
      const label = backend ? (tone ? tone==="light"?"Light glass":"Dark glass" : "Fixed dark glass") : mode;
      if (get("tone").textContent!==label) get("tone").textContent = label;
      const last = Math.round(offset())===scenes.length-1;
      if (next.hasAttribute("data-first")!==last) {
        next.toggleAttribute("data-first",last);
        next.setAttribute("aria-label",last ? "First background" : "Next background");
      }
      if (document.body.dataset.renderer!==(backend ?? mode)) document.body.dataset.renderer = backend ?? mode;
    },
  });
});
