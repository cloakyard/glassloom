"""A partially published release must resume only from reviewed bytes."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

import registry_status
from registry_status import RELEASE, main, published, release_packages


class RegistryStatusTests(unittest.TestCase):
    archive = b"reviewed archive"
    checksum = sha256(archive).hexdigest()

    def check(self, responses):
        with patch("registry_status.fetch", side_effect=responses):
            return published("glassloom", "0.1.0", self.checksum)

    def row(self, **changes):
        record = dict(name="glassloom", vers="0.1.0", cksum=self.checksum, yanked=False)
        return json.dumps(record | changes).encode()

    def test_existing_version_requires_both_checksums_and_non_yanked_status(self):
        self.assertTrue(self.check([self.row(), self.archive]))
        for responses in ([self.row(cksum="other")], [self.row(yanked=True)],
                          [self.row(), b"other"], [self.row(vers="0.2.0")]):
            with self.subTest(responses=responses), self.assertRaises(ValueError):
                self.check(responses)

    def test_only_a_missing_index_entry_means_pending(self):
        missing = HTTPError("url", 404, "Not Found", None, None)
        self.assertFalse(self.check([missing]))
        self.assertTrue(missing.closed)
        for responses in ([self.row(), missing], [HTTPError("url", 429, "Retry later", None, None)]):
            with self.assertRaises(HTTPError) as raised:
                self.check(responses)
            raised.exception.close()

    def test_upgrade_only_accepts_the_reviewed_predecessor_as_pending(self):
        def check(index):
            with patch("registry_status.fetch", return_value=index):
                return published("glassloom", "0.2.0", "next", {"0.1.0": self.checksum})

        self.assertFalse(check(self.row()))
        for record in (self.row(cksum="wrong"), self.row(yanked=True), self.row(name="unrelated"),
                       self.row() + b"\n" + self.row(vers="0.3.0")):
            with self.assertRaises(ValueError):
                check(record)

    def test_third_release_checks_every_reviewed_predecessor(self):
        candidate = RELEASE.parent / "0.3.0"
        history = registry_status.reviewed_history(candidate)
        self.assertEqual(set(history), {name for name, _, _ in release_packages(RELEASE.parent / "0.2.0")})
        for name, previous in history.items():
            self.assertEqual(set(previous), {"0.1.0", "0.2.0"})
            records = [self.row(name=name, vers=version, cksum=digest) for version, digest in previous.items()]
            with self.subTest(name=name), patch("registry_status.fetch", return_value=b"\n".join(records)):
                self.assertFalse(published(name, "0.3.0", "candidate", previous))

        previous = history["glassloom"]
        old, recent = [self.row(vers=v, cksum=previous[v]) for v in ("0.1.0", "0.2.0")]
        for invalid in ([recent], [old, old], [self.row(), recent], [old, recent, self.row(vers="0.4.0")]):
            with self.subTest(invalid=invalid), patch("registry_status.fetch", return_value=b"\n".join(invalid)):
                with self.assertRaises(ValueError):
                    published("glassloom", "0.3.0", "candidate", previous)

    def test_release_order_keeps_renderers_before_the_library(self):
        names = [name for name, _, _ in release_packages(RELEASE.parent / "0.3.0")]
        self.assertEqual(names[0], "glassloom-gpui")
        self.assertEqual(names[-2:], ["glassloom-gpui-platform", "glassloom"])
        for renderer, platform in (("renderer-wgpu", "linux"), ("renderer-d3d11", "windows"),
                                   ("platform-apple", "macos")):
            self.assertLess(names.index("glassloom-gpui-" + renderer),
                            names.index("glassloom-gpui-platform-" + platform))

    def test_candidate_lock_selects_reviewed_version_independently_of_public_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "workspace"
            work.mkdir()
            (work / "Cargo.lock").write_bytes((RELEASE.parent / "0.1.0/Cargo.lock").read_bytes())
            with (patch("sys.argv", ["registry_status.py", "--candidate", tmp]),
                  patch("registry_status.published", return_value=True) as checked,
                  redirect_stdout(StringIO())):
                self.assertEqual(main(), 0)
                self.assertEqual({call.args[1] for call in checked.call_args_list}, {"0.1.0"})
            with (patch("sys.argv", ["registry_status.py", "--candidate", tmp, "--version", "0.2.0"]),
                  patch("registry_status.published") as checked):
                with self.assertRaisesRegex(ValueError, "lockfile"):
                    main()
                checked.assert_not_called()

    def test_resume_only_rehearses_missing_packages_and_rejects_changed_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp).resolve()
            work = candidate / "workspace"
            work.mkdir()
            lock = work / "Cargo.lock"
            lock.write_bytes((RELEASE / "Cargo.lock").read_bytes())
            filename = f"glassloom-{RELEASE.name}.crate"
            packages = [("renderer", RELEASE.name, "already verified"),
                        ("glassloom", RELEASE.name, self.checksum)]

            def dry_run(command, *, cwd, check, env):
                self.assertTrue(check)
                self.assertEqual(cwd, work)
                self.assertIn("--dry-run", command)
                self.assertNotIn("renderer", command)
                self.assertEqual(command[command.index("--package") + 1], "glassloom")
                target = command[command.index("--target-dir") + 1]
                self.assertEqual(env["CARGO_TARGET_DIR"], target)
                self.assertEqual(env["CARGO_BUILD_BUILD_DIR"], target)
                self.assertNotEqual(os.environ["CARGO_BUILD_BUILD_DIR"], target)
                registry = Path(env["CARGO_BUILD_BUILD_DIR"]) / "package/tmp-registry"
                registry.mkdir(parents=True)
                (registry / filename).write_bytes(contents)

            output = StringIO()
            with (patch.dict(os.environ, CARGO_BUILD_BUILD_DIR=str(candidate / "shared"),
                             CARGO_TARGET_DIR=str(candidate / "cache")),
                  patch("sys.argv", ["registry_status.py", "--candidate", tmp]),
                  patch("registry_status.release_packages", return_value=packages),
                  patch("registry_status.published", side_effect=lambda name, *_: name == "renderer"),
                  patch("subprocess.run", side_effect=dry_run) as cargo, redirect_stdout(output)):
                contents = b"modified"
                with self.assertRaisesRegex(ValueError, "differs from the reviewed"):
                    main()
                self.assertNotIn("cargo publish", output.getvalue())
                contents = self.archive
                self.assertEqual(main(), 0)
                self.assertIn("--package glassloom", output.getvalue())
                lock.write_bytes(b"stale")
                with self.assertRaisesRegex(ValueError, "lockfile"):
                    main()
                self.assertEqual(cargo.call_count, 2)


if __name__ == "__main__":
    unittest.main()
