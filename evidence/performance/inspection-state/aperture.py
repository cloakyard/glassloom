"""Compare warm drive requests including generation guards in one headless session."""
import json
import statistics
import subprocess

expect = {"aperture.scene-1": {"selected": True}, "aperture.sample": {"visible": True}}
actions = [{"op": "tree"}, {"op": "check", "expect": expect}]
requests = [action for i in range(-6, 30) for action in (actions if i % 2 else actions[::-1])]
requests.append({"op": "quit"})
commands = "".join(json.dumps({**action, "id": i}) + "\n" for i, action in enumerate(requests, 1))
result = subprocess.run(["node", "site/scripts/inspect.mjs", "drive", "app/aperture", "--renderer", "webgl",
                         "--capture", "never", "--scale", "2", "--viewport", "390x844"],
                        input=commands, text=True, stdout=subprocess.PIPE, timeout=120)
lines = result.stdout.splitlines()
rows = [json.loads(line) for line in lines]
for i, row in enumerate(rows):
    assert row["id"] == i and row["status"] == "passed", (i, row.get("reason"))
assert result.returncode == 0 and len(rows) == len(requests) + 1
assert rows[0]["backend"] == "WebGL 2" and rows[-1]["op"] == "quit"
for i in range(1, len(rows) - 1, 2):
    pair = {row["op"]: row for row in rows[i:i+2]}
    observed = pair["check"]["observed"]["nodes"]
    ids = {node["id"] for node in observed}
    assert pair["check"]["passed"] and set(expect) <= ids
    assert observed == [node for node in pair["tree"]["tree"]["nodes"] if node["id"] in ids]
report = {key: rows[0][key] for key in ("browser", "backend", "viewport", "scale", "input", "module")}
for op in ("tree", "check"):
    indices = [i for i in range(13, len(rows)) if rows[i]["op"] == op]
    assert len(indices) == 30
    ms = [rows[i]["elapsedMs"] for i in indices]
    report[op] = {"medianMs": statistics.median(ms), "p95Ms": sorted(ms)[28],
                  "medianBytes": statistics.median(len(lines[i].encode()) for i in indices), "elapsedMs": ms}
print(json.dumps(report, indent=2))
