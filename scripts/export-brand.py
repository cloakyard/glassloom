#!/usr/bin/env python3
"""Export native Glassloom marks. Run on a Mac with Xcode 27 and Pillow."""
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artwork/Glassloom.icon"
PUBLIC = ROOT / "site/public/brand"
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)


def export(composer, project, platform, rendition, size, path):
    subprocess.run([
        composer, project, "--export-image", "--output-file", path, "--platform", platform,
        "--rendition", rendition, "--width", str(size), "--height", str(size), "--scale", "1",
        "--design-generation", "27",
    ], check=True, stdout=subprocess.DEVNULL)
    with Image.open(path) as image:
        if image.size != (size, size):
            raise ValueError(f"Unexpected dimensions for {rendition}: {image.size}")
        if image.info.get("icc_profile"):
            srgb = ImageCms.createProfile("sRGB")
            return ImageCms.profileToProfile(image.convert("RGBA"), io.BytesIO(image.info["icc_profile"]),
                                             srgb, outputMode="RGBA")
        return image.convert("RGBA")


def vector_master(document, square):
    svg = ET.Element(f"{{{NS}}}svg", {"viewBox": "0 0 128 128", "width": "256", "height": "256"})
    ET.SubElement(svg, "title").text = "Glassloom"
    ET.SubElement(svg, "desc").text = "A glass prism refracts indigo, violet and aqua strands."
    ET.SubElement(svg, "style").text = (
        ".field{fill:#f0f2f6;stroke:#dce1e8}"
        "@media(prefers-color-scheme:dark){.field{fill:#232830;stroke:#414957}}"
    )
    if square:
        ET.SubElement(svg, "rect", {"class": "field", "x": ".5", "y": ".5", "width": "127",
                                    "height": "127", "rx": "28"})
    else:
        ET.SubElement(svg, "circle", {"class": "field", "cx": "64", "cy": "64", "r": "63.5"})
    for group in reversed(document["groups"]):
        for layer in reversed(group["layers"]):
            artwork = ET.parse(SOURCE / "Assets" / layer["image-name"]).getroot()
            artwork.attrib.update(width="128", height="128")
            if layer.get("glass"):
                artwork.set("opacity", ".32")
            svg.append(artwork)
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode") + "\n"


def main():
    developer = Path(subprocess.check_output(["xcode-select", "-p"], text=True).strip())
    composer = developer.parent / "Applications/Icon Composer.app/Contents/Executables/ictool"
    document = json.loads((SOURCE / "icon.json").read_text())
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        project = work / SOURCE.name
        shutil.copytree(SOURCE, project)
        for appearance, rendition in [("light", "Default"), ("dark", "Dark")]:
            # The circular watchOS export always selects Default. Bake the chosen
            # field into the temporary document before asking Composer to light it.
            field = next(item["value"] for item in document["fill-specializations"]
                         if item.get("appearance", "light") == appearance)
            circular = {**document, "fill": field}
            del circular["fill-specializations"]
            (project / "icon.json").write_text(json.dumps(circular))
            image = export(composer, project, "watchOS", rendition, 512, work / "export.png")
            image.save(work / f"glassloom-{appearance}.webp", quality=96, method=6)
        # Export all six system appearances to catch unsupported layer settings.
        for rendition in ["Default", "Dark", "ClearLight", "ClearDark", "TintedLight", "TintedDark"]:
            export(composer, SOURCE, "macOS", rendition, 256, work / "export.png")
        launcher = export(composer, SOURCE, "iOS", "Default", 180, work / "export.png")
        tile = Image.new("RGB", launcher.size, "#f0f2f6")
        tile.paste(launcher, mask=launcher.getchannel("A"))
        tile.save(work / "apple-touch-icon.png", optimize=True)
        (work / "glassloom-mark.svg").write_text(vector_master(document, square=False))
        (work / "glassloom-app-icon.svg").write_text(vector_master(document, square=True))
        PUBLIC.mkdir(parents=True, exist_ok=True)
        for asset in ["glassloom-light.webp", "glassloom-dark.webp", "apple-touch-icon.png",
                      "glassloom-mark.svg", "glassloom-app-icon.svg"]:
            shutil.copyfile(work / asset, PUBLIC / asset)


if __name__ == "__main__":
    main()
