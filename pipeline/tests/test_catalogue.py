import unittest

from pipeline.catalogue import catalogue_entry, prior_paper_members


class CatalogueExportTests(unittest.TestCase):
    def setUp(self):
        self.bulletin = {
            "id": "RP0601234", "source_record_id": 101, "category": "road-rules", "points": 2,
            "text": "Zadání", "source_url": "https://etesty.md.gov.cz/ro/Bulletin/List?id=52",
            "media": [],
            "answers": [{"label": "A", "media": [{"url": "https://etesty.md.gov.cz/media/example.png", "kind": "image"}]}],
        }
        self.question = {
            "id": self.bulletin["id"], "category": "road-rules", "revision": "unchanged",
            "text": "Zadání", "correctId": "1", "choices": [{"id": "1", "text": "Odpověď"}],
        }

    def test_generic_lesson_is_not_evidence_for_a_driving_group(self):
        result, reason = catalogue_entry(self.bulletin, {
            "contentStatus": "matched", "practiceStatus": "verified-text",
        }, self.question, {1: {101}}, set())
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["points"], 2)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(reason, "")

    def test_disputed_record_has_provenance_and_no_answer_key(self):
        result, reason = catalogue_entry(self.bulletin, {
            "contentStatus": "disputed", "differences": ["correct option"],
        }, None, {1: {101}}, set())
        self.assertEqual(result["status"], "disputed")
        self.assertEqual(result["media"][0]["slot"], "A")
        self.assertNotIn("correctId", result)
        self.assertEqual(reason, "correct option")

    def test_paper_membership_requires_unchanged_revision_in_same_edition(self):
        code = self.question["id"]
        prior = {"officialRelease": "2026-10-08", "questions": [
            {**self.question, "paperProof": {"kind": "official-group-b-paper-sample"}},
        ]}
        self.assertEqual(prior_paper_members(prior, "2026-10-08", {code: self.question}), {code})
        self.assertEqual(prior_paper_members(prior, "2026-10-09", {code: self.question}), set())
        self.assertEqual(prior_paper_members(prior, "2026-10-08", {
            code: {**self.question, "correctId": "2"},
        }), set())
