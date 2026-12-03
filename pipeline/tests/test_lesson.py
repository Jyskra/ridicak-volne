import json
import unittest

from pipeline.sources.http import Snapshot, SourceError, digest
from pipeline.sources.lesson import (
    LESSON_URL,
    QUESTION_URL,
    parse_lesson_ids,
    parse_question,
    probe_lesson,
    probe_media,
    read_question,
)


def lesson(ids: str) -> str:
    return f"<html><script>\n  const questionList={ids};\n</script></html>"


def answer(numeric_id: int, order: int, text: str, media: dict | None = None) -> dict:
    return {
        "answerId": numeric_id,
        "sortOrder": order,
        "multilingualAnswerTexts": {"cs": text},
        "mediaContent": media,
    }


def question() -> dict:
    return {
        "id": 42,
        "questionCode": "RP0000001",
        "pointsCount": 2,
        "basketScopeId": 10,
        "validFrom": "2006-05-23T00:00:00",
        "validTo": "2099-12-31T00:00:00",
        "questionText": "Příliš žluťoučký kůň. ",
        "mediaContent": None,
        "correctAnswerId": 302,
        "questionAnswers": [answer(302, 2, "Druhá možnost "), answer(301, 1, "První možnost")],
    }


class FixtureSource:
    def __init__(self, lesson_id: int):
        self.lesson_id = lesson_id
        self.calls = []

    def get(self, url, *, content_types, max_bytes):
        self.calls.append((url, content_types, max_bytes))
        if url == f"{LESSON_URL}{self.lesson_id}":
            content_type = "text/html"
            body = lesson("[42,65,123]").encode("utf-8")
        elif url == f"{QUESTION_URL}42":
            content_type = "application/json"
            body = json.dumps(question(), ensure_ascii=False).encode("utf-8")
        else:
            raise AssertionError(f"Unexpected read: {url}")
        return Snapshot(
            url, "2026-12-03T19:00:00+00:00", content_type, "utf-8",
            digest(body), body, None, None,
        )


