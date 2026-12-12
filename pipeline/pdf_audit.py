"""Compare candidate IDs against an independently downloaded PDF bulletin.

Install Poppler's pdftotext (poppler-utils on Debian/Ubuntu). Save the complete
PDF release linked by the Ministry bulletin separately from the online import,
then run python -m pipeline.pdf_audit --candidate candidate.json --pdf bulletin.pdf.

Recognizes bracketed IDs and the numbered chapter layout with an answer grid. An unfamiliar PDF layout,
incomplete text extraction or an unequal all-groups scope needs manual review.
This audit cannot authenticate the file's origin or validate any other fields.
"""

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit


ID_PATTERN = r"[A-Z]{2}[0-9]{7}"
PDF_ID = re.compile(rf"^[ \t]*\[({ID_PATTERN})\](?=[ \t]|$)")
QUESTION_LIKE_MARKER = re.compile(r"^[ \t]*\[[A-Z]{2}[0-9]")
VISIBLE_CODE = re.compile(rf"\b{ID_PATTERN}\b")
LEGACY_NUMBER = re.compile(r"(?m)^[ \t]*(?:\[|\()?([0-9]{8})(?:\]|\))?(?=[ \t]|$)")
PDF_TO_TEXT = ("pdftotext", "-layout", "-enc", "UTF-8", "-", "-")


def extract_pdf_text(pdf: bytes) -> str:
    if not pdf.startswith(b"%PDF-"):
        raise ValueError("The bulletin does not have a PDF header.")

    try:
        result = subprocess.run(
            PDF_TO_TEXT, input=pdf, capture_output=True, timeout=60, check=False
        )
    except FileNotFoundError as error:
        raise ValueError("Install Poppler's pdftotext and add it to PATH.") from error
    except subprocess.TimeoutExpired as error:
        raise ValueError("Bulletin PDF text extraction timed out.") from error

    if result.returncode or result.stderr.strip():
        raise ValueError(
            "Poppler reported an extraction error or warning. Inspect the PDF before retrying."
        )
    return result.stdout.decode("utf-8")


CHAPTER = re.compile(r"(?m)^[ \t]*Kapitola[ \t]+(\d+)[ \t]*$")
POINT_HEADER = re.compile(rf"^[ \t]*({ID_PATTERN})[ \t]+\[([124]) b\.\]")
KEY = re.compile(rf"\b({ID_PATTERN})[ \t]+([abc])\)")


def chapter_data(text):
    """Treat the introductory demo separately, never filter on expected IDs."""
    markers = list(CHAPTER.finditer(text))
    if not markers:
        return None
    if [m[1] for m in markers] != list("123456789"):
        raise ValueError("Unexpected bulletin chapter sequence")
    demo, start, end = markers[0].start(), markers[1].start(), markers[-1].start()
    if "Cvičný test - řidiči" not in text[demo:start] or "Odpovědi" not in text[end:end+150]:
        raise ValueError("Cannot identify demonstration and key chapters")
    examples = {m[1] for line in text[demo:start].splitlines() if (m := POINT_HEADER.match(line))}
    pairs = KEY.findall(text[end:])
    if len(dict(pairs)) != len(pairs) or not examples.issubset(dict(pairs)):
        raise ValueError("Repeated key or missing demonstration answers")
    return text[start:end], examples, dict(pairs), text[:start].count("\f")


def expected_key(question):
    if "answers" in question:
        choices, correct = question["answers"], question["correct_answer_id"]
    else:
        body = question.get("videoPractice", question)
        choices, correct = body["choices"], body["correctId"]
    return "abc"[[c["id"] for c in choices].index(correct)]


