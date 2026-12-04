"""Build the draft practice expansion from fully matched paper-sample items."""

from collections import Counter
import json
from pathlib import Path
import re

from pipeline.paper_b_audit import PAPER_B, QUOTAS
from pipeline.sources.bulletin import content_hash


root = Path("release")
data_path = root / "web/data/practice.json"
before = json.loads(data_path.read_text(encoding="utf-8"))
report = json.loads(Path(".work/paper-report.json").read_text(encoding="utf-8"))
candidate = json.loads(Path(".work/paper-candidate.json").read_text(encoding="utf-8"))
proof = report["paperEvidence"]
questions = candidate["questions"]
records = {row["ordinal"]: row for row in report["records"]}
if (
    report["examPoolComplete"] is not False
    or report["slots"] != 25
    or set(records) != set(range(1, 26))
    or len(report["records"]) != 25
    or report["quotas"] != {category: count for category, count, _ in QUOTAS}
    or report["officialRelease"] != before["officialRelease"]
    or candidate["officialRelease"] != before["officialRelease"]
    or candidate["paperEvidence"] != proof
    or proof["url"] != PAPER_B
    or not re.fullmatch(r"[a-f0-9]{64}", proof["sha256"])
    or before["status"] != "approved-practice"
):
    raise SystemExit("The checked Group B paper evidence is incomplete or from a different release")

existing = {question["id"]: question for question in before["questions"]}
added = {}
ordinals = set()
for question in questions:
    evidence = question["paperProof"]
    ordinal = evidence["ordinal"]
    row = records.get(ordinal, {})
    exact_fields = {key: question[key] for key in ("id", "category", "text", "choices", "correctId")}
    if (
        ordinal in ordinals
        or evidence["sha256"] != proof["sha256"]
        or evidence["retrievedAt"] != proof["retrieved_at"]
        or row.get("status") != "verified-sample-membership"
        or row.get("id") != question["id"]
        or row.get("category") != question["category"]
        or ("image" in question or any("image" in choice for choice in question["choices"]))
        or content_hash(exact_fields) != question["revision"]
    ):
        raise SystemExit("A staged text item does not match the sample and structured evidence")
    ordinals.add(ordinal)
    previous = existing.get(question["id"])
    if previous:
        if previous["revision"] != question["revision"]:
            raise SystemExit("A confirmed sample would change a previous question revision")
        continue
    if question["id"] in added:
        raise SystemExit("A confirmed question occurred more than once")
    added[question["id"]] = question

print(json.dumps({
    "newPracticeQuestions": len(added),
    "addedByCategory": dict(sorted(Counter(question["category"] for question in added.values()).items())),
    "totalPracticeQuestions": len(existing) + len(added),
}))
if added:
    scope = "public-practice-group-b-safe-driving-and-paper-sample"
    merged = sorted([*existing.values(), *added.values()], key=lambda question: question["id"])
    checksum = content_hash({"scope": scope, "revisions": [question["revision"] for question in merged]})[:12]
    before["compatibleVersions"] = sorted({before["version"], *before.get("compatibleVersions", [])})
    before["version"] = f"preview-b-safe-driving-and-paper-{before['officialRelease']}-{checksum}"
    before["scope"] = scope
    before["scopeCounts"]["listed"] += len(added)
    before["scopeCounts"]["included"] = len(merged)
    before["paperEvidence"] = proof
    before["paperQuestionCount"] = len(added)
    before["questions"] = merged
    data_path.write_text(json.dumps(before, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    changelog = root / "web/assets/releases.mjs"
    original = changelog.read_text(encoding="utf-8")
    line = next(line for line in original.splitlines() if 'questions: ["Přibyly ověřené obrazové otázky' in line)
    addition = ("Přibyly také ověřené otázky z oficiálního vzorového testu pro skupinu B. "
                f"Celkem je dostupných {len(merged)} otázek.")
    updated = line[:-2] + ", " + json.dumps(addition, ensure_ascii=False) + "],"
    changelog.write_text(original.replace(line, updated, 1), encoding="utf-8")
