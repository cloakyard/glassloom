"""Compare the AppKit chooser payload and type with the approved GlassShareItem."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/share-mac"
BASE = "https://example.invalid/?"
QUERIES = ("tag[]=a&tag[]=b", "filter=a|b", "literal=%", "encoded=%5B1%5D")


def expected():
    fixtures = ROOT / "crates/glassloom/tests/share-items.json"
    for item in json.loads(fixtures.read_text()):
        if "value" in item:
            yield item["value"], "URL" if "url" in item else "text"
    for query in QUERIES:
        yield BASE + query, "URL" if query.startswith("encoded=") else "text"


def verify(report, baseline=False):
    items = list(expected())
    assert report["presentations"] == len(items) * 2 + 1
    assert report["retries"] == len(items) and report["teardownCancellations"] == 1
    mismatches = []
    for (value, kind), row in zip(items, report["items"], strict=True):
        assert row["review"] == value
        exact = row["picker"] == value
        assert row["exact"] is exact
        if not exact:
            mismatches.append(value)
        if baseline and value.startswith(BASE):
            kind = "URL"
        assert row["kind"] == kind, row
        # Installed capabilities can differ by machine. No service is invoked.
        choices = row["canPerform"]
        assert set(choices) == {"mail", "messages", "airDrop", "readingList"}
        assert all(x is None or type(x) is bool for x in choices.values())
    assert mismatches == ([BASE + q for q in QUERIES[:3]] if baseline else []), (
        mismatches
    )
    return len(items) - len(mismatches)


def verify_lifecycle(report, baseline=False):
    # Each completion immediately tries to reserve the same host again.
    # Across both runs an unrelated host is released with a request pending.
    expected = {}
    for name, selected in (("cancel", False), ("selection", True)):
        expected[name] = {
            "firstCount": 1,
            "firstSelected": selected,
            "otherCount": 1,
            "otherPreserved": True,
            "otherSelected": False,
            "presentations": 2 if baseline else 3,
            "releasedAtReply": not baseline,
            "retryCount": 0 if baseline else 1,
            "retryOpened": not baseline,
            "retrySelected": not baseline and not selected,
            "retrySurvived": not baseline,
        }
    expected.update(foreignIgnored=not baseline, ownerCount=1, ownerSelected=baseline)
    assert report == expected, report
    return sum(report[action]["retryCount"] for action in ("cancel", "selection"))


def live(lifecycle_only):
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "share-bridge"
        subprocess.run(
            [
                "xcrun",
                "clang",
                "-fobjc-arc",
                "-framework",
                "AppKit",
                "-Wall",
                "-Wextra",
                "-Werror",
                "reference/interaction/ShareBridge.m",
                "-o",
                binary,
            ],
            cwd=ROOT,
            check=True,
        )
        lifecycle = json.loads(subprocess.check_output([binary, "--lifecycle"], cwd=ROOT))
        items = None if lifecycle_only else json.loads(subprocess.check_output([binary], cwd=ROOT))
        return items, lifecycle


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Run a fresh hidden AppKit picker probe"
    )
    parser.add_argument(
        "--lifecycle-only", action="store_true",
        help="Check hidden host lifetimes without querying installed services"
    )
    args = parser.parse_args()
    if args.live:
        items, lifecycle = live(args.lifecycle_only)
    else:
        lifecycle = json.loads((ARCHIVE / "lifecycle-after.json").read_text())
        items = json.loads((ARCHIVE / "after.json").read_text())
    before = verify_lifecycle(json.loads((ARCHIVE / "lifecycle-before.json").read_text()), baseline=True)
    after = verify_lifecycle(lifecycle)
    print(f"AppKit retries from completion: {before} → {after} of 2. Host isolation passed.")
    if not args.lifecycle_only:
        before = verify(json.loads((ARCHIVE / "before.json").read_text()), baseline=True)
        after = verify(items)
        print(
            f"AppKit share items preserved exactly: {before} → {after} of {len(list(expected()))}"
        )
