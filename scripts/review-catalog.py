#!/usr/bin/env python3
"""Build a local HTML index from one iPhone and one iPad compare-catalog run."""
import argparse
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

import audit_interactions as audit
import components


def read_run(folder, entries, output):
    folder = folder.resolve()
    report = json.loads((folder / "results.json").read_text())
    model = report["device"].split(".")[-1]
    platform = {"iPhone": "iOS", "iPad": "iPadOS"}[model.split("-")[0]]
    for entry in entries:
        name = entry["component"]
        if report["inventory"].get(name) != entry["staticFixture"]:
            raise ValueError(f"{folder} has a different page assignment for {name}")

    # Resolve filenames from the local fixture plan. A failed screen grab
    # can leave a PNG on disk, so require a matching successful receipt.
    images = {}
    for page in sorted({e["staticFixture"]["page"] for e in entries} - {None}):
        images[page] = {}
        for mode in ("light", "dark"):
            name = f"{mode}-{page}.png"
            path = (folder / name).resolve()
            info = report["captures"].get(name)
            if name in report["failures"]:
                item = dict(error=report["failures"][name])
            elif not info:
                item = dict(error="No capture recorded")
            elif (info["page"], info["appearance"], info["platform"]) != (page, mode, platform):
                item = dict(error="Mismatched page, appearance or device")
            elif not re.match(r"^(?:Version )?27\.", info["os"]):
                item = dict(error="Requires a 27.x reference")
            elif path.parent != folder or not path.is_file() or not path.stat().st_size:
                item = dict(error="Original PNG unavailable")
            else:
                url = quote(Path(os.path.relpath(path, output.parent)).as_posix())
                item = dict(src=url, os=info["os"].removeprefix("Version "), scale=info["scale"],
                            width=info["width"], height=info["height"])
            images[page][mode] = item
    return dict(model=model.replace("-", " "), platform=platform, input=report["input"], images=images)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, action="append", required=True, help="compare-catalog output folder")
    parser.add_argument("--output", type=Path, default=components.ROOT / "target/catalog-review.html")
    parser.add_argument("--interactions", type=Path, action="append", default=[],
                        help="interactions.json from compare-catalog, repeat for the other device")
    args = parser.parse_args()
    output = args.output.resolve()
    if len(args.catalog) != 2 or output.suffix.lower() != ".html":
        parser.error("Supply two --catalog directories and an HTML destination")
    entries = list(audit.inventory(components.load_catalog()))
    runs = sorted((read_run(folder, entries, output) for folder in args.catalog), key=lambda d: d["platform"])
    if runs[0]["platform"] == runs[1]["platform"]:
        parser.error("Choose both an iPhone and an iPad run")
    records = audit.catalog_results(args.interactions)
    for entry in entries:
        if entry["component"] in records:
            entry["catalogTests"] = records[entry["component"]]
            entry["passed"] = audit.passed_catalog(entry["catalogTests"])
        del entry["catalogEvidence"]
        entry["rust"] = list(entry["rust"])
        entry["checks"] = audit.REVIEWS[entry["review"]][0]
    data = json.dumps(dict(entries=entries, runs=runs), separators=(",", ":")).replace("<", "\\u003c")
    template = Path(__file__).with_name("catalog-review.html").read_text()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("/*catalog*/", data))
    print(output)


if __name__ == "__main__":
    main()
