"""Verify the whole bulletin and export the public catalogue projection."""

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

from pipeline.__main__ import acquire_candidate, html
from pipeline.group_b_audit import audit_record, save_json, stage_images
from pipeline.preview import PRAGUE
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release
from pipeline.sources.http import OfficialSource, SourceError, write_atomic
from pipeline.sources.lesson import LESSON_URL, parse_lesson_ids, read_question


LESSONS = {
    1: (),
    2: ("A",),
    3: ("B",),
    4: ("C", "D"),
    5: (),
    6: (),
    7: (),
    8: (),
    9: (),
}
PRACTICE_STATUS = {
    "verified-text": "ready",
    "verified-static-image": "ready",
    "inactive": "inactive",
    "conditional-layout": "layout",
    "dynamic-video": "video",
    "unsupported-media-format": "media",
    "image-unavailable-or-invalid": "media",
    "image-bytes-unverified": "media",
}


def lesson_members(source):
    return {lesson: set(parse_lesson_ids(html(source, f"{LESSON_URL}{lesson}").text()))
            for lesson in LESSONS}


def video_decodes(source, proof):
    if proof["status"] != "bytes-verified":
        return "unavailable"
    path = source.cache / f"{proof['officialSha256']}.body"
    try:
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
             "-f", "mov", "-i", str(path), "-map", "0:v", "-map", "0:a?", "-f", "null", "-"],
            capture_output=True, check=False, timeout=60,
        )
    except FileNotFoundError:
        return "decoder-unavailable"
    except subprocess.TimeoutExpired:
        return "timeout"
    return "failed" if result.returncode else "decoded"


def same_question(previous, current):
    keys = ("id", "category", "text", "correctId", "choices", "image", "revision")
    return all(previous.get(key) == current.get(key) for key in keys)


def prior_paper_members(prior, release, candidates):
    if prior["officialRelease"] != release:
        return set()
    return {question["id"] for question in prior["questions"] if
            question.get("paperProof", {}).get("kind") == "official-group-b-paper-sample" and
            question["id"] in candidates and same_question(question, candidates[question["id"]])}


def issue_reason(audit, status):
    if status in {"missing", "disputed"}:
        return "; ".join(audit.get("differences") or [audit.get("reason", status)])
    if status == "inactive":
        return f"Source validity {audit['validFrom']} to {audit['validTo']}"
    if status == "layout":
        return "Official answer or media display settings require a different presentation"
    if status == "video":
        return "Interactive video or redistribution terms require separate review"
    if status == "media":
        return "; ".join(dict.fromkeys(
            asset.get("reason", f"{asset['format']}: {asset['status']}")
            for asset in audit.get("media", [])
        )) or "Required media could not be verified"
    return ""


def catalogue_entry(question, audit, verified, lesson_ids, paper_ids, *, decoded_videos=frozenset()):
    numeric_id = question["source_record_id"]
    groups = {group for lesson, confirmed in lesson_ids.items() if numeric_id in confirmed
              for group in LESSONS[lesson]}
    if question["id"] in paper_ids:
        groups.add("B")
    status = (PRACTICE_STATUS[audit["practiceStatus"]]
              if audit["contentStatus"] == "matched" else audit["contentStatus"])
    item = {
        "id": question["id"],
        "category": question["category"],
        "points": question["points"],
        "text": question["text"],
        "sourceUrl": question["source_url"],
        "groups": sorted(groups),
        "status": status,
    }
    if verified is not None:
        item.update(verified)
    if status != "ready":
        item["media"] = [
            {"kind": asset["kind"], "url": asset["url"], "slot": slot}
            for slot, entry in [("prompt", question), *((option["label"], option) for option in question["answers"])]
            for asset in entry["media"]
        ]
    if status == "video" and "videoPractice" in audit and audit["media"][0]["sourceUrl"] in decoded_videos:
        item["videoPractice"] = audit["videoPractice"]
        return item, ""
    return item, issue_reason(audit, status)


