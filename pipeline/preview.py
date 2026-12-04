"""Generate a scoped practice preview from verified text-only Ministry questions."""

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from pipeline.__main__ import PAGE_SIZE, html, read_category, reconcile_b_lesson
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release
from pipeline.sources.http import OfficialSource, SourceError, official_url, write_atomic
from pipeline.sources.lesson import LESSON_URL, QUESTION_CODE, compare_question, read_question


SAFE_DRIVING_CATEGORY = 53
LESSON = f"{LESSON_URL}3"
LESSON_SCOPE = "public-practice-group-b-safe-driving"
PREVIEW_SCOPE = f"{LESSON_SCOPE}-text-only"
PRAGUE = ZoneInfo("Europe/Prague")
PLAIN_TEXT_DISPLAY = {
    "questionTemplateId": 1,
    "noteDisplayTypeCode": "XNA",
    "questionFrameDisplayTypeCode": "XNA",
    "answerTextDisplayTypeCode": "ALWAYS",
    "questionTextDisplayTypeCode": "XNA",
    "maxNoOfDisplays": -1,
    "maxPostDisplayTime": -1,
    "answersOrder": "0000",
    "explanationNote": None,
}


def comparison_rows(scope: dict) -> dict[str, dict]:
    if scope["scope"] != LESSON_SCOPE or scope["lesson_source"]["url"] != LESSON:
        raise SourceError("Preview comparison is outside the verified group B lesson")
    ids = scope["question_ids"]
    if not isinstance(ids, list) or not ids or any(
        not isinstance(item, str) or not QUESTION_CODE.fullmatch(item) for item in ids
    ):
        raise SourceError("Preview comparison contains no valid lesson ID list")
    rows = scope["structured_comparison"]
    evidence = {row["id"]: row for row in rows}
    if len(set(ids)) != len(ids) or set(ids) != evidence.keys() or len(evidence) != len(rows):
        raise SourceError("Preview comparison does not account for each lesson ID exactly once")
    if any(row["differences"] != [] for row in rows):
        raise SourceError("Preview comparison found differences in the group B lesson")
    return evidence


def local_datetime(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=PRAGUE)
    return timestamp.astimezone(PRAGUE)


def exclusions(online: dict, record: dict, now: datetime) -> str | None:
    if (
        online["media"]
        or record["raw_media"] is not None
        or any(answer["media"] for answer in online["answers"])
        or any(answer["raw_media"] is not None for answer in record["answers"])
    ):
        return "media"

    details = record["raw_details"]
    for key, value in PLAIN_TEXT_DISPLAY.items():
        if key not in details or type(details[key]) is not type(value) or details[key] != value:
            return "conditional"
    if online["question_type"] not in {"text", "yes-no", "binary-choice"}:
        return "conditional"

    if (
        date.fromisoformat(online["change_date"]) > now.date()
        or not local_datetime(record["valid_from"]) <= now < local_datetime(record["valid_to"])
    ):
        return "inactive"
    return None


def build_preview_questions(
    questions: dict[str, dict], evidence: dict[str, dict], cache: OfficialSource, *, now: datetime
) -> tuple[list[dict], dict[str, int]]:
    entries = []
    counts = {"listed": len(evidence), "included": 0, "excluded": 0,
              "media": 0, "conditional": 0, "inactive": 0}
    for question_id, proof in sorted(evidence.items()):
        online = questions.get(question_id)
        if online is None or online["id"] != question_id or online["category"] != "safe-driving":
            raise SourceError(f"Unmatched preview question {question_id}")
        record, snapshot = read_question(cache, online["source_record_id"])
        if proof["source"] != snapshot.evidence() or compare_question(online, record):
            raise SourceError(f"Preview evidence changed for {question_id}")

        excluded = exclusions(online, record, now)
        if excluded:
            counts[excluded] += 1
            continue
        if not online["text"].strip() or any(not answer["text"].strip() for answer in online["answers"]):
            raise SourceError(f"Missing text in preview question {question_id}")
        content = {
            "id": question_id,
            "category": "safe-driving",
            "text": online["text"],
            "choices": [
                {"id": str(structured["id"]), "text": original["text"]}
                for original, structured in zip(online["answers"], record["answers"], strict=True)
            ],
            "correctId": str(record["correct_answer_id"]),
        }
        entries.append({
            **content,
            "revision": content_hash(content),
            "sourceUrl": official_url(online["source_url"]),
        })

    if not entries:
        raise SourceError("No verified text-only questions are eligible for preview")
    counts["included"] = len(entries)
    counts["excluded"] = counts["listed"] - counts["included"]
    return entries, counts


def generate_preview(source: OfficialSource, expected_release: str | None = None) -> dict:
    opening = html(source, BULLETIN)
    release = discover_release(opening.text())
    if expected_release is not None and release.date != expected_release:
        raise SourceError(f"Current release {release.date} differs from expected {expected_release}")
    if date.fromisoformat(release.date) > datetime.now(PRAGUE).date():
        raise SourceError("The current bulletin release is future-dated")

    questions, pages = read_category(source, SAFE_DRIVING_CATEGORY, PAGE_SIZE)
    if len({question["source_record_id"] for question in questions.values()}) != len(questions):
        raise SourceError("The safe-driving category contains repeated numeric source IDs")
    scope = reconcile_b_lesson(source, {"questions": list(questions.values())}, compare_all=True)
    comparisons = comparison_rows(scope)
    closing = html(source, BULLETIN)
    if discover_release(closing.text()) != release:
        raise SourceError("The current bulletin release changed during preview verification")

    cache = OfficialSource(source.cache, offline=True)
    entries, counts = build_preview_questions(questions, comparisons, cache, now=datetime.now(PRAGUE))
    evidence = [opening.evidence(), *pages, scope["lesson_source"], closing.evidence()]
    evidence.extend(row["source"] for row in comparisons.values())
    retrieved_at = [datetime.fromisoformat(item["retrieved_at"]) for item in evidence]
    if any(timestamp.tzinfo is None for timestamp in retrieved_at):
        raise SourceError("Preview evidence is missing a retrieval time zone")
    version_hash = content_hash({
        "scope": PREVIEW_SCOPE,
        "revisions": [entry["revision"] for entry in entries],
    })[:12]
    return {
        "schema": 1,
        "version": f"preview-b-safe-driving-{release.date}-{version_hash}",
        "officialRelease": release.date,
        "sourceUrl": LESSON,
        "scope": PREVIEW_SCOPE,
        "verifiedAt": min(retrieved_at).astimezone(timezone.utc).isoformat(),
        "scopeCounts": counts,
        "questions": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-release", help="Require a specific official release date")
    parser.add_argument("--work-dir", type=Path, default=Path(".work"))
    parser.add_argument("--offline", action="store_true", help="Use cached response bodies only")
    args = parser.parse_args(argv)
    source = OfficialSource(args.work_dir / "evidence", offline=args.offline)
    try:
        preview = generate_preview(source, args.expected_release)
        output = json.dumps(preview, ensure_ascii=False, indent=2) + "\n"
        write_atomic(args.output, output.encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Preview generation failed: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {len(preview['questions'])} verified text-only practice questions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
