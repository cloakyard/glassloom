// Reuse the live dock and markup from the software keyboard fixture.
const footer = main.parentNode;
const button = document.querySelector("#find");
const span = button.querySelector("span");
const phone = innerWidth < 700;
const width = phone ? 304 : 360;
const scale = phone ? 1.25 : 2;
const left = pixels => `calc(50% - ${pixels / 2}px)`;
const variants = [
  ["combined", {}],
  ["hidden-span", {}],
  ["no-transform", {transform:"none", left:left(width)}],
  ["width-only", {transform:"none", left:left(width*scale), width:width*scale+"px"}],
  ["scale-only", {transform:`scale(${scale})`, left:left(width*scale)}],
  ["translate-only", {transform:"translateX(-50%)"}],
  ["center-origin", {transform:`scale(${scale})`, transformOrigin:"bottom center", left:left(width)}],
  ["zoom", {transform:"none", zoom:scale, left:left(width), bottom:32/scale+"px"}]
];
let index = 0;
trial.cases = [];
function present() {
  const [name,style] = variants[index];
  footer.removeAttribute("style");
  Object.assign(footer.style,style);
  if (name==="hidden-span") span.setAttribute("aria-hidden","true");
  else span.removeAttribute("aria-hidden");
  invalidate();
  setTimeout(function ready() {
    const live = span.hasAttribute("data-gl-live");
    if (!live) return requestAnimationFrame(ready);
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
