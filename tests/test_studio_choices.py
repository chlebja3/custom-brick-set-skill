"""The Choices tab: `studio.py choice`, the answer in state.json and its summary for Claude."""
import io
import json
from pathlib import Path

import pytest

import studio
import studio_data

DECISION = {
    "id": "bench-colour",
    "question": "Which colour for the bench?",
    "options": [
        {"id": "brown", "label": "Brown", "files": ["renders/bench_brown.png"], "note": "as in the photo"},
        {"id": "green", "label": "Dark green", "files": ["model/bench_green.ldr", "work/bench_green.png"]},
        {"label": "Blue", "note": "+2 EUR"},
    ],
}
PACKED = {"file": "studio/models/bench_green-abc.ldr", "index": "studio/models/bench_green-abc.index.json"}


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "park"
    for sub in ("renders", "model", "work"):
        (root / sub).mkdir(parents=True)
    (root / "renders" / "bench_brown.png").write_bytes(b"brown")
    (root / "work" / "bench_green.png").write_bytes(b"green")
    (root / "model" / "bench_green.ldr").write_text("1 2 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n")
    monkeypatch.setattr(studio, "_packed", lambda project, model: dict(PACKED))
    return root


def publish(project: Path, decision: dict, tmp_path: Path) -> int:
    file = tmp_path / "decision.json"
    file.write_text(json.dumps(decision))
    return studio.main([str(project), "choice", str(file)])


def decisions(project: Path) -> list:
    return studio_data.manifest(project)["tabs"]["choices"]["decisions"]


def summary(project: Path, state: dict) -> list[str]:
    return studio_data.summarize_state(state, decisions(project))


def test_choice_publishes_decision(project, tmp_path, capsys):
    assert publish(project, DECISION, tmp_path) == 0
    assert "bench-colour with 3 options" in capsys.readouterr().out
    [entry] = decisions(project)
    assert entry["question"] == "Which colour for the bench?" and entry["many"] is False
    brown, green, blue = entry["options"]
    assert brown == {"id": "brown", "label": "Brown", "note": "as in the photo", "images": ["renders/bench_brown.png"],
                     "model": None}
    assert green["model"] == {"file": "model/bench_green.ldr", "packed": PACKED}
    [copy] = green["images"]           # work/ is not served: the picture is copied into studio/choices/
    assert copy.startswith("studio/choices/") and (project / copy).read_bytes() == b"green"
    assert studio_data.served_path(project, project / copy) == copy
    assert blue == {"id": "3", "label": "Blue", "note": "+2 EUR", "images": [], "model": None}
    assert studio_data.manifest(project)["tabs"]["choices"]["status"] == "ready"


def test_choice_from_stdin(project, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(DECISION)))
    assert studio.main([str(project), "choice", "-"]) == 0
    assert decisions(project)[0]["id"] == "bench-colour"


@pytest.mark.parametrize("change, message", [
    ({"id": "a b"}, "id must be"),
    ({"question": " "}, "question must be"),
    ({"many": "yes"}, "many must be"),
    ({"option": []}, "unknown key 'option'"),
    ({"options": [{"label": "Only one"}]}, "options must be a list of 2"),
    ({"options": [{"label": "A", "files": ["renders/gone.png"]}, {"label": "B"}]}, "is not an existing file"),
    ({"options": [{"label": "A", "files": ["../outside.png"]}, {"label": "B"}]}, "is not an existing file"),
    ({"options": [{"label": "A", "files": ["model/bench_green.ldr", "model/bench_green.ldr"]}, {"label": "B"}]},
     "one model file at most"),
    ({"options": [{"id": "x", "label": "A"}, {"id": "x", "label": "B"}]}, "is used twice"),
    ({"options": [{"label": "A", "file": "renders/bench_brown.png"}, {"label": "B"}]}, "unknown key 'file'"),
    ({"options": [{"label": ""}, {"label": "B"}]}, "label must be"),
    ({"own": "yes"}, "own must be"),
    ({"options": [{"note": "no label, no text"}, {"label": "B"}]}, "label must be"),
    ({"options": [{"text": " "}, {"label": "B"}]}, "text must be a non-empty text"),
    ({"options": [{"text": "x" * 301}, {"label": "B"}]}, "longer than 300"),
    ({"options": [{"text": "tab\there"}, {"label": "B"}]}, "control character"),
    ({"options": [{"text": "Sunny", "files": ["renders/bench_brown.png"]}, {"label": "B"}]}, "shows no files"),
])
def test_bad_decisions_fail_fast(project, tmp_path, change, message):
    (tmp_path / "outside.png").write_bytes(b"x")
    (project / "notes.txt").write_text("x")
    errors = studio_data.check_decision(project, {**DECISION, **change})
    assert any(message in error for error in errors), errors
    with pytest.raises(SystemExit, match="was not published"):
        publish(project, {**DECISION, **change}, tmp_path)
    assert not studio_data.manifest_path(project).exists()


