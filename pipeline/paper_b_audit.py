"""Verify individual text-only Group B memberships from one official paper sample."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
import re
import sys

from pipeline.__main__ import acquire_candidate, html
from pipeline.group_b_audit import compare_content, display_text, save_json
from pipeline.pdf_audit import extract_pdf_text
from pipeline.preview import PRAGUE, exclusions, local_datetime
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release
from pipeline.sources.http import OfficialSource, Snapshot, SourceError, official_url
from pipeline.sources.lesson import read_question


PAPER_B = "https://etesty.md.gov.cz/co/DLTest/SamplePaperTest/B"
PAPER_LIMIT = 12 * 1024 * 1024
GROUP_HEADING = "Žadatel skupina B"
QUOTAS = (
    ("road-rules", 10, 2),
    ("safe-driving", 4, 2),
    ("signs-signals", 3, 1),
    ("traffic-situations", 3, 4),
    ("vehicle-conditions", 2, 1),
    ("related-regulations", 2, 2),
    ("first-aid", 1, 1),
)
SLOTS = [(category, points) for category, count, points in QUOTAS for _ in range(count)]
QUESTION = re.compile(r"^([0-9]{1,2})\s*\.\s*\[\s*([124])\s*b\s*\.\s*\]\s*(.*)$")
CHOICE = re.compile(r"^([abc])\s*\)\s*(.*)$", re.I)
KEY_HEADER = "Otázkač.ABCDEFBodů"


@dataclass(frozen=True)
class PaperSlot:
    ordinal: int
    category: str
    points: int
    text: str
    choices: tuple[str, ...]
    correct_index: int


def answer_rows(characters: list[dict]) -> list[list[dict]]:
    rows = []
    baseline = float("-inf")
    for glyph in sorted((glyph for glyph in characters if glyph["text"].strip()), key=lambda c: c["top"]):
        if glyph["top"] - baseline > 2.5:
            baseline = glyph["top"]
            rows.append([])
        rows[-1].append(glyph)
    return [sorted(row, key=lambda glyph: glyph["x0"]) for row in rows]


def key_grid(characters: list[dict]) -> tuple[bool, list[int]]:
    rows = answer_rows(characters)
    headers = [
        index for index, row in enumerate(rows)
        if "".join(glyph["text"] for glyph in row) == KEY_HEADER
    ]
    if not headers:
        return False, []
    if len(headers) != 1:
        raise SourceError("The paper test contains ambiguous answer-grid headers")

    start = headers[0]
    header = rows[start]
    letters = header[len("Otázkač."):len("Otázkač.") + 6]
    if "".join(glyph["text"] for glyph in letters) != "ABCDEF":
        raise SourceError("The paper answer-grid column labels cannot be positioned")
    centers = [(glyph["x0"] + glyph["x1"]) / 2 for glyph in letters]
    spacing = min(right - left for left, right in zip(centers, centers[1:]))
    if spacing < 5:
        raise SourceError("The paper answer-grid columns are too close to resolve")

    marks = []
    blank_count = 0
    for row in rows[start + 1:]:
        ordinal = "".join(glyph["text"] for glyph in row if glyph["x1"] < centers[0] - spacing / 2)
        points = "".join(glyph["text"] for glyph in row if glyph["x0"] > centers[-1] + spacing / 2)
        if not (ordinal.isascii() and ordinal.isdecimal()):
            break
        position = len(marks) + blank_count + 1
        if not 1 <= position <= len(SLOTS) or int(ordinal) != position or points != str(SLOTS[position - 1][1]):
            raise SourceError("The paper answer grid has different slots or points")
        center = [
            glyph for glyph in row
            if glyph["x1"] >= centers[0] - spacing / 2 and glyph["x0"] <= centers[-1] + spacing / 2
        ]
        if not center:
            blank_count += 1
            continue
        if len(center) != 1 or center[0]["text"] != "X":
            raise SourceError("The paper sample has an ambiguous answer-key marker")
        x = (center[0]["x0"] + center[0]["x1"]) / 2
        distances = [abs(column - x) for column in centers]
        choice = distances.index(min(distances))
        if min(distances) > spacing / 3 or choice >= 3:
            raise SourceError("A paper answer-key marker cannot be uniquely assigned to A, B or C")
        marks.append(choice)
    if len(marks) == len(SLOTS) and blank_count == 0:
        return True, marks
    if not marks and blank_count == len(SLOTS):
        return True, []
    raise SourceError("The paper sample contains an incomplete answer grid")


def parse_slots(text_pages: list[str], key: list[int]) -> list[PaperSlot]:
    if not text_pages or not any(display_text(line) == GROUP_HEADING for line in text_pages[0].splitlines()):
        raise SourceError("The official paper sample does not identify Group B")
    if len(key) != len(SLOTS):
        raise SourceError("The official paper sample does not contain a complete answer key")

    questions: list[tuple[int, int, list[str], list[list[str]]]] = []
    ambiguous_choice_layouts = set()
    for page in text_pages:
        for line in page.splitlines():
            value = line.strip()
            if not value:
                continue
            header = QUESTION.fullmatch(value)
            if header:
                questions.append((int(header[1]), int(header[2]), [header[3]], []))
            elif questions:
                ordinal, _, prompt, answers = questions[-1]
                option = CHOICE.fullmatch(value)
                if option:
                    if ord(option[1].lower()) - ord("a") != len(answers):
                        ambiguous_choice_layouts.add(ordinal)
                    answers.append([option[2]])
                elif answers:
                    answers[-1].append(value)
                else:
                    prompt.append(value)
    if len(questions) != len(SLOTS):
        raise SourceError(f"The paper sample contains {len(questions)} identifiable question slots")

    slots = []
    for index, ((ordinal, score, prompt, answers), (category, points)) in enumerate(zip(questions, SLOTS, strict=True)):
        if ordinal != index + 1 or score != points:
            raise SourceError(f"Paper question ordinal or point value differs at slot {index + 1}")
        choices = ()
        if ordinal not in ambiguous_choice_layouts and len(answers) in {2, 3} and 0 <= key[index] < len(answers):
            choices = tuple(display_text(" ".join(answer)) for answer in answers)
        slots.append(PaperSlot(ordinal, category, points, display_text(" ".join(prompt)),
                               choices, key[index]))
    return slots


def decode_paper(body: bytes) -> list[PaperSlot]:
    try:
        import pdfplumber
    except ImportError as error:
        raise SourceError("Install pdfplumber to parse the official paper sample") from error

    body_text = extract_pdf_text(body).split("\f")
    if not body_text[-1].strip():
        body_text.pop()
    with pdfplumber.open(BytesIO(body)) as document:
        if not 3 <= len(document.pages) <= 35:
            raise SourceError("Unexpected official paper sample page count")
        if len(body_text) != len(document.pages):
            raise SourceError("The PDF text extraction and key reader disagree on the page count")
        text_pages = []
        keys = []
        for page, page_text in zip(document.pages, body_text, strict=True):
            is_grid, key = key_grid(page.chars)
            if key:
                keys.append(key)
            if not is_grid:
                text_pages.append(page_text)
        if len(keys) != 1:
            raise SourceError("The paper sample answer key was not uniquely identified")
        return parse_slots(text_pages, keys[0])


def question_signature(question: dict) -> tuple:
    return question["category"], question["points"], display_text(question["text"]), tuple(
        display_text(option["text"]) for option in question["answers"]
    )


def candidate_entry(
    online: dict, record: dict, slot: PaperSlot, paper: Snapshot, structured: Snapshot, now: datetime
) -> dict | None:
    if exclusions(online, record, now):
        return None
    content = {
        "id": online["id"],
        "category": online["category"],
        "text": online["text"],
        "choices": [
            {"id": str(second["id"]), "text": first["text"]}
            for first, second in zip(online["answers"], record["answers"], strict=True)
        ],
        "correctId": str(record["correct_answer_id"]),
    }
    return {
        **content,
        "revision": content_hash(content),
        "sourceUrl": official_url(online["source_url"]),
        "paperProof": {
            "kind": "official-group-b-paper-sample",
            "sourceUrl": PAPER_B,
            "sha256": paper.sha256,
            "retrievedAt": paper.retrieved_at,
            "ordinal": slot.ordinal,
            "structuredSha256": structured.sha256,
        },
    }


def audit_paper(source: OfficialSource, expected_release: str | None = None) -> tuple[dict, list[dict]]:
    start = html(source, BULLETIN)
    release = discover_release(start.text())
    if expected_release is not None and release.date != expected_release:
        raise SourceError("The official bulletin release differs from the requested edition")
    paper = source.get(PAPER_B, content_types={"application/pdf"}, max_bytes=PAPER_LIMIT)
    slots = decode_paper(paper.body)
    bulletin = acquire_candidate(source)
    if (bulletin["release"], bulletin["release_pdf"]) != (release.date, release.pdf_url):
        raise SourceError("The bulletin release changed during paper-sample acquisition")

    signatures = defaultdict(list)
    for question in bulletin["questions"]:
        signatures[question_signature(question)].append(question)

    rows = []
    entries = []
    active_at = datetime.fromisoformat(paper.retrieved_at).astimezone(PRAGUE)
    practice_at = datetime.now(PRAGUE)
    for slot in slots:
        row = {"ordinal": slot.ordinal, "category": slot.category, "points": slot.points}
        if not slot.text or not slot.choices or not all(slot.choices):
            rows.append({**row, "status": "choice-layout-unresolved"})
            continue
        candidates = signatures[(slot.category, slot.points, slot.text, slot.choices)]
        if len(candidates) != 1:
            rows.append({**row, "status": "ambiguous" if candidates else "no-exact-bulletin-match"})
            continue
        online = candidates[0]
        if online["media"] or any(option["media"] or not option["text"].strip() for option in online["answers"]):
            rows.append({**row, "status": "media-required"})
            continue
        if online["answers"][slot.correct_index]["id"] != online["correct_answer_id"]:
            rows.append({**row, "status": "paper-answer-disputed"})
            continue
        record, snapshot = read_question(source, online["source_record_id"])
        differences, _, media = compare_content(online, record)
        if differences or media:
            rows.append({**row, "status": "structured-record-disputed"})
            continue
        if not local_datetime(record["valid_from"]) <= active_at < local_datetime(record["valid_to"]):
            rows.append({**row, "status": "inactive"})
            continue
        rows.append({
            **row, "status": "verified-sample-membership",
            "id": online["id"], "recordSha256": snapshot.sha256,
        })
        practice = candidate_entry(online, record, slot, paper, snapshot, practice_at)
        if practice is not None:
            entries.append(practice)

    if discover_release(html(source, BULLETIN).text()) != release:
        raise SourceError("The bulletin release changed during structured comparison")
    verified = [row["id"] for row in rows if row["status"] == "verified-sample-membership"]
    if len(verified) != len(set(verified)):
        raise SourceError("The paper sample matched one official question in multiple slots")
    report = {
        "schema": 1, "scope": "one-random-official-group-b-paper-sample",
        "officialRelease": release.date, "examPoolComplete": False,
        "slots": len(slots), "quotas": {category: count for category, count, _ in QUOTAS},
        "counts": dict(sorted(Counter(row["status"] for row in rows).items())),
        "outsideSafeDrivingMemberships": sum(
            row["status"] == "verified-sample-membership" and row["category"] != "safe-driving"
            for row in rows
        ),
        "eligibleTextCandidates": len(entries),
        "eligibleOutsideSafeDrivingCandidates": sum(entry["category"] != "safe-driving" for entry in entries),
        "paperEvidence": paper.evidence(), "records": rows,
    }
    return report, entries


def practice_candidate(report: dict, entries: list[dict]) -> dict:
    if not entries:
        raise SourceError("No current text practice entries qualify from the paper sample")
    entries = sorted(entries, key=lambda question: question["id"])
    release = report["officialRelease"]
    revision = content_hash({"revisions": [entry["revision"] for entry in entries]})[:12]
    return {
        "schema": 1,
        "status": "candidate-unapproved",
        "version": f"preview-b-paper-text-{release}-{revision}",
        "officialRelease": release,
        "sourceUrl": PAPER_B,
        "scope": report["scope"],
        "counts": report["counts"],
        "scopeCounts": {"listed": report["slots"], "included": len(entries),
                        "excluded": report["slots"] - len(entries)},
        "verifiedAt": report["paperEvidence"]["retrieved_at"],
        "paperEvidence": report["paperEvidence"],
        "questions": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, help="Stage a text-only candidate inside the work directory")
    parser.add_argument("--expected-release")
    parser.add_argument("--work-dir", type=Path, default=Path(".work"))
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if args.candidate and (
        not args.candidate.resolve().is_relative_to(args.work_dir.resolve())
        or args.candidate.resolve() == args.output.resolve()
    ):
        parser.error("--candidate requires its own path within --work-dir")
    source = OfficialSource(args.work_dir / "evidence", offline=args.offline)
    try:
        result, entries = audit_paper(source, args.expected_release)
        save_json(args.output, result)
        if args.candidate:
            save_json(args.candidate, practice_candidate(result, entries))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Paper sample audit failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({key: value for key, value in result.items() if key != "records"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
