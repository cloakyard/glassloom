// Reuse the live dock and markup from the software keyboard fixture.
const footer = main.parentNode;
// Keep the host still during the drag away from Search. The scale
// fixture also scrolls this pane by 80 pt while editing. Keep that
// programmatic scroll available so we can check clearance on both legs.
footer.parentElement.style.overflow = "hidden";
const button = document.querySelector("#find");
const span = button.querySelector("span");
const phone = innerWidth < 700;
const width = phone ? 304 : 360;
const scale = phone ? 1.25 : 2;
const left = pixels => `calc(50% - ${pixels / 2}px)`;
// Isolate changes inside the transformed host while keeping its
// layout centered. The last case restores the layout-based control.
const isolate = document.body.hasAttribute("data-isolate");
const sheet = document.createElement("style");
if (isolate) document.head.append(sheet);
const zoom = ["zoom", {transform:"none", zoom:scale, left:left(width), bottom:32/scale+"px"}];
const variants = isolate ? [
  ["combined", ""],
  ["clip", "#find{overflow:clip}"],
  ["contain", "#find{contain:paint}"],
  ["mask", "#find{clip-path:inset(0)}"],
  ["flat", "main,main *{translate:none!important;transform:none!important;scale:none!important}"],
  ["layer", "#find{transform:translateZ(0)}"],
  ["no-icon", "#find svg{display:none}"],
  ["unscaled", "#find span,#find svg{scale:none!important}"],
  ["untranslated", "main{translate:none!important}"],
  ["no-span", "#find span{display:none}"],
  ["shift-only", "main{translate:var(--gl-search-shift,none)!important} #find span,#find svg{scale:var(--gl-scale,none)!important}"],
  zoom,
] : [
  ["combined", {}],
  ["hidden-span", {}],
  ["no-transform", {transform:"none", left:left(width)}],
  ["width-only", {transform:"none", left:left(width*scale), width:width*scale+"px"}],
  ["scale-only", {transform:`scale(${scale})`, left:left(width*scale)}],
  ["translate-only", {transform:"translateX(-50%)"}],
  ["center-origin", {transform:`scale(${scale})`, transformOrigin:"bottom center", left:left(width)}],
  zoom,
  ["activate", {}],
];
if (!isolate) {
  button.addEventListener("pointerdown",e=>{
    if (e.pointerType!=="touch" || !e.isTrusted) return;
    const lift=trial.lift={max:0,frames:0};
    let ended=false;
    function end(event) {
      if (event.pointerId!==e.pointerId) return;
      ended=true;
      lift.end=event.type;
      document.removeEventListener("pointerup",end,true);
      document.removeEventListener("pointercancel",end,true);
    }
    document.addEventListener("pointerup",end,true);
    document.addEventListener("pointercancel",end,true);
    requestAnimationFrame(function draw() {
      lift.frames++;
      lift.max=Math.max(lift.max,rect(span)[2]/rect(button)[2]);
      if (ended && getComputedStyle(span).scale==="none") {
        lift.rest=rect(span);
        lift.stage=bar.stage;
      } else if (lift.frames<240) requestAnimationFrame(draw);
    });
  },{once:true});
}
let index = 0;
trial.cases = [];
function present() {
  const [name,style] = variants[index];
  footer.removeAttribute("style");
  if (isolate) sheet.textContent = typeof style==="string" ? style : "";
  if (typeof style!=="string") Object.assign(footer.style,style);
  if (name==="hidden-span") span.setAttribute("aria-hidden","true");
  else span.removeAttribute("aria-hidden");
  invalidate();
  setTimeout(function ready() {
    const live = span.hasAttribute("data-gl-live");
    if (!live && name!=="no-span") return requestAnimationFrame(ready);
    trial.cases.push({name, face:rect(button), field:rect(field), stage:bar.stage, live});
    next.textContent = "Host "+index;
  },400);
}
next.onclick = () => {
  next.textContent = "Changing";
  index++;
  present();
};
button.addEventListener("click",()=>setTimeout(()=>{
  trial.selected = sample();
  if (bar.stage==="selected") next.textContent = "Selected";
},700));
present();
