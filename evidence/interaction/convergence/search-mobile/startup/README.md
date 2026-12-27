# First live WebKit dock

On an iPhone 17 simulator running iOS 27.3, the first live glass state took **2,391 ms on a fresh simulator and 358 ms on relaunch**. Both launches used WebGL 2. Times below are milliseconds from each navigation start.

| Marker | Fresh | Relaunch |
| --- | ---: | ---: |
| Page load event ended | 154 | 148 |
| Checking WebGPU | 357 | 167 |
| WGSL resource start to response end | 429–437 | 201–209 |
| Checking WebGL 2 | 456 | 210 |
| Canvas visible with seven live dock targets | 2,391 | 358 |
| Next animation callback | 2,418 | 381 |

The interval between checking WebGL 2 and observing the live dock was 1,935 ms and 148 ms. A fixed 800 ms pause after the UI appears can miss the live state. The [trace](phone.json) records the renderer attribute, canvas visibility and live targets using a mutation observer. These readings cannot identify the first displayed pixel or isolate shader compilation.

This was a separate diagnostic copy of `glassloom-f187e78f1b108bb0`. The trace includes SHA-256 digests of the original HTML, injected probe, diagnostic HTML and unchanged example module. The [interaction captures](../README.md) use the same module and a later version of the example’s light tint. The host ran macOS 27.3.1 and Xcode 27.3 under heavy concurrent load. Its one-minute load average was 78.11 before the first page load and 409.08 after the run. One launch pair on the same simulator cannot establish a stable performance baseline, cache effects or physical device timing.

With the [simulator check prerequisites](../README.md#reproduce), run the [probe](../../../../../scripts/measure-webkit-startup) from the repository root using a new output directory.

```sh
python3 scripts/measure-webkit-startup path/to/extracted-web target/startup-phone
```

The probe injects measurement code into a temporary package copy and reuses the two XCTest launches. It saves `startup.json`, `server.log` and the capture directory. The original package stays unchanged.

## WebGL 2 startup calls

A second probe records the existing WebGL calls on Coastline’s glass canvas. It adds no status queries, readbacks or fences. Each group of consecutive calls with the same name has start and end timestamps, a call count and the summed time spent in the calls (`busy`). A poll interval includes the time between polls. A long interval on its own does not imply a blocked JavaScript thread.

On the [iPad](pad-before.json) and [iPhone](phone-before.json), the original build submitted two links, waited for completion, then linked the foreground program during the first draw. Its `LINK_STATUS` query took **257 ms on iPad and 277 ms on iPhone**. The same query took 1 ms on both relaunches. Measuring only the “Checking WebGL 2” label misses some of this work because that label also waits for a frame.

Use the same probe command above with `--model iPad-A16` or `--model iPhone-17`. The original single-pair trace predates the WebGL call instrumentation.
