"""Windows reads and writes text in the local code page unless told otherwise, so every text file the tools touch
names its encoding, and every command-line tool switches its console output to UTF-8 (legoset/__init__.py)."""
import ast

import pytest
from conftest import SKILL_DIR

TOOLS = SKILL_DIR / "tools"
NOT_FILE_OPENS = {"tarfile", "zipfile", "gzip", "bz2", "lzma", "webbrowser", "os"}   # x.open(...) that is no text file
IN_BLENDER = {"blender_render.py"}       # runs inside Blender, whose console is Blender's business


def tool_files() -> list:
    return sorted([*TOOLS.glob("*.py"), *TOOLS.glob("legoset/*.py")])


def keywords(call: ast.Call) -> set:
    return {k.arg for k in call.keywords}


def mode_of(call: ast.Call, position: int) -> str | None:
    for k in call.keywords:
        if k.arg == "mode":
            return k.value.value if isinstance(k.value, ast.Constant) else None
    if len(call.args) > position and isinstance(call.args[position], ast.Constant):
        return call.args[position].value
    return "r" if len(call.args) <= position else None


def text_calls_without_encoding(tree: ast.AST) -> list:
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or "encoding" in keywords(node):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in ("read_text", "write_text"):
            found.append(node.lineno)
        elif isinstance(func, ast.Name) and func.id == "open":
            mode = mode_of(node, 1)
            if mode is None or "b" not in mode:
                found.append(node.lineno)
        elif isinstance(func, ast.Attribute) and func.attr == "open":
            owner = func.value
            if isinstance(owner, ast.Name) and (owner.id in NOT_FILE_OPENS or owner.id[0].isupper()):
                continue                                    # Image.open, Catalog.open, tarfile.open, ...
            mode = mode_of(node, 0)
            if mode is None or "b" not in mode:
                found.append(node.lineno)
    return found


@pytest.mark.parametrize("path", tool_files(), ids=lambda p: p.relative_to(TOOLS).as_posix())
def test_text_files_name_their_encoding(path):
    lines = text_calls_without_encoding(ast.parse(path.read_text(encoding="utf-8")))
    assert not lines, f"{path.name}: text read/write/open without encoding= on lines {lines}"


def test_the_check_catches_a_missing_encoding():
    code = 'p.read_text()\np.write_text("x")\nopen(f)\nopen(f, "w")\np.open("a")\nopen(f, "rb")\nImage.open(f)\n'
    assert text_calls_without_encoding(ast.parse(code)) == [1, 2, 3, 4, 5]


def imported_modules(path) -> set:
    names = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def reaches_legoset(name: str, seen: set) -> bool:
    if name == "legoset":
        return True
    path = TOOLS / f"{name}.py"
    if name in seen or not path.is_file():
        return False
    seen.add(name)
    return any(reaches_legoset(m, seen) for m in imported_modules(path))


def test_every_command_line_tool_gets_a_utf8_console():
    clis = [p for p in TOOLS.glob("*.py") if '__name__ == "__main__"' in p.read_text(encoding="utf-8")
            and p.name not in IN_BLENDER]
    assert len(clis) > 10
    missing = [p.name for p in clis if not reaches_legoset(p.stem, set())]
    assert not missing, f"import legoset (it switches the console to UTF-8) in: {missing}"