class LessonTests(unittest.TestCase):
    def test_reads_unique_ids_in_source_order_from_inline_script(self):
        html = lesson("[42,\n65,1]")
        self.assertEqual(parse_lesson_ids(html), (42, 65, 1))

    def test_invalid_missing_and_duplicate_lesson_lists_fail(self):
        for html in (
            "<html><title>Access denied</title>",
            '<script src="/other.js">const questionList=[1];</script>',
            lesson("[]"),
            lesson("[1,1]"),
            lesson("[true,2]"),
            lesson("[0,-3]"),
            lesson("[1.0,2]"),
            lesson("[1,]"),
            lesson("loadQuestions()"),
            lesson("[1]").replace(";", "; init()"),
            lesson("[1]") + lesson("[2]"),
        ):
            with self.subTest(html=html), self.assertRaises(SourceError):
                parse_lesson_ids(html)

    def test_validates_official_id_and_preserves_exact_czech_text_and_order(self):
        parsed = parse_question(json.dumps(question(), ensure_ascii=False), 42)
        self.assertEqual(parsed["id"], "RP0000001")
        self.assertEqual(parsed["numeric_id"], 42)
        self.assertEqual(parsed["raw_basket_scope_id"], 10)
        self.assertEqual(parsed["text"], "Příliš žluťoučký kůň. ")
        self.assertEqual([entry["id"] for entry in parsed["answers"]], [301, 302])
        self.assertEqual(parsed["answers"][1]["text"], "Druhá možnost ")
        self.assertEqual(parsed["correct_answer_id"], 302)
        self.assertIsNone(parsed["groups"])

    def test_preserves_unverified_media_and_unknown_display_details(self):
        source = question()
        source["mediaContent"] = {
            "isFullScreen": True, "mediaFormatCode": "video_mp4",
            "mediaDataHash": "1" * 64, "mediaUrl": "/binary_content_storage/sample.mp4",
            "printMediaName": None,
        }
        source["questionAnswers"][0] = answer(302, 2, ".", {"unrecognizedMediaField": "sample"})
        source["maxNoOfDisplays"] = -1
        result = parse_question(json.dumps(source), 42)
        self.assertEqual(result["raw_media"], source["mediaContent"])
        self.assertEqual(result["answers"][1]["text"], ".")
        self.assertEqual(result["answers"][1]["raw_media"], {"unrecognizedMediaField": "sample"})
        self.assertEqual(result["raw_details"], {"maxNoOfDisplays": -1})

    def test_rejects_malformed_question_evidence(self):
        invalid_records = (
            {"id": 43},
            {"id": True},
            {"questionCode": "invalid"},
            {"pointsCount": 5},
            {"basketScopeId": "10"},
            {"validFrom": "2006-02-31T00:00:00"},
            {"validTo": "1900-01-01T00:00:00"},
            {"validTo": "2099-12-31T00:00:00+01:00"},
            {"questionText": ""},
            {"mediaContent": "unknown"},
            {"correctAnswerId": 999},
            {"questionAnswers": [answer(302, 1, "Ano"), answer(302, 2, "Ne")]},
            {"questionAnswers": [answer(302, 1, "Ano"), answer(301, 1, "Ne")]},
            {"questionAnswers": [answer(302, 1, "Ano"), answer(301, 2, " ")]},
        )
        for changes in invalid_records:
            with self.subTest(changes=changes), self.assertRaises(SourceError):
                parse_question(json.dumps({**question(), **changes}), 42)

    def test_rejects_non_json_and_ambiguous_json_fields(self):
        for payload in ("<html>Not JSON", "[]", '{"id":42,"id":43}', '{"x":NaN}'):
            with self.subTest(payload=payload), self.assertRaises(SourceError):
                parse_question(payload, 42)

    def test_probe_fetches_only_the_first_dynamically_listed_record(self):
        source = FixtureSource(3)
        result = probe_lesson(source, 3)
        self.assertEqual(result["listed_question_count"], 3)
        self.assertEqual(result["lesson_label_group"], "B")
        self.assertEqual(result["answer_ids"], [301, 302])
        self.assertEqual(result["question_evidence"]["url"], f"{QUESTION_URL}42")
        self.assertEqual([(url, types) for url, types, _ in source.calls], [
            (f"{LESSON_URL}3", {"text/html"}),
            (f"{QUESTION_URL}42", {"application/json"}),
        ])

    def test_no_group_is_inferred_for_a_general_practice_lesson(self):
        self.assertIsNone(probe_lesson(FixtureSource(6), 6)["lesson_label_group"])

    def test_media_probe_checks_official_hash_and_container_signature(self):
        body = b"\xff\xd8\xfffixture"
        asset_url = "https://etesty.md.gov.cz/binary_content_storage/fixture.jpg"
        record = question()
        record["mediaContent"] = {
            "mediaFormatCode": "image_jpg",
            "mediaUrl": asset_url,
            "mediaDataHash": digest(body),
        }

        class MediaSource:
            bytes = body

            def get(self, url, *, content_types, max_bytes):
                if url == asset_url:
                    self.assert_image_type(content_types)
                    contents = self.bytes
                    content_type = "image/jpeg"
                else:
                    contents = json.dumps(record).encode()
                    content_type = "application/json"
                return Snapshot(url, "2026-12-03T19:00:00+00:00", content_type, None,
                                digest(contents), contents, None, None)

            @staticmethod
            def assert_image_type(content_types):
                if content_types != {"image/jpeg"}:
                    raise AssertionError(f"Unexpected content types: {content_types}")

        source = MediaSource()
        result = probe_media(source, 42)
        self.assertEqual(result["assets"][0]["official_checksum"], digest(body))
        source.bytes = b"changed"
        with self.assertRaisesRegex(SourceError, "checksum differs"):
            probe_media(source, 42)
        record["mediaContent"]["mediaDataHash"] = digest(source.bytes)
        with self.assertRaisesRegex(SourceError, "Invalid JPEG"):
            probe_media(source, 42)

    def test_rejects_unrecognized_lesson_and_noninteger_question_id_before_read(self):
        source = FixtureSource(3)
        with self.assertRaises(SourceError):
            probe_lesson(source, 100)
        with self.assertRaises(SourceError):
            read_question(source, True)
        self.assertEqual(source.calls, [])


if __name__ == "__main__":
    unittest.main()
