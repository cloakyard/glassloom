// Finite tracks share a monotonic clock. All durations and positions are in ms.
function time(value) {
  if (!Number.isFinite(value) || value < 0) throw new RangeError("Expected nonnegative milliseconds");
  return value;
}

export function createPhases(entries) {
  if (!entries.length) throw new RangeError("Expected at least one phase");
  let duration = 0;
  const phases = entries.map(({value, duration: length}) => {
    const start = duration;
    duration = time(start + time(length));
    return {value, start, end: duration};
  });
  return {duration, sample(elapsed) {
    time(elapsed);
    const phase = phases.find(p => p.end > elapsed);
    if (!phase) return {value: phases.at(-1).value, progress: 1};
    return {value: phase.value, progress: (elapsed - phase.start) / (phase.end - phase.start)};
  }};
}

export function createKeyframes(initial, segments) {
  const vector = v => {
    if (!Array.isArray(v) || !v.length || v.length !== initial.length || !v.every(Number.isFinite)) {
      throw new RangeError("Expected equal-length numeric vectors");
    }
    return v.slice();
  };
  let last = vector(initial);
  const phases = createPhases(segments.map(({to, duration, curve = "smooth"}) => {
    if (!["linear", "smooth", "hold"].includes(curve)) throw new RangeError("Unknown curve");
    const from = last;
    last = vector(to);
    return {duration, value: {from, to: last, curve}};
  }));
  function sample(elapsed) {
    const {value: {from, to, curve}, progress: t} = phases.sample(elapsed);
    if (t === 1) return to.slice();
    if (curve === "hold") return from.slice();
    const u = curve === "smooth" ? t*t*(3 - 2*t) : t;
    return from.map((v, i) => v * (1-u) + to[i] * u);
  }
  return {duration: phases.duration, sample, retarget(elapsed, segment) {
    return createKeyframes(sample(elapsed), [segment]);
  }};
}

// Sleep between periodic samples. A late wake-up skips missed ticks without
// accumulating drift. A paused seek always presents the exact requested time.
export function createTimeline({duration, interval = 0, render}) {
  time(duration);
  time(interval);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let offset = 0, start = null, timer, frame, disposed = false, reduce = false;
  const position = now => start === null ? offset : Math.min(duration, offset + now - start);
  function stop() {
    clearTimeout(timer);
    cancelAnimationFrame(frame);
  }
  function tick() {
    if (disposed) return;
    stop();
    const now = performance.now();
    let elapsed = position(now);
    if (start !== null && (reduce || reduced.matches)) elapsed = duration;
    if (elapsed >= duration) {
      offset = duration;
      start = null;
    }
    if (start !== null) {
      if (interval) {
        const wait = Math.min(interval - (now - start) % interval, duration - elapsed, 86400000);
        timer = setTimeout(tick, Math.ceil(wait));
      } else frame = requestAnimationFrame(tick);
    }
    render({elapsed, playing: start !== null, finished: elapsed === duration});
  }
  reduced.addEventListener("change", tick);
  return {
    get elapsed() { return position(performance.now()); },
    play() {
      const now = performance.now();
      if (position(now) >= duration) { offset = 0; start = null; }
      start ??= now;
      tick();
    },
    pause() { offset = position(performance.now()); start = null; tick(); },
    seek(ms) {
      offset = Math.min(time(ms), duration);
      if (start !== null) start = performance.now();
      tick();
    },
    setReduced(value) { reduce = value; tick(); },
    destroy() {
      disposed = true;
      stop();
      reduced.removeEventListener("change", tick);
    },
  };
}
