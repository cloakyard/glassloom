// A request supplies an image URL or a Blob, optionally via an async producer.
// The last successfully decoded frame stays drawable throughout a refresh.
async function decode(source, signal) {
  signal.throwIfAborted();
  const image = new Image();
  const url = source instanceof Blob ? URL.createObjectURL(source) : null;
  const abort = () => image.removeAttribute("src");
  signal.addEventListener("abort", abort, {once: true});
  try {
    if (!url && !(source instanceof URL) && typeof source !== "string") {
      throw new TypeError("Expected an image URL or Blob");
    }
    image.crossOrigin = "anonymous";
    image.src = url ?? source;
    await image.decode();
    return image;
  } finally {
    signal.removeEventListener("abort", abort);
    if (url) URL.revokeObjectURL(url);
  }
}

export function createAsyncImage(onChange) {
  let active, disposed = false;
  const empty = {phase: "empty", image: null, key: null, error: null};
  let state = empty;
  function publish(phase, changes) {
    state = {...state, phase, error: null, ...changes};
    onChange({...state});
  }
  async function load(key, source) {
    if (disposed) return false;
    const previous = active;
    const job = active = new AbortController();
    previous?.abort();
    if (active !== job) return false;
    publish("loading");
    let image;
    try {
      job.signal.throwIfAborted();
      const value = typeof source === "function" ? await source(job.signal) : source;
      image = await decode(value, job.signal);
    } catch (error) {
      if (active !== job) return false;
      active = null;
      publish("failed", {error});
      return false;
    }
    if (active !== job) return false;
    active = null;
    publish("ready", {key, image});
    return true;
  }
  function cancel() {
    if (!active) return;
    const job = active;
    active = null;
    job.abort();
    if (!active && !disposed && state.phase === "loading") publish("cancelled");
  }
  // Refresh cancellation keeps the last good frame. File switches must
  // also drop the image, key and error before any abort handler can read
  // them or synchronously start a different request.
  function clear() {
    if (state === empty && !active) return;
    const job = active;
    active = null;
    state = empty;
    try {
      if (!disposed) onChange({...state});
    } finally {
      job?.abort();
    }
  }
  return {
    get state() { return {...state}; },
    load,
    refresh(key, source) { return active ? Promise.resolve(false) : load(key, source); },
    cancel, clear,
    destroy() {
      disposed = true;
      clear();
    },
  };
}
