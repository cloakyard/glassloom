"""Check Linux glass snapshot coverage and summarize paired offscreen submissions."""
import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean, median

CHECKS = [[1, 67], [73, 1], [13, 11], [360, 200], [721, 401], [1031, 577]]
WINDOWS = [(360, 200, 1), (720, 400, 2), (1280, 720, 1), (1920, 1080, 2)]


def verify(data):
    assert data["backend"] == "Vulkan" and data["adapter"]
    comparisons = 0
    for capture, size in zip(data["checks"], CHECKS, strict=True):
        assert capture["size"] == size and capture["comparisons"] == 32
        assert capture["different_channels"] == 0 and 0 < capture["changed_images"] <= 32
        comparisons += capture["comparisons"]
    results = []
    for sample, (w, h, scale) in zip(data["timings"], WINDOWS, strict=True):
        assert sample["size"] == [w, h] and sample["scale"] == scale
        assert sample["full_copied"] == 2*w*h
        assert sample["full_downsampled"] == 2*sum((w >> i)*(h >> i) for i in range(1, 5))
        rows = sample["trials"]
        assert len(rows) == 32
        for i, r in enumerate(rows):
            assert r["full_first"] is (i % 2 == 0)
            assert r["full_us"] > 0 and r["bounded_us"] > 0
            assert r["offset_pt"] == ((i+4) % 12 - 5.5)*10
            assert r["copied"] == sum(a*b for x, y, a, b in r["boxes"])
            assert 0 < r["copied"] <= sample["full_copied"]
            assert 0 < r["downsampled"] <= sample["full_downsampled"]
            # Check coverage against the logical lens positions, independently
            # of the Rust renderer's rounding and reverse mip projections.
            shapes = [(r["offset_pt"]-14.5, -21, 29, 22), (-140, 16, 280, 44)]
            for (x, y, a, b), (left, top, width, height) in zip(r["boxes"], shapes, strict=True):
                assert 0 <= x <= w/2+left*scale < w/2+(left+width)*scale <= x+a <= w
                assert 0 <= y <= h/2+top*scale < h/2+(top+height)*scale <= y+b <= h

        def times(key):
            values = sorted(r[key] for r in rows)
            return dict(median_us=median(values), p95_us=values[ceil(.95*len(values))-1])

        results.append(dict(width=w, height=h, scale=scale,
                            copy_reduction_pct=round(100*(1-mean(r["copied"] for r in rows)/sample["full_copied"]), 2),
                            mip_reduction_pct=round(100*(1-mean(r["downsampled"] for r in rows)/sample["full_downsampled"]), 2),
                            full=times("full_us"), bounded=times("bounded_us"),
                            faster_pairs=sum(r["bounded_us"] < r["full_us"] for r in rows)))
    return dict(adapter=data["adapter"], comparisons=comparisons, windows=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = verify(json.loads((args.directory/"regions.json").read_text()))
    path = args.directory/"summary.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    print(f'{report["adapter"]} · {report["comparisons"]} identical offscreen comparisons')
    for row in report["windows"]:
        print(f'{row["width"]}×{row["height"]} · {row["copy_reduction_pct"]}% less copied · '
              f'median {row["full"]["median_us"]/1000:.2f} → {row["bounded"]["median_us"]/1000:.2f} ms')
