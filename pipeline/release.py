"""Build a non-public review candidate. Never push data, approve it or deploy."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

from pipeline.__main__ import PDF_LIMIT, ListingDifference, html
from pipeline.reconcile import reconcile
from pipeline.preview import PRAGUE
from datetime import datetime
from pipeline.catalogue import audit_catalogue, audit_markdown
from pipeline.group_b_audit import save_json, stage_images
from pipeline.pdf_audit import audit_candidate, extract_pdf_text
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release
from pipeline.sources.http import OfficialSource, SourceError, write_atomic

WORK = Path(".work/release")
DATA = Path("web/data")


def index(dataset):
    items = dataset["questions"]
    rows = {q["id"]: q for q in items}
    if (
        not rows
        or len(rows) != len(items)
        or any(not re.fullmatch(r"[A-Z]{2}\d{7}", code) for code in rows)
    ):
        raise SourceError("Invalid catalogue identities")
    return rows


def compare(previous, candidate):
    old, new = index(previous), index(candidate)
    changes = {"added": sorted(new.keys() - old.keys()), "removed": sorted(old.keys() - new.keys())}
    changed = {}
    for code in sorted(old.keys() & new.keys()):
        before, after = old[code], new[code]
        fields = sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))
        if fields:
            changed[code] = fields
        if (
            before.get("revision")
            and before.get("revision") == after.get("revision")
            and ({"text", "correctId", "choices", "image", "category"} & set(fields))
        ):
            raise SourceError(f"Unchanged revision for modified content {code}")
    return {**changes, "changed": changed}


def verify(previous, candidate, stats, text):
    changes = compare(previous, candidate)
    rows = index(candidate)
    if (
        stats["issues"]
        or len(rows) != stats["officialFound"]
        or any(q["status"] != "ready" and not q.get("videoPractice") for q in rows.values())
    ):
        raise SourceError("Unresolved records or missing media")
    if len({q["category"] for q in rows.values()}) != 7:
        raise SourceError("Incomplete category coverage")
    expected = f"catalogue-{candidate['officialRelease']}-{content_hash(candidate['questions'])[:16]}"
    if candidate["version"] != expected:
        raise SourceError("Inconsistent revision digest")
    report = audit_candidate(
        {
            "release": candidate["officialRelease"],
            "release_pdf": stats["releasePdf"],
            "questions": candidate["questions"],
        },
        text,
    )
    if not report["identities_match"] or report["checked_keys"] != len(rows):
        raise SourceError("PDF identity, key or point mismatch")
    return changes


def scope_review(work, source, previous):
    """Report only proven expirations. Never create a publishable candidate here."""
    baseline = json.loads(Path("docs/validity.json").read_text())
    report = reconcile(source, previous, datetime.now(PRAGUE))
    edition = discover_release(html(source, BULLETIN).text())
    if report["edition"] != edition.date or baseline["edition"] != edition.date:
        raise SourceError("Edition changed, require a full catalogue review")
    pdf = source.get(edition.pdf_url, content_types={"application/pdf"}, max_bytes=PDF_LIMIT)
    if pdf.sha256 != baseline["pdfSha256"]:
        raise SourceError("PDF bytes differ from the audited edition")
    report["pdfSha256"] = pdf.sha256
    summary = (
        "# Kontrola platnosti\n\n"
        f"Vydání {edition.date}, záznamů ve věstníku {report['listed']}, "
        f"v lekcích {report['lessonUnion']}, po platnosti {len(report['expired'])}.\n\n"
        "Jde pouze o porovnání platnosti se stejným vydáním. Kontrola nemění veřejné soubory.\n"
    )
    write_atomic(work / "audit.md", summary.encode())
    if report == baseline:
        print("Verified existing expiry evidence. No data changes.")
        return
    digest = content_hash(report)
    save_json(
        work / "manifest.json",
        {"type": "validity-only", "base": previous["version"], "sha256": digest, "report": report},
    )
    expired = report["expired"].keys() - baseline["expired"].keys()
    back = baseline["expired"].keys() - report["expired"].keys()
    summary += (
        f"\nNově po platnosti — {', '.join(sorted(expired)) or 'žádné'}\n\n"
        f"Znovu v lekcích — {', '.join(sorted(back)) or 'žádné'}\n\n"
        "Porovnej i změny důkazů v manifestu. Ověř nové intervaly a uprav seznam pro nové sady "
        "až po kontrole správcem. Tento report nelze převzít jako datovou sadu.\n"
    )
    write_atomic(work / "changes.md", summary.encode())


def prepare(work, offline=False):
    source = OfficialSource(work / "evidence", offline=offline)
    prior = json.loads((DATA / "practice.json").read_text())
    previous = json.loads((DATA / "catalogue.json").read_text())
    try:
        candidate, stats, proofs = audit_catalogue(source, prior)
    except ListingDifference:
        return scope_review(work, source, previous)
    write_atomic(work / "audit.md", audit_markdown(candidate, stats).encode())
    pdf = source.get(stats["releasePdf"], content_types={"application/pdf"}, max_bytes=PDF_LIMIT)
    changes = verify(previous, candidate, stats, extract_pdf_text(pdf.body))
    if candidate["version"] == previous["version"]:
        print("No changes to approved records")
        return
    new = index(candidate)
    # Carry an attempt across versions only if all prior revisions are available unchanged.
    if not changes["removed"] and all(
        set(fields) <= {"sourceUrl", "groups"} for fields in changes["changed"].values()
    ):
        candidate["compatibleVersions"] = list(
            dict.fromkeys(
                [previous["version"], *previous["compatibleVersions"], *candidate["compatibleVersions"]]
            )
        )
    subset = {q["id"] for q in prior["questions"]}
    needs_review = previous["officialRelease"] != candidate["officialRelease"] or any(
        "B" not in new[code]["groups"] for code in subset
    )
    media = {"questions": [q for q in new.values() if q["status"] == "ready"]}
    stage_images(OfficialSource(source.cache, offline=True), media, proofs, work / "media")
    save_json(work / "catalogue.json", candidate)
    manifest = {
        "base": previous["version"],
        "version": candidate["version"],
        "sha256": content_hash(candidate),
        "pdfSha256": pdf.sha256,
        "counts": dict(sorted(Counter(q["category"] for q in new.values()).items())),
        "changes": changes,
        "renewPracticeEvidence": needs_review,
    }
    save_json(work / "manifest.json", manifest)
    lines = [
        "# Kandidát ke kontrole",
        "",
        f"Výchozí verze `{previous['version']}`",
        f"Navržená verze `{candidate['version']}`",
        f"SHA-256 `{manifest['sha256']}`",
        "",
        "Tento návrh nemění veřejná data. Postup kontroly je v docs/DATA_PIPELINE.md.",
        "",
    ]
    if needs_review:
        lines.extend(["Před převzetím je nutná nová kontrola důkazů pro výběr B a jeho migraci.", ""])
    for key, title in [("added", "Přidané"), ("removed", "Odebrané"), ("changed", "Změněné")]:
        lines += [f"## {title} ({len(changes[key])})", ""]
        for code in changes[key]:
            fields = ", ".join(changes["changed"].get(code, []))
            lines.append(f"- `{code}` {fields}".rstrip())
        lines.append("")
    write_atomic(work / "changes.md", ("\n".join(lines).strip() + "\n").encode())


def stage(work, approval):
    """Only materialize signed-off content in a local worktree, never deploy."""
    manifest = json.loads((work / "manifest.json").read_text())
    if manifest.get("type") == "validity-only":
        raise SourceError("A validity report is not a dataset")
    candidate = json.loads((work / "catalogue.json").read_text())
    current = json.loads((DATA / "catalogue.json").read_text())
    if not (
        manifest["base"] == current["version"] and approval == manifest["sha256"] == content_hash(candidate)
    ):
        raise SourceError("Approval or base version does not match")
    if manifest["renewPracticeEvidence"] or candidate["officialRelease"] != current["officialRelease"]:
        raise SourceError("Renew practice evidence before staging a new edition")
    images = []
    for q in index(candidate).values():
        for item in [q, *q.get("choices", [])]:
            if "image" not in item:
                continue
            image = item["image"]
            name = Path(image["src"]).name
            path = work / "media" / name
            if (
                not re.fullmatch(r"[a-f0-9]{64}\.(?:png|jpe?g|gif|webp)", name)
                or image["src"] != f"./media/{name}"
                or path.stem != image["sha256"]
                or hashlib.sha256(path.read_bytes()).hexdigest() != path.stem
            ):
                raise SourceError("Missing or changed image")
            images.append(path)
    for path in images:
        shutil.copyfile(path, DATA.parent / "media" / path.name)
    save_json(DATA / "catalogue.json", candidate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--approved-sha256")
    args = parser.parse_args()
    try:
        if args.approved_sha256:
            stage(WORK, args.approved_sha256)
        else:
            for name in ("manifest.json", "changes.md", "catalogue.json"):
                (WORK / name).unlink(missing_ok=True)
            prepare(WORK, args.offline)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"Candidate blocked: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
