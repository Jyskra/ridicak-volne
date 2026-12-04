"""Retrieve and cache public Ministry response bytes with their provenance."""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from http.client import IncompleteRead
import json
from pathlib import Path
import re
import tempfile
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


OFFICIAL_HOST = "etesty.md.gov.cz"
USER_AGENT = "RidicakVolne/0.1 (+https://github.com/Jyskra/ridicak-volne)"
ACCESS_CONTROL_STATUSES = {401, 403, 407, 429}
RETRYABLE_STATUSES = {502, 503, 504}
HTML_TYPES = {"text/html", "application/xhtml+xml"}


class SourceError(ValueError):
    """The source response cannot be trusted or retrieved."""


class SourceAccessError(SourceError):
    """The service challenged, denied or rate-limited the acquisition."""


def official_url(url: str) -> str:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != OFFICIAL_HOST
        or parsed.fragment
    ):
        raise SourceError(f"Unexpected official URL: {url}")
    return url


def digest(body: bytes) -> str:
    return sha256(body).hexdigest()


def write_atomic(path: Path, contents: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary_path = Path(handle.name)
        try:
            handle.write(contents)
            handle.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourceError(f"Unexpected HTTP {code} from {req.full_url}")


@dataclass(frozen=True)
class Snapshot:
    url: str
    retrieved_at: str
    content_type: str
    charset: str | None
    sha256: str
    body: bytes
    etag: str | None
    last_modified: str | None

    def text(self) -> str:
        return self.body.decode(self.charset or "utf-8-sig", errors="strict")

    def evidence(self) -> dict:
        return {
            "url": self.url,
            "retrieved_at": self.retrieved_at,
            "content_type": self.content_type,
            "sha256": self.sha256,
        }


class OfficialSource:
    def __init__(self, cache: Path, offline: bool = False):
        self.cache = cache
        self.offline = offline
        self.opener = build_opener(RejectRedirects())
        self.last_request = float("-inf")

    def _cached(
        self, path: Path, url: str, content_types: set[str], max_bytes: int
    ) -> Snapshot | None:
        if not path.exists():
            return None
        meta = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict) or meta.get("url") != url:
            raise SourceError(f"Corrupted cache entry for {url}")
        checksum = meta.get("sha256")
        if not isinstance(checksum, str) or not re.fullmatch(r"[a-f0-9]{64}", checksum):
            raise SourceError(f"Corrupted cache entry for {url}")
        if meta.get("content_type") not in content_types:
            raise SourceError(f"Cached response outside requested type at {url}")
        with (path.parent / (checksum + ".body")).open("rb") as handle:
            body = handle.read(max_bytes + 1)
        if not body or len(body) > max_bytes or checksum != digest(body):
            raise SourceError(f"Corrupted cache entry for {url}")
        return Snapshot(body=body, **meta)

    def get(self, url: str, *, content_types: set[str], max_bytes: int) -> Snapshot:
        official_url(url)
        path = self.cache / (digest(url.encode()) + ".json")
        cached = self._cached(path, url, content_types, max_bytes)
        if self.offline:
            if not cached:
                raise SourceError(f"No cached evidence for {url}")
            return cached

        headers = {"User-Agent": USER_AGENT, "Accept": ", ".join(sorted(content_types))}
        if cached and cached.etag:
            headers["If-None-Match"] = cached.etag
        if cached and cached.last_modified:
            headers["If-Modified-Since"] = cached.last_modified

        for attempt in range(3):
            sleep(max(0.0, 1.5 - (monotonic() - self.last_request)))
            self.last_request = monotonic()
            try:
                with self.opener.open(Request(url, headers=headers), timeout=20) as response:
                    response_type = response.headers.get_content_type()
                    if response.status in ACCESS_CONTROL_STATUSES:
                        raise SourceAccessError(f"HTTP {response.status} from {url}")
                    if response_type in HTML_TYPES and response_type not in content_types:
                        raise SourceAccessError(f"Unexpected HTML from the non-HTML endpoint {url}")
                    if response.status != 200 or response_type not in content_types:
                        raise SourceError(f"Unexpected HTTP response type {response_type} at {url}")
                    declared_length = response.headers.get("Content-Length")
                    if declared_length and not declared_length.isdecimal():
                        raise SourceError(f"Invalid declared response length at {url}")
                    if declared_length and int(declared_length) > max_bytes:
                        raise SourceError(
                            f"Declared response length {declared_length} exceeds {max_bytes} at {url}"
                        )
                    body = response.read(max_bytes + 1)
                    if not body or len(body) > max_bytes:
                        raise SourceError(f"Empty or oversized response from {url}")
                    if declared_length and len(body) != int(declared_length):
                        raise IncompleteRead(body, max(0, int(declared_length) - len(body)))
                    if response_type not in HTML_TYPES:
                        first = body[:512].removeprefix(b"\xef\xbb\xbf").lstrip().lower()
                        if first.startswith((b"<!doctype html", b"<html", b"<head", b"<body")):
                            raise SourceAccessError(f"HTML challenge at the non-HTML endpoint {url}")
                    if response_type == "application/pdf" and not body.startswith(b"%PDF-"):
                        raise SourceError(f"Invalid PDF header at {url}")
                    snapshot = Snapshot(
                        url=url,
                        retrieved_at=datetime.now(timezone.utc).isoformat(),
                        content_type=response_type,
                        charset=response.headers.get_content_charset(),
                        sha256=digest(body),
                        body=body,
                        etag=response.headers.get("ETag"),
                        last_modified=response.headers.get("Last-Modified"),
                    )
                    write_atomic(self.cache / (snapshot.sha256 + ".body"), body)
                    metadata = {
                        **snapshot.evidence(),
                        "charset": snapshot.charset,
                        "etag": snapshot.etag,
                        "last_modified": snapshot.last_modified,
                    }
                    write_atomic(path, json.dumps(metadata, sort_keys=True).encode())
                    return snapshot
            except HTTPError as error:
                if error.code == 304 and cached:
                    return cached
                if error.code in ACCESS_CONTROL_STATUSES:
                    raise SourceAccessError(f"HTTP {error.code} from {url}") from error
                if error.code not in RETRYABLE_STATUSES or attempt == 2:
                    raise SourceError(f"HTTP {error.code} from {url}") from error
                retry_after = error.headers.get("Retry-After")
                if retry_after:
                    if not retry_after.isdecimal() or int(retry_after) > 60:
                        raise SourceError(f"Source requested a longer retry delay at {url}") from error
                    sleep(max(2 ** attempt, int(retry_after)))
                else:
                    sleep(2 ** attempt)
            except (URLError, TimeoutError, IncompleteRead) as error:
                if attempt == 2:
                    raise SourceError(f"Could not retrieve {url}: {error}") from error
                sleep(2 ** attempt)
        raise AssertionError("Retrieval exhausted unexpectedly")
