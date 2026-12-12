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

    def test_expiry_report_cannot_stage_a_dataset(self):
        with TemporaryDirectory() as root:
            work = Path(root)
            record = {"type": "validity-only", "sha256": "a"}
            (work / "manifest.json").write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "not a dataset"):
                release.stage(work, "a")

    def test_scope_review_checks_edition_and_pdf_and_only_proposes_changes(self):
        with TemporaryDirectory() as root, patch.object(release, "reconcile") as reconcile, patch.object(
            release, "discover_release"
        ) as discover, patch.object(release, "html"), patch.object(release, "OfficialSource") as source:
            work = Path(root)
            prior = {"version": "prior"}
            baseline = json.loads(Path("docs/validity.json").read_text())
            discover.return_value.date = baseline["edition"]
            reconcile.return_value = dict(baseline)
            with self.assertRaisesRegex(ValueError, "PDF bytes"):
                release.scope_review(work, source, prior)
            source.get.return_value.sha256 = baseline["pdfSha256"]
            release.scope_review(work, source, prior)
            self.assertFalse((work / "manifest.json").exists())
            reconcile.return_value = dict(baseline, expired={})
            release.scope_review(work, source, prior)
            self.assertFalse((work / "catalogue.json").exists())
            manifest = json.loads((work / "manifest.json").read_text())
            self.assertEqual(manifest["type"], "validity-only")
            self.assertEqual(manifest["sha256"], content_hash(manifest["report"]))
            discover.return_value.date = "other"
            with self.assertRaisesRegex(ValueError, "Edition changed"):
                release.scope_review(work, source, prior)
