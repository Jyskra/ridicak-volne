"""Probe one question listed by a public Ministry practice lesson."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from pipeline.sources.http import OFFICIAL_HOST, OfficialSource, Snapshot, SourceError, official_url


LESSON_URL = f"https://{OFFICIAL_HOST}/ro/DLArea/Index?id="
QUESTION_URL = f"https://{OFFICIAL_HOST}/api/v1/PublicWeb/Question/"
LESSON_IDS = (1, 3, 5, 6, 7, 8, 9)
LESSON_LIST = re.compile(r"^[ \t]*const[ \t]+questionList\b", re.MULTILINE)
LIST_VALUE = re.compile(r"\s*=\s*(\[[^\[\]]*\])\s*;[ \t]*(?=\r?$)", re.MULTILINE)
QUESTION_CODE = re.compile(r"[A-Z]{2}[0-9]{7}")
DATE_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")
RESPONSE_LIMIT = 4 * 1024 * 1024
MEDIA_LIMIT = 64 * 1024 * 1024
MEDIA_TYPES = {"image_jpg": "image/jpeg", "video_mp4": "video/mp4"}


def parse_lesson_ids(html: str) -> tuple[int, ...]:
    soup = BeautifulSoup(html, "html.parser")
    declarations = [
        script[match.end():]
        for tag in soup.find_all("script", src=False)
        if (script := tag.string)
        for match in LESSON_LIST.finditer(script)
    ]
    if len(declarations) != 1:
        raise SourceError(f"Expected one public question list, found {len(declarations)}")

    match = LIST_VALUE.match(declarations[0])
    if not match:
        raise SourceError("Unrecognized question list declaration")
    try:
        ids = json.loads(match[1])
    except ValueError as error:
        raise SourceError("Question list is not a JSON array") from error
    if not ids or any(type(value) is not int or value < 1 for value in ids):
        raise SourceError("Question list requires positive integer IDs")
    if len(ids) != len(set(ids)):
        raise SourceError("Question list contains duplicate IDs")
    return tuple(ids)


def strict_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SourceError("Question JSON contains duplicate fields")
    return result


def invalid_constant(value: str) -> None:
    raise SourceError(f"Invalid JSON constant: {value}")


def integer(record: dict, key: str, minimum: int = 0) -> int:
    value = record.get(key)
    if type(value) is not int or value < minimum:
        raise SourceError(f"Invalid integer field: {key}")
    return value


def timestamp(record: dict, key: str) -> datetime:
    value = record.get(key)
    if not isinstance(value, str) or not DATE_TIME.match(value):
        raise SourceError(f"Missing or invalid timestamp: {key}")
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise SourceError(f"Invalid timestamp: {key}") from error


def raw_media(record: dict) -> dict | None:
    if "mediaContent" not in record:
        raise SourceError("Missing mediaContent")
    value = record["mediaContent"]
    if value is not None and not isinstance(value, dict):
        raise SourceError("Unrecognized mediaContent shape")
    return value


def parse_question(payload: str, expected_id: int) -> dict:
    """Validate visible source fields and preserve unvalidated raw media values."""
    try:
        record = json.loads(payload, object_pairs_hook=strict_object, parse_constant=invalid_constant)
    except json.JSONDecodeError as error:
        raise SourceError("Question response is malformed JSON") from error
    if not isinstance(record, dict):
        raise SourceError("Question response must be an object")

    question_id = integer(record, "id", 1)
    if question_id != expected_id:
        raise SourceError("Question response does not match the requested ID")
    code = record.get("questionCode")
    if not isinstance(code, str) or not QUESTION_CODE.fullmatch(code):
        raise SourceError("Invalid official question code")
    points = integer(record, "pointsCount", 1)
    if points not in {1, 2, 4}:
        raise SourceError("Unexpected point value")
    scope_id = integer(record, "basketScopeId")
    valid_from = timestamp(record, "validFrom")
    valid_to = timestamp(record, "validTo")
    if bool(valid_from.tzinfo) != bool(valid_to.tzinfo) or valid_from > valid_to:
        raise SourceError("Question validity interval is inconsistent")

    text = record.get("questionText")
    media = raw_media(record)
    if not isinstance(text, str) or (not text.strip() and not media):
        raise SourceError("Missing Czech question content")

    raw_answers = record.get("questionAnswers")
    if not isinstance(raw_answers, list) or len(raw_answers) not in {2, 3}:
        raise SourceError("Expected two or three official answer options")
    answers = []
    for answer in raw_answers:
        if not isinstance(answer, dict):
            raise SourceError("Answer option is not an object")
        languages = answer.get("multilingualAnswerTexts")
        czech = languages.get("cs") if isinstance(languages, dict) else None
        answer_media = raw_media(answer)
        if not isinstance(czech, str) or (not czech.strip() and not answer_media):
            raise SourceError("Missing Czech answer content")
        answers.append({
            "id": integer(answer, "answerId", 1),
            "sort_order": integer(answer, "sortOrder"),
            "text": czech,
            "raw_media": answer_media,
        })

    answer_ids = {answer["id"] for answer in answers}
    sort_orders = {answer["sort_order"] for answer in answers}
    if len(answer_ids) != len(answers) or len(sort_orders) != len(answers):
        raise SourceError("Answer IDs or sort positions are duplicated")
    correct = integer(record, "correctAnswerId", 1)
    if correct not in answer_ids:
        raise SourceError("Correct answer refers to an unknown answer ID")

    validated_keys = {
        "id", "questionCode", "pointsCount", "basketScopeId", "validFrom", "validTo",
        "questionText", "mediaContent", "questionAnswers", "correctAnswerId",
    }
    return {
        "id": code,
        "numeric_id": question_id,
        "points": points,
        "raw_basket_scope_id": scope_id,
        "valid_from": record["validFrom"],
        "valid_to": record["validTo"],
        "text": text,
        "raw_media": media,
        "answers": sorted(answers, key=lambda answer: answer["sort_order"]),
        "correct_answer_id": correct,
        "groups": None,
        "raw_details": {key: value for key, value in record.items() if key not in validated_keys},
    }


def question_snapshot(source: OfficialSource, numeric_id: int) -> Snapshot:
    if type(numeric_id) is not int or numeric_id < 1:
        raise SourceError("Official question ID must be a positive integer")
    return source.get(
        f"{QUESTION_URL}{numeric_id}", content_types={"application/json"}, max_bytes=RESPONSE_LIMIT
    )


def read_question(source: OfficialSource, numeric_id: int) -> tuple[dict, Snapshot]:
    snapshot = question_snapshot(source, numeric_id)
    return parse_question(snapshot.text(), numeric_id), snapshot


def compare_question(online: dict, record: dict) -> list[str]:
    differences = []
    for field in ("id", "points"):
        if online[field] != record[field]:
            differences.append(field)
    if online["source_record_id"] != record["numeric_id"]:
        differences.append("numeric ID")
    if online["text"].split() != record["text"].split():
        differences.append("question wording")
    if not same_media(online["media"], record["raw_media"]):
        differences.append("question media")

    online_answers, record_answers = online["answers"], record["answers"]
    if len(online_answers) != len(record_answers):
        differences.append("answer count")
        return differences

    for first, second in zip(online_answers, record_answers):
        record_text = second["text"].split()
        if second["raw_media"] is not None and record_text == ["."] and not first["text"]:
            record_text = []
        if first["text"].split() != record_text:
            differences.append(f"option {first['label']} wording or order")
        if not same_media(first["media"], second["raw_media"]):
            differences.append(f"option {first['label']} media")
        if (first["id"] == online["correct_answer_id"]) != (second["id"] == record["correct_answer_id"]):
            differences.append("correct option")
    return list(dict.fromkeys(differences))


def same_media(online: list[dict], record: dict | None) -> bool:
    if record is None:
        return not online
    raw_url = record.get("mediaUrl")
    if not isinstance(raw_url, str) or not raw_url:
        return False
    url = official_url(urljoin(QUESTION_URL, raw_url))
    return [asset["url"] for asset in online] == [url]


def probe_lesson(source: OfficialSource, lesson_id: int = 3) -> dict:
    if type(lesson_id) is not int or lesson_id not in LESSON_IDS:
        raise SourceError("Unknown public practice lesson")
    lesson = source.get(
        f"{LESSON_URL}{lesson_id}", content_types={"text/html"}, max_bytes=RESPONSE_LIMIT
    )
    ids = parse_lesson_ids(lesson.text())
    question, snapshot = read_question(source, ids[0])
    return {
        "status": "single-question-probe",
        "lesson_id": lesson_id,
        "lesson_label_group": "B" if lesson_id == 3 else None,
        "listed_question_count": len(ids),
        "question_id": question["id"],
        "numeric_id": question["numeric_id"],
        "answer_ids": [answer["id"] for answer in question["answers"]],
        "lesson_evidence": lesson.evidence(),
        "question_evidence": snapshot.evidence(),
        "unverified": [
            "Complete group membership and release equivalence",
            "Media contents, checksums and distribution rights",
            "Display configuration, playback rules and scope ID meaning",
        ],
    }


def probe_media(source: OfficialSource, record_id: int) -> dict:
    record, record_snapshot = read_question(source, record_id)
    assets = [record["raw_media"], *(answer["raw_media"] for answer in record["answers"])]
    references = [asset for asset in assets if asset is not None]
    if not references:
        raise SourceError(f"No media declared for {record['id']}")

    evidence = []
    for asset in references:
        format_code = asset.get("mediaFormatCode")
        checksum = asset.get("mediaDataHash")
        path = asset.get("mediaUrl")
        if not isinstance(format_code, str) or format_code not in MEDIA_TYPES:
            raise SourceError("Unrecognized official media format")
        if not isinstance(checksum, str) or not re.fullmatch(r"[a-f0-9]{64}", checksum):
            raise SourceError("Missing or invalid official media checksum")
        if not isinstance(path, str) or not path:
            raise SourceError("Missing official media URL")
        url = official_url(urljoin(QUESTION_URL, path))
        snapshot = source.get(url, content_types={MEDIA_TYPES[format_code]}, max_bytes=MEDIA_LIMIT)
        if snapshot.sha256 != checksum:
            raise SourceError(f"Media checksum differs from the official record for {record['id']}")
        if format_code == "image_jpg" and not snapshot.body.startswith(b"\xff\xd8\xff"):
            raise SourceError("Invalid JPEG header")
        if format_code == "video_mp4" and snapshot.body[4:8] != b"ftyp":
            raise SourceError("Invalid MP4 header")
        evidence.append({**snapshot.evidence(), "official_checksum": checksum})

    return {
        "status": "media-sample-verified",
        "question_id": record["id"],
        "question_evidence": record_snapshot.evidence(),
        "assets": evidence,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lesson", type=int, default=3, choices=LESSON_IDS)
    parser.add_argument("--media-record", type=int, help="Check all assets for one official record")
    parser.add_argument("--work-dir", type=Path, default=Path(".work"))
    parser.add_argument("--offline", action="store_true", help="Use cached response bodies only")
    args = parser.parse_args(argv)
    source = OfficialSource(args.work_dir / "evidence", offline=args.offline)
    try:
        result = (
            probe_media(source, args.media_record)
            if args.media_record is not None
            else probe_lesson(source, args.lesson)
        )
        print(json.dumps(result, indent=2))
    except (OSError, ValueError) as error:
        print(f"Lesson probe failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
