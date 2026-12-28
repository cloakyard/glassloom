# What happens when the iPhone viewport grows during context loss

The [first failed iPhone launch](README.md#what-passed-and-what-failed) reproduced on an isolated iPhone 17 simulator. These [launch records](transient.json) use iOS 27.3 (24C64) in Xcode 27.3 (27C47) on macOS 27.3.1, December 28, 2026. The tests used programmatic startup and graphics recovery. They supplied no touch input.

The [host](../../../../../reference/Orbit/WebKit/WebHost.swift) constrains WKWebView to 402 × 778 points. The [probe](../../../../../reference/Orbit/WebKit/restore.js) asks SwiftUI to expand it to 402 × 874 after the first high-density WebGL draw. It invokes `WEBGL_lose_context` and requests restoration 50 ms after the loss event. It never injects `INVALID_VALUE`. Every other launch samples WebGL errors. Early trials sampled after calls. Later trials also sampled before calls and at idle intervals until the first renderer check. The probe relays every sampled error to the renderer in order.

## Where the error appeared

The earlier player (`67c61eb8…`) fell back to solid controls twice in six launches with the native resize. One later run (`oldRetry` 01) recorded zero at restoration, then `0x501` **before the first call to getContextAttributes**. Another (`oldRetry` 03) caught it on an idle poll between calls. The code also surfaced without extra polling. These observations do not identify a single offending JavaScript operation.

In a separate ten-launch experiment with that player, four launches reported a setup error, two with tracing and two without. A diagnostic click on the existing Retry graphics button triggered two fresh program links. All four produced live 402 × 874 panels. Six launches recovered without the click. The candidate experiment never pressed Retry.

## The candidate rebuilt the pipeline automatically

The candidate (`dd2d9a99…`) presented 402 × 874 glass in all 18 resize launches. **Three real setup errors recovered without a button click.** The other 15 launches needed no extra program links. All 18 readbacks had 256 visible pixels and 256 changed pixels. Every unmodified high-density control launch used 1072 × 2331 and passed.

The first ten launches (`candidatePilot`) included two automatic recoveries. The observer captured both warnings, but a link counter expected the earlier error text and missed the renamed setup error. Two other launches missed the exact viewport sequence. Those four recordings failed the original diagnostic assertions.

The corrected counter saw this sequence in `candidate` 05. Times are milliseconds since this document started.

| Time | Observation |
| ---: | --- |
| 432 | An idle poll observed `0x501`. The preceding two idle polls returned zero. |
| 466 | The renderer received the original error. |
| 467 | The renderer warned once about rebuilding the pipeline. Its backing was 1 × 1 and no recovery texture had been requested. |
| 570 | After two fresh program links the 1× panel sample was visible and changed in all 256 pixels. |

Seven of these final eight launches met the strict viewport and rendering requirements. The remaining launch (`candidate` 03) restored while the viewport was still 402 × 778. Its first recovered panel reached the requested 402 × 874. The test still rejected the timing miss. Across both candidate groups, the proportions describe this sample of launches only.

## What remains open

The launch records include failed and off-target cases. An exploratory native resize before the first draw (`earlyResize`) changed timing enough that all six first draws used 1072 × 2331. Three panel reads timed out and one launch reported `0x501` during backdrop upload. That separate draw failure lies outside setup recovery. A further six launches of the earlier player (`oldRepeat`) included two readback timeouts. Normal high-density controls for both players passed without graphics warnings.

The simulator alone cannot establish hardware reliability, display cadence, memory-pressure behavior or the outcome on a hosted runner. The browser controls and the [full gesture replay](README.md) cover separate use cases.

## Repeat the check

Prepare a fresh [simulator build](README.md#reproduce) and run the following commands in its WebKit directory.

```sh
node test-restore.mjs
python3 restore.py --pairs 4
```

The [runner](../../../../../reference/Orbit/WebKit/restore.py) creates one temporary iPhone 17 simulator, checks an ordinary launch, then runs four pairs of plain and traced launches. It retains raw files and a summary under `restore-captures`. Use `--manual-retry` only for the earlier player in a separate build directory. The strict candidate run permits a single setup rebuild with the backing at 1 × 1, before the first recovery texture request. It rejects an opaque fallback, an extra graphics warning or a missed viewport transition. The driver error is intermittent. A run without a warning cannot verify the rebuild path.

In the [records](transient.json), each panel lists width, height, visible pixels and changed pixels in that order. A missing panel failed readback or never reached presentation. The final element of each error sample is the WebGL status in decimal. 1281 means `0x501`.
