"""Audit official Group B lesson evidence and optionally stage a practice candidate."""

import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys

from pipeline.__main__ import PAGE_SIZE, acquire_candidate, html, read_category
from pipeline.preview import LESSON, LESSON_SCOPE, PLAIN_TEXT_DISPLAY, PRAGUE, local_datetime
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release
from pipeline.sources.http import OfficialSource, SourceAccessError, SourceError, official_url, write_atomic
from pipeline.sources.lesson import compare_question, parse_lesson_ids, parse_question, question_snapshot
from pipeline.sources.media import (
    IMAGE_LIMIT,
    MEDIA_FORMATS,
    STATIC_IMAGE_FORMATS,
    STATIC_IMAGE_STATUSES,
    describe_reference,
    fetch_media,
)


DISPLAY_WHITESPACE = re.compile(r"[ \t\r\n\f\u00a0\u202f]+")
IMAGE_SCOPE = LESSON_SCOPE + "-verified-still-images"
STATIC_DISPLAY_DEFAULTS = {
    **PLAIN_TEXT_DISPLAY,
    "answerTextDisplayTypeCode": "XNA",
    "maxNoOfDisplays": 0,
    "maxPostDisplayTime": 0,
    "explanationNote": "XNA",
}


def display_text(text: str) -> str:
    return DISPLAY_WHITESPACE.sub(" ", text).strip(" ")


def compare_content(online: dict, record: dict) -> tuple[list[str], list[str], list[dict]]:
    if len(online["answers"]) != len(record["answers"]):
        return compare_question(online, record), [], []

    if record["raw_details"].get("questionTemplateId") == 3:
        # Template 3 shows only the image for image-only bulletin answers.
        # The structured description can give away what the picture depicts.
        record = {**record, "answers": [
            {**answer, "text": ""} if not visible["text"] and visible["media"] and answer["raw_media"] else answer
            for visible, answer in zip(online["answers"], record["answers"], strict=True)
        ]}
    differences = compare_question(online, record)

    formatting_differences = []
    references = []
    fields = [("prompt", None, online["text"], record["text"], online["media"], record["raw_media"])]
    fields.extend(
        (f"choice {first['label']}", str(second["id"]), first["text"], second["text"],
         first["media"], second["raw_media"])
        for first, second in zip(online["answers"], record["answers"], strict=True)
    )
    for label, choice_id, displayed, structured, online_media, raw_media in fields:
        if choice_id is not None and raw_media is not None and not displayed and display_text(structured) == ".":
            structured = ""
        if displayed != structured:
            if display_text(displayed) == display_text(structured):
                formatting_differences.append(label)
            else:
                differences.append(f"{label} exact wording")

        if raw_media is not None:
            try:
                references.append(describe_reference(
                    online_media, raw_media, "prompt" if choice_id is None else "choice", choice_id
                ))
            except SourceError as error:
                differences.append(f"{label} media: {error}")
    return list(dict.fromkeys(differences)), formatting_differences, references


def matches_settings(settings: dict, expected: dict) -> bool:
    return all(key in settings and type(settings[key]) is type(value) and settings[key] == value
               for key, value in expected.items())


def still_image_layout(settings: dict) -> bool:
    layout_keys = {"questionTemplateId", "questionFrameDisplayTypeCode", "questionTextDisplayTypeCode"}
    signatures = [{key: value for key, value in signature.items() if key not in layout_keys}
                  for signature in (PLAIN_TEXT_DISPLAY, STATIC_DISPLAY_DEFAULTS)]
    return (
        type(settings.get("questionTemplateId")) is int
        and settings["questionTemplateId"] in {1, 2, 3}
        and settings.get("questionFrameDisplayTypeCode") in ("XNA", "ALWAYS")
        and settings.get("questionTextDisplayTypeCode") in ("XNA", "ALWAYS")
        and any(matches_settings(settings, signature) for signature in signatures)
    )


def candidate_question(online: dict, record: dict, images: dict[str | None, dict]) -> dict:
    choices = []
    for original, verified in zip(online["answers"], record["answers"], strict=True):
        choice_id = str(verified["id"])
        choice = {"id": choice_id, "text": original["text"]}
        if choice_id in images:
            choice["image"] = images[choice_id]
        choices.append(choice)
    content = {
        "id": online["id"],
        "category": online["category"],
        "text": online["text"],
        "choices": choices,
        "correctId": str(record["correct_answer_id"]),
    }
    if None in images:
        content["image"] = images[None]
    return {**content, "revision": content_hash(content), "sourceUrl": official_url(online["source_url"])}


