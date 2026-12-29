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


def live():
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
        return json.loads(subprocess.check_output([binary], cwd=ROOT))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Run a fresh hidden AppKit picker probe"
    )
    args = parser.parse_args()
    before = verify(json.loads((ARCHIVE / "before.json").read_text()), baseline=True)
    after = verify(
        live() if args.live else json.loads((ARCHIVE / "after.json").read_text())
    )
    print(
        f"AppKit share items preserved exactly: {before} → {after} of {len(list(expected()))}"
    )