def test_text_file_is_no_option_file(project):
    (project / "notes.txt").write_text("x")
    bad = {**DECISION, "options": [{"label": "A", "files": ["notes.txt"]}, {"label": "B"}]}
    assert any("must be a picture" in error for error in studio_data.check_decision(project, bad))


def test_answer_summary_open_answered_and_stale(project, tmp_path):
    publish(project, DECISION, tmp_path)
    key = decisions(project)[0]["key"]
    assert summary(project, {}) == [
        'Choices — bench-colour waiting: "Which colour for the bench?" (Brown / Dark green / Blue)']
    state = {"choices": {"bench-colour": {"picked": ["green", "nonsense"], "comment": "darker\nplease", "key": key}}}
    assert studio_data.validate_state(state) == []
    assert summary(project, state) == ['Choices — bench-colour: picked Dark green, comment: "darker please"']

    # new notes keep the answer; other options make it stale
    publish(project, {**DECISION, "options": [{**o, "note": "new"} for o in DECISION["options"]]}, tmp_path)
    assert summary(project, state)[0].startswith("Choices — bench-colour: picked Dark green")
    publish(project, {**DECISION, "options": DECISION["options"][:2]}, tmp_path)
    assert summary(project, state) == [
        'Choices — bench-colour waiting: "Which colour for the bench?" (Brown / Dark green) '
        "(the options changed since the user's earlier pick)"]


def test_newest_first_many_and_remove(project, tmp_path, capsys):
    publish(project, DECISION, tmp_path)
    publish(project, {"id": "cat-spot", "question": "Where does the cat sit?", "many": True,
                      "options": [{"id": "bench", "label": "On the bench"}, {"id": "tree", "label": "Under the tree"}]},
            tmp_path)
    assert [d["id"] for d in decisions(project)] == ["cat-spot", "bench-colour"]
    cat = decisions(project)[0]
    state = {"choices": {"cat-spot": {"picked": ["bench", "tree"], "key": cat["key"]}}}
    assert summary(project, state) == [
        'Choices — bench-colour waiting: "Which colour for the bench?" (Brown / Dark green / Blue)',
        "Choices — cat-spot: picked On the bench + Under the tree"]
    publish(project, DECISION, tmp_path)           # republishing moves it to the top
    assert [d["id"] for d in decisions(project)] == ["bench-colour", "cat-spot"]
    assert studio.main([str(project), "choice", "--remove", "cat-spot"]) == 0
    assert [d["id"] for d in decisions(project)] == ["bench-colour"]
    with pytest.raises(SystemExit, match="No decision 'cat-spot'"):
        studio.main([str(project), "choice", "--remove", "cat-spot"])


def test_state_command_lists_choices(project, tmp_path, capsys):
    publish(project, DECISION, tmp_path)
    key = decisions(project)[0]["key"]
    studio_data.write_json_atomic(project / "studio" / "state.json",
                                  {"schema": 1, "choices": {"bench-colour": {"picked": ["brown"], "key": key}},
                                   "tutorial": {"page": 2}})
    capsys.readouterr()
    assert studio.main([str(project), "state"]) == 0
    assert capsys.readouterr().out.splitlines() == ["Choices — bench-colour: picked Brown", "Tutorial — page 2"]


