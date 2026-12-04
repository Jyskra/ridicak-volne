"""Recheck the remaining display and media discrepancies for this bulletin edition."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import statistics
from urllib.parse import parse_qs, urlsplit

from pipeline.__main__ import html
from pipeline.catalogue import save_json, stage_images, video_decodes
from pipeline.group_b_audit import audit_record, compare_content
from pipeline.preview import PRAGUE
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release, parse_page
from pipeline.sources.http import OfficialSource, SourceError, write_atomic
from pipeline.sources.lesson import read_question


def review(data, source, earlier):
    pages, proofs, reviewed, issues = {}, {}, [], {}
    for item in data["questions"]:
        if item["status"] not in {"layout", "disputed"}:
            continue
        url = item["sourceUrl"]
        if url not in pages:
            category = int(parse_qs(urlsplit(url).query)["id"][0])
            page = parse_page(html(source, url).text(), category, url)
            pages[url] = {question["id"]: question for question in page.questions}
        official = pages[url][item["id"]]
        if (official["text"], official["category"], official["points"]) != (item["text"], item["category"], item["points"]):
            raise SourceError(f"The bulletin changed for {item['id']}")
        audit, candidate = audit_record(
            source, official, listed_for_b="B" in item["groups"], now=datetime.now(PRAGUE),
            checked_assets=proofs, images=True, videos=item["id"] not in earlier, catalogue=True,
        )
        if candidate is not None:
            reviewed.append(candidate)
            item.update(candidate, status="ready")
            item.pop("media", None)
            print(f"Static question verified: {item['id']}", flush=True)
            continue
        media = audit.get("media", [])
        if audit.get("practiceStatus") == "dynamic-video" and len(media) == 1 and media[0]["slot"] == "prompt":
            proof = earlier.get(item["id"])
            if proof is not None and proof["sha256"] == media[0]["officialSha256"]:
                media[0]["previouslyVerifiedSize"] = proof["bytes"]
            if media[0]["status"] == "bytes-verified" or "previouslyVerifiedSize" in media[0]:
                yield item, official, media[0], reviewed, proofs, issues
                continue
            issues[item["id"]] = "Media validation did not match the recorded audit"
            print(f"Review pending: {item['id']} ({issues[item['id']]})", flush=True)
        else:
            issues[item["id"]] = ", ".join(audit.get("differences", [])) or audit.get("practiceStatus", "failed review")
            print(f"Review pending: {item['id']} ({issues[item['id']]})", flush=True)
    yield None, None, None, reviewed, proofs, issues


def reconcile(data, source, earlier):
    clips = []
    for item, official, media, reviewed, proofs, issues in review(data, source, earlier):
        if item is not None:
            clips.append((item, official, media))
    sizes = []
    with ThreadPoolExecutor(max_workers=2) as decoder:
        results = decoder.map(lambda clip: "decoded" if "previouslyVerifiedSize" in clip[2]
                              else video_decodes(source, clip[2]), clips)
        for (item, official, media), decoded in zip(clips, results, strict=True):
            if decoded != "decoded":
                issues[item["id"]] = f"Official video failed playback verification: {decoded}"
                continue
            record, _ = read_question(OfficialSource(source.cache, offline=True), official["source_record_id"])
            differences, _, _ = compare_content(official, record)
            if differences or any(not answer["text"].strip() for answer in official["answers"]):
                raise SourceError(f"Unable to publish video choices for {item['id']}")
            item["status"] = "video"
            item["videoPractice"] = {
                "choices": [{"id": str(answer["id"]), "text": shown["text"]} for shown, answer in
                            zip(official["answers"], record["answers"], strict=True)],
                "correctId": str(record["correct_answer_id"]),
            }
            size = media.get("previouslyVerifiedSize")
            if size is None:
                size = (source.cache / f"{media['officialSha256']}.body").stat().st_size
            sizes.append(size)
            print(f"Video verified: {item['id']} ({size} bytes)", flush=True)
    return reviewed, proofs, issues, sizes


def main():
    dataset = Path("web/data/catalogue.json")
    data = json.loads(dataset.read_text(encoding="utf-8"))
    source = OfficialSource(Path(".work/exclusion-follow-up"))
    release = discover_release(html(source, BULLETIN).text())
    if data["officialRelease"] != release.date:
        raise SourceError("The audit requires the same release as the catalogue")
    earlier = json.loads(Path("../docs/reviewed-video-assets.json").read_text(encoding="utf-8"))
    reviewed, proofs, issues, sizes = reconcile(data, source, earlier["decoded"])
    if discover_release(html(source, BULLETIN).text()) != release:
        raise SourceError("The official bulletin changed during the review")
    stage_images(OfficialSource(source.cache, offline=True), {"questions": reviewed}, proofs, Path("web/media"))
    version = f"catalogue-{release.date}-{content_hash(data['questions'])[:16]}"
    if data["version"] != version:
        data["compatibleVersions"].insert(0, data["version"])
        data["version"] = version
    statuses = Counter(item["status"] for item in data["questions"])
    b_items = [item for item in data["questions"] if "B" in item["groups"]]
    video_questions = sum(bool(item.get("videoPractice")) for item in data["questions"])
    report = [
        "# Official catalogue audit", "",
        f"Official edition {release.date}. [Electronic bulletin]({BULLETIN}) and [dated PDF]({release.pdf_url}).", "",
        f"- Bulletin codes found: {len(data['questions'])}",
        f"- Available for regular practice: {statuses['ready']}",
        f"- Catalogue video exercises with an official playback link: {video_questions}",
        f"- Source only, without an in-app answer: {len(data['questions']) - statuses['ready'] - video_questions}",
        f"- Confirmed Group B memberships: {len(b_items)} ({sum(q['status'] == 'ready' for q in b_items)} available for regular practice)",
        f"- Missing structured records: {statuses['missing']}", "",
        "The audit cross-checked bulletin listings, official answer order and answer keys against the eTesty practice responses. "
        "For the follow-up, modern MIME codes and upper-case SHA-256 values were normalized. Static display defaults "
        "were matched exactly. For image-only choices the visible bulletin content was retained without hidden descriptions.", "",
        "Video exercises use the official media links. Clips are not mirrored, embedded or added to timed training. "
        "The complete Group B exam pool is unconfirmed.", "",
        "## Records requiring review", "",
    ]
    report.extend(f"- {key}: {value}" for key, value in sorted(issues.items()))
    if not issues:
        report.append("No entries remain source-only in this edition.")
    save_json(dataset, data)
    write_atomic(Path("docs/CATALOGUE_AUDIT.md"), ("\n".join(report) + "\n").encode())
    print("RESULT", json.dumps({
        "records": len(data["questions"]), "static": statuses["ready"], "videoPractice": video_questions,
        "staticPromoted": len(reviewed), "videoPromoted": len(sizes), "pending": issues,
        "videoMin": min(sizes, default=0), "videoMedian": statistics.median(sizes) if sizes else 0,
        "videoMax": max(sizes, default=0), "videoTotal": sum(sizes),
    }), flush=True)


if __name__ == "__main__":
    main()
