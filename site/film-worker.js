// Serve the film through the assets binding, including the byte ranges used
// by media players to seek. Only this URL runs the Worker before static assets.
import filmSize from "./.wrangler/film-size.json";

const filmPath = "/media/glassloom-0.1-preview.mp4";

function sliceStream(body, start, end) {
  const reader = body.getReader();
  let offset = 0;
  return new ReadableStream({
    async pull(controller) {
      while (offset <= end) {
        const { done, value } = await reader.read();
        if (done) {
          controller.error(new Error("Film asset ended before the requested range"));
          return;
        }
        const first = Math.max(start - offset, 0);
        const last = Math.min(end + 1 - offset, value.byteLength);
        offset += value.byteLength;
        if (last > first) {
          controller.enqueue(value.subarray(first, last));
          if (offset > end) {
            controller.close();
            await reader.cancel();
          }
          return;
        }
      }
    },
    cancel(reason) {
      return reader.cancel(reason);
    },
  });
}

function sizedBody(stream, length) {
  const { readable, writable } = new FixedLengthStream(length);
  // The readable side delivers upstream errors to the client. A browser may
  // also cancel this copy when it starts a different seek.
  stream.pipeTo(writable).catch(() => {});
  return readable;
}

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname !== filmPath || !["GET", "HEAD"].includes(request.method)) {
      return env.ASSETS.fetch(request);
    }
    const headers = new Headers(request.headers);
    headers.delete("Range");
    headers.delete("If-Range");
    headers.set("Accept-Encoding", "identity");
    const asset = await env.ASSETS.fetch(new Request(request, { headers }));
    if (asset.status !== 200) return asset;

    const size = filmSize;
    const responseHeaders = new Headers(asset.headers);
    responseHeaders.set("Accept-Ranges", "bytes");
    responseHeaders.set("Content-Length", String(size));
    const range = /^bytes=(\d*)-(\d*)$/i.exec(request.headers.get("Range")?.trim() ?? "");
    const validator = request.headers.get("If-Range");
    const canReturnRange = !validator || (
      (validator.startsWith('"') && validator === asset.headers.get("ETag")) ||
      validator === asset.headers.get("Last-Modified")
    );
    if (request.method === "HEAD" || !range || (!range[1] && !range[2]) || !canReturnRange) {
      const body = asset.body ? sizedBody(asset.body, size) : null;
      return new Response(body, { headers: responseHeaders });
    }

    const start = range[1] ? Number(range[1]) : Math.max(0, size - Number(range[2]));
    const end = range[1] && range[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
    if (start > end || start >= size) {
      await asset.body.cancel();
      responseHeaders.set("Content-Range", `bytes */${size}`);
      responseHeaders.delete("Content-Length");
      return new Response(null, { status: 416, headers: responseHeaders });
    }
    responseHeaders.set("Content-Range", `bytes ${start}-${end}/${size}`);
    responseHeaders.set("Content-Length", String(end - start + 1));
    // Workers derives the wire Content-Length from a fixed-length stream.
    const body = sizedBody(sliceStream(asset.body, start, end), end - start + 1);
    return new Response(body, { status: 206, headers: responseHeaders });
  },
};
