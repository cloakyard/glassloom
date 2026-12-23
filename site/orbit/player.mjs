import {mountTabDock} from "./glassloom/navigation.mjs";
import {mountTouchSlider} from "./glassloom/slider.mjs";
import {mountGlass,mountSleeve,thumbMotion} from "./glass.mjs";

const get = id => document.getElementById(id);
const paths = {
  wave:"M2 10v4 M6 6v12 M10 2v20 M14 7v10 M18 4v16 M22 10v4",
  layers:"m2 8 10-5 10 5-10 5z M2 12l10 5 10-5 M2 16l10 5 10-5",
  chevron:"m5 9 7 7 7-7",
  sun:"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 1v2 M12 21v2 M1 12h2 M21 12h2 M4.2 4.2l1.5 1.5 M18.3 18.3l1.5 1.5 M4.2 19.8l1.5-1.5 M18.3 5.7l1.5-1.5",
  moon:"M20.6 14.2A9.1 9.1 0 0 1 9.8 3.4 9.1 9.1 0 1 0 20.6 14.2Z",
  heart:"M12 21C10.6 20 2 14.4 2 8.1 2 2.7 8.9 1 12 6 15.1 1 22 2.7 22 8.1 22 14.4 13.4 20 12 21Z",
  queue:"M3 5h18 M3 10h18 M3 15h9 M3 20h9 M16.5 14.5l5 3-5 3Z",
  repeat:"M18 3l3 3-3 3M21 6H8a5 5 0 0 0-5 5v2 M6 21l-3-3 3-3 M3 18h13a5 5 0 0 0 5-5v-2",
  shuffle:"M3 6h2c6 0 8 12 14 12h2m-3-3 3 3-3 3 M3 18h2q2 0 4.5-3 M14.5 9Q17 6 19 6h2m-3-3 3 3-3 3",
  play:"M5 4.5Q5 1 8.2 2.9L21 10.5q2.6 1.5 0 3L8.2 21.1Q5 23 5 19.5Z",
  pause:"M4 4q0-2 2-2h2q2 0 2 2v16q0 2-2 2H6q-2 0-2-2Z M14 4q0-2 2-2h2q2 0 2 2v16q0 2-2 2h-2q-2 0-2-2Z",
  forward:"M1 5q0-2 1.8-.8L12 10V5q0-2 1.8-.8L23 10.7q1.3 1.3 0 2.6l-9.2 6.5Q12 21 12 19v-5l-9.2 5.8Q1 21 1 19Z",
};
paths.back = paths.forward;
function icon(node,key) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 24 24");
  svg.setAttribute("aria-hidden","true");
  const shape = document.createElementNS(svg.namespaceURI,"path");
  const fill = ["play","pause","back","forward"].includes(key);
  shape.setAttribute("d",paths[key]);
  shape.setAttribute("fill",fill ? "currentColor" : "none");
  if (!fill) shape.setAttribute("stroke","currentColor");
  shape.setAttribute("stroke-linecap","round");
  shape.setAttribute("stroke-linejoin","round");
  svg.setAttribute("stroke-width",key==="wave" ? 2.4 : 1.9);
  if (key==="back") shape.setAttribute("transform","translate(24) scale(-1 1)");
  svg.append(shape);
  node.querySelector("svg")?.remove();
  node.prepend(svg);
}
for (const el of document.querySelectorAll("[data-icon]")) icon(el,el.dataset.icon);

