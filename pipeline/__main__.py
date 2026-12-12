"""Retrieve a candidate bulletin release without activating or publishing it."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

from pipeline.sources.bulletin import (
    BULLETIN,
    CATEGORIES,
    content_hash,
    discover_release,
    page_url,
    parse_page,
)
from pipeline.sources.http import OfficialSource, SourceError, write_atomic
from pipeline.sources.lesson import LESSON_URL, compare_question, parse_lesson_ids, read_question


PAGE_SIZE = 50
HTML_LIMIT = 4 * 1024 * 1024
PDF_LIMIT = 512 * 1024 * 1024


def html(source: OfficialSource, url: str):
    return source.get(url, content_types={"text/html"}, max_bytes=HTML_LIMIT)


def read_category(source: OfficialSource, category: int, size: int) -> tuple[dict, list]:
    questions = {}
    evidence = []
    total = None
    page_index = 1
    while total is None or page_index <= total:
        url = page_url(category, page_index, size)
        snapshot = html(source, url)
        page = parse_page(snapshot.text(), category, url)
        if page.number != page_index or page.size != size or total not in {None, page.total}:
            raise SourceError(f"Pagination changed while acquiring {url}")
        total = page.total
        evidence.append({**snapshot.evidence(), "page": page_index, "questions": len(page.questions)})
        for question in page.questions:
            question_id = question["id"]
            if question_id in questions:
                raise SourceError(f"Duplicate official ID {question_id} in category {category}")
            questions[question_id] = question
        page_index += 1
    return questions, evidence


def comparison_content(question: dict) -> dict:
    omitted = {"category", "points", "revision", "source_url"}
    return {key: value for key, value in question.items() if key not in omitted}


class ListingDifference(SourceError):
    """The edition and current lesson lists may cover different validity dates."""


def acquire_candidate(source: OfficialSource, size: int = PAGE_SIZE) -> dict:
    home = html(source, BULLETIN)
    release = discover_release(home.text())
    if datetime.fromisoformat(release.date).date() > datetime.now().date():
        raise SourceError(f"Current bulletin release is future-dated: {release.date}")

    all_questions, page_evidence = read_category(source, 99, size)
    categories = {}
    category_counts = {}
    for category, (name, _) in CATEGORIES.items():
        questions, evidence = read_category(source, category, size)
        page_evidence.extend(evidence)
        duplicate = categories.keys() & questions.keys()
        if duplicate:
            raise SourceError(f"Duplicate IDs across categories: {', '.join(sorted(duplicate))}")
        categories.update(questions)
        category_counts[name] = len(questions)

    missing = all_questions.keys() - categories.keys()
    unexpected = categories.keys() - all_questions.keys()
    if missing or unexpected:
        raise ListingDifference(
            "All-question list and category lists disagree. "
            f"Missing: {sorted(missing)}. Unexpected: {sorted(unexpected)}."
        )
    for question_id, question in categories.items():
        if comparison_content(question) != comparison_content(all_questions[question_id]):
            raise SourceError(f"Content differs between bulletin listings for {question_id}")

    final_home = html(source, BULLETIN)
    if discover_release(final_home.text()) != release:
        raise SourceError("The published bulletin changed during acquisition")

    online = [categories[question_id] for question_id in sorted(categories)]
    if len({question["source_record_id"] for question in online}) != len(online):
        raise SourceError("The bulletin assigned one numeric source record ID to several questions")
    report = {
        "schema_version": 1,
        "release": release.date,
        "release_pdf": release.pdf_url,
        "status": "unapproved-candidate",
        "source": home.evidence(),
        "source_end": final_home.evidence(),
        "pages": page_evidence,
        "bulletin_question_ids": sorted(all_questions),
        "category_counts": category_counts,
        "nonliteral_binary_choice_ids": [
            item["id"] for item in online
            if len(item["answers"]) == 2
            and {answer["text"].casefold().rstrip(".") for answer in item["answers"]} != {"ano", "ne"}
        ],
        "questions": online,
        "questions_sha256": content_hash({"questions": online}),
        "unresolved": [
            "The two online listings are one source. Independent PDF comparison remains required.",
            "Group applicability and complete group B ID coverage have not been independently established.",
            "The legal scoring table was applied to validated category IDs. Per-question points still need independent reconciliation.",
            "Referenced media bytes, checksums and distribution rights have not been validated.",
            "Official validity intervals and exclusions still need independent reconciliation.",
            "Nonliteral two-choice records require review against the independent representation.",
        ],
    }
    return report


def reconcile_b_lesson(source: OfficialSource, candidate: dict, *, compare_all: bool = False) -> dict:
    snapshot = html(source, f"{LESSON_URL}3")
    record_ids = parse_lesson_ids(snapshot.text())
    by_record_id = {question["source_record_id"]: question for question in candidate["questions"]}
    lesson_questions = []
    for record_id in record_ids:
        question = by_record_id.get(record_id)
        if question is None or question["category"] != "safe-driving":
            raise SourceError(f"Unmatched group B safe-driving lesson record {record_id}")
        lesson_questions.append(question)

    selections = lesson_questions if compare_all else lesson_questions[:1]
    comparison = []
    for online in selections:
        record, record_snapshot = read_question(source, online["source_record_id"])
        fields = compare_question(online, record)
        comparison.append({
            "id": online["id"],
            "source": record_snapshot.evidence(),
            "differences": fields,
        })

    return {
        "scope": "public-practice-group-b-safe-driving",
        "question_ids": sorted(question["id"] for question in lesson_questions),
        "lesson_source": snapshot.evidence(),
        "structured_comparison": comparison,
        "compared": ["ID", "points", "wording", "answer order", "correct choice", "media URLs"],
        "limits": [
            "This is the safe-driving lesson only.",
            "The bulletin and structured lesson are served by the same Ministry service.",
            "The structured record comparison does not verify media bytes.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["discover", "sample", "acquire", "pdf"])
    parser.add_argument("--work-dir", type=Path, default=Path(".work"))
    parser.add_argument("--offline", action="store_true", help="Use cached response bodies only")
    parser.add_argument("--with-pdf", action="store_true", help="Download the candidate's exact PDF")
    parser.add_argument("--with-lesson", action="store_true", help="Reconcile the group B safe-driving lesson")
    parser.add_argument("--compare-lesson-records", action="store_true", help="Compare every record in the B lesson")
    args = parser.parse_args()
    if (args.with_pdf or args.with_lesson) and args.command != "acquire":
        parser.error("--with-pdf and --with-lesson require acquire")
    if args.compare_lesson_records and not args.with_lesson:
        parser.error("--compare-lesson-records requires --with-lesson")
    source = OfficialSource(args.work_dir / "evidence", offline=args.offline)
    try:
        if args.command == "acquire":
            candidate = acquire_candidate(source)
            print(f"Cross-checked {len(candidate['questions'])} online records across all categories.")
            if args.with_lesson:
                scope = reconcile_b_lesson(source, candidate, compare_all=args.compare_lesson_records)
                candidate["lesson_scope_evidence"] = scope
                print(f"Matched {len(scope['question_ids'])} group B safe-driving practice IDs.")
                rows = scope["structured_comparison"]
                differences = [row for row in rows if row["differences"]]
                print(f"Compared {len(rows)} structured records. {len(differences)} differ.")
                if differences:
                    report_path = args.work_dir / f"lesson-differences-{candidate['release']}.json"
                    write_atomic(report_path, (json.dumps(differences, ensure_ascii=False) + "\n").encode())
                    raise SourceError("Structured lesson records differ from the bulletin. See the local report.")
            if args.with_pdf:
                pdf_url = candidate["release_pdf"]
                pdf = source.get(pdf_url, content_types={"application/pdf"}, max_bytes=PDF_LIMIT)
                candidate["pdf_evidence"] = pdf.evidence()
                path = args.work_dir / f"bulletin-{candidate['release']}.pdf"
                write_atomic(path, pdf.body)
            out = args.work_dir / f"candidate-{candidate['release']}.json"
            write_atomic(out, (json.dumps(candidate, ensure_ascii=False, indent=2) + "\n").encode())
            print(f"Wrote {len(candidate['questions'])} unapproved questions to {out}")
            return 0

        if args.command == "sample":
            url = page_url(54, 2, 5)
            page = parse_page(html(source, url).text(), 54, url)
            if (page.number, page.size) != (2, 5):
                raise SourceError("Live sample did not return the requested page")
            print(f"Parsed {len(page.questions)} question records on page {page.number} of {page.total}.")
            return 0

        snapshot = html(source, BULLETIN)
        release = discover_release(snapshot.text())
        if args.command == "discover":
            print(json.dumps({"release": release.date, "pdf": release.pdf_url}))
        else:
            pdf = source.get(release.pdf_url, content_types={"application/pdf"}, max_bytes=PDF_LIMIT)
            out = args.work_dir / f"bulletin-{release.date}.pdf"
            write_atomic(out, pdf.body)
            print(f"Wrote {out} with SHA-256 {pdf.sha256}")
    except (OSError, ValueError) as error:
        print(f"Source verification failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
