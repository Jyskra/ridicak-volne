from copy import deepcopy
from datetime import datetime
from importlib.util import find_spec
from io import BytesIO
import json
import subprocess
import unittest
from unittest.mock import patch

from pipeline import group_b_audit as audit
from pipeline.sources.bulletin import BULLETIN, Release, content_hash
from pipeline.sources.http import Snapshot, SourceAccessError, SourceError, digest
from pipeline.sources.lesson import QUESTION_URL
from pipeline.sources.media import describe_reference, fetch_media, still_image_dimensions, video_details


NOW = datetime(2026, 12, 4, 12, tzinfo=audit.PRAGUE)
IMAGE_URL = "https://etesty.md.gov.cz/binary_content_storage/fixture.jpg"
IMAGE_REFERENCE = {
    "mediaFormatCode": "image_jpg",
    "mediaDataHash": "1" * 64,
    "mediaUrl": IMAGE_URL,
    "isFullScreen": False,
}


def snapshot(url, body, content_type="application/json"):
    return Snapshot(url, "2026-12-04T11:00:00+00:00", content_type, "utf-8",
                    digest(body), body, None, None)


def bulletin(numeric_id=42, category="safe-driving"):
    return {
        "id": f"RP{numeric_id:07}", "points": 2, "text": "Příliš žluťoučký kůň.",
        "source_record_id": numeric_id, "change_date": "2026-10-08",
        "media": [], "category": category, "source_url": f"{BULLETIN}/List?id=53",
        "answers": [
            {"id": "original-one", "label": "A", "text": "Možnost A.", "media": []},
            {"id": "original-two", "label": "B", "text": "Možnost B.", "media": []},
        ],
        "correct_answer_id": "original-two",
    }


def structured(numeric_id=42):
    return {
        "id": numeric_id, "pointsCount": 2, "questionCode": f"RP{numeric_id:07}",
        "questionText": "Příliš žluťoučký kůň. ",
        "basketScopeId": 10, "validFrom": "2006-01-01T00:00:00", "validTo": "2099-12-31T00:00:00",
        "correctAnswerId": 102, "mediaContent": None,
        "questionAnswers": [
            {"answerId": 101, "sortOrder": 1, "multilingualAnswerTexts": {"cs": "Možnost A."},
             "mediaContent": None},
            {"answerId": 102, "sortOrder": 2, "multilingualAnswerTexts": {"cs": "Možnost B. "},
             "mediaContent": None},
        ],
        **audit.PLAIN_TEXT_DISPLAY,
    }


class FixtureSource:
    def __init__(self, urls):
        self.urls = urls
        self.calls = []

    def get(self, url, *, content_types, max_bytes):
        self.calls.append(url)
        if url not in self.urls:
            raise SourceError(f"No fixture for {url}")
        proof = self.urls[url]
        if proof.content_type not in content_types or len(proof.body) > max_bytes:
            raise AssertionError("Unexpected requested content type or limit")
        return proof


def record_source(payload):
    url = f"{QUESTION_URL}{payload['id']}"
    return FixtureSource({url: snapshot(url, json.dumps(payload).encode())})