def check_assets(
    source: OfficialSource, references: list[dict], checked: dict[str, dict],
    *, images: bool, videos: bool,
) -> list[dict]:
    result = []
    for reference in references:
        image = reference["format"] in STATIC_IMAGE_FORMATS
        video = reference["format"] == "video_mp4"
        if not (image and images or video and videos):
            result.append(reference)
            continue

        url = reference["sourceUrl"]
        proof = checked.get(url)
        if proof is not None:
            if proof["officialSha256"] != reference["officialSha256"] or proof["format"] != reference["format"]:
                raise SourceError(f"Conflicting official media metadata for {url}")
            result.append({**proof, **{key: reference[key] for key in ("slot", "choiceId", "fullScreen")}})
            continue
        try:
            proof, _ = fetch_media(source, reference)
        except SourceAccessError:
            raise
        except (OSError, SourceError) as error:
            proof = {**reference, "status": "bytes-unavailable-or-invalid", "reason": str(error)}
        checked[url] = proof
        result.append(proof)
    return result


def audit_record(
    source: OfficialSource, online: dict, *, listed_for_b: bool, now: datetime,
    checked_assets: dict[str, dict], images: bool = False, videos: bool = False,
    catalogue: bool = False,
) -> tuple[dict, dict | None]:
    numeric_id = online["source_record_id"]
    row = {
        "id": online["id"],
        "recordId": numeric_id,
        "category": online["category"],
        "groupBMembership": "official-safe-driving-lesson" if listed_for_b else "unresolved",
        "bulletinUrl": online["source_url"],
    }
    try:
        snapshot = question_snapshot(source, numeric_id)
    except SourceAccessError:
        raise
    except (OSError, SourceError) as error:
        return {**row, "contentStatus": "missing", "reason": str(error)}, None

    row["structuredEvidence"] = snapshot.evidence()
    try:
        record = parse_question(snapshot.text(), numeric_id)
        differences, formatting, references = compare_content(online, record)
    except (ValueError, KeyError, TypeError) as error:
        return {**row, "contentStatus": "disputed", "differences": [str(error)]}, None
    row.update({
        "contentStatus": "disputed" if differences else "matched",
        "differences": differences,
        "presentationWhitespaceOnly": formatting,
        "validFrom": record["valid_from"],
        "validTo": record["valid_to"],
        "rawBasketScopeId": record["raw_basket_scope_id"],
        "media": references,
    })
    if differences or not (listed_for_b or catalogue):
        return row, None

    if (date.fromisoformat(online["change_date"]) > now.date()
        or not local_datetime(record["valid_from"]) <= now < local_datetime(record["valid_to"])):
        return {**row, "practiceStatus": "inactive"}, None

    if not references:
        settings = record["raw_details"]
        if not any(matches_settings(settings, signature) for signature in (PLAIN_TEXT_DISPLAY, STATIC_DISPLAY_DEFAULTS)):
            return {**row, "practiceStatus": "conditional-layout"}, None
        return {**row, "practiceStatus": "verified-text"}, candidate_question(online, record, {})

    references = check_assets(source, references, checked_assets, images=images, videos=videos)
    row["media"] = references
    if any(asset["kind"] == "video" for asset in references):
        if (catalogue and len(references) == 1 and references[0]["slot"] == "prompt"
                and references[0]["status"] == "bytes-verified" and
                all(option["text"].strip() for option in online["answers"])):
            candidate = candidate_question(online, record, {})
            row["videoPractice"] = {"choices": candidate["choices"], "correctId": candidate["correctId"]}
        return {**row, "practiceStatus": "dynamic-video"}, None
    if any(asset["format"] not in MEDIA_FORMATS for asset in references):
        return {**row, "practiceStatus": "unsupported-media-format"}, None
    if any(asset["status"] == "bytes-unavailable-or-invalid" for asset in references):
        return {**row, "practiceStatus": "image-unavailable-or-invalid"}, None
    if any(asset["status"] not in STATIC_IMAGE_STATUSES for asset in references):
        return {**row, "practiceStatus": "image-bytes-unverified"}, None
    if not still_image_layout(record["raw_details"]):
        return {**row, "practiceStatus": "conditional-layout"}, None

    public_images = {}
    for asset in references:
        checksum = asset["officialSha256"]
        _, extension = STATIC_IMAGE_FORMATS[asset["format"]]
        public_images[asset["choiceId"]] = {
            "src": f"./media/{checksum}.{extension}",
            "sha256": checksum,
            "width": asset["width"],
            "height": asset["height"],
        }
    return {**row, "practiceStatus": "verified-static-image"}, candidate_question(online, record, public_images)


