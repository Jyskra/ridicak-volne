"""Read the unresolved official records without publishing or modifying the dataset."""
import json
from pathlib import Path
import subprocess
from urllib.parse import parse_qs, urljoin, urlsplit

from pipeline.__main__ import html
from pipeline.group_b_audit import compare_content
from pipeline.preview import PLAIN_TEXT_DISPLAY
from pipeline.sources.bulletin import BULLETIN, discover_release, parse_page
from pipeline.sources.http import OfficialSource, SourceError, official_url
from pipeline.sources.lesson import QUESTION_URL, read_question

data = json.loads(Path("web/data/catalogue.json").read_text(encoding="utf-8"))
source = OfficialSource(Path(".work/exclusion-evidence"))
opening = discover_release(html(source, BULLETIN).text())
if opening.date != data["officialRelease"]:
    raise SourceError("The audit requires the same published edition")

pages = {}
sampled_legacy_video = False
for item in data["questions"]:
    status = item["status"]
    if status == "ready" or (status == "video" and sampled_legacy_video):
        continue
    url = item["sourceUrl"]
    if url not in pages:
        category = int(parse_qs(urlsplit(url).query)["id"][0])
        body = html(source, url)
        page = parse_page(body.text(), category, url)
        pages[url] = ({record["id"]: record for record in page.questions}, body.evidence())
    records, _ = pages[url]
    code = item["id"]
    online = records[code]
    record, _ = read_question(source, online["source_record_id"])
    differences, formatting, references = compare_content(online, record)
    detail_changes = {key: record["raw_details"].get(key) for key, value in PLAIN_TEXT_DISPLAY.items()
                      if key not in record["raw_details"] or record["raw_details"][key] != value}
    row = {"code": code, "status": status, "numericId": online["source_record_id"],
           "differences": differences, "settings": detail_changes, "references": [r["format"] for r in references]}
    if status == "layout":
        row["hasMedia"] = bool(online["media"] or any(a["media"] for a in online["answers"]))
        row["mediaFlags"] = [(r["slot"], r["fullScreen"]) for r in references]
        row["explanationIsText"] = isinstance(record["raw_details"].get("explanationNote"), str)
    if status == "disputed" and code in {"RP1401016", "RP2110003"}:
        row["bulletinOptions"] = [(option["label"], option["text"], bool(option["media"])) for option in online["answers"]]
        row["structuredOptions"] = [(option["id"], option["text"], bool(option["raw_media"])) for option in record["answers"]]
    if record["raw_media"] and item.get("media") and item["media"][0]["kind"] == "video":
        ref = record["raw_media"]
        asset = item["media"][0]["url"]
        raw = ref.get("mediaUrl")
        row["media"] = {key: ref.get(key) for key in ["mediaFormatCode", "mediaDataHash", "isFullScreen"]}
        row["matchesStructuredUrl"] = bool(isinstance(raw, str) and official_url(urljoin(QUESTION_URL, raw)) == asset)
        sampled_legacy_video = sampled_legacy_video or status == "video"
        if row["matchesStructuredUrl"]:
            try:
                clip = source.get(asset, max_bytes=64 * 1024 * 1024, content_types={"video/mp4"})
                name = source.cache / f"{clip.sha256}.body"
                decode = subprocess.run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
                     "-f", "mov", "-i", str(name), "-map", "0:v", "-map", "0:a?", "-f", "null", "-"],
                    capture_output=True, timeout=60, check=False,
                )
                row.update(byteLength=len(clip.body), decodes=not decode.returncode and not decode.stderr,
                           digest=clip.sha256)
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                row["downloadIssue"] = str(error)
    print("DIAGNOSIS", json.dumps(row, ensure_ascii=False), flush=True)

if discover_release(html(source, BULLETIN).text()) != opening:
    raise SourceError("The official bulletin changed during the check")
