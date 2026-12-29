// A request supplies an image URL or a Blob, optionally via an async producer.
// The last successfully decoded frame stays drawable throughout a refresh.
async function decode(source, signal) {
  signal.throwIfAborted();
  let image, url, abort;
  // A producer can ignore its signal, and clearing src need not settle a
  // browser decode while the server holds the response open. Stop waiting
  // on either operation and keep observing any late rejection.
  const cancelled = new Promise(resolve => {
    abort = () => {
      image?.removeAttribute("src");
      resolve();
    };
    signal.addEventListener("abort", abort, {once: true});
  });
  try {
    if (typeof source === "function") {
      source = await Promise.race([cancelled, source(signal)]);
      signal.throwIfAborted();
    }
    if (source instanceof Blob) url = URL.createObjectURL(source);
    else if (!(source instanceof URL) && typeof source !== "string") {
      throw new TypeError("Expected an image URL or Blob");
    }
    image = new Image();
    image.crossOrigin = "anonymous";
    image.src = url ?? source;
    await Promise.race([cancelled, image.decode()]);
    signal.throwIfAborted();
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
      image = await decode(source, job.signal);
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
