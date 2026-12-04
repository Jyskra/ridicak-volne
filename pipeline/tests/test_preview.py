from copy import deepcopy
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pipeline import preview
from pipeline.sources.bulletin import BULLETIN, Release
from pipeline.sources.http import Snapshot, SourceError, digest
from pipeline.sources.lesson import QUESTION_URL


NOW = datetime(2026, 12, 3, 20, tzinfo=preview.PRAGUE)
BULLETIN_PAGE = f"{BULLETIN}/List?id=53&pageSize=50&pagex=1"


def snapshot(url, retrieved_at="2026-12-03T19:00:00+00:00"):
    body = url.encode()
    return Snapshot(url, retrieved_at, "application/json", "utf-8", digest(body), body, None, None)


def question(numeric_id: int) -> tuple[dict, dict, Snapshot]:
    code = f"RP{numeric_id:07}"
    text = "Příliš žluťoučký kůň."
    original = {
        "id": code, "points": 2, "text": text, "source_record_id": numeric_id,
        "change_date": "2026-10-08", "question_type": "text",
        "media": [], "category": "safe-driving", "source_url": BULLETIN_PAGE,
        "answers": [
            {"id": "a", "label": "A", "text": "První možnost", "media": []},
            {"id": "b", "label": "B", "text": "Druhá možnost", "media": []},
        ],
        "correct_answer_id": "b",
    }
    record = {
        "id": code, "points": 2, "text": f"{text}  ", "numeric_id": numeric_id,
        "raw_media": None, "raw_details": deepcopy(preview.PLAIN_TEXT_DISPLAY),
        "valid_from": "2026-10-08T00:00:00", "valid_to": "2099-12-31T00:00:00",
        "answers": [
            {"id": 101, "text": "První možnost ", "sort_order": 1, "raw_media": None},
            {"id": 102, "text": "Druhá možnost", "sort_order": 2, "raw_media": None},
        ],
        "correct_answer_id": 102,
    }
    return original, record, snapshot(f"{QUESTION_URL}{numeric_id}")


def comparison(original, source):
    return {"id": original["id"], "source": source.evidence(), "differences": []}


def lesson_scope(*rows):
    return {
        "scope": preview.LESSON_SCOPE,
        "lesson_source": snapshot(preview.LESSON).evidence(),
        "question_ids": [row["id"] for row in rows],
        "structured_comparison": list(rows),
    }