def audit_catalogue(source, prior):
    onto = acquire_candidate(source)
    lesson_ids = lesson_members(source)
    now = datetime.now(PRAGUE)
    proofs = {}
    candidates = {}
    audits = {}
    questions = sorted(onto["questions"], key=lambda question: question["id"])
    for index, question in enumerate(questions, 1):
        question_id = question["id"]
        result, candidate = audit_record(
            source, question, listed_for_b=question["source_record_id"] in lesson_ids[3],
            now=now, checked_assets=proofs, images=True, videos=True, catalogue=True,
        )
        audits[question_id] = result
        if candidate is not None:
            candidates[question_id] = candidate
        if index % 100 == 0:
            print(f"Compared {index}/{len(questions)} official records", flush=True)

    video_results = {url: video_decodes(source, proof) for url, proof in proofs.items() if proof["kind"] == "video"}
    decoded_videos = {url for url, status in video_results.items() if status == "decoded"}
    paper_ids = prior_paper_members(prior, onto["release"], candidates)
    entries = []
    issues = []
    for question in questions:
        code = question["id"]
        item, reason = catalogue_entry(
            question, audits[code], candidates.get(code), lesson_ids, paper_ids, decoded_videos=decoded_videos,
        )
        entries.append(item)
        if reason:
            issues.append((code, item["status"], reason))
    bulletin_ids = {question["source_record_id"] for question in questions}
    for missing in sorted(set().union(*lesson_ids.values()) - bulletin_ids):
        record, _ = read_question(source, missing)
        issues.append((record["id"], "lesson-only", "Official lesson record absent from the current bulletin"))

    closing = discover_release(html(source, BULLETIN).text())
    if (closing.date, closing.pdf_url) != (onto["release"], onto["release_pdf"]) or lesson_members(source) != lesson_ids:
        raise SourceError("The official bulletin or lesson lists changed during the audit")

    counts = dict(sorted(Counter(item["status"] for item in entries).items()))
    b_items = [item for item in entries if "B" in item["groups"] and item["status"] != "inactive"]
    previous_safe = all(
        question["id"] in candidates and same_question(question, candidates[question["id"]])
        for question in prior["questions"]
    )
    if not previous_safe:
        raise SourceError("The approved practice revisions changed and require explicit data migration review")
    version = content_hash(entries)[:16]
    return {
        "schema": 1,
        "version": f"catalogue-{onto['release']}-{version}",
        "officialRelease": onto["release"],
        "sourceUrl": BULLETIN,
        "examPoolComplete": False,
        "compatibleVersions": [prior["version"], *prior.get("compatibleVersions", [])],
        "questions": entries,
    }, {
        "officialFound": len(entries),
        "usable": counts.get("ready", 0),
        "verifiedB": len(b_items),
        "playableB": sum(item["status"] == "ready" for item in b_items),
        "statuses": counts,
        "videoPractice": sum("videoPractice" in item for item in entries),
        "videoDecodes": dict(sorted(Counter(video_results.values()).items())),
        "lessonCounts": {lesson: len(ids) for lesson, ids in lesson_ids.items()},
        "releasePdf": onto["release_pdf"],
        "issues": sorted(issues),
    }, proofs


def audit_markdown(data, stats):
    lines = [
        "# Official catalogue audit", "",
        f"Official edition {data['officialRelease']}. [Electronic bulletin]({data['sourceUrl']}) "
        f"and [dated PDF]({stats['releasePdf']}).", "",
        f"- Bulletin codes found: {stats['officialFound']}",
        f"- Available for practice: {stats['usable']}",
        f"- Confirmed Group B memberships: {stats['verifiedB']} ({stats['playableB']} playable)",
        f"- Catalogue video exercises with an official playback link: {stats['videoPractice']}",
        f"- Source-only catalogue entries: {stats['officialFound'] - stats['usable'] - stats['videoPractice']}",
        f"- Conflicting records: {stats['statuses'].get('disputed', 0)}",
        f"- Video decoding: {json.dumps(stats['videoDecodes'])}", "",
        "Catalogue coverage and verified Group B membership have separate scopes. The paper sample provides "
        "positive evidence only for exact unchanged items. The full Group B exam pool is unconfirmed.", "",
        "## Records requiring review", "",
        "| Official code | Status | Reason |", "| --- | --- | --- |",
    ]
    for code, status, reason in stats["issues"]:
        reason = " ".join(reason.split()).replace("|", "&#124;").replace("<", "&lt;")
        lines.append(f"| `{code}` | {status} | {reason} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, default=Path("web/data/practice.json"))
    parser.add_argument("--work-dir", type=Path, default=Path(".work/catalogue"))
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    source = OfficialSource(args.work_dir / "evidence", offline=args.offline)
    try:
        prior = json.loads(args.prior.read_text(encoding="utf-8"))
        data, stats, proofs = audit_catalogue(source, prior)
        ready = {"questions": [item for item in data["questions"] if item["status"] == "ready"]}
        stage_images(OfficialSource(source.cache, offline=True), ready, proofs, args.work_dir / "media")
        save_json(args.work_dir / "catalogue.json", data)
        write_atomic(args.work_dir / "audit.md", audit_markdown(data, stats).encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Catalogue audit failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({key: value for key, value in stats.items() if key != "issues"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
