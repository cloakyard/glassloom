import {useCallback, useLayoutEffect, useRef, useState} from "react";
import {IconRail, PrecisionField, useEditorLayout, type IconRailHandle} from "./glassloom/react.mjs";
import {useEditorGlass} from "./glassloom/react-glass.mjs";
import "./glassloom/editor.css";
import "./react-editor.css";

const tools = [
  {id:"light", label:"Exposure", icon:"sun", aliases:["brightness"]},
  {id:"color", label:"Saturation", icon:"drop", aliases:["color"]},
] as const;
type Tool = typeof tools[number]["id"];
type Tone = Record<Tool,number>;
const initial = {light:0, color:0};
const paths = {
  Search:"M16 16l5 5 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0",
  X:"M6 6l12 12M18 6 6 18",
  sun:"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
  drop:"M12 2Q5 11 5 15a7 7 0 0 0 14 0Q19 11 12 2ZM9 15q0 3 3 3",
};
function icon(name: keyof typeof paths) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round">
    <path d={paths[name]} />
  </svg>;
}

// The app explicitly authorizes a procedural landscape. No document or
// writing field supplies pixels. Keep the painter stable during adjustments.
function ridge(i: number) {
  const path = new Path2D();
  path.moveTo(0,1);
  for (let j=0;j<=500;j++) {
    const x = j/500;
    path.lineTo(x,.49+i*.116+Math.sin(x*7+i*3)*.12+Math.cos(x*28+i)*.024+Math.sin(x*129)*.006);
  }
  path.lineTo(1,1);
  return path;
}
function landscape() {
  // Paths are in unit coordinates. Resize and tone changes only affect
  // the transform and fill, so build them once per authorized landscape.
  let ridges: Path2D[] | undefined;
  const source = {
    tone:initial,
    backdropKey:(): Tone => source.tone,
    paintBackdrop(canvas: HTMLCanvasElement) {
      const {width:w,height:h} = canvas, ctx = canvas.getContext("2d")!;
      const {light,color} = source.tone;
      // Adjust the palette once per draw, without reading back the canvas.
      function tint(r: number,g: number,b: number,alpha = 1) {
        const y = .2126*r+.7152*g+.0722*b;
        const channel = (v: number) => Math.round((v+(v-y)*color/100)*2**light);
        return `rgb(${channel(r)} ${channel(g)} ${channel(b)} / ${alpha})`;
      }
      ctx.save();
      ctx.scale(w,h);
      const sky = ctx.createLinearGradient(0,0,0,.74);
      sky.addColorStop(0,tint(70,120,151));
      sky.addColorStop(.64,tint(247,195,151));
      sky.addColorStop(1,tint(227,122,86));
      ctx.fillStyle = sky;
      ctx.fillRect(0,0,1,1);
      const radius = .064*Math.min(w,h);
      const glow = ctx.createRadialGradient(.38,.41,0,.38,.41,.36);
      glow.addColorStop(0,tint(255,223,166,.5));
      glow.addColorStop(1,tint(255,189,124,0));
      ctx.fillStyle = glow;
      ctx.fillRect(0,0,1,1);
      ctx.fillStyle = tint(255,243,202);
      ctx.beginPath();
      ctx.ellipse(.38,.41,radius/w,radius/h,0,0,Math.PI*2);
      ctx.fill();
      const colors = [tint(135,108,121),tint(85,86,106),tint(49,73,98),tint(20,45,65)];
      ridges ??= colors.map((_,i) => ridge(i));
      for (const [i,fill] of colors.entries()) {
        ctx.fillStyle = fill;
        ctx.fill(ridges[i]);
      }
      ctx.restore();
    },
  };
  return source;
}

export default function ToneEditor() {
  const root = useRef<HTMLElement>(null), panel = useRef<HTMLElement>(null);
  const art = useRef<HTMLCanvasElement>(null), canvas = useRef<HTMLCanvasElement>(null);
  const rail = useRef<IconRailHandle>(null);
  const [tool,choose] = useState<Tool>("light");
  const [history,save] = useState([initial]);
  const [source,authorize] = useState<ReturnType<typeof landscape> | null>(landscape);
  const value = history.at(-1)!;
  const glass = useEditorGlass({art,canvas,layers:[rail,panel],scrollSource:root,backdrop:source});
  useEditorLayout(root,{onChange:glass.invalidateLayout});
  // A live drag only changes the painter. React owns committed history.
  const display = useCallback((tone: Tone) => {
    if (!source || (tone.light === source.tone.light && tone.color === source.tone.color)) return;
    source.tone = tone;
    glass.invalidate();
  },[source,glass]);
  useLayoutEffect(() => display(value),[display,value,tool]);
  const preview = (n: number) => display({...value,[tool]:n});
  return <div className="tone-editor">
    <canvas aria-hidden="true" ref={art} />
    <canvas aria-hidden="true" ref={canvas} hidden />
    <main ref={root} aria-label="Tone editor" onKeyDown={event => {
      const key = event.nativeEvent;
      if (event.defaultPrevented || key.isComposing || key.keyCode === 229 || key.repeat ||
          key.shiftKey || key.altKey || key.ctrlKey === key.metaKey || key.key.toLowerCase() !== "k" ||
          document.querySelector("dialog[open]")) return;
      event.preventDefault();
      rail.current?.open();
    }}>
      <IconRail ref={rail} items={tools} icon={icon} selected={tool}
        strings={{title:"Adjustments",browse:"All adjustments",search:"Search adjustments",
          close:"Close",count:(shown,total) => shown+" of "+total}}
        onChoose={choose} />
      <div className="gl-stage" />
      <aside ref={panel} className="gl-inspector">
        <h2>Adjust</h2>
        <div className="gl-body">
          <PrecisionField key={tool} value={value[tool]} resetValue={0}
            {...(tool === "light" ? {label:"Exposure",min:-3,max:3,step:.1,unit:"EV"}
              : {label:"Saturation",min:-100,max:100,step:1,unit:"%"})}
            onPreview={preview}
            onCancel={preview}
            onCommit={n => save([...history.slice(-49),{...value,[tool]:n}])} />
        </div>
        <footer>
          <button type="button" disabled={history.length === 1}
            onClick={() => save(history.slice(0,-1))}>Undo</button>
          <button type="button" onClick={() => {
            if (source) { glass.revoke(); authorize(null); }
            else authorize(landscape());
          }}>{source ? "Hide artwork" : "Show artwork"}</button>
        </footer>
      </aside>
    </main>
  </div>;
}
