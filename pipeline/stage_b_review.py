"""Build the separately reviewed safe-driving practice set from checked evidence."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from pipeline.sources.http import OfficialSource
from pipeline.sources.lesson import MEDIA_LIMIT


root = Path("release")
candidate = json.loads(Path(".work/scoped-candidate.json").read_text(encoding="utf-8"))
report = json.loads(Path(".work/scoped-report.json").read_text(encoding="utf-8"))
target = root / "web/data/practice.json"
previous = json.loads(target.read_text(encoding="utf-8"))
checked = {row["id"]: row for row in report["records"]}
revised = {question["id"]: question for question in candidate["questions"]}

if (
    candidate["status"] != "candidate-unapproved"
    or candidate["officialRelease"] != previous["officialRelease"]
    or report["officialRelease"] != candidate["officialRelease"]
    or report["examPoolComplete"] is not False
    or report["lessonContentCounts"] != {"matched": report["knownLessonQuestionCount"], "missing": 0, "disputed": 0}
    or len(checked) != report["knownLessonQuestionCount"]
    or len(revised) != len(candidate["questions"])
    or any(revised.get(question["id"]) != question for question in previous["questions"])
):
    raise SystemExit("Scope, source, or existing revision check failed")

new_questions = set(revised) - {question["id"] for question in previous["questions"]}
media = root / "web/media"
for question_id in sorted(new_questions):
    row = checked[question_id]
    if row["practiceStatus"] != "verified-static-image":
        raise SystemExit("New record lacks verified static image evidence")
    question = revised[question_id]
    images = {(None if entry is question else entry["id"]): entry["image"]
              for entry in (question, *question["choices"]) if "image" in entry}
    proofs = {reference["choiceId"]: reference for reference in row["media"]}
    if not images or set(images) != set(proofs):
        raise SystemExit("Image slots do not match review evidence")
    for slot, image in images.items():
        proof = proofs[slot]
        digest = image["sha256"]
        if (
            proof["status"] not in {"jpeg-decoded", "png-decoded", "gif-decoded", "webp-decoded", "still-image-decoded"}
            or proof["officialSha256"] != digest
            or proof["width"] != image["width"]
            or proof["height"] != image["height"]
            or not re.fullmatch(rf"\./media/{re.escape(digest)}\.(jpg|png|gif|webp)", image["src"])
        ):
            raise SystemExit("Official image metadata disagrees with stage data")
        origin = Path(".work/scoped-assets") / Path(image["src"]).name
        if sha256(origin.read_bytes()).hexdigest() != digest:
            raise SystemExit("Image bytes disagreed with the official checksum")
        media.mkdir(exist_ok=True)
        shutil.copyfile(origin, media / origin.name)

sources = OfficialSource(Path(".work/evidence"), offline=True)
videos = {asset["officialSha256"]: asset for record in report["records"] for asset in record.get("media", [])
          if asset["kind"] == "video"}
results = Counter()
for asset in videos.values():
    if asset["status"] != "bytes-verified" or shutil.which("ffmpeg") is None:
        results["unavailable"] += 1
        continue
    snapshot = sources.get(asset["sourceUrl"], content_types={"video/mp4"}, max_bytes=MEDIA_LIMIT)
    if snapshot.sha256 != asset["officialSha256"]:
        raise SystemExit("Cached video changed after verification")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "clip.mp4"
        path.write_bytes(snapshot.body)
        try:
            result = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
                 "-f", "mov", "-i", str(path), "-map", "0:v", "-map", "0:a?", "-f", "null", "-"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False,
            )
        except subprocess.TimeoutExpired:
            results["timed_out"] += 1
        else:
            results["decode_error" if result.returncode else "decoded"] += 1
print(json.dumps({"newVerifiedImageQuestions": len(new_questions), "uniqueVideoDecode": dict(results)}))

if new_questions:
    candidate["status"] = "approved-practice"
    candidate["compatibleVersions"] = sorted({previous["version"], *previous.get("compatibleVersions", [])})
    target.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    changelog = root / "web/assets/releases.mjs"
    old = "Stávajících 65 ověřených otázek ze zásad bezpečné jízdy."
    content = changelog.read_text(encoding="utf-8")
    if content.count(old) != 1:
        raise SystemExit("Unexpected changelog")
    line = ("Přibyly ověřené obrazové otázky ze zásad bezpečné jízdy. "
            f"Počet dostupných otázek v této lekci vzrostl z {len(previous['questions'])} na {len(revised)}.")
    changelog.write_text(content.replace(old, line), encoding="utf-8")
