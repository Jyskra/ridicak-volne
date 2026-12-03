"""Extract only fields explicitly available in the Ministry's online bulletin."""

from dataclasses import dataclass
from datetime import datetime
import json
import re
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup, Tag

from pipeline.sources.http import SourceError, digest, official_url


BULLETIN = "https://etesty.md.gov.cz/ro/Bulletin"
CATEGORIES = {
    52: ("road-rules", 2),
    53: ("safe-driving", 2),
    54: ("signs-signals", 1),
    55: ("traffic-situations", 4),
    56: ("vehicle-conditions", 1),
    57: ("related-regulations", 2),
    58: ("first-aid", 1),
}
PDF_PATH = re.compile(r"/binary_content_storage/Vestnik/etesty_za_(\d{8})_\d{6}\.pdf")
QUESTION_CODE = re.compile(r"\[([A-Z]{2}\d{7})\]")
CHANGE_DATE = re.compile(r"\((\d{2}\.\d{2}\.\d{4}) \d{1,2}:\d{2}:\d{2}\)")


@dataclass(frozen=True)
class Release:
    date: str
    pdf_url: str


@dataclass(frozen=True)
class Page:
    number: int
    total: int
    size: int
    questions: list[dict]


def one(tags: list[Tag], field: str) -> Tag:
    if len(tags) != 1:
        raise SourceError(f"Expected exactly one {field}, found {len(tags)}")
    return tags[0]


