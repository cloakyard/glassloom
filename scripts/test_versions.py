"""Check Cargo and container audits offline with representative registry responses."""
import importlib.util
import json
from pathlib import Path
import sys
import tomllib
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


class HostVersions(unittest.TestCase):
    def test_host_tools_only_query_apple_utilities_on_mac(self):
        responses = {"rustup": "rustup 1.29.4 (hash date)",
                     "xcodebuild": "Xcode 27.3 beta 2\nBuild version 27C1",
                     "xcodegen": "Version: 2.49.1"}
        with patch.object(versions.subprocess, "check_output",
                          side_effect=lambda args, **_: responses[args[0]]):
            with patch.object(sys, "platform", "darwin"):
                tools = {name: value for _, name, value, _ in versions.host_tools()}
            self.assertEqual(tools["Xcode"], "27.3 beta 2")
            self.assertEqual(tools["XcodeGen"], "2.49.1")
            self.assertEqual(tools["rustup"], "1.29.4")
            with patch.object(sys, "platform", "linux"):
                self.assertEqual([name for _, name, _, _ in versions.host_tools()], ["Python", "rustup"])

    def test_python_ignores_maintenance_branches_install_manager_and_prereleases(self):
        release = {"name": "Python 3.15.3", "is_published": True,
                   "is_latest": True, "pre_release": False}
        records = [dict(release, name="Python install manager 26.5"),
                   dict(release, name="Python 2.7.18"),
                   dict(release, name="Python 3.16.0", pre_release=True),
                   dict(release, name="Python 3.14.9", is_latest=False)]
        with patch.object(versions, "fetch", return_value=json.dumps([*records, release])) as fetch:
            self.assertEqual(versions.latest(("host", "Python")), "3.15.3")
            fetch.return_value = json.dumps(records)
            with self.assertRaisesRegex(ValueError, "stable Python"):
                versions.latest_host("Python")

    def test_stable_host_feeds(self):
        with patch.object(versions, "fetch", return_value=b"version = '1.29.4'") as fetch:
            self.assertEqual(versions.latest_host("rustup"), "1.29.4")
            fetch.return_value = '{"results":[{"bundleId":"com.apple.dt.Xcode","version":"27.3"}]}'
            self.assertEqual(versions.latest_host("Xcode"), "27.3")
            fetch.return_value = '{"results":[{"bundleId":"other","version":"27.3"}]}'
            with self.assertRaisesRegex(ValueError, "App Store"):
                versions.latest_host("Xcode")
            fetch.return_value = '{"tag_name":"v2.49.1","draft":false,"prerelease":false}'
            self.assertEqual(versions.latest_host("XcodeGen"), "2.49.1")
            fetch.return_value = '{"tag_name":"2.49.1","draft":false,"prerelease":true}'
            with self.assertRaisesRegex(ValueError, "stable XcodeGen"):
                versions.latest_host("XcodeGen")


class CargoVersions(unittest.TestCase):
    def test_gpui_reports_local_base_separately_from_stable(self):
        registry = [{"vers": "0.3.0", "yanked": False}, {"vers": "0.4.0-rc.1", "yanked": False},
                    {"vers": "0.3.1", "yanked": True}]
        with patch.object(versions, "fetch", return_value="\n".join(map(json.dumps, registry))):
            base, stable = versions.gpui_versions()
        self.assertEqual(base, versions.runpy.run_path(str(HERE / "check-gpui"))["GPUI_VERSION"])
        self.assertEqual(stable, "0.3.0")

    def test_standalone_probe_direct_pins_are_audited(self):
        folder = HERE.parent / "ports/windows"
        manifest = tomllib.loads((folder / "Cargo.toml").read_text())
        lock = tomllib.loads((folder / "Cargo.lock").read_text())
        registry = {pkg["name"]: pkg["version"] for pkg in lock["package"] if "source" in pkg}
        expected = {name: registry[name] for name in manifest["dev-dependencies"]}
        actual = {name: version for source, name, version, path in versions.check()
                  if source == "crate" and path == "ports/windows/Cargo.lock"}
        self.assertEqual(actual, expected)

    def test_missing_probe_does_not_silently_disable_audit(self):
        with patch.dict(versions.CARGO_ROOTS, {"ports/windows/Cargo.lock": {"renamed-probe"}}):
            with self.assertRaisesRegex(ValueError, "renamed-probe"):
                list(versions.direct_crates("ports/windows/Cargo.lock"))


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
