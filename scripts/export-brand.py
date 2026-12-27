#!/usr/bin/env python3
"""Render the shared Glassloom masters with Xcode 27 Icon Composer and Pillow."""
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
OUTPUT = ROOT / "target/native-brand"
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


def field_color(document, appearance):
    fill = next(item["value"]["solid"] for item in document["fill-specializations"]
                if item.get("appearance", "light") == appearance)
    channels = fill.removeprefix("extended-srgb:").split(",")
    return "#%02x%02x%02x" % tuple(round(float(v) * 255) for v in channels[:3])


def vector_master(document, square):
    svg = ET.Element(f"{{{NS}}}svg", {"viewBox": "0 0 128 128", "width": "256", "height": "256"})
    ET.SubElement(svg, "title").text = "Glassloom"
    ET.SubElement(svg, "desc").text = "A circular lens over red, green and blue strands."
    light = field_color(document, "light")
    dark = field_color(document, "dark")
    ET.SubElement(svg, "style").text = (
        f".field{{fill:{light}}}"
        f"@media(prefers-color-scheme:dark){{.field{{fill:{dark}}}}}"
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
            # Static fallback. The native and raster exports use Composer's lighting.
            artwork.set("opacity", str(1 - 0.55 * group["translucency"]["value"]))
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
            image = export(composer, project, "watchOS", rendition, 1024, work / "export.png")
            name = "Glassloom-circle.png" if appearance == "light" else "Glassloom-circle-dark.png"
            image.save(work / name, optimize=True)
            image.resize((512, 512), Image.Resampling.LANCZOS).save(
                work / f"glassloom-{appearance}.webp", quality=96, method=6)
        # Export all six system appearances to catch unsupported layer settings.
        for rendition in ["Default", "Dark", "ClearLight", "ClearDark", "TintedLight", "TintedDark"]:
            icon = export(composer, SOURCE, "macOS", rendition, 1024, work / "export.png")
            icon.save(work / f"Glassloom-{rendition}.png")
        launcher = export(composer, SOURCE, "iOS", "Default", 1024, work / "export.png")
        launcher.save(work / "Glassloom-square.png", optimize=True)
        # The home screen supplies its own mask. Fill the transparent corners.
        tile = Image.new("RGB", launcher.size, field_color(document, "light"))
        tile.paste(launcher, mask=launcher.getchannel("A"))
        tile.save(work / "Glassloom-tile.png", optimize=True)
        tile.resize((180, 180), Image.Resampling.LANCZOS).save(work / "apple-touch-icon.png", optimize=True)
        (work / "glassloom-mark.svg").write_text(vector_master(document, square=False))
        (work / "glassloom-app-icon.svg").write_text(vector_master(document, square=True))
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for shape in ("circle", "circle-dark", "square", "tile"):
            asset = f"Glassloom-{shape}.png"
            shutil.copyfile(work / asset, SOURCE.parent / asset)
        for asset in work.glob("Glassloom-[A-Z]*.png"):
            shutil.copyfile(asset, OUTPUT / asset.name)
        for asset in ["glassloom-light.webp", "glassloom-dark.webp", "apple-touch-icon.png",
                      "glassloom-mark.svg", "glassloom-app-icon.svg"]:
            shutil.copyfile(work / asset, OUTPUT / asset)


if __name__ == "__main__":
    main()
