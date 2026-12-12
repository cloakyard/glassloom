"""Check Linux glass snapshot coverage and summarize paired offscreen submissions."""
import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean, median

CHECKS = [[1, 67], [73, 1], [13, 11], [360, 200], [721, 401], [1031, 577]]
WINDOWS = [(360, 200, 1), (720, 400, 2), (1280, 720, 1), (1920, 1080, 2)]


def verify(data, require_direct=False):
    assert data["backend"] == "Vulkan" and data["adapter"]
    direct = any("direct_comparisons" in c for c in data["checks"])
    assert direct or not require_direct, "Missing direct render checks"
    comparisons = 0
    for capture, size in zip(data["checks"], CHECKS, strict=True):
        assert capture["size"] == size and capture["comparisons"] == 32
        assert capture["different_channels"] == 0 and 0 < capture["changed_images"] <= 32
        if direct:
            assert capture.get("direct_comparisons") == 32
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
            if direct:
                order = r["order"]
                assert sorted(order) == [0, 1, 2] and r["direct_us"] > 0
                assert (order.index(0) < order.index(1)) == r["full_first"]
            else:
                assert "direct_us" not in r and "order" not in r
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
        if direct:
            orders = [tuple(r["order"]) for r in rows]
            assert len(set(orders)) == 6
            for a, b in ((0, 1), (1, 2)):
                assert sum(order.index(a) < order.index(b) for order in orders) == len(rows)//2
            results[-1].update(direct=times("direct_us"),
                               direct_faster_pairs=sum(r["direct_us"] < r["bounded_us"] for r in rows),
                               scene_bytes_saved=w*h*4)
    report = dict(adapter=data["adapter"], comparisons=comparisons, windows=results)
    if "ordinary_checks" in data:
        checks = data["ordinary_checks"]
        calibrated = any("finish_comparisons" in row for row in checks)
        extra = 12 if calibrated else 0
        for row, size in zip(checks, CHECKS[-3:], strict=True):
            assert row.get("finish_comparisons", 0) == extra
            assert row["size"] == size and row["comparisons"] == row["direct_comparisons"] == 48 + extra
            assert row["different_channels"] == 0 and max(1, extra) <= row["changed_images"] <= 48 + extra
        if calibrated:
            report["finish_comparisons"] = sum(row["finish_comparisons"] for row in checks)
        report["ordinary_comparisons"] = sum(row["comparisons"] for row in checks)
    if direct:
        report["direct_comparisons"] = comparisons
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--direct", action="store_true")
    parser.add_argument("--ordinary", action="store_true", help="require the standalone-surface sweep")
    parser.add_argument("--finish", action="store_true", help="require the calibrated panels and thumbs")
    args = parser.parse_args()
    report = verify(json.loads((args.directory/"regions.json").read_text()), args.direct)
    if args.ordinary:
        assert report.get("ordinary_comparisons") == 144 + report.get("finish_comparisons", 0), "Missing standalone surface sweep"
    if args.finish:
        assert report.get("finish_comparisons") == 36, "Missing custom finishes"
    path = args.directory/"summary.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    print(f'{report["adapter"]} · {report["comparisons"]} identical offscreen comparisons')
    if "ordinary_comparisons" in report:
        print(f'{report["ordinary_comparisons"]} additional standalone and mixed comparisons matched')
    for row in report["windows"]:
        print(f'{row["width"]}×{row["height"]} · {row["copy_reduction_pct"]}% less copied · '
              f'median {row["full"]["median_us"]/1000:.2f} → {row["bounded"]["median_us"]/1000:.2f} ms')
        if "direct" in row:
            print(f'    direct {row["direct"]["median_us"]/1000:.2f} ms · '
                  f'{row["direct_faster_pairs"]}/32 faster than bounded with blit')
