"""Instrument an isolated, prepared checkout. The working renderer stays untouched."""

import re
import shutil
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
if root == here.parents[2] or root == Path.cwd():
    raise SystemExit("Supply a temporary checkout")
crate = root / "crates/glassloom"
gpu = root / ".deps/gpui/src"
if any(
    not folder.resolve().is_relative_to(root) for folder in (gpu, crate / "examples")
):
    raise SystemExit("Refusing to instrument a linked checkout")
helpers = (crate / "src/shape.rs").read_text()
scene = gpu / "scene.rs"
assert "pub mod path_study" not in scene.read_text()
window = (gpu / "window.rs").read_text()
call = re.search(
    r"insert_primitive\(path\.(scale|into_scaled)\(scale_factor\)\)", window
)
assert call
probe = (here / "probe.rs").read_text().replace("SUBMIT", call[1])
builders = helpers[
    helpers.index("fn continuous_path(") : helpers.index(
        "/// The outside of a solid menu"
    )
]
paint = helpers[
    helpers.index("pub(super) fn paint_continuous(") : helpers.index(
        "impl Outline {", helpers.index("pub(super) fn paint_continuous(")
    )
]
(gpu / "path_study.rs").write_text(
    probe + "\n" + builders + paint.replace("&mut Window", "&mut Probe")
)
with scene.open("a") as f:
    f.write('\n#[doc(hidden)]\n#[path = "path_study.rs"]\npub mod path_study;\n')
for name in ("count", "clock"):
    shutil.copyfile(here / (name + ".rs"), crate / f"examples/path_{name}.rs")