def present(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SourceError(f"Missing {field}")
    return value


def text_content(tag: Tag) -> str:
    if tag.select_one("script, style, template, [hidden]"):
        raise SourceError("Unexpected hidden content inside a source text field")
    for br in tag.select("br"):
        br.replace_with("\n")
    for block in tag.select("p, li"):
        block.insert_after("\n")
    return tag.get_text().strip()


def discover_release(html: str) -> Release:
    soup = BeautifulSoup(html, "html.parser")
    sections = soup.select(".form-inputs")
    links = soup.select(".form-inputs > a[href]")
    if not links:
        pdf_links = sum(
            bool(PDF_PATH.fullmatch(str(link["href"]).replace("\\", "/")))
            for link in soup.select("a[href]")
        )
        challenge = bool(re.search(r"captcha|access denied|request rejected|support id", html, re.I))
        raise SourceError(
            f"No current release link in {len(html)} characters "
            f"(bulletin sections: {len(sections)}; PDF links: {pdf_links}; "
            f"access challenge indicators: {challenge})"
        )
    link = one(links, "current release link")
    # The Ministry uses a backslash between the bulletin directory and its filename.
    href = present(link.get("href"), "release PDF path").replace("\\", "/")
    path = PDF_PATH.fullmatch(href)
    if path is None:
        raise SourceError(f"Unexpected bulletin file path: {href}")
    date = datetime.strptime(path[1], "%Y%m%d").date()
    # Older issues are nested under subsequent rows. The current issue has a direct dated label.
    release_label = one(link.parent.find_all("span", recursive=False), "current release date")
    if text_content(release_label) != date.strftime("%d.%m.%Y"):
        raise SourceError("The release label and the dated PDF filename disagree")
    return Release(date.isoformat(), official_url(urljoin(BULLETIN, href)))


def page_url(category: int, number: int, size: int) -> str:
    if category not in CATEGORIES and category != 99:
        raise SourceError(f"Unknown bulletin category: {category}")
    query = urlencode({"id": category, "pageSize": size, "pagex": number})
    return f"{BULLETIN}/List?{query}"


def media_urls(container: Tag, url: str) -> list[dict]:
    references = []
    seen = set()
    for media in container.select("img, video, audio, source, iframe, object, embed"):
        if media.find_parent("dialog") or "question-mark" in media.get("class", []):
            continue
        if media.name in {"iframe", "object", "embed"} or media.get("srcset"):
            raise SourceError(f"Unsupported multimedia markup: {media.name}")
        owner = media.find_parent(["video", "audio"]) if media.name == "source" else media
        if owner is None:
            raise SourceError("Media source has no audio or video parent")
        src = media.get("src")
        if not src and media.name in {"video", "audio"} and media.select("source"):
            continue
        resolved = official_url(urljoin(url, present(src, f"{media.name} src")))
        kind = "image" if owner.name == "img" else owner.name
        key = (kind, resolved)
        if key not in seen:
            references.append({"kind": kind, "url": resolved})
            seen.add(key)
    return references


def question_answer(marker: Tag, url: str) -> tuple[dict, bool]:
    row = marker.parent
    if row.name != "div" or len(row.select(".answer-checkbox")) != 1:
        raise SourceError("Unrecognized answer row structure")
    label = text_content(marker)
    if label not in {"A", "B", "C"}:
        raise SourceError(f"Unknown answer label: {label!r}")

    flag_nodes = row.select("[data-iscorrect]")
    flags = {node.get("data-iscorrect") for node in flag_nodes}
    marker_flag = one(marker.select(".question-mark[data-iscorrect]"), f"option {label} marker")
    flag = marker_flag.get("data-iscorrect")
    if flag not in {"True", "False"} or flags != {flag}:
        raise SourceError(f"Missing or conflicting correctness markers for option {label}")

    text_nodes = row.select(".answer-text")
    if any(node.get("data-iscorrect") != flag for node in row.select(".answer-text, .answer-image")):
        raise SourceError(f"Missing or conflicting answer content marker for option {label}")
    answer_text = text_content(one(text_nodes, "answer text")) if text_nodes else ""
    media = media_urls(row, url)
    if not answer_text and not media:
        raise SourceError(f"Empty option {label}")
    if len(media) != len(row.select(".answer-image")):
        raise SourceError(f"Unexpected media structure for option {label}")

    body = {"text": answer_text, "media": media}
    return {"id": content_hash(body), "label": label, **body}, flag == "True"


def content_hash(content: dict) -> str:
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return digest(canonical.encode("utf-8"))


def read_question(panel: Tag, category: int, url: str) -> dict:
    code_tag = one(panel.select(".QuestionCode"), "question code")
    code = QUESTION_CODE.fullmatch(text_content(code_tag))
    if not code:
        raise SourceError("Invalid official question code")
    question_id = code[1]

    date_tag = one(panel.select(".QuestionChangeDate"), f"{question_id} change date")
    date = CHANGE_DATE.fullmatch(text_content(date_tag))
    if not date:
        raise SourceError(f"Invalid change date for {question_id}")
    change_date = datetime.strptime(date[1], "%d.%m.%Y").date().isoformat()

    prompt = one(panel.select(".QuestionImagePanel"), f"{question_id} prompt")
    media = media_urls(prompt, url)
    text = text_content(prompt)
    if not text and not media:
        raise SourceError(f"Empty question prompt {question_id}")

    container = one(panel.select('[id^="answer-container-"]'), f"{question_id} answers")
    record_id = re.fullmatch(r"answer-container-([1-9][0-9]*)", str(container.get("id")))
    if record_id is None:
        raise SourceError(f"Invalid record ID for {question_id}")
    answer_area = one(panel.select(".AnswersPanel"), f"{question_id} answer area")
    answer_markers = container.select(".answer-checkbox")
    if len(answer_markers) != len(answer_area.select(".answer-checkbox")):
        raise SourceError(f"Answer labels escape the official container for {question_id}")
    answers = [question_answer(marker, url) for marker in answer_markers]
    labels = [answer["label"] for answer, _ in answers]
    if labels not in (["A", "B"], ["A", "B", "C"]):
        raise SourceError(f"Unexpected source answer order for {question_id}: {labels}")

    correct = [answer["id"] for answer, is_correct in answers if is_correct]
    if len(correct) != 1 or len({answer["id"] for answer, _ in answers}) != len(answers):
        raise SourceError(f"Ambiguous correct answer or repeated option content for {question_id}")

    name, points = CATEGORIES.get(category, (None, None))
    yes_no = (
        len(answers) == 2
        and {answer["text"].casefold().rstrip(".") for answer, _ in answers} == {"ano", "ne"}
        and not any(answer["media"] for answer, _ in answers)
    )
    result = {
        "id": question_id,
        "source_record_id": int(record_id[1]),
        "change_date": change_date,
        "category": name,
        "points": points,
        "groups": None,
        "question_type": (
            "video" if any(item["kind"] == "video" for item in media)
            else "yes-no" if yes_no
            else "binary-choice" if len(answers) == 2
            else "image" if media or any(answer["media"] for answer, _ in answers)
            else "text"
        ),
        "text": text,
        "media": media,
        "answers": [answer for answer, _ in answers],
        "correct_answer_id": correct[0],
    }
    return {**result, "revision": content_hash(result), "source_url": url}


def parse_page(html: str, category: int, url: str) -> Page:
    soup = BeautifulSoup(html, "html.parser")
    one(soup.select("#ShowAllAnswersButtonID"), "bulletin answer control")
    page_input = one(soup.select("#pageNumber"), "page number input")
    page_size = one(soup.select("#pageSize"), "page size input")
    total_label = one(page_input.parent.select("span"), "page total")
    total = re.fullmatch(r"z\s+(\d+)", text_content(total_label))
    number = present(page_input.get("value"), "page number")
    size = present(page_size.get("value"), "page size")
    if total is None or not number.isdecimal() or not size.isdecimal():
        raise SourceError("Unrecognized bulletin pagination")
    number, size, total = int(number), int(size), int(total[1])
    if not 1 <= number <= total or size < 1:
        raise SourceError("Invalid bulletin pagination")

    panels = soup.select(".QuestionPanel")
    if not 1 <= len(panels) <= size or (number < total and len(panels) != size):
        raise SourceError(f"Incomplete bulletin page {number} of {total}")
    if len(soup.select(".QuestionCode")) != len(panels):
        raise SourceError("Question panel count disagrees with visible question code count")

    questions = [read_question(panel, category, url) for panel in panels]
    return Page(number, total, size, questions)
