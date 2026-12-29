# Comparing two recorded macOS interfaces

Median wall time fell from **619.75 to 488.60 ms** over [12 paired command runs](timings.json). Both versions returned the same JSON bytes and exit status in every pair. The [two native suites](../../../macos/inspection/tree/README.md#compare-the-same-gesture) each contain 447 cases and 3,432 checkpoints. They differ in ten element bounds. A faster comparison still needs to report all ten changes.

The inspector checks 64,960 elements and 17,893 hitboxes per report, including all coordinates of both the bounds and the clip. The revised loop checks number types and finiteness inline. It also counts focused elements during the parent traversal. It keeps separate checks for booleans, invalid parents and mismatched native hit stacks. [NativeQuery](../../../../scripts/test_inspect_macos.py) covers these failure cases.

The comparison ran on an M2 Max with macOS 27.3.1 and Python 3.15.3 on December 29, 2026 while browser validation was active. The [runner](compare.py) alternated the command order. Times include interpreter launch, reading two saved reports, validation, comparison and output. They exclude the earlier GPUI replays. The replays used synthetic contact and keyboard input in hidden Metal windows. This measures feedback time for an agent.

## Repeat

From the repository root, use two completed `--tree` suites with matching settings. For a quick check, these commands use only the saved range gesture. Expect smaller times for one case.

```sh
mkdir -p target/inspection-cost
git show 6271bdbb7:scripts/inspect-macos.py > target/inspection-cost/previous.py
trees=evidence/macos/inspection/tree
python3 evidence/performance/macos-inspection/trees/compare.py target/inspection-cost/previous.py "$trees/range-before.json" "$trees/range-after.json" --pairs 2
```

For the full workload, save two runs of `python3 scripts/inspect-macos.py suite --jobs 3 --capture failure --tree` to separate files. Pass their paths to the same runner and omit `--pairs 2`. Motion can change recorded coordinates between new suites. Each command pair must use the same two files.
