"""Recheck the previously unsupported GIF records in the audited catalogue."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from pipeline.__main__ import html
from pipeline.catalogue import audit_markdown, issue_reason, PRACTICE_STATUS, save_json, stage_images
from pipeline.group_b_audit import audit_record
from pipeline.preview import PRAGUE
from pipeline.sources.bulletin import BULLETIN, content_hash, discover_release, parse_page
from pipeline.sources.http import OfficialSource, SourceError, write_atomic


def report_issues(report):
    return {
        code: (status, reason.replace("&#124;", "|"))
        for code, status, reason in re.findall(r"^\| \x60([A-Z]{2}\d{7})\x60 \| (\S+) \| (.+) \|$", report, re.M)
    }


def recheck(source, data, issues):
    pages = {}
    proofs = {}
    promoted = []
    for item in data["questions"]:
        code = item["id"]
        issue = issues.get(code)
        if issue is None or issue != ("media", "image_gif: unsupported-format"):
            continue
        url = item["sourceUrl"]
        if url not in pages:
            category = int(parse_qs(urlsplit(url).query)["id"][0])
            page = parse_page(html(source, url).text(), category, url)
            pages[url] = {record["id"]: record for record in page.questions}
        official = pages[url][code]
        if (item["text"], item["points"], item["category"]) != (
            official["text"], official["points"], official["category"]
        ):
            raise SourceError(f"Audited bulletin fields changed for {code}")
        row, ready = audit_record(
            source, official, listed_for_b="B" in item["groups"], now=datetime.now(PRAGUE),
            checked_assets=proofs, images=True, catalogue=True,
        )
        if row["contentStatus"] != "matched":
            raise SourceError(f"Official GIF record changed for {code}")
        if ready is None:
            status = PRACTICE_STATUS[row["practiceStatus"]]
            item["status"] = status
            issues[code] = (status, issue_reason(row, status))
            continue
        item.update(ready, status="ready")
        del item["media"]
        del issues[code]
        promoted.append(item)
    return promoted, proofs


def main():
    data_path = Path("web/data/catalogue.json")
    report_path = Path("docs/CATALOGUE_AUDIT.md")
    data = json.loads(data_path.read_text(encoding="utf-8"))
    report = report_path.read_text(encoding="utf-8")
    issues = report_issues(report)
    pending = sum(issue == ("media", "image_gif: unsupported-format") for issue in issues.values())
    if not pending:
        raise SourceError("There are no audited GIF records awaiting recheck")
    source = OfficialSource(Path(".work/gif-evidence"))
    release = discover_release(html(source, BULLETIN).text())
    if release.date != data["officialRelease"] or release.pdf_url not in report:
        raise SourceError("The official bulletin edition changed")
    promoted, proofs = recheck(source, data, issues)
    if discover_release(html(source, BULLETIN).text()) != release:
        raise SourceError("The official bulletin edition changed during the recheck")
    if promoted:
        data["compatibleVersions"].insert(0, data["version"])
        data["version"] = f"catalogue-{release.date}-{content_hash(data['questions'])[:16]}"
        stage_images(OfficialSource(source.cache, offline=True), {"questions": promoted}, proofs, Path("web/media"))
    counts = Counter(item["status"] for item in data["questions"])
    b_items = [item for item in data["questions"] if "B" in item["groups"] and item["status"] != "inactive"]
    stats = {
        "officialFound": len(data["questions"]),
        "usable": counts["ready"],
        "verifiedB": len(b_items),
        "playableB": sum(item["status"] == "ready" for item in b_items),
        "statuses": dict(counts),
        "videoDecodes": json.loads(re.search(r"^- Video decoding: (.+)$", report, re.M)[1]),
        "releasePdf": release.pdf_url,
        "issues": sorted((code, *issue) for code, issue in issues.items()),
    }
    save_json(data_path, data)
    write_atomic(report_path, audit_markdown(data, stats).encode("utf-8"))
    print(json.dumps({key: value for key, value in stats.items() if key != "issues"}, sort_keys=True))
    print(f"Rechecked {pending} GIF questions. Promoted {len(promoted)} verified still-image questions.")


if __name__ == "__main__":
    main()