const tracks = [
  {name:"First Light",artist:"June Vale",file:"light",seconds:44,scene:1,cover:"camp",position:"0% 0%"},
  {name:"Blue Hour",artist:"June Vale",file:"hour",seconds:40,scene:3,cover:"camp",position:"100% 0%"},
  {name:"Canopy",artist:"The Quiet Sea",file:"canopy",seconds:28,scene:2,cover:"woodland",position:"0% 0%"},
];
const root = document.documentElement, audio = get("audio"), seek = get("seek");
for (const name of ["camp","woodland"]) root.style.setProperty("--"+name,"url("+orbitFiles.media[name]+")");
const time = value => Math.floor(value/60)+":"+String(Math.floor(value%60)).padStart(2,"0");
const pressed = node => node.getAttribute("aria-pressed")==="true";
const favorites = new Set(), history = [];
let index = 0, surface, dragging = false, request = 0;
const dock = mountTabDock(get("dock"),{
  adaptive:{container:document.querySelector("main"),invalidate:()=>surface?.invalidate()},
  onChange:showPanel,
});
surface = mountGlass(dock,()=>tracks[index].scene);
const center = mountSleeve(surface.invalidate);
const panel = get("player"), motion = matchMedia("(prefers-reduced-motion: reduce)");
let height = panel.getBoundingClientRect().height, resizing, entering;
new ResizeObserver(([entry])=>{
  height = entry.borderBoxSize[0].blockSize;
}).observe(panel);
function stopSwap() {
  resizing?.cancel();
  entering?.cancel();
  resizing = entering = null;
}
motion.addEventListener("change",stopSwap);
window.addEventListener("resize",stopSwap);
function showPanel(tab) {
  center();
  // Retarget an interrupted change at the height on screen. ResizeObserver
  // keeps the glass surface in sync while the browser animates the bounds.
  const from = resizing ? panel.getBoundingClientRect().height : height;
  stopSwap();
  panel.scrollTop = 0;
  get("mini").hidden = tab === "listen";
  if (!motion.matches) {
    const to = panel.getBoundingClientRect().height;
    if (Math.abs(from-to)>.5 && CSS.supports("animation-timing-function","linear(0,1)")) {
      resizing = panel.animate([{height:from+"px"},{height:to+"px"}],{
        duration:440,easing:getComputedStyle(root).getPropertyValue("--response").trim(),
      });
      resizing.onfinish = () => { resizing = null; surface.invalidate(); };
    }
    const content = get(get(tab).getAttribute("aria-controls"));
    entering = content.animate([{opacity:.12,transform:"translateY(5px)"},{opacity:1,transform:"none"}],
      {duration:200,easing:"ease-out"});
  }
  surface.invalidate();
}
function returnToPlayer() {
  dock.update({selection:"listen"});
  showPanel("listen");
  get("listen").focus({preventScroll:true,focusVisible:false});
}
get("return").onclick = returnToPlayer;
get("theme").onclick = () => {
  const light = root.dataset.theme === "dark";
  root.dataset.theme = light ? "light" : "dark";
  get("theme").setAttribute("aria-label",light ? "Use dark appearance" : "Use light appearance");
  icon(get("theme-face"),light ? "moon" : "sun");
  surface.invalidate();
};

function cover(el,track) {
  el.style.backgroundImage = "var(--"+track.cover+")";
  el.style.backgroundPosition = track.position;
  el.style.backgroundSize = track.cover === "camp" ? "200% 100%" : "200% 200%";
}
function lists() {
  for (const key of ["queuePanel","savedPanel"]) {
    const list = get(key).querySelector("ul");
    if (!list.children.length) tracks.forEach((track,i) => {
      const li = document.createElement("li");
      const row = document.createElement("button");
      row.className = "row";
      const image = document.createElement("span");
      image.className = "thumb";
      cover(image,track);
      const label = document.createElement("span"), by = document.createElement("small");
      by.textContent = track.artist;
      label.append(track.name,by);
      const length = document.createElement("time");
      length.textContent = time(track.seconds);
      row.append(image,label,length);
      row.onclick = () => { select(i,true); returnToPlayer(); };
      li.append(row);
      list.append(li);
    });
    [...list.children].forEach((li,i)=>{
      li.hidden = key==="savedPanel" && !favorites.has(i);
      li.firstChild.setAttribute("aria-current",String(index===i));
    });
  }
  get("heart").setAttribute("aria-pressed",String(favorites.has(index)));
  get("empty").hidden = favorites.size !== 0;
}
get("heart").onclick = () => {
  if (favorites.has(index)) favorites.delete(index);
  else favorites.add(index);
  lists();
};
for (const id of ["repeat","shuffle"]) {
  const el = get(id);
  el.onclick = () => {
    el.setAttribute("aria-pressed",String(!pressed(el)));
    if (id === "repeat") audio.loop = pressed(el);
  };
}

