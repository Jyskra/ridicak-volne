from email.message import Message
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from pipeline.__main__ import acquire_candidate, read_category, reconcile_b_lesson
from pipeline.sources.bulletin import discover_release, page_url, parse_page
from pipeline.sources.http import OfficialSource, Snapshot, SourceError, digest


SOURCE = "https://etesty.md.gov.cz"
CURRENT = (
    '<div class="form-inputs"><div>Aktuální znění</div><span>08.10.2026</span>'
    '<a href="/binary_content_storage/Vestnik\\etesty_za_20261008_195641.pdf">'
    '<input type="button" value="Zobrazit kompletní věstník"></a></div>'
)
RAW_MEDIA = "/binary_content_storage/fixture.jpg"


def answer(label, text="", *, flag="False", media="", marker=None):
    if marker is None:
        marker = flag
    choice_text = f'<div class="answer-text" data-iscorrect="{flag}">{text}</div>' if text else ""
    choice_media = (
        f'<div class="answer-image" data-iscorrect="{flag}"><img src="{escape(media)}"></div>'
        f'<dialog><img src="{escape(media)}"></dialog>'
        if media else ""
    )
    return (
        f'<div><span class="answer-checkbox">{label}'
        f'<img class="question-mark" data-iscorrect="{marker}" src="/marker.png"></span>'
        f"{choice_media}{choice_text}</div><hr>"
    )


def question(question_id="RP0000001", *, prompt="<div>Příliš žluťoučký <b>kůň</b>?</div>", answers=None):
    if answers is None:
        answers = answer("A", "První") + answer("B", "Druhý", flag="True") + answer("C", "Třetí")
    return f"""
    <div class="QuestionPanel">
      <div class="QuestionText">
        <span class="QuestionCode">[{question_id}]</span>
        <span class="QuestionChangeDate">(08.10.2026 0:00:00)</span>
      </div>
      <div class="QuestionImagePanel">{prompt}</div>
    <div class="AnswersPanel"><div id="answer-container-{int(question_id[2:])}"><hr>{answers}</div></div>
    </div>
    """


def page(body, *, size=1, number=1, total=1):
    return (
        '<input id="ShowAllAnswersButtonID">'
        f'<div><input id="pageNumber" value="{number}"><span>z {total}</span></div>'
        f'<input id="pageSize" value="{size}">{body}'
    )


class MemorySource:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url, *, content_types, max_bytes):
        body = self.pages[url].encode("utf-8")
        return Snapshot(url, "2026-12-03T19:00:00+00:00", "text/html", "utf-8",
                        digest(body), body, None, None)


