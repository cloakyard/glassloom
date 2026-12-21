// The builder supplies the immutable URL and integrity digest. A surface
// owns its subscription, never another surface's pending fetch.
let verified, pending;

function download() {
  const controller = new AbortController();
  const clients = new Set();
  const request = pending = {clients, cancel};
  function finish(ok, value) {
    if (pending !== request) return;
    pending = undefined;
    globalThis.removeEventListener?.("pagehide", cancel);
    globalThis.document?.removeEventListener("freeze", cancel);
    if (ok) verified = value;
    for (const complete of clients) complete(ok, value);
    clients.clear();
  }
  function cancel() {
    controller.abort();
    finish(false, controller.signal.reason);
  }
  globalThis.addEventListener?.("pagehide", cancel, {once:true});
  globalThis.document?.addEventListener("freeze", cancel, {once:true});
  fetch(url, {integrity, signal:controller.signal})
    .then(response => {
      if (!response.ok) throw new Error("Glass shader request failed with " + response.status);
      return response.text();
    })
    .then(text => finish(true, text), error => finish(false, error));
  return request;
}

export function loadShader(signal) {
  if (signal?.aborted) return Promise.reject(signal.reason);
  if (verified !== undefined) return Promise.resolve(verified);
  const request = pending ?? download();
  return new Promise((resolve, reject) => {
    function complete(ok, value) {
      signal?.removeEventListener("abort", leave);
      if (ok) resolve(value);
      else reject(value);
    }
    function leave() {
      request.clients.delete(complete);
      reject(signal.reason);
      if (!request.clients.size) request.cancel();
    }
    request.clients.add(complete);
    signal?.addEventListener("abort", leave, {once:true});
  });
}
