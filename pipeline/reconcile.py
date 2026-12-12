"""Diagnose edition vs current lesson scope without promoting any changes."""

import argparse
from datetime import datetime
import json
from pathlib import Path

from pipeline.__main__ import CATEGORIES, PAGE_SIZE, comparison_content, html, read_category
from pipeline.catalogue import lesson_members
from pipeline.pdf_audit import expected_key
from pipeline.preview import local_datetime, PRAGUE
from pipeline.sources.bulletin import BULLETIN, discover_release
from pipeline.sources.http import OfficialSource, SourceError
from pipeline.sources.lesson import compare_question, read_question


def matches(row, item):
    body = item.get("videoPractice", item)
    return (
        row["text"] == item["text"]
        and [a["text"] for a in row["answers"]] == [c["text"] for c in body["choices"]]
        and expected_key(row) == expected_key(item)
    )


def reconcile(source, catalogue, now):
    release = discover_release(html(source, BULLETIN).text())
    previous = {q["id"]: q for q in catalogue["questions"]}
    if release.date != catalogue["officialRelease"]:
        raise SourceError("A new official edition needs a full verification")
    rows, _ = read_category(source, 99, PAGE_SIZE)
    if rows.keys() != previous.keys() or any(not matches(row, previous[code]) for code, row in rows.items()):
        raise SourceError("Edition IDs, wording, order or keys differ")
    live = {}
    counts = {}
    for category, (name, points) in CATEGORIES.items():
        subset, _ = read_category(source, category, PAGE_SIZE)
        counts[name] = len(subset)
        for code, row in subset.items():
            if (
                code in live
                or code not in rows
                or previous[code]["category"] != name
                or previous[code]["points"] != points
                or comparison_content(row) != comparison_content(rows[code])
            ):
                raise SourceError(f"Unmatched category record {code}")
        live.update(subset)
    lessons = lesson_members(source)
    numbers = {row["source_record_id"] for row in live.values()}
    if numbers != set().union(*lessons.values()) or len(numbers) != len(live):
        raise SourceError("Category and lesson record ID sets differ")
    b_safe = {
        row["source_record_id"]
        for code, row in live.items()
        if previous[code]["category"] == "safe-driving" and "B" in previous[code]["groups"]
    }
    if lessons[3] != b_safe:
        raise SourceError("The group B safe-driving lesson has changed")
    expired = {}
    for code in sorted(rows.keys() - live.keys()):
        row = rows[code]
        record, evidence = read_question(source, row["source_record_id"])
        if (
            compare_question({**row, "points": previous[code]["points"]}, record)
            or local_datetime(record["valid_to"]) > now
        ):
            raise SourceError(f"Unexplained omission of {code}")
        expired[code] = {
            "record": row["source_record_id"],
            "validTo": record["valid_to"],
            "evidenceSha256": evidence.sha256,
        }
    if discover_release(html(source, BULLETIN).text()) != release:
        raise SourceError("Edition changed during reconciliation")
    return {
        "edition": release.date,
        "listed": len(rows),
        "categories": counts,
        "lessonUnion": len(numbers),
        "safeDrivingB": len(b_safe),
        "expired": expired,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            reconcile(
                OfficialSource(Path(".work/evidence"), offline=args.offline),
                json.loads(Path("web/data/catalogue.json").read_text()),
                datetime.now(PRAGUE),
            ),
            indent=2,
        )
    )