class BulletinTests(unittest.TestCase):
    def parse(self, body):
        return parse_page(page(body), 54, page_url(54, 1, 1)).questions[0]

    def test_discovers_current_release_with_different_button_text(self):
        release = discover_release(CURRENT.replace("Zobrazit kompletní věstník", "PDF"))
        self.assertEqual(release.date, "2026-10-08")
        self.assertTrue(release.pdf_url.endswith("20261008_195641.pdf"))

    def test_rejects_missing_ambiguous_or_untrusted_release(self):
        for body in (
            "<h1>CAPTCHA</h1>",
            CURRENT * 2,
            CURRENT.replace('href="/', 'href="//other/'),
            CURRENT.replace("08.10.2026", "09.10.2026"),
        ):
            with self.subTest(body=body), self.assertRaises(SourceError):
                discover_release(body)

    def test_preserves_czech_nested_prompt_and_official_order(self):
        entry = self.parse(question())
        self.assertEqual(entry["text"], "Příliš žluťoučký kůň?")
        self.assertEqual(entry["source_record_id"], 1)
        self.assertEqual(entry["points"], 1)
        self.assertIsNone(entry["groups"])
        self.assertEqual([item["label"] for item in entry["answers"]], ["A", "B", "C"])
        self.assertEqual(entry["correct_answer_id"], entry["answers"][1]["id"])

    def test_supports_image_only_questions_and_answers(self):
        options = "".join(
            answer(label, media=f"{RAW_MEDIA}?option={label}", flag=str(label == "A"))
            for label in "ABC"
        )
        entry = self.parse(question(prompt=f'<img src="{RAW_MEDIA}">', answers=options))
        self.assertEqual(entry["text"], "")
        self.assertEqual(entry["media"], [{"kind": "image", "url": SOURCE + RAW_MEDIA}])
        self.assertEqual(len(entry["answers"][0]["media"]), 1)

    def test_supports_video_and_yes_no(self):
        options = answer("A", "Ano.", flag="True") + answer("B", "Ne.")
        entry = self.parse(question(answers=options))
        self.assertEqual(entry["question_type"], "yes-no")
        dynamic = self.parse(question(prompt='<video><source src="/fixture.mp4"></video>'))
        self.assertEqual(dynamic["question_type"], "video")

    def test_accepts_absolute_ministry_media_urls(self):
        url = SOURCE + RAW_MEDIA
        entry = self.parse(question(prompt=f'<img src="{url}">'))
        self.assertEqual(entry["media"][0]["url"], url)

    def test_preserves_nonliteral_binary_options_for_review(self):
        options = answer("A", "První možnost.", flag="True") + answer("B", "Druhá možnost.")
        entry = self.parse(question(answers=options))
        self.assertEqual(entry["question_type"], "binary-choice")
        self.assertEqual([item["text"] for item in entry["answers"]],
                         ["První možnost.", "Druhá možnost."])

    def test_preserves_paragraph_and_line_boundaries(self):
        entry = self.parse(question(prompt="<p>První věta.</p><p>Druhá.<br>Třetí.</p>"))
        self.assertEqual(entry["text"], "První věta.\nDruhá.\nTřetí.")

    def test_reads_labeled_answers_inside_presentation_wrappers(self):
        options = (
            answer("A", "První")
            + "<section>" + answer("B", "Druhý", flag="True") + "</section>"
            + answer("C", "Třetí")
        )
        entry = self.parse(question(answers=options))
        self.assertEqual([item["label"] for item in entry["answers"]], ["A", "B", "C"])

    def test_rejects_invalid_correctness_or_changed_markup(self):
        options = [
            answer("A", "Ano", flag="True") + answer("B", "Ne", flag="True"),
            answer("A", "Ano", marker="True") + answer("B", "Ne"),
            answer("A", "Ano") + answer("B", "Ne"),
            answer("A", "Ano", flag="True") + answer("B", "Ne"),
        ]
        for index, option in enumerate(options):
            body = question(answers=option)
            if index == 3:
                body = body.replace("data-iscorrect", "data-new-marker")
            with self.subTest(index=index), self.assertRaises(SourceError):
                self.parse(body)

    def test_rejects_cross_origin_and_missing_media(self):
        for prompt in ('<img src="//unknown.example/a.png">', '<img>', '<iframe src="/x"></iframe>'):
            with self.subTest(prompt=prompt), self.assertRaises(SourceError):
                self.parse(question(prompt=prompt))

    def test_rejects_partial_or_wrong_page(self):
        with self.assertRaises(SourceError):
            parse_page(page(question(), size=2, total=3), 54, page_url(54, 1, 2))
        url = page_url(54, 1, 1)
        with self.assertRaises(SourceError):
            read_category(MemorySource({url: page(question(), size=2)}), 54, 1)

    def test_rejects_duplicate_ids_across_pages(self):
        pages = {
            page_url(54, i, 1): page(question(), number=i, total=2)
            for i in range(1, 3)
        }
        with self.assertRaisesRegex(SourceError, "Duplicate official ID"):
            read_category(MemorySource(pages), 54, 1)

    def test_reads_all_seven_categories_and_cross_checks_ids(self):
        items = [question(f"RP000000{i}") for i in range(1, 8)]
        pages = {
            SOURCE + "/ro/Bulletin": CURRENT,
            page_url(99, 1, 10): page("".join(items), size=10),
            **{page_url(category, 1, 10): page(item, size=10)
               for category, item in zip(range(52, 59), items)},
        }
        candidate = acquire_candidate(MemorySource(pages), size=10)
        self.assertEqual(len(candidate["questions"]), 7)
        self.assertEqual(candidate["status"], "unapproved-candidate")
        self.assertEqual(candidate["questions"][3]["points"], 4)
        pages[page_url(58, 1, 10)] = page(question("RP0000008"), size=10)
        with self.assertRaisesRegex(SourceError, "lists disagree"):
            acquire_candidate(MemorySource(pages), size=10)

    def test_release_changes_during_acquisition_are_rejected(self):
        items = [question(f"RP000000{i}") for i in range(1, 8)]
        pages = {
            SOURCE + "/ro/Bulletin": CURRENT,
            page_url(99, 1, 10): page("".join(items), size=10),
            **{page_url(category, 1, 10): page(item, size=10)
               for category, item in zip(range(52, 59), items)},
        }

        class ChangingSource(MemorySource):
            def get(self, url, *, content_types, max_bytes):
                result = super().get(url, content_types=content_types, max_bytes=max_bytes)
                if url == SOURCE + "/ro/Bulletin":
                    self.pages[url] = CURRENT.replace("08.10.2026", "09.10.2026").replace(
                        "20261008", "20261009"
                    )
                return result

        with self.assertRaisesRegex(SourceError, "changed during acquisition"):
            acquire_candidate(ChangingSource(pages), size=10)

    def test_reconciles_group_b_lesson_without_activating_group_membership(self):
        lesson_url = SOURCE + "/ro/DLArea/Index?id=3"
        question_url = SOURCE + "/api/v1/PublicWeb/Question/1"
        online = parse_page(page(question()), 53, page_url(53, 1, 1)).questions[0]
        record = {
            "id": 1,
            "questionCode": online["id"],
            "pointsCount": online["points"],
            "basketScopeId": 10,
            "validFrom": "2026-10-08T00:00:00",
            "validTo": "2099-12-31T00:00:00",
            "questionText": online["text"],
            "mediaContent": None,
            "questionAnswers": [
                {"answerId": index, "sortOrder": index, "mediaContent": None,
                 "multilingualAnswerTexts": {"cs": option["text"]}}
                for index, option in enumerate(online["answers"], start=1)
            ],
            "correctAnswerId": 2,
        }
        inputs = {
            lesson_url: "<script>const questionList=[1];</script>",
            question_url: json.dumps(record),
        }
        scope = reconcile_b_lesson(MemorySource(inputs), {"questions": [online]})
        self.assertEqual(scope["question_ids"], [online["id"]])
        self.assertIsNone(online["groups"])
        record["correctAnswerId"] = 1
        inputs[question_url] = json.dumps(record)
        scope = reconcile_b_lesson(MemorySource(inputs), {"questions": [online]})
        self.assertEqual(scope["structured_comparison"][0]["differences"], ["correct option"])

    def test_rejects_invalid_category(self):
        with self.assertRaisesRegex(SourceError, "Unknown bulletin category"):
            page_url(100, 1, 5)

    def test_offline_cache_rejects_changed_bytes(self):
        body = b"<html>fixture</html>"
        url = page_url(54, 1, 1)
        with TemporaryDirectory() as temporary:
            cache = Path(temporary)
            sha = digest(body)
            path = cache / f"{sha}.body"
            path.write_bytes(body)
            meta = {"url": url, "retrieved_at": "2026-12-03", "sha256": sha,
                    "content_type": "text/html", "charset": "utf-8",
                    "etag": None, "last_modified": None}
            (cache / (digest(url.encode()) + ".json")).write_text(json.dumps(meta))
            source = OfficialSource(cache, offline=True)
            self.assertEqual(source.get(url, content_types={"text/html"}, max_bytes=100).body, body)
            path.write_bytes(b"corrupted")
            with self.assertRaisesRegex(SourceError, "Corrupted cache entry"):
                source.get(url, content_types={"text/html"}, max_bytes=100)

    @patch("pipeline.sources.http.sleep")
    def test_partial_http_body_is_retried_and_not_cached(self, _sleep):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.headers = Message()
        response.headers["Content-Type"] = "text/html"
        response.headers["Content-Length"] = "30"
        response.read.return_value = b"short response"
        url = page_url(54, 1, 1)
        with TemporaryDirectory() as temporary:
            cache = Path(temporary)
            source = OfficialSource(cache)
            source.opener = MagicMock()
            source.opener.open.return_value = response
            with self.assertRaisesRegex(SourceError, "Could not retrieve"):
                source.get(url, content_types={"text/html"}, max_bytes=100)
            self.assertEqual(source.opener.open.call_count, 3)
            self.assertEqual(list(cache.iterdir()), [])

    @patch("pipeline.sources.http.sleep")
    def test_access_denial_is_not_retried(self, _sleep):
        url = page_url(54, 1, 1)
        with TemporaryDirectory() as temporary:
            source = OfficialSource(Path(temporary))
            source.opener = MagicMock()
            source.opener.open.side_effect = HTTPError(url, 403, "Forbidden", Message(), None)
            with self.assertRaisesRegex(SourceError, "HTTP 403"):
                source.get(url, content_types={"text/html"}, max_bytes=100)
            source.opener.open.assert_called_once()


if __name__ == "__main__":
    unittest.main()
