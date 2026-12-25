# Working on this repository

A Claude Code plugin (`custom-brick-set`): `skills/custom-brick-set/` holds the guide (`SKILL.md`, `reference/`), the
Python tools (`tools/`), a project template and the fonts. `examples/park/` is an invented example set. `web/` is
the source of the studio page (Svelte + three.js, built with Vite); `skills/custom-brick-set/studio/` is the built
page that users get.

## Rules
- Python: all imports at the top of the file, type hints only in function headers, few exceptions (fail fast).
- Keep everything anonymous and general: no real names or personal details in any tracked file. Only exception: the
  author's email in the README's Contact section and the `plugin.json` author. The GitHub handle
  `chlebja3` appears only in `plugin.json`, `marketplace.json`, the install lines, the `LICENSE` copyright line,
  the User-Agent in `tools/legoset/polite.py`, `tests/test_repo.py` (which allows it) and this file. Invented example texts are
  marked as examples. `tests/test_repo.py` enforces this; the words it bans live in the git-ignored
  `.personal-words` file (one per line, never committed), which exists only on the maintainer's machine.
- No LEGO logo anywhere, and no `*logo*.png` files. The trademark notice in `README.md` stays.
- Commit only web-size images (each still image about 300 KB at most, each demo GIF about 2.5 MB at most); never
  print PDFs or 600 dpi art.

## Tests
```
python -m pip install -r skills/custom-brick-set/tools/requirements.txt
python -m pytest -m "not blender"
```
`tests/test_example.py` builds `examples/park` and needs a real LDraw library: set `LDRAW_DIR` to the folder that
holds `parts/` and `p/`. Without it the whole module is skipped (CI has no library).
```
LDRAW_DIR=/path/to/ldraw python -m pytest -m "not blender"
```
Tests marked `blender` need a Blender install and are skipped on CI.

## Studio page (`web/`)
Users never need Node.js: the built page in `skills/custom-brick-set/studio/` is committed. Only the maintainer builds
it (Node.js 22):
```
cd web && npm ci && npm run build      # writes skills/custom-brick-set/studio/ (and its build.json)
cd web && npm test                     # vitest
cd web && STUDIO_URL=http://127.0.0.1:8765 npm run dev   # live reload against a running studio.py
```
- **Rebuild and commit `studio/` with every change under `web/`.** `build.json` holds a hash of the sources;
  `tests/test_studio_build.py::test_build_matches_source` fails when it is stale. The rebuild renames hashed assets:
  stage the deletions too (`git add -A skills/custom-brick-set/studio`), or `test_repo` reads a missing file.
- npm dependencies are only vite, svelte (with its Vite plugin), three and vitest. No other packages, no headless
  browser in the repo; check UI changes by hand in a browser against a copy of `examples/park`.
- The page fetches nothing from the internet (`test_build_offline`) and is served by the stdlib server in
  `tools/studio.py`; the tools publish its data through `tools/studio_data.py`.

## Release process
1. Bump the version in `.claude-plugin/plugin.json` and `skills/custom-brick-set/VERSION`.
2. Update the line `Current version: X.Y.Z (released YYYY-MM-DD)` in `README.md` and add a `## X.Y.Z – YYYY-MM-DD`
   section to `CHANGELOG.md`. `tests/test_repo.py::test_versions_match` checks that all of these agree.
3. Run the tests (with `LDRAW_DIR`), commit, then `git tag vX.Y.Z` and `gh release create vX.Y.Z --notes-file`
   with that changelog section.
