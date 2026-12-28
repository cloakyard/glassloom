"""Check the container audit offline with representative registry responses."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(HERE), *sys.path]):
    spec = importlib.util.spec_from_file_location("versions", HERE / "check-versions.py")
    versions = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(versions)
container_pins = versions.container_pins
RUST = "ports/linux/Dockerfile"
VULKAN = "scripts/vulkan.Dockerfile"
DIGEST = "sha256:" + "1" * 64


class ContainerVersions(unittest.TestCase):
    def test_rust_release_can_lead_the_base_image(self):
        image = f"FROM rust:1-trixie@{DIGEST}\nENV RUSTUP_TOOLCHAIN=1.99.0"
        self.assertEqual(list(container_pins(RUST, image)), [
            ("image", "rust:1-trixie", DIGEST, RUST), ("rust", "Rust stable", "1.99.0", RUST)])
        response = b'[pkg.rust]\nversion = "1.100.0 (abcd 2026-01-01)"'
        with patch.object(versions, "fetch", return_value=response):
            self.assertEqual(versions.latest(("rust", "Rust stable")), "1.100.0")

    def test_multi_arch_digest(self):
        response = json.dumps({"digest": DIGEST, "images": [{"architecture": "arm64", "digest": "other"}]})
        with patch.object(versions, "fetch", return_value=response) as fetch:
            self.assertEqual(versions.latest(("image", "python:3-slim-trixie")), DIGEST)
            fetch.assert_called_once_with(
                "https://hub.docker.com/v2/namespaces/library/repositories/python/tags/3-slim-trixie")
            fetch.return_value = '{"digest": "invalid"}'
            with self.assertRaises(ValueError):
                versions.latest(("image", "python:3-slim-trixie"))

    def test_all_python_packages_including_new_pins(self):
        image = (f"FROM python:3-slim-trixie@{DIGEST}\n"
                 "RUN python -m pip install --no-cache-dir wgpu==1.0 numpy==2.0 Pillow==3.0 extra==4.0")
        self.assertEqual([p[:3] for p in container_pins(VULKAN, image)][1:], [
            ("pip", "wgpu", "1.0"), ("pip", "numpy", "2.0"),
            ("pip", "Pillow", "3.0"), ("pip", "extra", "4.0")])

    def test_missing_or_floating_inputs_fail(self):
        for path, image in [
            (RUST, "FROM rust:1-trixie\nENV RUSTUP_TOOLCHAIN=1.100.0"),
            (RUST, f"FROM rust:1-trixie@{DIGEST}\nENV RUSTUP_TOOLCHAIN=stable"),
            (VULKAN, f"FROM python:3-slim-trixie@{DIGEST}\nRUN python -m pip install wgpu==1.0"),
            (VULKAN, f"FROM python:3-slim-trixie@{DIGEST}\nRUN python -m pip install wgpu==1.0 numpy==2.0 Pillow>=3.0"),
        ]:
            with self.subTest(path=path, image=image), self.assertRaises(ValueError):
                list(container_pins(path, image))


if __name__ == "__main__":
    unittest.main()
