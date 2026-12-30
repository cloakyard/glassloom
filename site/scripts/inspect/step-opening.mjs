// CI may skip the entire ink ramp between two frames. Step the actual
// animation once per callback. Leave pointer and keyboard input on real time.
// The default browser replays never install this hook.
export function installOpeningClock() {
  window.stepOpening = (element, sample, opacity) => {
    const effects = element.getAnimations();
    if (effects.length !== 1) return false;
    const [animation] = effects;
    const duration = animation.effect.getTiming().duration;
    if (duration !== 400) return false;
    sample.clock = "animation";
    animation.pause();
    let time = 0;
    function step() {
      // A dismissal can cancel or replace the opening before the next frame.
      if (animation.playState === "idle" || animation.playState === "finished" ||
          animation.playbackRate < 0 || !element.getAnimations().includes(animation)) return;
      animation.currentTime = time;
      sample.trace.push([animation.currentTime, +opacity().toFixed(4)]);
      if (time === duration) {
        animation.finish();
        return;
      }
      time += 25;
      requestAnimationFrame(step);
    }
    step();
    return true;
  };
}
