import {mountSwipeActions} from "../../ports/web/swipe.mjs";
import {mountPresentation} from "../../ports/web/presentation.mjs";
import {documentScene} from "./document-scene";

export function mountDispatch(root: HTMLElement) {
  const get = (id:string) => root.querySelector<HTMLElement>("#"+id)!;
  const rows = [...root.querySelectorAll<HTMLElement>(".gl-swipe")];
  const faces = rows.map(row => row.querySelector<HTMLButtonElement>(".message")!);
  const stamps = rows.map(row => row.querySelector<HTMLElement>(".stamp")!);
  const times = stamps.map(el => el.textContent);
  const strength = get("strength") as HTMLInputElement;
  const grip = get("grip"), read = get("read"), mirror = get("mirror");
  const sheet = mountPresentation(root.querySelector(".gl-sheet"), {
    initial:grip, grip, closeButton:get("close"), detents:[176,350,456], scroller:get("itinerary"),
    expandToEdges:true,
  });
  const reader = mountPresentation(root.querySelector(".gl-cover"), {
    initial:get("reader"), closeButton:get("back"), dismissOutside:false,
  });
  read.onclick = () => reader.open(read);
  function count() {
    const removed = rows.filter(row => row.hidden).length;
    get("count").textContent = (rows.length-removed) + " in inbox · " + removed + " archived";
    get("empty").hidden = removed !== rows.length;
  }
  function mark(i:number, state:string) {
    const stamp = stamps[i];
    stamp.dataset.state = stamp.dataset.state === state ? "" : state;
    stamp.textContent = stamp.dataset.state === "pin" ? "Pinned" : stamp.dataset.state ? "Later" : times[i];
  }
  const swipes = rows.map((row,i) => mountSwipeActions(row,{
    button:faces[i],
    onReveal() { swipes.forEach((swipe,j) => { if (i !== j) swipe.close(); }); },
    leading:[{label:() => stamps[i].dataset.state === "pin" ? "Unpin" : "Pin",color:"#176458",fullSwipe:true,
      run:() => mark(i,"pin")}],
    trailing:[
      {label:"Archive",color:"#b13d40",fullSwipe:true,run() {
        row.hidden = true;
        const next = [...rows.slice(i+1), ...rows.slice(0,i).reverse()].find(item => !item.hidden);
        (next?.querySelector<HTMLButtonElement>(".message") ?? get("reset")).focus({preventScroll:true});
        count();
        glass.invalidate();
      }},
      {label:() => stamps[i].dataset.state === "later" ? "Today" : "Later",color:"#734e91",run:() => mark(i,"later")},
    ],
    activate() {
      const subject = faces[i].getAttribute("aria-label");
      get("subject").textContent = get("headline").textContent = subject;
      get("author").textContent = "By " + row.querySelector("strong")!.textContent + " · 8 stops";
      sheet.open(faces[i]);
    },
  }));
  function direction(rtl:boolean) {
    swipes.forEach(swipe => swipe.close());
    for (const row of rows) row.dir = rtl ? "rtl" : "ltr";
    mirror.setAttribute("aria-pressed",String(rtl));
  }
  mirror.onclick = () => direction(mirror.getAttribute("aria-pressed") !== "true");
  function frost(value:number) {
    strength.valueAsNumber = value;
    strength.dispatchEvent(new Event("input"));
  }
  get("frost").onclick = () => frost(strength.valueAsNumber === 100 ? 0 : 100);
  strength.addEventListener("input", () => {
    get("frost").setAttribute("aria-pressed",String(strength.valueAsNumber === 100));
  });
  get("reset").onclick = () => {
    direction(false);
    rows.forEach((row,i) => { row.hidden = false; mark(i,""); });
    count();
    frost(0);
    faces[0].focus();
  };
  count();
  root.hidden = false;
  const glass = documentScene(root);
  frost(0);
  faces[0].focus({preventScroll:true});
  window.addEventListener("pagehide", event => {
    if (event.persisted) return;
    reader.destroy();
    sheet.destroy();
    swipes.forEach(swipe => swipe.destroy());
  });
}
