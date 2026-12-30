import {mountMenuExtra, toolbarDefault} from "../../ports/web/extra.mjs";
import {documentScene} from "./document-scene";

const capture = [["photo","Take Photo"],["scan","Scan Document"],["sketch","Add Sketch"]] as const;
type Source = Partial<Record<(typeof capture)[number][0], () => void>>;

// The same two generated sample pages as the desktop fixture.
function paint(canvas: HTMLCanvasElement, sketch: boolean) {
  const ctx = canvas.getContext("2d")!;
  const bitmap = ctx.createImageData(640,384);
  for (let y=0; y<384; y++) for (let x=0; x<640; x++) {
    let color;
    if (sketch) {
      const angle = Math.atan2(y-191,x-318);
      const r = Math.hypot((x-318)*.6,y-191)+19*Math.sin(3*angle)+7*Math.cos(6*angle);
      color = r>=20 && r<154 && r%15<3 ? 0x136f6a : Math.hypot(x-433,y-166)<24 ? 0xe87540 : 0xe4f2eb;
    } else if (x>=48 && x<592 && y>=46 && y<54) color = 0xcb6235;
    else if (x>=48 && x<264 && y>=84 && y<112) color = 0x253f56;
    else if (x>=420 && x<592 && y>=84 && y<284) color = y>152+(x-420)/3 ? 0x286d74 : y>115+(592-x)/3 ? 0x6ab5b2 : 0xffc17c;
    else if (x>=48 && x<384 && y>=145 && y<292 && y%26<7 && (Math.floor(y/26)%3!==1 || x<282)) color = 0x75858b;
    else color = x>=48 && x<148 && y>=320 && y<334 ? 0xcb6235 : 0xfff7e7;
    const i = (y*640+x)*4;
    bitmap.data[i] = color>>16;
    bitmap.data[i+1] = color>>8 & 255;
    bitmap.data[i+2] = color & 255;
    bitmap.data[i+3] = 255;
  }
  ctx.putImageData(bitmap,0,0);
}

export function mountLightbox(root:HTMLElement) {
  const get = (id:string) => root.querySelector<HTMLElement>("#"+id)!;
  const devices = [...root.querySelectorAll<HTMLButtonElement>("#devices button")];
  const page = get("page") as HTMLCanvasElement;
  let device = 0, layout = 0, count = 0;
  function show(index:number) {
    get("blank").hidden = index >= 0;
    get("photo").hidden = index !== 0;
    page.hidden = index <= 0;
    if (index > 0) paint(page,index === 2);
    const title = ["Delta survey","Field record","Contour study"][index] ?? "No image";
    get("caption").textContent = title;
    page.setAttribute("aria-label",title);
    count = index < 0 ? 0 : count+1;
    get("total").textContent = String(count);
  }
  const photo = () => show(0);
  const sources: Source[] = [{scan:() => show(1)},{photo,sketch:() => show(2)},{},{photo}];
  // A source can change while Capture is open or when the opener regains focus.
  // Keep the provider live for both the menu and the panel.
  const provider = () => sources[device];
  const group = {id:"devices",items:capture.map(([id,label]) => ({
    id,label,enabled:() => typeof provider()?.[id] === "function",
    run:() => provider()?.[id]?.(),
  }))};
  const extra = mountMenuExtra(root,{bar:get("extra"),label:"Capture",groups:[group],
    dialog:get("panel"),initial:get("next")});
  extra.opener.setAttribute("data-gl-lens","");
  const sidebar = toolbarDefault(get("sidebar"),{leading:get("leading"),trailing:get("trailing")});
  const clear = document.createElement("button");
  clear.textContent = "Clear";
  clear.onclick = () => { show(-1); extra.opener.focus(); };
  function select(i:number) {
    const previous = device;
    device = i%devices.length;
    if (previous!==device) extra.invalidateCommands();
    devices.forEach((button,j) => button.setAttribute("aria-pressed",String(j === device)));
    get("active").textContent = get("device").textContent = devices[device].textContent;
    get("available").textContent = group.items.filter(action => action.enabled()).map(action => action.label).join(" · ") || "No device available";
  }
  function place() {
    sidebar.place(["leading","trailing","hidden","replace"][layout],clear);
    get("placement").textContent = ["Standard","Moved","Hidden","Replaced"][layout];
    glass.invalidate();
  }
  function toggle(id:string, target:string) {
    get(id).onclick = () => {
      get(target).hidden = !get(target).hidden;
      get(id).setAttribute("aria-pressed",String(!get(target).hidden));
      extra.opener.focus();
    };
  }
  toggle("sidebar","sources");
  toggle("inspector","details");
  devices.forEach((button,i) => button.onclick = () => { select(i); extra.opener.focus(); });
  get("layout").onclick = () => { layout = (layout+1)%4; place(); extra.opener.focus(); };
  get("style").onclick = () => {
    extra.setPanel(!extra.panel);
    get("style").textContent = extra.panel ? "Use menu" : "Use panel";
    extra.opener.focus();
  };
  get("next").onclick = () => select(device+1);
  get("done").onclick = () => (get("panel") as HTMLDialogElement).close();
  root.addEventListener("keydown",e => {
    if (extra.expanded || e.defaultPrevented || e.isComposing || e.repeat || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    switch (e.key) {
      case "a": extra.activate(); break;
      case "d": select(device+1); break;
      case "v": get("style").click(); break;
      case "l": get("layout").click(); break;
      default: return;
    }
    e.preventDefault();
  });
  root.hidden = false;
  const glass = documentScene(root);
  show(-1);
  select(0);
  place();
  extra.opener.focus({preventScroll:true});
  window.addEventListener("pagehide",e => {
    if (!e.persisted) { extra.destroy(); sidebar.destroy(); }
  });
}
