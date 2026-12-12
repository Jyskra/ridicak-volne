import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pipeline import release
from pipeline.sources.bulletin import content_hash


class ReleaseTests(unittest.TestCase):
    def test_diff_and_stale_revision(self):
        row = dict(id="RP0000001", revision="one", text="old")
        before = {"questions": [row]}
        after = {"questions": [dict(row, text="new")]}
        with self.assertRaises(ValueError):
            release.compare(before, after)
        after["questions"][0]["revision"] = "two"
        self.assertEqual(release.compare(before, after)["changed"], {"RP0000001": ["revision", "text"]})
        after["questions"].append(row)
        with self.assertRaises(ValueError):
            release.compare(before, after)

    def test_rejected_candidate_never_touches_current_data(self):
        with TemporaryDirectory() as root:
            work = Path(root)
            data = work / "data"
            data.mkdir()
            rows = [{"id": "RP0000001", "choices": [], "text": "old"}]
            before = dict(version="v1", officialRelease="2026-10-08", questions=rows)
            after = dict(before, version="v2")
            current = data / "catalogue.json"
            current.write_text(json.dumps(before))
            with patch.object(release, "DATA", data):
                digest = content_hash(after)
                manifest = dict(base="v1", sha256=digest, renewPracticeEvidence=False)
                (work / "catalogue.json").write_text(json.dumps(after))
                (work / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    release.stage(work, "unrelated")
                self.assertEqual(json.loads(current.read_text()), before)
                (work / "catalogue.json").write_text(json.dumps(dict(after, version="v3")))
                with self.assertRaises(ValueError):
                    release.stage(work, digest)
                self.assertEqual(json.loads(current.read_text()), before)
                with self.assertRaises(ValueError):
                    release.verify(before, after, {"issues": ["bad media"]}, "")
                (work / "catalogue.json").write_text(json.dumps(after))
                release.stage(work, digest)
                self.assertEqual(json.loads(current.read_text()), after)