def audit_group_b(
    source: OfficialSource, *, expected_release: str | None = None,
    all_records: bool = False, images: bool = False, videos: bool = False,
) -> tuple[dict, dict, dict[str, dict]]:
    opening = html(source, BULLETIN)
    release = discover_release(opening.text())
    if expected_release is not None and release.date != expected_release:
        raise SourceError(f"Current release {release.date} differs from expected {expected_release}")
    now = datetime.now(PRAGUE)
    if date.fromisoformat(release.date) > now.date():
        raise SourceError("The current bulletin release is future-dated")
    if all_records:
        full = acquire_candidate(source)
        if (full["release"], full["release_pdf"]) != (release.date, release.pdf_url):
            raise SourceError("Acquired bulletin candidate has a different release")
        questions = full["questions"]
        pages = full["pages"]
    else:
        category, pages = read_category(source, 53, PAGE_SIZE)
        questions = list(category.values())
    by_id = {question["source_record_id"]: question for question in questions}
    if len(by_id) != len(questions):
        raise SourceError("Duplicate numeric IDs in the audited bulletin scope")

    lesson_opening = html(source, LESSON)
    lesson_ids = set(parse_lesson_ids(lesson_opening.text()))
    selected_ids = lesson_ids | by_id.keys() if all_records else lesson_ids
    rows = []
    candidate_entries = []
    checked_assets: dict[str, dict] = {}
    for record_id in sorted(selected_ids):
        question = by_id.get(record_id)
        listed = record_id in lesson_ids
        if question is None or listed and question["category"] != "safe-driving":
            rows.append({
                "id": question["id"] if question else None, "recordId": record_id,
                "groupBMembership": "official-safe-driving-lesson",
                "contentStatus": "missing" if question is None else "disputed",
                "reason": "Lesson ID absent from the bulletin" if question is None else "Lesson ID has a different bulletin category",
            })
            continue
        row, candidate = audit_record(
            source, question, listed_for_b=listed, now=now,
            checked_assets=checked_assets, images=images, videos=videos,
        )
        rows.append(row)
        if candidate is not None:
            candidate_entries.append(candidate)

    lesson_closing = html(source, LESSON)
    closing = html(source, BULLETIN)
    if (
        set(parse_lesson_ids(lesson_closing.text())) != lesson_ids
        or discover_release(closing.text()) != release
    ):
        raise SourceError("The official lesson or bulletin changed during the audit")

    lesson_rows = [row for row in rows if row["recordId"] in lesson_ids]
    lesson_content = Counter(row["contentStatus"] for row in lesson_rows)
    all_content = Counter(row["contentStatus"] for row in rows)
    practice = Counter(row["practiceStatus"] for row in lesson_rows if "practiceStatus" in row)
    audited_assets = [asset for row in rows for asset in row.get("media", [])]
    reference_counts = Counter(asset["status"] for asset in audited_assets)
    format_counts = Counter(asset["format"] for asset in audited_assets)
    video_probe_counts = Counter(
        asset["videoProbe"]["status"] for asset in audited_assets if "videoProbe" in asset
    )
    per_category = {}
    for row in rows:
        category = row.get("category") or "unassigned"
        counts = per_category.setdefault(category, Counter())
        counts[row["contentStatus"]] += 1
        if row["groupBMembership"] == "unresolved":
            counts["groupBMembershipUnresolved"] += 1

    report = {
        "schema": 1,
        "status": "candidate-unapproved",
        "officialRelease": release.date,
        "officialReleasePdf": release.pdf_url,
        "group": "B",
        "scope": LESSON_SCOPE,
        "examPoolComplete": False,
        "officialActiveQuestionCount": None,
        "knownLessonQuestionCount": len(lesson_ids),
        "enumeratedBulletinQuestionCount": len(questions),
        "auditedBulletinQuestionCount": sum("bulletinUrl" in row for row in rows),
        "officialBMembershipProofComplete": False,
        "auditedAt": now.isoformat(),
        "groupBMembershipUnresolved": sum(row["groupBMembership"] == "unresolved" for row in rows),
        "contentCounts": {status: all_content[status] for status in ("matched", "missing", "disputed")},
        "lessonContentCounts": {status: lesson_content[status] for status in ("matched", "missing", "disputed")},
        "lessonPracticeCounts": dict(sorted(practice.items())),
        "mediaReferenceCounts": dict(sorted(reference_counts.items())),
        "mediaFormatCounts": dict(sorted(format_counts.items())),
        "videoProbeCounts": dict(sorted(video_probe_counts.items())),
        "categories": per_category,
        "officialEvidence": {
            "bulletinOpening": opening.evidence(), "bulletinClosing": closing.evidence(),
            "lessonOpening": lesson_opening.evidence(), "lessonClosing": lesson_closing.evidence(),
            "bulletinPages": pages,
        },
        "limitations": [
            "Only the public safe-driving lesson is explicitly labelled for Group B.",
            "The bulletin and structured records are separate representations from the same Ministry service.",
            "Media verification is technical. The candidate requires maintainer approval and applicable distribution rights.",
            "A video byte or container check does not verify playback or establish redistributability.",
        ],
        "records": rows,
    }
    candidate_entries.sort(key=lambda question: question["id"])
    version = content_hash({
        "scope": IMAGE_SCOPE if practice["verified-static-image"] else LESSON_SCOPE + "-text-only",
        "revisions": [entry["revision"] for entry in candidate_entries],
    })[:12]
    dated_evidence = [opening.evidence(), closing.evidence(), lesson_opening.evidence(),
                      lesson_closing.evidence(), *pages]
    dated_evidence.extend(row["structuredEvidence"] for row in lesson_rows if "structuredEvidence" in row)
    dated_evidence.extend(
        asset["evidence"] for row in lesson_rows for asset in row.get("media", [])
        if asset["status"] in STATIC_IMAGE_STATUSES
    )
    oldest = min(datetime.fromisoformat(item["retrieved_at"]) for item in dated_evidence)
    candidate = {
        "schema": 1,
        "status": "candidate-unapproved",
        "version": f"preview-b-safe-driving-{release.date}-{version}",
        "officialRelease": release.date,
        "sourceUrl": LESSON,
        "scope": IMAGE_SCOPE if practice["verified-static-image"] else LESSON_SCOPE + "-text-only",
        "verifiedAt": oldest.astimezone(timezone.utc).isoformat(),
        "scopeCounts": {
            "listed": len(lesson_ids),
            "included": len(candidate_entries),
            "excluded": len(lesson_ids) - len(candidate_entries),
            "media": sum(count for status, count in practice.items() if status in {
                "dynamic-video", "unsupported-media-format", "image-unavailable-or-invalid", "image-bytes-unverified"
            }),
            "conditional": practice["conditional-layout"],
            "inactive": practice["inactive"],
            "missing": lesson_content["missing"],
            "disputed": lesson_content["disputed"],
        },
        "questions": candidate_entries,
    }
    return report, candidate, checked_assets


