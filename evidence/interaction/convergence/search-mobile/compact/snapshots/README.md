# When does Search first show live glass?

**Two of four cold openings still showed the solid fallback.** All four returned to the same live appearance for their device. The first tap alone would have missed one of these failures. On the second iPad run, the screenshot request ended 200 ms before the page reported live glass. The tap arrived 417 ms after that mark.

The [offline comparison](comparison.json) covers two runs of the same preview, `glassloom-fc25c195e95b2a86`. “Before” and “after” identify when we added screenshot timing to the test. The application, shaders and HTTP cache policy stayed the same. These runs used disposable iOS 27.3 and iPadOS 27.3 simulators, WebKit with WebGL 2 and XCTest taps and typing. An M2 Max running macOS 27.3.1 hosted one simulator at a time on December 30, 2026. Other validation work on the host varied between runs. These four observations cannot establish a failure rate or a speed difference.

| Device and run | Interactive to live | First tap relative to live | Opening screenshot request relative to live | Pixel check |
| --- | ---: | ---: | --- | --- |
| [iPhone 17, first](before/iPhone-17/startup.json) | 2,701 ms | −184 ms | Unmeasured | [Solid then live](before/iPhone-17/rest.json) |
| [iPhone 17, repeat](after/iPhone-17/startup.json) | 1,885 ms | +745 ms | 227 to 393 ms after | [Both live](after/iPhone-17/rest.json) |
| [iPad A16, first](before/iPad-A16/startup.json) | 2,001 ms | +802 ms | Unmeasured | [Both live](before/iPad-A16/rest.json) |
| [iPad A16, repeat](after/iPad-A16/startup.json) | 2,112 ms | +417 ms | 391 to 200 ms before | [Solid then live](after/iPad-A16/rest.json) |

The [XCTest host](../../../../../../reference/search-web/SearchWebTests.swift) records the time immediately before and after the screenshot call. The [reader](../../../../../../scripts/check-webkit-search) aligns those times with the first navigation using the page’s time origin. The intervals describe the request. The compositor can present the result later. The pixel test independently rejects either fallback color and requires mean absolute error of at most one level per channel. Both failed openings remain in the archive.

All 25 phone and 24 tablet control bounds matched between runs. The [phone](before/iPhone-17/rotation.json) and [tablet](before/iPad-A16/rotation.json) passed all six rotation checkpoints with keyboard editing, selection and return. Separate submission launches reached live glass 139–171 ms after interaction became available. Further work should reduce cold shader and first-frame delays while preserving early input.

## Inspect the captures

From the repository root, generate a self-contained HTML viewer. Select a device, expansion or submission, and the control state. Screenshots belong to expansion. Each timing card shows the selected state’s request window when the timestamps exist.

```sh
study=evidence/interaction/convergence/search-mobile/compact/snapshots
python3 scripts/view-webkit-startup.py target/Search.html \
  --before "$study/before" --after "$study/after" --report target/Search.json
cmp target/Search.json "$study/comparison.json"
node site/scripts/test-webkit-startup.mjs target/Search.html --snapshots
python3 -m unittest scripts.test_webkit_search_startup
```

To record a new run, set `WEB` to the extracted `glassloom-web` directory and choose fresh output paths. Stop any active guest before running a simulator. The strict command returns a failure after preserving the traces and screenshots if the opening or return misses the target.

```sh
python3 scripts/check-webkit-search "$WEB" iPhone-17 target/search-phone --profile-startup --require-matched-rest
python3 scripts/check-webkit-search "$WEB" iPad-A16 target/search-pad --profile-startup --require-matched-rest
```
