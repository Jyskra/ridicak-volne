"""Verify exact bytes for an official question-media reference."""

from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urljoin
import warnings

from pipeline.sources.http import OfficialSource, Snapshot, SourceError, official_url
from pipeline.sources.lesson import MEDIA_LIMIT, QUESTION_URL


MEDIA_FORMATS = {
    "image_jpg": ("image", "image/jpeg"),
    "image_png": ("image", "image/png"),
    "image_gif": ("image", "image/gif"),
    "video_mp4": ("video", "video/mp4"),
}
STATIC_IMAGE_FORMATS = {
    "image_jpg": ("JPEG", "jpg"),
    "image_png": ("PNG", "png"),
    "image_gif": ("GIF", "gif"),
}
STATIC_IMAGE_STATUSES = {"jpeg-decoded", "png-decoded", "gif-decoded"}
CHECKSUM = re.compile(r"[a-fA-F0-9]{64}")
FORMAT_ALIASES = {"video/mp4": "video_mp4"}
FORMAT_CODE = re.compile(r"[a-z0-9_]{1,48}")
IMAGE_LIMIT = 12 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000


def describe_reference(online: list[dict], raw: dict, slot: str, choice_id: str | None) -> dict:
    format_code = raw.get("mediaFormatCode")
    if isinstance(format_code, str):
        format_code = FORMAT_ALIASES.get(format_code, format_code)
    if not isinstance(format_code, str) or not FORMAT_CODE.fullmatch(format_code):
        format_code = "unrecognized-format-code"
    mime = MEDIA_FORMATS.get(format_code)
    expected_hash = raw.get("mediaDataHash")
    if not isinstance(expected_hash, str) or not CHECKSUM.fullmatch(expected_hash):
        raise SourceError(f"Missing official media checksum for {slot}")
    path = raw.get("mediaUrl")
    if not isinstance(path, str) or not path:
        raise SourceError(f"Missing official media URL for {slot}")
    url = official_url(urljoin(QUESTION_URL, path))
    if len(online) != 1 or online[0]["url"] != url:
        raise SourceError(f"Bulletin and structured media URLs differ for {slot}")
    kind = online[0]["kind"]
    if mime and kind != mime[0]:
        raise SourceError(f"Bulletin and structured media kinds differ for {slot}")
    if type(raw.get("isFullScreen")) is not bool:
        raise SourceError(f"Missing official media display flag for {slot}")
    return {
        "slot": slot,
        "choiceId": choice_id,
        "sourceUrl": url,
        "officialSha256": expected_hash.lower(),
        "kind": kind,
        "format": format_code,
        "fullScreen": raw["isFullScreen"],
        "status": "reference-matched" if mime else "unsupported-format",
    }


def still_image_dimensions(body: bytes, format_code: str) -> tuple[int, int]:
    image_format, _ = STATIC_IMAGE_FORMATS[format_code]
    try:
        from PIL import Image
    except ImportError as error:
        raise SourceError("Pillow is required to decode official image files") from error

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(body), formats=[image_format]) as image:
                width, height = image.size
                if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
                    raise SourceError("Official image dimensions exceed the preview limits")
                if getattr(image, "is_animated", False) or getattr(image, "n_frames", 1) != 1:
                    raise SourceError("Animated images cannot enter the still-image candidate")
                image.load()
                orientation = image.getexif().get(274, 1)
                return (height, width) if orientation in {5, 6, 7, 8} else (width, height)
    except SourceError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise SourceError(f"Official {image_format} did not decode safely") from error


def video_details(body: bytes) -> dict:
    with TemporaryDirectory() as directory:
        path = Path(directory) / "official.mp4"
        path.write_bytes(body)
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
                 "-show_entries", "stream=codec_type,width,height:format=duration",
                 "-of", "json", str(path)],
                capture_output=True, check=False, timeout=30,
            )
        except FileNotFoundError:
            return {"status": "ffprobe-unavailable"}
        except subprocess.TimeoutExpired:
            return {"status": "metadata-timeout"}

    try:
        if result.returncode or result.stderr.strip():
            return {"status": "metadata-error"}
        data = json.loads(result.stdout)
        streams = data["streams"]
        video = next(item for item in streams if item["codec_type"] == "video")
        duration = float(data["format"]["duration"])
        width, height = int(video["width"]), int(video["height"])
        if not math.isfinite(duration) or duration <= 0 or width <= 0 or height <= 0:
            return {"status": "invalid-video-metadata"}
    except (ValueError, KeyError, TypeError, StopIteration, OverflowError):
        return {"status": "metadata-error"}
    return {"status": "container-probed", "durationSeconds": duration, "width": width, "height": height}


def fetch_media(source: OfficialSource, reference: dict) -> tuple[dict, Snapshot]:
    kind, mime = MEDIA_FORMATS[reference["format"]]
    url = reference["sourceUrl"]
    limit = IMAGE_LIMIT if kind == "image" else MEDIA_LIMIT
    snapshot = source.get(url, content_types={mime}, max_bytes=limit)
    if snapshot.sha256 != reference["officialSha256"]:
        raise SourceError(f"Downloaded media differs from the official checksum at {url}")
    proof = {**reference, "status": "bytes-verified", "evidence": snapshot.evidence()}
    if kind == "image":
        image_format, _ = STATIC_IMAGE_FORMATS[reference["format"]]
        width, height = still_image_dimensions(snapshot.body, reference["format"])
        proof.update({"status": f"{image_format.lower()}-decoded", "width": width, "height": height})
    else:
        if len(snapshot.body) < 12 or snapshot.body[4:8] != b"ftyp":
            raise SourceError(f"Official MP4 has no valid file-type header at {url}")
        proof["videoProbe"] = video_details(snapshot.body)
    return proof, snapshot