class GroupBAuditTests(unittest.TestCase):
    def test_video_mime_and_uppercase_sha256_match_the_official_reference(self):
        url = "https://etesty.md.gov.cz/binary_content_storage/fixture.mp4"
        raw = {
            "mediaFormatCode": "video/mp4", "mediaDataHash": "AB" * 32,
            "mediaUrl": url, "isFullScreen": True,
        }
        proof = describe_reference([{"kind": "video", "url": url}], raw, "prompt", None)
        self.assertEqual(proof["officialSha256"], "ab" * 32)
        self.assertEqual(proof["format"], "video_mp4")
        self.assertEqual(proof["status"], "reference-matched")

    def test_new_static_layout_defaults_still_require_the_exact_signature(self):
        settings = {**audit.STATIC_DISPLAY_DEFAULTS, "questionTemplateId": 2}
        self.assertTrue(audit.still_image_layout(settings))
        settings["maxPostDisplayTime"] = 20
        self.assertFalse(audit.still_image_layout(settings))

    def test_only_still_gif_images_are_accepted(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is unavailable")

        first = Image.new("RGB", (12, 8), "white")
        second = Image.new("RGB", (12, 8), "black")
        still = BytesIO()
        first.save(still, format="GIF")
        self.assertEqual(still_image_dimensions(still.getvalue(), "image_gif"), (12, 8))

        animated = BytesIO()
        first.save(animated, format="GIF", save_all=True, append_images=[second], duration=100)
        with self.assertRaisesRegex(SourceError, "Animated images"):
            still_image_dimensions(animated.getvalue(), "image_gif")

    def test_existing_text_hash_and_exact_stable_answers_are_preserved(self):
        online = bulletin()
        row, question = audit.audit_record(
            record_source(structured()), online, listed_for_b=True, now=NOW, checked_assets={}
        )
        self.assertEqual(row["contentStatus"], "matched")
        self.assertEqual(row["presentationWhitespaceOnly"], ["prompt", "choice B"])
        self.assertEqual(row["practiceStatus"], "verified-text")
        self.assertEqual(question["revision"], content_hash({
            "id": "RP0000042", "category": "safe-driving", "text": online["text"],
            "choices": [{"id": "101", "text": "Možnost A."}, {"id": "102", "text": "Možnost B."}],
            "correctId": "102",
        }))

    def test_wording_discrepancy_and_correctness_dispute_exclude_entire_question(self):
        payload = structured()
        payload["questionText"] = payload["questionText"].replace(" ", "\v", 1)
        payload["correctAnswerId"] = 101
        row, question = audit.audit_record(
            record_source(payload), bulletin(), listed_for_b=True, now=NOW, checked_assets={}
        )
        self.assertIsNone(question)
        self.assertEqual(row["contentStatus"], "disputed")
        self.assertIn("prompt exact wording", row["differences"])
        self.assertIn("correct option", row["differences"])

    def test_verified_text_does_not_infer_membership_from_a_basket_id(self):
        row, question = audit.audit_record(
            record_source(structured()), bulletin(), listed_for_b=False, now=NOW, checked_assets={}
        )
        self.assertEqual(row["rawBasketScopeId"], 10)
        self.assertEqual(row["contentStatus"], "matched")
        self.assertEqual(row["groupBMembership"], "unresolved")
        self.assertIsNone(question)

    def test_missing_and_invalid_records_are_reported_separately(self):
        url = f"{QUESTION_URL}42"
        for expected, fixtures in (
            ("missing", {}),
            ("disputed", {url: snapshot(url, b'{"id":42}')}),
        ):
            row, question = audit.audit_record(
                FixtureSource(fixtures), bulletin(), listed_for_b=True, now=NOW, checked_assets={}
            )
            self.assertEqual(row["contentStatus"], expected)
            self.assertIsNone(question)

    @patch("pipeline.group_b_audit.question_snapshot", side_effect=SourceAccessError("HTTP 403"))
    def test_structured_access_challenge_stops_audit(self, _snapshot):
        with self.assertRaisesRegex(SourceAccessError, "403"):
            audit.audit_record(
                FixtureSource({}), bulletin(), listed_for_b=True, now=NOW, checked_assets={}
            )

    @patch("pipeline.group_b_audit.fetch_media", side_effect=SourceAccessError("HTTP 429"))
    def test_binary_access_challenge_stops_audit(self, _fetch):
        references = [describe_reference(
            [{"kind": "image", "url": IMAGE_URL}], IMAGE_REFERENCE, "prompt", None
        )]
        with self.assertRaisesRegex(SourceAccessError, "429"):
            audit.check_assets(FixtureSource({}), references, {}, images=True, videos=False)

    @unittest.skipUnless(find_spec("PIL"), "Pillow is needed for full JPEG decoding")
    def test_prompt_and_choice_images_are_both_decoded_and_associated(self):
        from PIL import Image

        encoded = BytesIO()
        Image.new("RGB", (4, 7)).save(encoded, format="JPEG")
        jpeg = encoded.getvalue()
        asset = {**IMAGE_REFERENCE, "mediaDataHash": digest(jpeg)}
        online = bulletin()
        online["media"] = online["answers"][1]["media"] = [{"kind": "image", "url": IMAGE_URL}]
        online["answers"][1]["text"] = ""
        payload = structured()
        payload["mediaContent"] = deepcopy(asset)
        payload["questionAnswers"][1]["mediaContent"] = deepcopy(asset)
        payload["questionAnswers"][1]["multilingualAnswerTexts"]["cs"] = "."
        source = record_source(payload)
        source.urls[IMAGE_URL] = snapshot(IMAGE_URL, jpeg, "image/jpeg")
        row, question = audit.audit_record(
            source, online, listed_for_b=True, now=NOW, checked_assets={}, images=True
        )
        self.assertEqual(row["practiceStatus"], "verified-static-image")
        self.assertEqual([(item["slot"], item["choiceId"]) for item in row["media"]],
                         [("prompt", None), ("choice", "102")])
        self.assertEqual(question["image"], question["choices"][1]["image"])
        self.assertEqual(question["image"]["width"], 4)
        self.assertEqual(question["image"]["height"], 7)
        self.assertEqual(question["choices"][1]["text"], "")
        self.assertEqual(source.calls.count(IMAGE_URL), 1)

    def test_wrong_choice_media_is_not_accepted_under_another_slot(self):
        payload = structured()
        payload["questionAnswers"][0]["mediaContent"] = deepcopy(IMAGE_REFERENCE)
        online = bulletin()
        online["answers"][1]["media"] = [{"kind": "image", "url": IMAGE_URL}]
        row, question = audit.audit_record(
            record_source(payload), online, listed_for_b=True, now=NOW, checked_assets={}, images=True
        )
        self.assertEqual(row["contentStatus"], "disputed")
        self.assertIsNone(question)

    def test_a_matching_checksum_is_required_before_any_decode(self):
        reference = describe_reference([{"kind": "image", "url": IMAGE_URL}], IMAGE_REFERENCE, "prompt", None)
        source = FixtureSource({IMAGE_URL: snapshot(IMAGE_URL, b"wrong bytes", "image/jpeg")})
        with patch("pipeline.sources.media.still_image_dimensions") as decode:
            with self.assertRaisesRegex(SourceError, "official checksum"):
                fetch_media(source, reference)
            decode.assert_not_called()

    def test_unknown_format_codes_are_reportable_without_raw_field_values(self):
        online = [{"kind": "image", "url": IMAGE_URL}]
        for value, expected in (("image_example", "image_example"), ("<script>", "unrecognized-format-code")):
            with self.subTest(value=value):
                raw = {**IMAGE_REFERENCE, "mediaFormatCode": value}
                reference = describe_reference(online, raw, "prompt", None)
                self.assertEqual(reference["format"], expected)
                self.assertEqual(reference["status"], "unsupported-format")

    @unittest.skipUnless(find_spec("PIL"), "Pillow is needed for full PNG decoding")
    def test_static_png_is_decoded_and_animation_is_rejected(self):
        from PIL import Image

        png_url = "https://etesty.md.gov.cz/binary_content_storage/fixture.png"
        still = Image.new("RGB", (4, 7))
        encoded = BytesIO()
        still.save(encoded, format="PNG")
        png = encoded.getvalue()
        payload = structured()
        payload["mediaContent"] = {
            **IMAGE_REFERENCE, "mediaFormatCode": "image_png", "mediaDataHash": digest(png),
            "mediaUrl": png_url,
        }
        source = record_source(payload)
        source.urls[png_url] = snapshot(png_url, png, "image/png")
        online = bulletin()
        online["media"] = [{"kind": "image", "url": png_url}]
        row, question = audit.audit_record(
            source, online, listed_for_b=True, now=NOW, checked_assets={}, images=True
        )
        self.assertEqual(row["practiceStatus"], "verified-static-image")
        self.assertEqual(row["media"][0]["status"], "png-decoded")
        self.assertEqual(question["image"]["src"], f"./media/{digest(png)}.png")
        with self.assertRaisesRegex(SourceError, "JPEG"):
            still_image_dimensions(png, "image_jpg")

        encoded = BytesIO()
        animation_frame = Image.new("RGB", still.size, "red")
        still.save(encoded, format="PNG", save_all=True, append_images=[animation_frame])
        with self.assertRaisesRegex(SourceError, "Animated"):
            still_image_dimensions(encoded.getvalue(), "image_png")

    @patch("pipeline.sources.media.subprocess.run")
    def test_ffprobe_reports_container_metadata_and_missing_command_distinctly(self, run):
        data = {"streams": [{"codec_type": "video", "width": 640, "height": 480}],
                "format": {"duration": "3.75"}}
        run.return_value = subprocess.CompletedProcess(args=[], returncode=0,
                                                       stdout=json.dumps(data).encode(), stderr=b"")
        self.assertEqual(video_details(b"fixture"), {
            "status": "container-probed", "durationSeconds": 3.75, "width": 640, "height": 480,
        })
        run.side_effect = FileNotFoundError
        self.assertEqual(video_details(b"fixture"), {"status": "ffprobe-unavailable"})

    @patch("pipeline.group_b_audit.discover_release")
    @patch("pipeline.group_b_audit.acquire_candidate")
    def test_full_audit_reports_unknown_membership_and_missing_coverage(self, acquire, discover):
        release = Release("2026-10-08", "https://etesty.md.gov.cz/fixture.pdf")
        discover.return_value = release
        acquire.return_value = {
            "release": release.date, "release_pdf": release.pdf_url, "pages": [],
            "questions": [bulletin(42), bulletin(43, "road-rules")],
        }
        source = record_source(structured())
        url = f"{QUESTION_URL}43"
        source.urls[url] = snapshot(url, json.dumps(structured(43)).encode())
        source.urls[BULLETIN] = snapshot(BULLETIN, b"fixture", "text/html")
        source.urls[audit.LESSON] = snapshot(audit.LESSON,
            b"<script>const questionList=[42,99];</script>", "text/html")
        report, candidate, _ = audit.audit_group_b(source, all_records=True)
        self.assertFalse(report["examPoolComplete"])
        self.assertIsNone(report["officialActiveQuestionCount"])
        self.assertEqual(report["auditedBulletinQuestionCount"], 2)
        self.assertEqual(report["groupBMembershipUnresolved"], 1)
        self.assertEqual(report["contentCounts"], {"matched": 2, "missing": 1, "disputed": 0})
        self.assertEqual(report["mediaFormatCounts"], {})
        self.assertEqual(candidate["scopeCounts"]["missing"], 1)
        self.assertEqual([entry["id"] for entry in candidate["questions"]], ["RP0000042"])


if __name__ == "__main__":
    unittest.main()
