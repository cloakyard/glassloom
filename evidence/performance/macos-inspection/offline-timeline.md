# Reading a native interaction in one query

On December 28, 2026, an Apple M2 Max running macOS 27.3.1 queried a saved 1,761,969-byte suite with Python 3.9.6. The suite had 398 scenarios from inspector build `e8c33e4c1970`, recorded in dark appearance at 2× with simulated activation and capture on failure.

The input was `native/context`, scenario `mouse-transfer`, at window point (61, 84). Both paths returned the same eight checkpoints. For each checkpoint the comparison kept only its own events from the single-stage response and then compared every field of the timeline frame. All matched.

| Python CLI calls per interaction | Six elapsed times in ms | Median in ms | Total stdout bytes |
| --- | --- | ---: | ---: |
| One per stage | 552.11, 566.79, 605.93, 549.94, 586.24, 550.10 | 559.45 | 13,228 |
| One with `--timeline` | 66.10, 70.43, 68.37, 68.80, 68.76, 69.07 | 68.78 | 6,217 |

One untimed timeline query supplied stage names. Six pairs alternated which path ran first. Wall time included launching each process, parsing the suite and collecting stdout. The parent process checked JSON after each timed block. These measurements cover offline inspection only. Rendering, input latency and display timing were outside the test.

## Coverage

An in-process check of all 3,212 checkpoints verified stage order, area counts, original input and matching events at the first recorded pointer location per case, falling back to (15, 20) when absent. The same checks on 72 picker cases from build `7e8ceb6cf3ef` covered all 533 checkpoints with PNG metadata. The query did not read PNGs. Glass and pixel-probe bounds do not establish hit targets or a component hierarchy.

## Repeat

Use a saved native suite containing `mouse-transfer` and run the [offline tests](../../../scripts/test_inspect_macos.py) from the repository root. Replace the report path with the saved file. For the individual measurements replace `--timeline` with `--stage NAME` for each entry in `stages`.

```sh
python3 -m unittest scripts.test_inspect_macos.NativeQuery
python3 scripts/inspect-macos.py query native/context --report target/native-all.json \
  --scenario mouse-transfer --at 61,84 --timeline
```