class PreviewTests(unittest.TestCase):
    @patch("pipeline.preview.read_question")
    def test_preview_includes_only_supported_active_plain_text(self, read_question):
        included = question(1)
        media = question(2)
        conditional = question(3)
        inactive = question(4)
        changed_later = question(5)
        cases = [included, media, conditional, inactive, changed_later]
        media[0]["answers"][0]["media"] = [{"url": "https://etesty.md.gov.cz/sample.jpg"}]
        media[1]["answers"][0]["raw_media"] = {"mediaUrl": "/sample.jpg"}
        conditional[1]["raw_details"]["answerTextDisplayTypeCode"] = "AFTER"
        inactive[1]["valid_to"] = NOW.isoformat()
        changed_later[0]["change_date"] = "2026-12-04"
        originals = {item["id"]: item for item, _, _ in cases}
        rows = [comparison(item, evidence) for item, _, evidence in cases]
        read_question.side_effect = [(record, evidence) for _, record, evidence in cases]
        entries, counts = preview.build_preview_questions(
            originals, preview.comparison_rows(lesson_scope(*reversed(rows))), object(), now=NOW
        )

        self.assertEqual(counts, {"listed": 5, "included": 1, "excluded": 4,
                                  "media": 1, "conditional": 1, "inactive": 2})
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["text"], "Příliš žluťoučký kůň.")
        self.assertEqual(entries[0]["choices"], [
            {"id": "101", "text": "První možnost"},
            {"id": "102", "text": "Druhá možnost"},
        ])
        self.assertEqual(entries[0]["correctId"], "102")
        self.assertEqual(entries[0]["sourceUrl"], BULLETIN_PAGE)
        self.assertEqual(len(entries[0]["revision"]), 64)
        self.assertEqual(read_question.call_count, 5)

    def test_requires_full_unique_and_matching_lesson_comparison(self):
        first, _, proof = question(1)
        entry = comparison(first, proof)
        for invalid in (
            {**lesson_scope(entry), "scope": "all-group-b"},
            {**lesson_scope(entry), "question_ids": ["RP0000003"]},
            {**lesson_scope(entry), "structured_comparison": [entry, entry]},
            lesson_scope({**entry, "differences": ["correct option"]}),
        ):
            with self.subTest(scope=invalid), self.assertRaises(SourceError):
                preview.comparison_rows(invalid)

    @patch("pipeline.preview.read_question")
    def test_cached_record_must_still_match_evidence_and_official_answer(self, read_question):
        original, record, proof = question(2)
        record["correct_answer_id"] = 101
        rows = preview.comparison_rows(lesson_scope(comparison(original, proof)))
        for cached in (proof, snapshot(f"{QUESTION_URL}3")):
            read_question.return_value = (record, cached)
            with self.assertRaisesRegex(SourceError, "evidence changed"):
                preview.build_preview_questions({original["id"]: original}, rows, object(), now=NOW)

    @patch("pipeline.preview.read_question")
    def test_unknown_display_and_no_eligible_records_cannot_produce_a_preview(self, read_question):
        original, record, proof = question(1)
        del record["raw_details"]["questionTemplateId"]
        rows = preview.comparison_rows(lesson_scope(comparison(original, proof)))
        read_question.return_value = (record, proof)
        with self.assertRaisesRegex(SourceError, "No verified text-only questions"):
            preview.build_preview_questions({original["id"]: original}, rows, object(), now=NOW)

    def test_validity_uses_prague_local_time_with_exclusive_end(self):
        original, record, _ = question(2)
        record["valid_from"] = "2026-12-03T20:00:00"
        record["valid_to"] = "2026-12-03T20:00:01"
        self.assertIsNone(preview.exclusions(original, record, NOW))
        end = datetime(2026, 12, 3, 20, 0, 1, tzinfo=preview.PRAGUE)
        self.assertEqual(preview.exclusions(original, record, end), "inactive")

    @patch("pipeline.preview.OfficialSource")
    @patch("pipeline.preview.read_question")
    @patch("pipeline.preview.reconcile_b_lesson")
    @patch("pipeline.preview.read_category")
    @patch("pipeline.preview.discover_release")
    @patch("pipeline.preview.html")
    def test_generator_verifies_only_required_category_and_builds_stable_version(
        self, html, release, category, reconcile, read_question, cached_source
    ):
        original, record, proof = question(1)
        release.return_value = Release("2026-10-08", f"{BULLETIN}/test.pdf")
        html.return_value = snapshot(BULLETIN, "2026-12-01T19:00:00+00:00")
        category.return_value = ({original["id"]: original}, [snapshot(BULLETIN_PAGE).evidence()])
        reconcile.return_value = lesson_scope(comparison(original, proof))
        read_question.return_value = (record, proof)

        first = preview.generate_preview(cached_source.return_value, "2026-10-08")
        second = preview.generate_preview(cached_source.return_value, "2026-10-08")

        self.assertEqual(first, second)
        self.assertEqual(first["officialRelease"], "2026-10-08")
        self.assertEqual(first["scope"], preview.PREVIEW_SCOPE)
        self.assertEqual(first["verifiedAt"], "2026-12-01T19:00:00+00:00")
        self.assertEqual(first["sourceUrl"], preview.LESSON)
        self.assertEqual(first["schema"], 1)
        self.assertEqual(html.call_count, 4)
        category.assert_called_with(cached_source.return_value, 53, preview.PAGE_SIZE)
        reconcile.assert_called_with(cached_source.return_value, {"questions": [original]}, compare_all=True)
        cached_source.assert_called_with(cached_source.return_value.cache, offline=True)

    @patch("pipeline.preview.OfficialSource")
    @patch("pipeline.preview.generate_preview", side_effect=SourceError("mismatch"))
    def test_cli_preserves_existing_output_when_generation_fails(self, _generate, _source):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "preview.json"
            path.write_bytes(b"known-good")
            self.assertEqual(preview.main(["--output", str(path), "--offline"]), 1)
            self.assertEqual(path.read_bytes(), b"known-good")


if __name__ == "__main__":
    unittest.main()
