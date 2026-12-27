"""Recheck captured Metal path resolves against both layouts and the original controls."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZES = (1920, 3840, 513)
STEPS = ("first", "reuse", "smaller")
STORAGE = ("private", "production", "unsupported", "declined")


def check(directory, original):
    controls = json.loads(original.read_text())["runs"]
    reports = {}
    for build, layout in (("before", "inline"), ("after", "compact")):
        for case in ("solid", "gradient"):
            result = json.loads((directory / f"{build}-{case}.json").read_text())
            assert result["layout"] == layout and result.get("gradients", False) == (case == "gradient")
            assert result["metalDebugLayerRequested"]
            assert result["resolvedFrames"] == 9 and result["byteExactComparisons"] == 27
            assert set(result["runs"]) == {f"{size}-{step}" for size in SIZES for step in STEPS}
            for name, frame in result["runs"].items():
                reference = controls[name]
                for key in ("viewport", "resolveBytes", "msaa"):
                    assert frame[key] == reference[key], (name, key)
                assert set(frame["msaa"]) == set(STORAGE)
                assert len(bytes.fromhex(frame["bgraSha256"])) == 32
                if case == "solid":
                    assert frame == reference, name
                else:
                    assert frame["alphaLevels"] >= 32 and frame["bgraSha256"] != reference["bgraSha256"]
            reports[build, case] = result

    for key in ("macOS", "build", "xcode", "rust", "gpu", "fixtureSha256", "patchSha256"):
        assert len({r[key] for r in reports.values()}) == 1, key
    for key in ("shadersSha256", "rendererSha256", "uploaderSha256", "sourceSha256"):
        for build in ("before", "after"):
            assert reports[build, "solid"][key] == reports[build, "gradient"][key], key
        assert reports["before", "solid"][key] != reports["after", "solid"][key], key
    for case in ("solid", "gradient"):
        assert reports["before", case]["runs"] == reports["after", case]["runs"], case


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=HERE)
    parser.add_argument("--original", type=Path, default=HERE.parent / "transient-paths/results.json")
    if not __debug__:
        parser.error("Run with assertions enabled")
    args = parser.parse_args()
    check(args.directory, args.original)
    if args.directory.resolve() == HERE:
        report = json.loads((HERE / "regression.json").read_text())
        windows = json.loads((HERE.parent / "path-upload/windows.json").read_text())
        product = json.loads((HERE.parent / "startup/product/results.json").read_text())
        assert report["windowChecks"] == windows and report["probes"] == product["probes"]
        shaders = report["shaderSha256"]
        assert shaders["before"] != shaders["after"]
        assert len(report["replaySha256"]) == 36
        for digest in (*shaders.values(), *report["replaySha256"].values()):
            assert len(bytes.fromhex(digest)) == 32
    print("Verified 18 Metal image pairs, each with four attachment configurations")