function progress(value) {
  const max = Number(seek.max);
  value = Math.max(0,Math.min(max,value));
  // The track spans the full control. Keep the thumb's center one
  // half-width inside each end, even when the player resizes.
  const fraction = value/max;
  get("rail").style.setProperty("--progress","calc("+100*fraction+"% + "+(1-2*fraction)*thumb.inset+"px)");
  if (get("thumb").hasAttribute("data-lift")) surface.invalidate();
  get("elapsed").textContent = time(value);
  get("remaining").textContent = "−"+time(max-value);
  seek.setAttribute("aria-valuetext",time(value)+" of "+time(max));
}
const thumb = thumbMotion(surface.invalidate);
let contactStart;
seek.addEventListener("pointerdown",event=>{
  if (!event.isPrimary || event.button!==0) return;
  contactStart = performance.now();
  seek.focus({focusVisible:false,preventScroll:true});
});
const slider = mountTouchSlider(seek,{
  inset:thumb.inset,gripRadius:16,mouse:true,previewOnPress:true,
  onBegin(type) { dragging = true; thumb.press(type,contactStart); },
  onEnd() { dragging = false; thumb.release(); },
  onCancel() {
    thumb.cancel();
    seek.valueAsNumber = audio.currentTime;
    progress(audio.currentTime);
  },
});
// A grip leaves the value unchanged, so there may be no input event until
// the first drag. Seed travel after any bare-track preview has been applied.
seek.addEventListener("pointerdown",event=>{
  if (event.isPrimary && event.button===0 && dragging) thumb.move(seek.valueAsNumber/Number(seek.max));
});
seek.oninput = () => {
  thumb.move(seek.valueAsNumber/Number(seek.max));
  progress(seek.valueAsNumber);
};
seek.onchange = () => { audio.currentTime = seek.valueAsNumber; };
audio.ontimeupdate = () => {
  if (!dragging) {
    seek.valueAsNumber = audio.currentTime;
    progress(audio.currentTime);
  }
};
function transport() {
  const playing = !audio.paused;
  document.body.toggleAttribute("data-playing",playing);
  for (const button of document.querySelectorAll(".play")) {
    button.setAttribute("aria-label",playing ? "Pause" : "Play");
    icon(button,playing ? "pause" : "play");
  }
}
function failed() {
  get("message").textContent = "Playback unavailable. Try opening Orbit in a browser with MP3 support.";
  get("message").hidden = false;
}
function play() {
  const ticket = ++request;
  get("message").hidden = true;
  audio.play().catch(error=>{
    if (ticket === request && error.name !== "AbortError") failed();
  });
}
function select(i,playing,remember = true) {
  ++request;
  if (remember && index!==i) {
    history.push(index);
    if (history.length>40) history.shift();
  }
  index = i;
  const track = tracks[i];
  slider.cancel();
  thumb.cancel();
  dragging = false;
  audio.src = orbitFiles.media[track.file];
  seek.max = track.seconds;
  slider.setValue(0);
  progress(0);
  get("song").textContent = get("current").textContent = track.name;
  get("artist").textContent = track.artist;
  document.querySelector(".cover").setAttribute("aria-label",track.name+" album sleeve");
  for (const node of document.querySelectorAll("#sleeve .cover,#mini .thumb")) cover(node,track);
  lists();
  surface.invalidate();
  if (playing) play();
  else transport();
}
function next() {
  const delta = pressed(get("shuffle")) ? 1+Math.floor(Math.random()*(tracks.length-1)) : 1;
  select((index+delta)%tracks.length,!audio.paused || audio.ended);
}
get("next").onclick = next;
get("previous").onclick = () => select(history.pop() ?? (index+tracks.length-1)%tracks.length,!audio.paused,false);
audio.onplay = audio.onpause = transport;
audio.onended = next;
audio.onerror = failed;
for (const button of document.querySelectorAll(".play")) button.onclick = () => {
  if (audio.paused) play();
  else { ++request; audio.pause(); }
};
select(0,false);