def audit_candidate(candidate: object, pdf_text: str) -> dict[str, object]:
    if not isinstance(candidate, dict):
        raise ValueError("The candidate must be a JSON object.")

    release = candidate.get("release")
    if not isinstance(release, str) or date.fromisoformat(release).isoformat() != release:
        raise ValueError("The candidate must contain a YYYY-MM-DD release date.")

    release_pdf = candidate.get("release_pdf")
    if not isinstance(release_pdf, str):
        raise ValueError("The candidate must contain the release PDF URL.")
    parsed_url = urlsplit(release_pdf)
    if (
        parsed_url.scheme != "https"
        or parsed_url.netloc != "etesty.md.gov.cz"
        or not parsed_url.path.endswith(".pdf")
        or parsed_url.fragment
    ):
        raise ValueError("The release PDF URL must refer to a public Ministry eTesty PDF.")

    questions = candidate.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError("The candidate must contain a non-empty questions list.")

    candidate_counts: Counter[str] = Counter()
    candidate_categories: dict[str, set[str]] = defaultdict(set)
    for index, question in enumerate(questions):
        if not isinstance(question, dict):
            raise ValueError(f"Candidate question {index + 1} must be an object.")
        question_id = question.get("id")
        category = question.get("category")
        if not isinstance(question_id, str) or not re.fullmatch(ID_PATTERN, question_id):
            raise ValueError(f"Candidate question {index + 1} has an invalid ID.")
        if not isinstance(category, str) or not category.strip():
            raise ValueError(f"Candidate question {index + 1} has an invalid category.")
        candidate_counts[question_id] += 1
        candidate_categories[category].add(question_id)

    pdf_locations: dict[str, list[dict[str, int]]] = defaultdict(list)
    unexpected_markers: list[dict[str, int]] = []
    chapters = chapter_data(pdf_text)
    source, examples, keys, offset = chapters or (pdf_text, set(), {}, 0)
    points = {}
    for page_number, page in enumerate(source.split("\f"), start=offset+1):
        for line_number, line in enumerate(page.splitlines(), start=1):
            location = {"page": page_number, "line": line_number}
            match = (POINT_HEADER if chapters else PDF_ID).match(line)
            if chapters and match:
                points[match[1]] = int(match[2])
            if match:
                pdf_locations[match[1]].append(location)
            elif QUESTION_LIKE_MARKER.match(line):
                unexpected_markers.append(location)

    candidate_ids = set(candidate_counts)
    pdf_ids = set(pdf_locations)
    missing_from_pdf = sorted(candidate_ids - pdf_ids)
    missing_from_candidate = sorted(pdf_ids - candidate_ids)
    candidate_duplicates = {
        question_id: count
        for question_id, count in sorted(candidate_counts.items())
        if count > 1
    }
    pdf_duplicates = {
        question_id: locations
        for question_id, locations in sorted(pdf_locations.items())
        if len(locations) > 1
    }
    field_errors = []
    if chapters:
        if set(keys) != pdf_ids | examples or pdf_ids & examples:
            raise ValueError("The PDF answer grid and question headers disagree")
        for question in questions:
            code = question["id"]
            if points.get(code) != question["points"] or keys.get(code) != expected_key(question):
                field_errors.append(code)
    differences = (
        field_errors,
        missing_from_pdf,
        missing_from_candidate,
        candidate_duplicates,
        pdf_duplicates,
        unexpected_markers,
    )
    identities_match = bool(pdf_ids) and not any(differences)
    observed_codes = set(VISIBLE_CODE.findall(pdf_text))
    return {
        "audit": "bulletin-pdf-id-comparison",
        "identities_match": identities_match,
        "demo_count": len(examples),
        "checked_keys": len(questions) if chapters else 0,
        "key_or_point_mismatches": field_errors,
        "release": release,
        "candidate_release_pdf": release_pdf,
        "pdf_layout_recognized": bool(pdf_ids) and not unexpected_markers,
        "candidate_unique_id_count": len(candidate_ids),
        "pdf_unique_id_count": len(pdf_ids),
        "matched_unique_id_count": len(candidate_ids & pdf_ids),
        "extracted_pdf_characters": len(pdf_text),
        "candidate_codes_visible_in_any_position": len(candidate_ids & observed_codes),
        "legacy_style_number_count": len(set(LEGACY_NUMBER.findall(pdf_text))),
        "missing_from_pdf": missing_from_pdf,
        "missing_from_candidate": missing_from_candidate,
        "duplicate_candidate_ids": candidate_duplicates,
        "duplicate_pdf_ids": pdf_duplicates,
        "unexpected_pdf_markers": unexpected_markers,
        "candidate_categories": {
            category: {"candidate_ids": len(ids), "found_in_pdf": len(ids & pdf_ids)}
            for category, ids in sorted(candidate_categories.items())
        },
        "pdf_id_locations": dict(sorted(pdf_locations.items())),
        "unverified": [
            "Official origin and release date of the local PDF bytes",
            "PDF layout completeness and equivalence of the two source scopes",
            "Question wording, category, group eligibility and media",
            *([] if chapters else ["Keys and points in legacy format"]),
        ],
    }


def audit_files(candidate_path: Path, pdf_path: Path) -> dict[str, object]:
    candidate_bytes = candidate_path.read_bytes()
    pdf_bytes = pdf_path.read_bytes()
    candidate = json.loads(candidate_bytes)
    pdf_checksum = hashlib.sha256(pdf_bytes).hexdigest()
    pdf_evidence = candidate.get("pdf_evidence") if isinstance(candidate, dict) else None
    if pdf_evidence is not None and (
        not isinstance(pdf_evidence, dict)
        or pdf_evidence.get("sha256") != pdf_checksum
        or pdf_evidence.get("url") != candidate.get("release_pdf")
    ):
        raise ValueError("The PDF bytes do not match the candidate's recorded source evidence.")
    report = audit_candidate(candidate, extract_pdf_text(pdf_bytes))
    report["evidence"] = {
        "candidate_sha256": hashlib.sha256(candidate_bytes).hexdigest(),
        "pdf_sha256": pdf_checksum,
        "extraction_command": list(PDF_TO_TEXT),
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--summary", action="store_true", help="Print aggregate counts and audit status only")
    arguments = parser.parse_args(argv)
    try:
        report = audit_files(arguments.candidate, arguments.pdf)
    except (OSError, ValueError) as error:
        print(f"PDF ID audit failed: {error}", file=sys.stderr)
        return 2
    if arguments.summary:
        keys = (
            "identities_match",
            "pdf_layout_recognized",
            "candidate_unique_id_count",
            "pdf_unique_id_count",
            "matched_unique_id_count",
            "extracted_pdf_characters",
            "candidate_codes_visible_in_any_position",
            "legacy_style_number_count",
        )
        print(json.dumps({**{key: report[key] for key in keys}, "evidence": report["evidence"]}))
    else:
        print(json.dumps(report, indent=2))
    return 0 if report["identities_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
