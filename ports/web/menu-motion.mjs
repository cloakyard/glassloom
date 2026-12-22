import {createSpring} from "./spring.mjs";

// The same response as the SwiftUI Orbit menu. Include the settling
// tail. The spring period and the length of a CSS animation differ.
export function menuTiming({duration = 320, bounce = .16} = {}) {
  const spring = createSpring({duration,bounce});
  const span = duration * 1.25;
  const stops = Array.from({length:41},(_,i) =>
    i === 40 ? 1 : +spring.sample(0,1,0,i*span/40).value.toFixed(4));
  return {duration:span,easing:"linear("+stops.join(",")+")"};
}

const standard = menuTiming();

// Sample once for all menus. Opening a row menu should need only the
// current placement, even when many context menus share one document.
function samples() {
  const response = createSpring({duration:320,bounce:.16});
  return Array.from({length:41},(_,i)=>{
    const ms = i*10;
    const progress = (delay,span) => ms<=delay ? 0 : ms>=delay+span ? 1 :
      response.sample(0,1,0,(ms-delay)*400/span).value;
    return {lead:progress(16,280),widen:progress(36,276),unfurl:progress(72,264),
      shadow:24*progress(180,220),opacity:Math.min(1,ms/80),
      filter:"blur("+Math.max(0,3*(1-progress(88,240)))+"px)"};
  });
}
let phases;

// Reveal the surface from the nearest point to the invoker, including
// menus that flipped above it or were pushed sideways by a viewport edge.
// Clip the paint, never scale the hit targets or change layout measurements.
function reveal(panel,source) {
  const box = panel.getBoundingClientRect();
  const axis = (position,size,start,span) => {
    const extent = Math.min(span,Math.max(16,size));
    const offset = Math.min(span-extent,Math.max(0,position-start+(size-extent)/2));
    return [offset,span-extent-offset];
  };
  const [left,right] = axis(source.left,source.width ?? 0,box.left,box.width);
  const [top,bottom] = axis(source.top,source.height ?? 0,box.top,box.height);
  // The leading edge travels before the near edge unfurls. Mirror the
  // response after placement, including a submenu opening sideways.
  const vertical = Math.abs(bottom-top)/box.height >= Math.abs(right-left)/box.width;
  const start = [top,right,bottom,left];
  const near = vertical ? (top<bottom ? 0 : 2) : (left<right ? 3 : 1);
  const radius = Math.min(80,box.width*.45,box.height*.45);
  const travel = Math.min(36,Math.max(...start)*.23);
  phases ??= samples();
  return phases.map(({lead,widen,unfurl,shadow,opacity,filter})=>{
    const drift = travel*lead*(1-unfurl);
    const edges = start.map((v,i)=>i===near ? v*(1-unfurl)+drift :
      v*(1-(Math.abs(i-near)===2 ? lead : widen)));
    const inset = edges.map(v=>(v-shadow).toFixed(2)+"px").join(" ");
    const r = radius+(18-radius)*unfurl;
    return {clipPath:"inset("+inset+" round "+r.toFixed(2)+"px)",opacity,filter};
  });
}

// Ephemeral menus discard their commands on dismissal. Keep no outgoing
// copy or delayed action, and never cancel an application-owned animation.
export function menuMotion(panel,signal) {
  const win = panel.ownerDocument.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  let running;
  function stop() {
    reduced.removeEventListener("change",stop);
    running?.cancel();
    running = undefined;
  }
  function play(node,frames,sampled = false) {
    stop();
    if (signal.aborted || reduced.matches || !node.animate) return;
    const timing = win.CSS.supports("animation-timing-function",standard.easing) ? standard :
      {duration:standard.duration,easing:"cubic-bezier(.2,.8,.25,1)"};
    const animation = node.animate(frames,sampled ? standard.duration : timing);
    running = animation;
    reduced.addEventListener("change",stop);
    animation.onfinish = animation.oncancel = () => {
      if (running === animation) {
        running = undefined;
        reduced.removeEventListener("change",stop);
      }
    };
  }
  signal.addEventListener("abort",stop,{once:true});
  return {
    stop,
    open(source) {
      if (reduced.matches) return;
      play(panel,reveal(panel,source),true);
    },
    branch(menu,back) {
      if (reduced.matches) return;
      const direction = (win.getComputedStyle(menu).direction === "rtl") !== back ? -1 : 1;
      play(menu,[{translate:direction*12+"px",opacity:.2},{translate:"0px",opacity:1}]);
    },
  };
}
