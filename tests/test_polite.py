import os
from pathlib import Path

import pytest

from legoset.polite import Blocked, Polite


class Fake:
    def __init__(self, responses=None):
        self.responses = responses or {}
        self.calls = []
        self.now = 1000.0
        self.sleeps = []

    def opener(self, url, headers):
        self.calls.append(url)
        return self.responses.get(url, (200, b"body:" + url.encode()))

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self):
        return self.now


def make(tmp_path: Path, fake: Fake) -> Polite:
    return Polite(tmp_path / "cache", opener=fake.opener, sleep=fake.sleep, clock=fake.clock)


def test_cache_hit_makes_no_request(tmp_path):
    fake = Fake()
    polite = make(tmp_path, fake)
    first = polite.get("https://a.example/x")
    second = polite.get("https://a.example/x")
    assert first == second
    assert len(fake.calls) == 1


def test_waits_between_requests_same_host(tmp_path):
    fake = Fake()
    polite = make(tmp_path, fake)
    polite.get("https://a.example/1")
    polite.get("https://a.example/2")
    assert len(fake.calls) == 2
    assert sum(fake.sleeps) >= 2.5


def test_no_wait_for_other_host(tmp_path):
    fake = Fake()
    polite = make(tmp_path, fake)
    polite.get("https://a.example/1")
    polite.get("https://b.example/1")
    assert fake.sleeps == []


@pytest.mark.parametrize("status", [403, 429])
def test_blocked_and_stop(tmp_path, status):
    fake = Fake({"https://a.example/bad": (status, b"")})
    polite = make(tmp_path, fake)
    with pytest.raises(Blocked):
        polite.get("https://a.example/bad")
    calls = len(fake.calls)
    with pytest.raises(Blocked):
        polite.get("https://a.example/other")
    assert len(fake.calls) == calls


def test_other_status_raises_and_is_not_cached(tmp_path):
    fake = Fake({"https://a.example/x": (500, b"err")})
    polite = make(tmp_path, fake)
    with pytest.raises(RuntimeError, match="500.*https://a.example/x"):
        polite.get("https://a.example/x")
    with pytest.raises(RuntimeError):
        polite.get("https://a.example/x")
    assert len(fake.calls) == 2


def test_stale_cache_refetched(tmp_path):
    fake = Fake()
    polite = make(tmp_path, fake)
    polite.get("https://a.example/x")
    for f in (tmp_path / "cache").iterdir():
        os.utime(f, (0, 0))
    polite.get("https://a.example/x", max_age_days=30)
    assert len(fake.calls) == 2
