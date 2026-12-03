import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_public_sources as audit


class PublisherEvidence(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.original = b"reviewed gazette edition"
        (folder / "gazette").write_bytes(self.original)
        root = patch.object(audit, "ROOT", folder)
        root.start()
        self.addCleanup(root.stop)
        self.source = {"url": "https://publisher.example/document", "kind": "law",
                       "snapshot": "gazette", "snapshotUrl": "https://archive.example/document",
                       "sha256": hashlib.sha256(self.original).hexdigest(),
                       "statusProof": [{"url": "https://register.example/law", "title": "Test regulation",
                                        "field": "Status", "value": "In force"}]}
        self.register = b"<h1>Test regulation</h1><dt>Status</dt><dd>In force</dd>"

    def fetch(self, url):
        if url == self.source["url"]:
            raise subprocess.CalledProcessError(22, ["curl"])
        if url == self.source["snapshotUrl"]:
            return self.original
        return self.register

    def test_transport_denial_requires_both_exact_copy_and_live_status(self):
        self.assertIn("archived original", audit.verify_source(self.source, self.fetch))
        self.register = b"<h1>Test regulation</h1><dt>Status</dt><dd>Repealed</dd>"
        with self.assertRaisesRegex(ValueError, "status"):
            audit.verify_source(self.source, self.fetch)

    def test_changed_publisher_bytes_never_fall_back(self):
        with self.assertRaisesRegex(ValueError, "differs"):
            audit.verify_source(self.source, lambda _: b"different official file")

    def test_a_document_copy_alone_is_insufficient(self):
        self.register = b"<p>Site unavailable</p>"
        with self.assertRaisesRegex(ValueError, "no accessible official register"):
            audit.verify_source(self.source, self.fetch)
