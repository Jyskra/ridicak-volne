from datetime import datetime
import unittest

from pipeline.paper_b_audit import PAPER_B, SLOTS, candidate_entry, key_grid, parse_slots, practice_candidate
from pipeline.preview import PLAIN_TEXT_DISPLAY, PRAGUE
from pipeline.sources.bulletin import content_hash
from pipeline.sources.http import Snapshot, SourceError, digest


def glyphs(text, x, top):
    return [
        {"text": letter, "x0": x + 3 * index, "x1": x + 3 * index + 2, "top": top}
        for index, letter in enumerate(text)
    ]


def grid(*, key=True, corrupt_at=None):
    contents = [*glyphs("Otázka č.", 8, 10), *glyphs("Bodů", 146, 10)]
    for index, label in enumerate("ABCDEF"):
        contents.extend(glyphs(label, 60 + index * 13, 10))
    for index, (_, points) in enumerate(SLOTS):
        baseline = 22 + 12 * index
        contents.extend(glyphs(str(index + 1), 8, baseline))
        contents.extend(glyphs(str(points), 146, baseline))
        if key:
            shift = 6.5 if index == corrupt_at else 0
            contents.extend(glyphs("X", 60 + index % 3 * 13 + shift, baseline))
    return contents


def question_pages():
    lines = ["Test: fixture", "Žadatel skupina B"]
    for index, (_, points) in enumerate(SLOTS, start=1):
        lines += [
            f"{index}. [{points} b.] Znění otázky {index}.",
            "a) První možnost.",
            "b) Druhá možnost.",
            "c) Třetí možnost.",
        ]
    return ["\n".join(lines[:42]), "\n".join(lines[42:])]


class PaperAuditTests(unittest.TestCase):
    def test_selects_letters_by_position_for_every_official_slot(self):
        self.assertEqual(key_grid(grid()), (True, [i % 3 for i in range(25)]))
        self.assertEqual(key_grid(grid(key=False)), (True, []))

    def test_rejects_marker_between_answer_columns_and_incomplete_grid(self):
        with self.assertRaisesRegex(SourceError, "uniquely assigned"):
            key_grid(grid(corrupt_at=3))
        with self.assertRaisesRegex(SourceError, "incomplete"):
            key_grid(grid()[:-4])

    def test_requires_exact_question_quota_sequence_and_consistent_choices(self):
        pages = question_pages()
        slots = parse_slots(pages, [0] * 25)
        self.assertEqual([slot.ordinal for slot in slots], list(range(1, 26)))
        self.assertEqual(slots[10].category, "safe-driving")
        self.assertEqual(slots[17].points, 4)
        self.assertEqual(slots[-1].category, "first-aid")
        self.assertEqual(slots[0].choices, ("První možnost.", "Druhá možnost.", "Třetí možnost."))
        with self.assertRaisesRegex(SourceError, "ordinal"):
            parse_slots([pages[0].replace("2. [2 b.]", "2. [1 b.]", 1), pages[1]], [0] * 25)
        with self.assertRaisesRegex(SourceError, "Group B"):
            parse_slots([pages[0].replace("skupina B", "skupina C"), pages[1]], [0] * 25)
        with self.assertRaisesRegex(SourceError, "complete answer key"):
            parse_slots(pages, [0] * 24)

    def test_unresolved_choice_layout_still_preserves_slot_count_and_other_slots(self):
        pages = question_pages()
        pages[0] = pages[0].replace("b) Druhá možnost.\nc) Třetí možnost.\n", "", 1)
        slots = parse_slots(pages, [0] * 25)
        self.assertEqual(len(slots), 25)
        self.assertEqual(slots[0].choices, ())
        self.assertEqual(len(slots[1].choices), 3)

    def test_candidate_retains_original_category_revision_and_private_paper_proof(self):
        on = {
            "id": "RP0000042", "category": "road-rules", "text": "Znění otázky 1.",
            "source_url": "https://etesty.md.gov.cz/ro/Bulletin/List?id=52",
            "media": [], "question_type": "text", "change_date": "2026-10-08",
            "answers": [{"text": choice, "media": []}
                        for choice in ("První možnost.", "Druhá možnost.", "Třetí možnost.")],
        }
        source = {
            "raw_media": None, "raw_details": dict(PLAIN_TEXT_DISPLAY),
            "valid_from": "2026-10-08T00:00:00", "valid_to": "2099-01-01T00:00:00",
            "answers": [{"id": number, "raw_media": None} for number in (101, 102, 103)],
            "correct_answer_id": 101,
        }
        stamp = "2026-12-04T16:02:35+00:00"
        paper = Snapshot(PAPER_B, stamp, "application/pdf", None, digest(b"pdf"), b"pdf", None, None)
        structured = Snapshot("https://etesty.md.gov.cz/api/v1/PublicWeb/Question/42", stamp,
                              "application/json", "utf-8", digest(b"data"), b"data", None, None)
        slot = parse_slots(question_pages(), [0] * 25)[0]
        now = datetime(2026, 12, 4, 17, tzinfo=PRAGUE)
        item = candidate_entry(on, source, slot, paper, structured, now)
        self.assertEqual(item["category"], "road-rules")
        self.assertEqual(item["correctId"], "101")
        self.assertEqual(item["paperProof"]["ordinal"], 1)
        self.assertEqual(item["paperProof"]["sha256"], paper.sha256)
        self.assertEqual(item["paperProof"]["retrievedAt"], stamp)
        self.assertEqual(item["revision"], content_hash({
            key: value for key, value in item.items() if key not in {"paperProof", "sourceUrl", "revision"}
        }))
        report = {"scope": "sample", "slots": 25, "counts": {"verified-sample-membership": 1},
                  "officialRelease": "2026-10-08", "paperEvidence": paper.evidence()}
        built = practice_candidate(report, [item])
        self.assertEqual(built["paperEvidence"], paper.evidence())
        self.assertEqual(built["counts"], {"verified-sample-membership": 1})
        self.assertEqual(built["scopeCounts"], {"listed": 25, "included": 1, "excluded": 24})
        source["raw_details"]["answerTextDisplayTypeCode"] = "AFTER"
        self.assertIsNone(candidate_entry(on, source, slot, paper, structured, now))


if __name__ == "__main__":
    unittest.main()
