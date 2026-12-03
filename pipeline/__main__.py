"""Retrieve a candidate bulletin release without activating or publishing it."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from urllib.error import URLError

from pipeline.sources.bulletin import (
    BULLETIN,
    CATEGORIES,
    content_hash,
    discover_release,
    page_url,
    parse_page,
)
from pipeline.sources.http import OfficialSource, SourceError, write_atomic


PAGE_SIZE = 25
HTML_LIMIT = 4 * 1024 * 1024
PDF_LIMIT = 150 * 1024 * 1024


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
        raise SourceError(
            "All-question list and category lists disagree. "
            f"Missing: {sorted(missing)}. Unexpected: {sorted(unexpected)}."
        )
    for question_id, question in categories.items():
        if comparison_content(question) != comparison_content(all_questions[question_id]):
            raise SourceError(f"Content differs between bulletin listings for {question_id}")

    online = [categories[question_id] for question_id in sorted(categories)]
    report = {
        "schema_version": 1,
        "release": release.date,
        "release_pdf": release.pdf_url,
        "status": "unapproved-candidate",
        "source": home.evidence(),
        "pages": page_evidence,
        "bulletin_question_ids": sorted(all_questions),
        "category_counts": category_counts,
        "questions": online,
        "questions_sha256": content_hash({"questions": online}),
        "unresolved": [
            "The two online listings are one source. Independent PDF comparison remains required.",
            "Group applicability and complete group B ID coverage have not been independently established.",
            "The legal scoring table was applied to validated category IDs. Per-question points still need independent reconciliation.",
            "Referenced media bytes, checksums and distribution rights have not been validated.",
            "Official validity intervals and exclusions still need independent reconciliation.",
        ],
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["discover", "sample", "acquire", "pdf"])
    parser.add_argument("--work-dir", type=Path, default=Path(".work"))
    parser.add_argument("--offline", action="store_true", help="Use cached response bodies only")
    args = parser.parse_args()
    source = OfficialSource(args.work_dir / "evidence", offline=args.offline)
    try:
        if args.command == "acquire":
            candidate = acquire_candidate(source)
            out = args.work_dir / f"candidate-{candidate['release']}.json"
            write_atomic(out, (json.dumps(candidate, ensure_ascii=False, indent=2) + "\n").encode())
            print(f"Wrote {len(candidate['questions'])} unapproved questions to {out}")
            return 0

        snapshot = html(source, BULLETIN)
        release = discover_release(snapshot.text())
        if args.command == "discover":
            print(json.dumps({"release": release.date, "pdf": release.pdf_url}))
        elif args.command == "sample":
            url = page_url(54, 2, 5)
            page = parse_page(html(source, url).text(), 54, url)
            if (page.number, page.size) != (2, 5):
                raise SourceError("Live sample did not return the requested page")
            print(f"Parsed {len(page.questions)} question records on page {page.number} of {page.total}.")
        else:
            pdf = source.get(release.pdf_url, content_types={"application/pdf"}, max_bytes=PDF_LIMIT)
            out = args.work_dir / f"bulletin-{release.date}.pdf"
            write_atomic(out, pdf.body)
            print(f"Wrote {out} with SHA-256 {pdf.sha256}")
    except (OSError, SourceError, UnicodeError, ValueError, URLError) as error:
        print(f"Source verification failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
