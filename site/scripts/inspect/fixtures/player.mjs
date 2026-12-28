// A development-only consumer. All controls share a single real surface.
// Count control requests separately from paints at the sampled checkpoints.
import {editorLayer,loadShader,mountGlassButton,mountMediaSlider,mountSurface,mountSwitch} from "./glassloom/index.mjs";

const get = id => document.getElementById(id);
const position = get("position"), repeat = get("repeat"), play = get("play");
let invalidations = 0, dirty = false, interactive = false, backdrop, painted;
function invalidate() {
  invalidations++;
  dirty = true;
  // Manual sessions need live paints between commands. Deterministic
  // replay flushes explicitly at each virtual clock tick.
  if (interactive) window.player.flush();
}
const events = {input:0,change:0,click:0,cancel:0,grips:0,releases:0};
const slider = mountMediaSlider(position,{width:37,height:24,invalidate,
  onBegin() { events.grips++; }, onEnd() { events.releases++; }});
const toggle = mountSwitch(repeat,{invalidate});
const button = mountGlassButton(play,{invalidate});
const output = document.querySelector("output");
position.oninput = () => { output.value = position.value+"%"; };
for (const field of [position,repeat,play]) {
  for (const type of ["input","change","click","pointercancel"])
    field.addEventListener(type,() => events[type === "pointercancel" ? "cancel" : type]++);
}

// Track material actually requested for this draw, including the inactive
// layers that disappear once the resting cap takes ownership again.
let materials = {};
function observe(name, layer) {
  return {...layer,material(box,...args) {
    const result = layer.material(box,...args);
    materials[name] = {center:box.x+box.width/2,centerY:box.y+box.height/2,width:box.width,height:box.height,lift:result.lift,role:result.role,
      magnification:result.magnification,opacity:result.lensOpacity};
    return result;
  }};
}
const plate = editorLayer(document.querySelector("section"),() => {
  materials = {};
  return {continuous:true,strength:.45};
});
const surface = mountSurface({
  art:get("art"), canvas:get("lens"), shader:loadShader,
  layers:[plate,slider.layers[0],observe("position",slider.layers[1]),toggle.layers[0],
    observe("repeat",toggle.layers[1]),observe("play",button.layer)],
  // The matrix keeps each procedural image fixed through a replay.
  // Unset in regular player runs, preserving the unkeyed painter.
  backdropKey:()=>backdrop,
  paintBackdrop(canvas,dark) {
    const ctx = canvas.getContext("2d"), {width:w,height:h} = canvas;
    if (backdrop) dark = backdrop==="dark";
    const gradient = ctx.createLinearGradient(0,0,w,h);
    gradient.addColorStop(0,dark ? "#092641" : "#6baad5");
    gradient.addColorStop(.58,dark ? "#215567" : "#a2dedd");
    gradient.addColorStop(1,dark ? "#654a73" : "#f4cda5");
    ctx.fillStyle = gradient;
    ctx.fillRect(0,0,w,h);
    for (let i=0;i<3;i++) {
      ctx.beginPath();
      ctx.moveTo(0,h*(.38+i*.12));
      ctx.bezierCurveTo(.35*w,h*(.7+i*.12),.58*w,h*(.19+i*.12),w,h*(.48+i*.12));
      ctx.lineTo(w,h); ctx.lineTo(0,h); ctx.fillStyle = dark ? "#14224462" : "#1565a544";
      ctx.fill();
    }
    if (backdrop==="detail") {
      // A high-frequency pattern traverses each moving control. The same
      // CSS appearance is used for all three backgrounds in a matrix.
      const pitch = w/32;
      for (let y=0,row=0;y<h;y+=pitch,row++) {
        for (let x=-pitch;x<w;x+=pitch*2) {
          ctx.fillStyle = row%2 ? "#17294ad8" : "#782f5cc8";
          ctx.fillRect(x+row%2*pitch,y,pitch,pitch);
        }
      }
    }
    painted = backdrop;
  },
  onState({mode}) { document.querySelector("p[role=status]").textContent = mode; }
});

window.player = {
  interactive() { interactive = true; this.flush(); },
  async background(name) {
    if (!["light","dark","detail"].includes(name)) return false;
    backdrop = name;
    surface.invalidate();
    await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
    return painted===name;
  },
  get invalidations() { return invalidations; },
  get materials() { return materials; },
  events,
  flush() {
    if (dirty) surface.invalidate();
    dirty = false;
  }
};
