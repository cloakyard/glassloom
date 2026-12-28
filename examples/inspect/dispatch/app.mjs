// A synthetic consumer. The inspector serves only this fixture and the local
// package, replacing ./glassloom/ with its versioned path for each build.
import {editorLayer,loadShader,mountGlassButton,mountSurface} from "./glassloom/index.mjs";

const get = id => document.getElementById(id);
const save = get("save"), toggle = get("test"), cover = get("cover");
const invalidate = () => surface.invalidate();
const button = target => mountGlassButton(target,{invalidate,pointerScale:1.04}).layer;
const surface = mountSurface({
  art:get("art"),canvas:get("lens"),shader:loadShader,preferStandalone:"controls",
  layers:[editorLayer(document.querySelector("section"),()=>({continuous:true,strength:.48})),
    button(toggle),button(save)],
  backdropKey:()=>1,
  paintBackdrop(canvas,dark) {
    const ctx = canvas.getContext("2d");
    ctx.setTransform(canvas.width/390,0,0,canvas.height/520,0,0);
    const sea = ctx.createLinearGradient(0,0,390,520);
    sea.addColorStop(0,dark ? "#07375b" : "#70becf");
    sea.addColorStop(1,dark ? "#19627b" : "#a8e3e3");
    ctx.fillStyle = sea;
    ctx.fillRect(0,0,390,520);
    const shore = new Path2D("M-20 -20H260C205 44 317 70 216 124S43 228 193 278S410 386 399 540H-20Z");
    ctx.lineWidth=12;
    ctx.strokeStyle=dark ? "#518187" : "#cef0e6";
    ctx.stroke(shore);
    ctx.fillStyle=dark ? "#244b40" : "#b7d7a4";
    ctx.fill(shore);
    ctx.save();
    ctx.clip(shore);
    ctx.lineWidth=1;
    ctx.strokeStyle=dark ? "#bfe1bd28" : "#49755a3b";
    for (let i=0;i<14;i++) {
      ctx.translate(-14,8);
      ctx.stroke(shore);
    }
    ctx.restore();
    ctx.lineWidth=6;
    ctx.lineCap="round";
    ctx.strokeStyle=dark ? "#ffb46e" : "#1265d2";
    ctx.stroke(new Path2D("M171 76Q205 113 136 124C45 140 58 196 104 231S108 285 218 316"));
    for (const [x,y] of [[171,76],[218,316]]) {
      ctx.beginPath();
      ctx.arc(x,y,9,0,Math.PI*2);
      ctx.fillStyle="white";
      ctx.fill();
      ctx.stroke();
    }
  },
  onState({backend,mode}) {
    if (backend || mode.startsWith("Opaque")) document.body.dataset.glInspectReady=backend || "Solid";
  }
});

toggle.onclick = () => {
  cover.hidden = !cover.hidden;
  toggle.setAttribute("aria-pressed",String(!cover.hidden));
  toggle.firstElementChild.textContent = cover.hidden ? "Simulate blocker" : "Remove blocker";
  invalidate();
};
save.onclick = () => {
  const saved = save.getAttribute("aria-pressed")!=="true";
  save.setAttribute("aria-pressed",String(saved));
  save.firstElementChild.textContent = saved ? "Saved" : "Save route";
};