def stage_images(source: OfficialSource, candidate: dict, proofs: dict[str, dict], path: Path) -> None:
    images = {
        entry["image"]["sha256"]
        for question in candidate["questions"] for entry in (question, *question["choices"])
        if "image" in entry
    }
    by_hash = {proof["officialSha256"]: proof for proof in proofs.values()
               if proof["status"] in STATIC_IMAGE_STATUSES}
    for checksum in sorted(images):
        proof = by_hash[checksum]
        _, content_type = MEDIA_FORMATS[proof["format"]]
        _, extension = STATIC_IMAGE_FORMATS[proof["format"]]
        snapshot = source.get(proof["sourceUrl"], content_types={content_type}, max_bytes=IMAGE_LIMIT)
        if snapshot.evidence() != proof["evidence"] or snapshot.sha256 != checksum:
            raise SourceError("Cached image evidence changed before candidate staging")
        write_atomic(path / f"{checksum}.{extension}", snapshot.body)


def save_json(path: Path, value: dict) -> None:
    write_atomic(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--expected-release")
    parser.add_argument("--work-dir", type=Path, default=Path(".work"))
    parser.add_argument("--asset-dir", type=Path)
    parser.add_argument("--verify-images", action="store_true")
    parser.add_argument("--verify-videos", action="store_true")
    parser.add_argument("--audit-all", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if args.candidate and args.verify_images and not args.asset_dir:
        parser.error("--candidate with --verify-images requires --asset-dir")
    if args.asset_dir and not (args.verify_images and args.candidate):
        parser.error("--asset-dir requires --verify-images and --candidate")
    if args.candidate and args.report.resolve() == args.candidate.resolve():
        parser.error("--report and --candidate require distinct paths")

    source = OfficialSource(args.work_dir / "evidence", offline=args.offline)
    try:
        report, candidate, proofs = audit_group_b(
            source, expected_release=args.expected_release, all_records=args.audit_all,
            images=args.verify_images, videos=args.verify_videos,
        )
        save_json(args.report, report)
        if args.candidate:
            if not candidate["questions"]:
                raise SourceError("No verified questions qualify for the practice candidate")
            if args.asset_dir:
                stage_images(OfficialSource(source.cache, offline=True), candidate, proofs, args.asset_dir)
            save_json(args.candidate, candidate)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Group B audit failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps({key: report[key] for key in (
        "officialRelease", "examPoolComplete", "knownLessonQuestionCount", "auditedBulletinQuestionCount",
        "groupBMembershipUnresolved", "contentCounts", "lessonContentCounts", "lessonPracticeCounts",
        "mediaReferenceCounts", "mediaFormatCounts", "videoProbeCounts",
    )}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