@pytest.mark.parametrize("choices, message", [
    ([], "choices must be an object"),
    ({"x": "brown"}, "choices.x must be an object"),
    ({"x": {"picked": "brown"}}, "choices.x.picked"),
    ({"x": {"picked": [1]}}, "choices.x.picked"),
    ({"x": {"comment": 5}}, "choices.x.comment"),
    ({"x": {"comment": "a" * (studio_data.MAX_COMMENT + 1)}}, "choices.x.comment"),
    ({"x": {"key": 3}}, "choices.x.key"),
    ({"x": {"own": 3}}, "choices.x.own"),
    ({"x": {"own": "o" * 301}}, "choices.x.own"),
])
def test_validate_choices_state(choices, message):
    assert any(message in error for error in studio_data.validate_state({"choices": choices}))


def test_long_comment_is_cut_in_summary(project, tmp_path):
    publish(project, DECISION, tmp_path)
    key = decisions(project)[0]["key"]
    line = summary(project, {"choices": {"bench-colour": {"picked": ["brown"], "comment": "x" * 1000, "key": key}}})[0]
    assert line.endswith("…\"") and len(line) < 400


def test_tabs_follow_the_phases():
    assert studio_data.TABS == ("choices", "figures", "scene", "box", "tutorial", "print")
    assert "phase" not in studio_data.HINTS["choices"]


TAGLINE = {   # example texts, invented for the park set
    "id": "tagline", "question": "Which tagline goes on the front?", "own": True,
    "options": [{"id": "a", "text": "A bench, a tree\nand one very polite cat. "},
                {"id": "b", "label": "Short", "text": "Sunny days in the park.", "note": "fits on one line"}],
}


def test_text_options_and_own_wording(project, tmp_path):
    assert publish(project, TAGLINE, tmp_path) == 0
    [entry] = decisions(project)
    assert entry["own"] is True
    a, b = entry["options"]
    assert a == {"id": "a", "label": "A bench, a tree\nand one very polite cat.", "note": "", "images": [],
                 "model": None, "text": "A bench, a tree\nand one very polite cat."}
    assert (b["label"], b["text"], b["note"]) == ("Short", "Sunny days in the park.", "fits on one line")
    key = entry["key"]
    assert summary(project, {}) == ['Choices — tagline waiting: "Which tagline goes on the front?" ("A bench, a tree '
                                    'and one very polite cat." / "Sunny days in the park." / or own wording)']
    picked = {"choices": {"tagline": {"picked": ["a"], "key": key}}}
    assert summary(project, picked) == ['Choices — tagline: picked "A bench, a tree\\nand one very polite cat."']
    own = {"choices": {"tagline": {"picked": [], "own": "Our park,\nour cat.", "comment": "or shorter", "key": key}}}
    assert studio_data.validate_state(own) == []
    assert summary(project, own) == ['Choices — tagline: own wording: "Our park,\\nour cat.", comment: "or shorter"']
    both = {"choices": {"tagline": {"picked": ["b"], "own": "Our park.", "key": key}}}
    assert summary(project, both) == ['Choices — tagline: picked "Sunny days in the park.", own wording: "Our park."']
    blank = {"choices": {"tagline": {"picked": [], "own": "  ", "key": key}}}
    assert summary(project, blank)[0].startswith("Choices — tagline waiting")
    publish(project, {**TAGLINE, "options": [TAGLINE["options"][0], {**TAGLINE["options"][1], "text": "Other."}]},
            tmp_path)                                                   # another wording: the answer is stale
    assert summary(project, own)[0].endswith("(the options changed since the user's earlier pick)")


def test_own_wording_counts_only_where_offered(project, tmp_path):
    publish(project, DECISION, tmp_path)
    key = decisions(project)[0]["key"]
    state = {"choices": {"bench-colour": {"picked": [], "own": "purple", "key": key}}}
    assert summary(project, state)[0].startswith("Choices — bench-colour waiting")


def test_decision_key_unchanged_for_picture_options():
    """Answers given before text options existed keep counting: the fingerprint of label/files options is as before."""
    old = [[o.get("id", str(i + 1)), o["label"], o.get("files", [])] for i, o in enumerate(DECISION["options"])]
    expected = studio_data.hashlib.sha1(json.dumps(old, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
    assert studio_data.decision_key(DECISION) == expected
