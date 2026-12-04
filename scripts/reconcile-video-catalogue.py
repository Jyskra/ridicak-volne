"""Reconcile the verified video questions for catalogue-only practice."""
from datetime import datetime
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pipeline.__main__ import html
from pipeline.catalogue import save_json
from pipeline.group_b_audit import compare_content
from pipeline.preview import PRAGUE, local_datetime
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release, parse_page
from pipeline.sources.http import OfficialSource, SourceError
from pipeline.sources.lesson import read_question


def add_video_practice(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    source = OfficialSource(Path(".work/catalogue-video-practice"))
    release = discover_release(html(source, BULLETIN).text())
    if data["officialRelease"] != release.date:
        raise SourceError("The official bulletin changed since the stored video audit")

    pages = {}
    ready = 0
    now = datetime.now(PRAGUE)
    for item in data["questions"]:
        if item["status"] != "video":
            continue
        url = item["sourceUrl"]
        if url not in pages:
            category = int(parse_qs(urlsplit(url).query)["id"][0])
            page = parse_page(html(source, url).text(), category, url)
            pages[url] = {question["id"]: question for question in page.questions}
        official = pages[url][item["id"]]
        record, _ = read_question(source, official["source_record_id"])
        differences, _, media = compare_content(official, record)
        if differences or (official["text"], official["category"], official["points"]) != (
            item["text"], item["category"], item["points"]
        ):
            raise SourceError(f"Official wording or answer has changed for {item['id']}: {differences}")
        if (len(media) != 1 or media[0]["slot"] != "prompt" or media[0]["format"] != "video_mp4"
                or item.get("media") != [{"kind": "video", "url": media[0]["sourceUrl"], "slot": "prompt"}]
                or not local_datetime(record["valid_from"]) <= now < local_datetime(record["valid_to"])):
            raise SourceError(f"Official video or active validity has changed for {item['id']}")
        item["videoPractice"] = {
            "choices": [{"id": str(choice["id"]), "text": option["text"]} for choice, option in
                        zip(record["answers"], official["answers"], strict=True)],
            "correctId": str(record["correct_answer_id"]),
        }
        ready += 1
        if ready % 25 == 0:
            print(f"Matched {ready} official video exercises", flush=True)

    if discover_release(html(source, BULLETIN).text()) != release:
        raise SourceError("The official bulletin changed during the review")
    if ready == 0:
        raise SourceError("No matching official video questions were found")
    version = f"catalogue-{release.date}-{content_hash(data['questions'])[:16]}"
    if data["version"] != version:
        data["compatibleVersions"].insert(0, data["version"])
        data["version"] = version
    save_json(path, data)
    print(f"Verified the answer options and key of {ready} official video exercises", flush=True)


if __name__ == "__main__":
    import sys

    add_video_practice(Path(sys.argv[1]))
