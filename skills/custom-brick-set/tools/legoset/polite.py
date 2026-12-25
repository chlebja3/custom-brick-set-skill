"""Polite HTTP fetching: disk cache, per-host spacing, stop on 403/429."""
import hashlib
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

USER_AGENT = "custom-brick-set (+https://github.com/chlebja3/custom-brick-set-skill)"


class Blocked(Exception):
    """The host answered 403/429; no further requests to it are made."""


def urllib_opener(url: str, headers: dict) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class Polite:
    def __init__(
        self,
        cache_dir: Path,
        min_interval: float = 2.5,
        opener: Callable | None = None,
        sleep: Callable = time.sleep,
        clock: Callable = time.monotonic,
    ):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = min_interval
        self.opener = opener or urllib_opener
        self.sleep = sleep
        self.clock = clock
        self.last_request = {}
        self.blocked = set()

    def get(self, url: str, headers: dict | None = None, max_age_days: float = 30) -> bytes:
        cache_file = self.cache_dir / hashlib.sha256(url.encode()).hexdigest()
        if cache_file.exists() and time.time() - cache_file.stat().st_mtime <= max_age_days * 86400:
            return cache_file.read_bytes()

        host = urlparse(url).netloc
        if host in self.blocked:
            raise Blocked(f"{host} blocked us earlier; not requesting {url}")
        if host in self.last_request:
            wait = self.min_interval - (self.clock() - self.last_request[host])
            if wait > 0:
                self.sleep(wait)
        self.last_request[host] = self.clock()
        status, body = self.opener(url, headers or {})
        self.last_request[host] = self.clock()

        if status in (403, 429):
            self.blocked.add(host)
            raise Blocked(f"HTTP {status} from {host} for {url}")
        if status != 200:
            raise RuntimeError(f"HTTP {status} for {url}")
        cache_file.write_bytes(body)
        return body
