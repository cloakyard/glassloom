"""Check Linux glass snapshot coverage and summarize paired offscreen submissions."""
import argparse
import json
from math import ceil, floor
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
        sampling = any("inward" in row or "transposed" in row for row in checks)
        finishes = 12 if calibrated else 0
        extra = finishes + (9 if sampling else 0)
        for row, size in zip(checks, CHECKS[-3:], strict=True):
            assert row.get("finish_comparisons", 0) == finishes
            if sampling:
                assert row["inward"] == 6 and row["transposed"] == 3
            assert row["size"] == size and row["comparisons"] == row["direct_comparisons"] == 48 + extra
            assert row["different_channels"] == 0 and max(1, extra) <= row["changed_images"] <= 48 + extra
        if sampling:
            report["sampling_comparisons"] = sum(row["inward"] + row["transposed"] for row in checks)
        if calibrated:
            report["finish_comparisons"] = sum(row["finish_comparisons"] for row in checks)
        report["ordinary_comparisons"] = sum(row["comparisons"] for row in checks)
    if direct:
        report["direct_comparisons"] = comparisons
    return report


def compare_sampling(data):
    # One cycle of the four-level Vulkan group-color reference. The same
    # 12 offsets repeat across 32 trials. Only geometry and work counts matter.
    previous = Path(__file__).resolve().parents[1] / "reference/fixtures/calibration/group-regions.json"
    baseline = json.loads(previous.read_text())
    for old, current in zip(baseline, data["timings"], strict=True):
        assert old["size"] == current["size"] and old["scale"] == current["scale"]
        assert len(old["positions"]) == 12 and len(current["trials"]) == 32
        for i, after in enumerate(current["trials"]):
            before = old["positions"][i % 12]
            assert before["offset_pt"] == after["offset_pt"]
            # Previous records generated all four levels. The 1× Regular
            # thumb now stops at level three. Check the new bounds exactly
            # against the logical bounds and its 1.5 × 3 px outward bend.
            thumb, panel = after["boxes"]
            if thumb != before["boxes"][0]:
                assert current["scale"] == 1, "2× thumb must retain all four levels"
                w, h = current["size"]
                assert w % 8 == h % 8 == 0
                x, y = w/2 + after["offset_pt"] - 14.5, h/2 - 21
                pad = 1 + 1.5 * 3 + 1.5 * 8
                left = (floor((x - pad)/8) - 1) * 8
                top = (floor((y - pad)/8) - 1) * 8
                right = (ceil((x + 29 + pad)/8) + 1) * 8
                bottom = (ceil((y + 22 + pad)/8) + 1) * 8
                assert thumb == [left, top, right-left, bottom-top], "Incorrect level-three thumb"
            old_panel = before["boxes"][1]
            assert panel[2]*panel[3] < old_panel[2]*old_panel[3], "Regular capsule lost its tighter bound"
            assert before["copied"] > after["copied"], "Copy area did not shrink"
            assert before["downsampled"] > after["downsampled"], "Mip area did not shrink"


def compare_mips(first, repeat, adapter):
    """Check the amount of work, without making timing a pass condition."""
    for data in first, repeat:
        assert data["backend"] == "Vulkan" and data["adapter"] == adapter
    results = []
    cases = [(0., 1), (0., 2), (.5, 1), (.5, 2)]
    for (strength, scale), a, b in zip(cases, first["runs"], repeat["runs"], strict=True):
        work = a["copied_and_filtered_pixels"]
        (base, filtered), (new_base, new_filtered) = work
        assert 0 < new_base <= base and filtered > 0
        if strength == 0:
            assert new_filtered == 0 and new_base < base, "Clear must only copy the base"
        elif scale == 1:
            assert 0 < new_filtered < filtered and new_base < base, "Regular 1× needs three levels"
        else:
            assert work[0] == work[1], "Regular 2× must retain all four levels"
        times = []
        faster = 0
        for run in a, b:
            assert run["size"] == [1920, 1080] and run["controls"] == 8
            assert run["strength"] == strength and run["scale"] == scale
            assert run["matching_frames"] == 4 and run["copied_and_filtered_pixels"] == work
            pairs = run["paired_us"]
            assert len(pairs) == 32 and all(min(old, new) > 0 for old, new in pairs)
            times.append([median(values) for values in zip(*pairs)])
            faster += sum(new < old for old, new in pairs)
        results.append(dict(strength=strength, scale=scale, mean_base_pixels=[base/32, new_base/32],
                            mean_filtered_pixels=[filtered/32, new_filtered/32],
                            median_us=times, faster_pairs=faster))
    return results


def compare_materials(first, repeat, adapter):
    """Report both runs without turning a software driver timing into a gate."""
    for capture in first, repeat:
        assert capture["adapter"] == adapter and capture["backend"] == "Vulkan"
    results = []
    for strength, a, b in zip((.5, 1.), first["runs"], repeat["runs"], strict=True):
        times = []
        tails = []
        faster = 0
        for run in a, b:
            assert run["strength"] == strength and run["size"] == [433, 197]
            assert run["controls"] == 24 and run["matching_frames"] == 40
            assert run["stationary_bytes"] == 0 and run["single_change_bytes"] == 28*4
            pairs = run["paired_encode_us"]
            assert len(pairs) == 32 and all(min(old, new) > 0 for old, new in pairs)
            times.append([median(values) for values in zip(*pairs)])
            tails.append([sorted(values)[ceil(.95*len(values))-1] for values in zip(*pairs)])
            faster += sum(new < old for old, new in pairs)
        results.append(dict(strength=strength, median_encode_us=times, p95_encode_us=tails,
                            faster_pairs=faster))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--direct", action="store_true")
    parser.add_argument("--ordinary", action="store_true", help="require the standalone-surface sweep")
    parser.add_argument("--finish", action="store_true", help="require the calibrated panels and thumbs")
    parser.add_argument("--sampling", action="store_true", help="require clipped capsules and vertical buttons")
    pairs = parser.add_mutually_exclusive_group()
    pairs.add_argument("--mips", action="store_true", help="check both paired filtering runs")
    pairs.add_argument("--materials", action="store_true", help="check both uniform reuse runs")
    args = parser.parse_args()
    data = json.loads((args.directory/"regions.json").read_text())
    report = verify(data, args.direct)
    if args.ordinary:
        base = report.get("ordinary_comparisons", 0) - report.get("finish_comparisons", 0)
        assert base - report.get("sampling_comparisons", 0) == 144, "Missing standalone surface sweep"
    if args.sampling:
        assert report.get("sampling_comparisons") == 27, "Missing capsule and vertical button sweep"
        compare_sampling(data)
    if args.finish:
        assert report.get("finish_comparisons") == 36, "Missing custom finishes"
    if args.mips or args.materials:
        runs = [json.loads((args.directory/name).read_text()) for name in ("first.json", "repeat.json")]
        if args.mips:
            report["mips"] = compare_mips(*runs, report["adapter"])
        else:
            report["materials"] = compare_materials(*runs, report["adapter"])
            isolated = [args.directory/f"isolated-{n}.json" for n in (1, 2)]
            if any(path.exists() for path in isolated):
                runs = [json.loads(path.read_text()) for path in isolated]
                report["isolated"] = compare_materials(*runs, report["adapter"])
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
