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

// Reveal the surface from the nearest point to the invoker, including
// menus that flipped above it or were pushed sideways by a viewport edge.
// Clip the paint, never scale the hit targets or change layout measurements.
function aperture(panel,source) {
  const box = panel.getBoundingClientRect();
  const axis = (position,size,start,span) => {
    const extent = Math.min(span,Math.max(16,size));
    const offset = Math.min(span-extent,Math.max(0,position-start+(size-extent)/2));
    return [offset,span-extent-offset];
  };
  const [left,right] = axis(source.left,source.width ?? 0,box.left,box.width);
  const [top,bottom] = axis(source.top,source.height ?? 0,box.top,box.height);
  return "inset("+[top,right,bottom,left].map(n=>n+"px").join(" ")+" round 18px)";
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
  function play(node,frames) {
    stop();
    if (signal.aborted || reduced.matches || !node.animate) return;
    const timing = win.CSS.supports("animation-timing-function",standard.easing) ? standard :
      {duration:standard.duration,easing:"cubic-bezier(.2,.8,.25,1)"};
    const animation = node.animate(frames,timing);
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
      play(panel,[
        {clipPath:aperture(panel,source),opacity:0},
        {offset:.7,opacity:1},
        {clipPath:"inset(-24px round 18px)",opacity:1},
      ]);
    },
    branch(menu,back) {
      if (reduced.matches) return;
      const direction = (win.getComputedStyle(menu).direction === "rtl") !== back ? -1 : 1;
      play(menu,[{translate:direction*12+"px",opacity:.2},{translate:"0px",opacity:1}]);
    },
  };
}
