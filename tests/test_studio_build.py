"""The committed studio page (skills/custom-brick-set/studio/) is built from web/ and works offline."""
import hashlib
import json
import re

from conftest import ROOT, SKILL_DIR
from test_repo import SKIPPED_PREFIXES, tracked_files

WEB = ROOT / "web"
BUILT = SKILL_DIR / "studio"
# Never fetched: XML namespace names (identifiers that look like URLs) and the documentation links inside Svelte's
# error messages.
NOT_FETCHED = re.compile(r"https?://www\.w3\.org/(1999/xhtml|2000/svg|1998/Math/MathML|1999/xlink|XML/1998/namespace|2000/xmlns/?)"
                         r"|https://svelte\.dev/e/[a-z_]+")
LICENCE_COMMENT = re.compile(r"/\*[!*][^*]*?(@license|license|copyright)[\s\S]*?\*/", re.I)


def normalised(data: bytes) -> bytes:
    """Text files count with LF line ends (a Windows checkout may have CRLF); files with a zero byte (fonts) as they are."""
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


def source_hash() -> str:
    """Must match web/scripts/write-build-info.js: every source file (tests excluded) by sorted path."""
    files = [p for p in (WEB / "src").rglob("*") if p.is_file() and not p.name.endswith(".test.js")]
    files += [p for p in (WEB / "public").rglob("*") if p.is_file()]
    files += [WEB / "index.html", WEB / "vite.config.js", WEB / "package-lock.json"]
    digest = hashlib.sha256()
    for rel in sorted(p.relative_to(WEB).as_posix() for p in files):
        digest.update(rel.encode("utf-8") + b"\0")
        digest.update(normalised((WEB / rel).read_bytes()) + b"\0")
    return digest.hexdigest()


def test_build_matches_source():
    info = json.loads((BUILT / "build.json").read_text(encoding="utf-8"))
    assert info["source_hash"] == source_hash(), "web/ changed: run `cd web && npm ci && npm run build` and commit studio/"


def test_build_is_complete():
    index = (BUILT / "index.html").read_text(encoding="utf-8")
    assets = [p.name for p in (BUILT / "assets").iterdir()]
    assert any(n.endswith(".js") for n in assets) and any(n.endswith(".css") for n in assets)
    assert any(n.endswith((".ttf", ".woff", ".woff2")) for n in assets)
    assert './assets/' in index and '"/assets/' not in index       # relative asset paths
    licences = (BUILT / "LICENSES.txt").read_text(encoding="utf-8")
    for needle in ("three.js", "Svelte", "MIT License", "UBUNTU FONT LICENCE Version 1.0"):
        assert needle in licences
    assert "OFL" not in licences


def test_build_offline():
    built = [p for p in BUILT.rglob("*") if p.suffix in (".js", ".css", ".html")]
    assert built
    for path in built:
        text = LICENCE_COMMENT.sub("", path.read_text(encoding="utf-8"))
        urls = [m.group(0) for m in re.finditer(r"https?://[^\s\"'`)<>]*", text) if not NOT_FETCHED.fullmatch(m.group(0))]
        assert not urls, f"{path.name} reaches the internet: {urls[:5]}"
        assert "//fonts.googleapis" not in text and "//cdn" not in text


def test_build_is_small():
    total = sum(p.stat().st_size for p in BUILT.rglob("*") if p.is_file())
    assert total < 3_000_000, f"the built page is {total} bytes"


def test_scrub_covers_web():
    """The banned-word scan in test_repo.py reads every tracked file; web/ and studio/ must be among them."""
    names = [p.relative_to(ROOT).as_posix() for p in tracked_files()]
    assert any(n.startswith("web/src/") for n in names)
    assert any(n.startswith("skills/custom-brick-set/studio/assets/") for n in names)
    assert not any("web/".startswith(prefix) or "skills/custom-brick-set/studio/".startswith(prefix)
                   for prefix in SKIPPED_PREFIXES)
