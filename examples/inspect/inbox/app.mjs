import {editorLayer,loadShader,mountGlassButton,mountSurface,mountSwipeActions} from "./glassloom/index.mjs";

const panel = document.querySelector("section"), status = document.querySelector("output");
const reset = document.querySelector("#reset");
const hint = "Swipe left or press → to reveal actions.";
const choices = {
  later:["Later","Later","#0765bc"],
  remind:["Remind Me","Reminder","#653eba"],
  flag:["Flag","Flagged","#b44805"],
};
const rows = [];
function message(id,sender,subject,time,colors,actionWidth,keys) {
  const root = document.createElement("div");
  root.className = "gl-swipe";
  root.dataset.glInspect = id+".row";
  root.innerHTML = '<button class="message" type="button"><span aria-hidden="true" class="avatar"></span>'+
    '<strong></strong><time></time><span class="state" hidden></span><span class="subject"></span></button>';
  panel.append(root);
  const button = root.firstElementChild, mark = root.querySelector(".state"), stamp = root.querySelector("time");
  button.dataset.glInspect = id;
  button.setAttribute("aria-keyshortcuts","ArrowRight");
  const avatar = button.firstElementChild;
  avatar.style.setProperty("--from",colors[0]);
  avatar.style.setProperty("--to",colors[1]);
  avatar.textContent = sender.split(" ").map(word=>word[0]).join("");
  button.querySelector("strong").textContent = sender;
  button.querySelector(".subject").textContent = subject;
  stamp.textContent = time;
  const badges = keys.map(key=>{
    const badge = mark.cloneNode();
    badge.dataset.glInspect = id+"."+key+"-set";
    badge.textContent = choices[key][1];
    return badge;
  });
  mark.replaceWith(...badges);
  const row = mountSwipeActions(root,{button,actionWidth,
    activate() {
      const read = button.getAttribute("aria-pressed")!=="true";
      button.setAttribute("aria-pressed",String(read));
      status.textContent = sender+(read ? " marked read." : " marked unread.");
    },
    trailing:keys.map((key,index)=>{
      const [label,badge,color] = choices[key];
      return {label,color,run() {
        stamp.hidden = true;
        badges.forEach((node,i)=>{ node.hidden = i!==index; });
        status.textContent = sender+" · "+badge;
      }};
    }),
    onReveal() {
      // The controller remounts real action buttons when the tray becomes interactive.
      for (const [i,action] of [...tray.children].entries()) action.dataset.glInspect = id+"."+keys[i];
    },
  });
  const tray = root.querySelector(".gl-swipe-actions");
  tray.dataset.glInspect = id+".tray";
  rows.push(()=>{
    row.close();
    button.setAttribute("aria-pressed","false");
    for (const badge of badges) badge.hidden = true;
    stamp.hidden = false;
  });
}
message("maya","Maya Lane","Photos from the coast","9:41",["#1b8a9b","#065673"],75.5,["later"]);
message("nico","Nico Kim","Saturday ferry tickets","9:12",["#8171d9","#4d38a0"],111.75,["remind"]);
message("iris","Iris Bell","The new trail map","8:56",["#d06b52","#973554"],70.375,["later","flag"]);
function clear() {
  for (const restore of rows) restore();
  status.textContent = hint;
}
clear();
reset.onclick = clear;
const glass = mountGlassButton(reset,{invalidate:()=>surface.invalidate()});
const surface = mountSurface({
  art:document.querySelector("#art"),canvas:document.querySelector("#lens"),shader:loadShader,
  layers:[editorLayer(panel,()=>({continuous:true,strength:.52})),glass.layer],
  preferStandalone:"controls",backdropKey:()=>1,
  paintBackdrop(canvas,dark) {
    const ctx = canvas.getContext("2d");
    ctx.setTransform(canvas.width/390,0,0,canvas.height/520,0,0);
    const sky = ctx.createLinearGradient(0,0,155,520);
    sky.addColorStop(0,dark ? "#111e3c" : "#c2e4ff");
    sky.addColorStop(1,dark ? "#34507a" : "#fff1dc");
    ctx.fillStyle = sky;
    ctx.fillRect(0,0,390,520);
    ctx.fillStyle = dark ? "#763b66" : "#ffa686";
    ctx.beginPath();
    ctx.arc(335,211,97,0,Math.PI*2);
    ctx.fill();
    ctx.fillStyle = dark ? "#244367" : "#80c6dc";
    ctx.fill(new Path2D("M0 144 Q75 129 195 254 T390 277 V520 H0Z"));
    ctx.fillStyle = dark ? "#0b334b" : "#a6ddd9";
    ctx.fill(new Path2D("M0 308 Q158 272 270 368 T390 368 V520 H0Z"));
  },
  onState({backend,mode}) {
    if (backend || mode.startsWith("Opaque")) document.body.dataset.glInspectReady=backend || "Solid";
  }
});
