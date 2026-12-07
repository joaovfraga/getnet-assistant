"""Polite fetcher with an on-disk cache (research.md §R5).

One request at a time, a custom User-Agent, a delay between network requests, a 30 s timeout and
2 retries on 5xx and timeouts. A cached response younger than the TTL is reused without a request.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

USER_AGENT = "getnet-assistant-ingest/0.1 (+challenge project)"
TIMEOUT_SECONDS = 30.0
RETRIES = 2


class FetchError(Exception):
    pass


@dataclass
class Fetched:
    url: str
    final_url: str
    status: int
    content: bytes
    content_type: str
    last_modified: str | None
    from_cache: bool

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class Fetcher:
    def __init__(
        self,
        cache_dir: str | Path,
        *,
        delay_seconds: float = 1.0,
        ttl_hours: float = 24.0,
        client: httpx.Client | None = None,
        sleep=time.sleep,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.delay = delay_seconds
        self.ttl = timedelta(hours=ttl_hours)
        self.client = client or httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
            follow_redirects=True,
        )
        self._sleep = sleep
        self._last_request: float | None = None

    def _paths(self, url: str) -> tuple[Path, Path]:
        key = hashlib.sha1(url.encode("utf-8")).hexdigest()
        suffix = Path(url.split("?")[0]).suffix.lower()
        ext = suffix if suffix in {".pdf", ".xml"} else ".html"
        return self.cache_dir / f"{key}{ext}", self.cache_dir / f"{key}.meta.json"

    def _cached(self, url: str) -> Fetched | None:
        body, meta_path = self._paths(url)
        if not (body.exists() and meta_path.exists()):
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            fetched_at = datetime.fromisoformat(meta["fetched_at"])
        except (ValueError, KeyError):
            return None
        if datetime.now(UTC) - fetched_at > self.ttl:
            return None
        return Fetched(
            url=url,
            final_url=meta.get("final_url", url),
            status=meta.get("status", 200),
            content=body.read_bytes(),
            content_type=meta.get("content_type", ""),
            last_modified=meta.get("last_modified"),
            from_cache=True,
        )

    def _store(self, fetched: Fetched) -> None:
        body, meta_path = self._paths(fetched.url)
        body.write_bytes(fetched.content)
        meta_path.write_text(
            json.dumps(
                {
                    "url": fetched.url,
                    "final_url": fetched.final_url,
                    "status": fetched.status,
                    "content_type": fetched.content_type,
                    "last_modified": fetched.last_modified,
                    "fetched_at": datetime.now(UTC).isoformat(),
                }
            ),
            encoding="utf-8",
        )

    def _wait(self) -> None:
        if self._last_request is not None:
            remaining = self.delay - (time.monotonic() - self._last_request)
            if remaining > 0:
                self._sleep(remaining)

    def fetch(self, url: str) -> Fetched:
        cached = self._cached(url)
        if cached is not None:
            return cached
        last_error: Exception | None = None
        for _attempt in range(RETRIES + 1):
            self._wait()
            self._last_request = time.monotonic()
            try:
                response = self.client.get(url)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                continue
            if response.status_code >= 500:
                last_error = FetchError(f"HTTP {response.status_code}")
                continue
            if response.status_code != 200:
                raise FetchError(f"HTTP {response.status_code}")
            fetched = Fetched(
                url=url,
                final_url=str(response.url),
                status=response.status_code,
                content=response.content,
                content_type=response.headers.get("content-type", ""),
                last_modified=response.headers.get("last-modified"),
                from_cache=False,
            )
            self._store(fetched)
            return fetched
        raise FetchError(f"failed after {RETRIES + 1} attempts: {last_error}")

    def fetch_text(self, url: str) -> str:
        return self.fetch(url).text

    def close(self) -> None:
        self.client.close()
