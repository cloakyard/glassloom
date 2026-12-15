"""Grade the Web drawings against the same SwiftUI tiles as the desktop ports."""
import argparse
import json
from pathlib import Path
import runpy


def grade(study, folder, theme):
    tools = runpy.run_path(str(Path(__file__).with_name(f"verify-{study}.py")))
    inspect = tools["inspect"]
    native = inspect(tools["REFERENCE"]/theme/"swiftui", 2, theme)
    result = tools["compare"](native, inspect(folder/study, 2, theme), 2)
    if study == "gradients":
        return result["score"]
    return {key: result[key] for key in ("max_edge_error_pt", "crop_samples", "max_swatch_channel_error",
            "restored_max", "worst_tile_mae", "glass_face_mae", "glass_rim_mae")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", choices=("light", "dark"))
    args = parser.parse_args()
    print(json.dumps({name: grade(name, args.root, args.theme) for name in ("gradients", "images")}))
