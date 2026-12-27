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

### Preparing artwork before first use

The WebGL renderer now starts the artwork program alongside the glass and backdrop programs when the surface contains tab docks, media sliders, switches or segmented pickers. It waits for all three before asking for link status or uniforms. Other surfaces can still load artwork on demand. The [startup regression](../../../../../site/scripts/test-dock-startup.mjs) delays completion, leaves the page mid-link, exercises one shared fence without the parallel extension and confirms that a plain surface still links just two programs.

Each row compares `glassloom-f187e78f1b108bb0` with `glassloom-9aba795972f1d166` on a fresh simulator, in milliseconds. The columns measure different intervals. “Context to live” starts at the first WebGL 2 context request and ends when the observer sees live controls on a visible canvas. “Navigation to live” also includes document loading, layout and initial artwork. “Relaunch” uses navigation time on the same simulator.

| Test order and traces | Foreground link status | Context to live | Navigation to live | Relaunch |
| --- | ---: | ---: | ---: | ---: |
| iPad A16, [original](pad-before.json) then [updated](pad-after.json) | 257 → 0 | 1,714 → 1,553 | 2,083 → 1,922 | 265 → 246 |
| iPhone 17, [original](phone-before.json) then [updated](phone-after.json) | 277 → 0 | 1,890 → 1,735 | 2,976 → 4,583 | 236 → 288 |
| iPhone 17, [updated](phone-repeat-after.json) run first, then [original](phone-repeat-before.json)¹ | 228 → 0 | 1,768 → 1,760 | 2,148 → 2,138 | 198 → 267 |

¹ All numeric columns read original → updated, including the reversed launch order. Zero means the start and end readings agreed at the simulator’s millisecond precision.

The first draw no longer performs a late foreground link. In the reversed iPhone pair, the asynchronous polling interval increased from 1,331 to 1,562 ms. End-to-end startup differed by only 10 ms. In the other iPhone pair, the probe itself first ran at 766 ms and 2,520 ms respectively. The host was running other tests and simulator setup under variable load. The updated iPhone build was slower on both relaunches. These samples establish the change in call order and removal of the measured synchronous wait. They cannot establish a general launch speedup, first displayed pixels or responsiveness on a physical device.

All six fresh simulators ran iOS or iPadOS 27.3 on the same M2 Max with Xcode 27.3. Each completed the Search and software keyboard submission tests. The probes used temporary copies of the two Web builds. Their code and example files matched the respective preview ZIPs with SHA-256 prefixes `c590a292fd51` and `dd763b3aab21` before instrumentation.
