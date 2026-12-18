"""A partially published first release must resume only from reviewed public bytes."""
from hashlib import sha256
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from registry_status import published, release_packages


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
        for responses in ([self.row(), missing], [HTTPError("url", 429, "Retry later", None, None)]):
            with self.assertRaises(HTTPError):
                self.check(responses)

    def test_upgrade_only_accepts_the_reviewed_predecessor_as_pending(self):
        def check(index):
            with patch("registry_status.fetch", return_value=index):
                return published("glassloom", "0.2.0", "next", ("0.1.0", self.checksum))

        self.assertFalse(check(self.row()))
        for record in (self.row(cksum="wrong"), self.row(yanked=True), self.row(name="unrelated"),
                       self.row() + b"\n" + self.row(vers="0.3.0")):
            with self.assertRaises(ValueError):
                check(record)

    def test_release_order_keeps_renderers_before_the_library(self):
        names = [name for name, _, _ in release_packages()]
        self.assertEqual(names[-1], "glassloom")
        self.assertLess(names.index("glassloom-gpui"), names.index("glassloom-gpui-wgpu"))
        self.assertLess(names.index("glassloom-gpui-wgpu"), names.index("glassloom-gpui-linux"))


if __name__ == "__main__":
    unittest.main()
