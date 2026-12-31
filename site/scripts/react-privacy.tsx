// Simulate an app that retains the last source during a document transition.
import {StrictMode, useRef, useState} from "react";
import {createRoot} from "react-dom/client";
import {useEditorGlass} from "./glassloom/react-glass.mjs";

function source() {
  return {backdropKey:() => 1, paintBackdrop(canvas: HTMLCanvasElement, dark: boolean) {
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = dark ? "black" : "white";
    ctx.fillRect(0,0,canvas.width,canvas.height);
    document.body.dataset.paints = String(Number(document.body.dataset.paints ?? 0)+1);
  }};
}
function Host() {
  const [backdrop,replace] = useState(source);
  const [visible,toggle] = useState(true);
  const [count,refresh] = useState(0);
  const [live,enable] = useState(false);
  const [revision,swap] = useState(0);
  const [small,limit] = useState(false);
  const [margin,setMargin] = useState<number>();
  const [paused,pause] = useState(false);
  const [automatic,adapt] = useState(false);
  const [color,setColor] = useState("wheat");
  const [timeout,setTimeoutMs] = useState<number>();
  const art = useRef<HTMLCanvasElement>(null), canvas = useRef<HTMLCanvasElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  const glass = useEditorGlass({art,canvas,backdrop,layers:[panel],scrollSource:panel,
    adaptiveForeground:automatic && [label],foregroundTimeoutMs:3000,
    maxBackdropPixels:small ? 4096 : 16384, suspended:paused, viewportMargin:margin,
    eager:true,startupTimeoutMs:timeout,opaque:!live,appearance:"dark",onState:({canRetry}) => {
      document.body.dataset.canRetry = String(canRetry);
      document.body.dataset.frames = String(Number(document.body.dataset.frames ?? 0)+1);
    }});
  const size = {width:512,height:512};
  return <>
    <div>
      <button onClick={() => refresh(n => n+1)}>Refresh {count}</button>
      <button onClick={() => toggle(!visible)}>Toggle</button>
      <button onClick={() => { glass.revoke(); refresh(n => n+1); }}>Revoke</button>
      <button onClick={() => replace(source())}>Replace</button>
      <button onClick={() => enable(true)}>Enable</button>
      <button onClick={() => swap(n => n+1)}>Swap</button>
      <button onClick={() => limit(!small)}>Budget</button>
      <button onClick={glass.invalidateLayout}>Layout</button>
      <button onClick={() => pause(!paused)}>Pause</button>
      <button onClick={() => setMargin(margin === undefined ? 0 : undefined)}>Viewport</button>
      <button onClick={() => adapt(!automatic)}>Contrast</button>
      <button onClick={() => setColor("navy")}>Recolor</button>
      <button onClick={() => setTimeoutMs(timeout === undefined ? 4000 : 0)}>Deadline</button>
      <button onClick={() => { document.body.dataset.accepted = String(glass.retry()); }}>Retry</button>
    </div>
    <div key={revision} ref={panel} data-panel={revision}
      style={{position:"absolute",top:80,left:48+revision*10,width:280,height:180,borderRadius:20,display:"grid",placeItems:"center"}}>
      <span ref={label} className="gl-legible" style={{color}}>Panel</span>
    </div>
    {visible && <><canvas ref={art} style={size}/><canvas ref={canvas} style={size} hidden/></>}
  </>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><Host /></StrictMode>);
