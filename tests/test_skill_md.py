import json
import re

import yaml

from conftest import SKILL_DIR

# The reference guides SKILL.md links to (test_reference_files_nonempty_and_linked checks they exist).
PLANNED_REFERENCES = {
    "setup.md", "modeling.md", "minifigs.md", "ordering.md", "price-comparison.md", "rendering.md",
    "box-art.md", "instructions.md", "printing.md", "printing-czechia.md", "parts-czechia.md", "legal.md", "pitfalls.md",
    "studio.md", "review.md",
}
# modules of box_net.py, studio.py, instructions.py and render.py (camera_world: render.py and blender_render.py), not run by Claude
NOT_TOOLS = {"__init__.py", "a4.py", "box_dimensioned.py", "box_lid_base.py", "camera_world.py", "print_pdf.py", "studio_data.py", "studio_pack.py",
             "web_copies.py"}


def skill_text() -> str:
    return (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")


def test_frontmatter_valid():
    text = skill_text()
    assert text.startswith("---\n")
    meta = yaml.safe_load(text.split("---\n")[1])
    assert meta["name"] == "custom-brick-set"
    assert len(meta["description"]) <= 1024
    for phrase in ("custom LEGO set", "my own LEGO set", "LEGO box", "building instructions",
                   "gift made of LEGO bricks", "MOC", "continue my brick set", "STATUS.md"):
        assert phrase in meta["description"], phrase


def test_every_referenced_file_exists():
    text = skill_text()
    tools = set(re.findall(r"tools/([a-z_]+\.py)", text))
    assert tools
    for name in tools:
        assert (SKILL_DIR / "tools" / name).is_file(), name
    refs = set(re.findall(r"reference/([a-z-]+\.md)", text))
    assert refs == PLANNED_REFERENCES


def test_mentions_all_tools():
    text = skill_text()
    names = {p.name for p in (SKILL_DIR / "tools").glob("*.py")} - NOT_TOOLS
    assert names
    assert not [n for n in sorted(names) if not re.search(rf"(?<![a-z_]){re.escape(n)}", text)]


def test_phases_in_order_and_logo_only_on_request():
    text = skill_text()
    positions = [text.index(f"### Phase {i} ") for i in range(10)]
    assert positions == sorted(positions)
    assert text.index("**Logo slot.**") > positions[6]
    flat = " ".join(text.split())
    assert "Don't propose a brand logo" in flat and "explicitly asks" in flat and "drawn plain mark" in flat


def test_short_enough_and_template_matches_dpi_rule():
    assert len(skill_text().splitlines()) <= 420
    assert json.loads((SKILL_DIR / "template/project.json").read_text())["print_dpi"] == 600


def test_reference_files_nonempty_and_linked():
    text = skill_text()
    found = {p.name for p in (SKILL_DIR / "reference").glob("*.md")}
    assert found == PLANNED_REFERENCES
    for name in sorted(found):
        assert len((SKILL_DIR / "reference" / name).read_text(encoding="utf-8").splitlines()) > 40, name
        assert f"reference/{name}" in text, name


def section(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end, text.index(start))]


def test_studio_section():
    text = skill_text()
    studio = section(text, "## Studio", "## The journey")
    for phrase in ("studio.py PROJECT start", "studio.py PROJECT state", "snapshot", "never take requests from the page"):
        assert phrase in studio, phrase
    start = section(text, "## Start of every conversation", "## Studio")
    assert "Studio" in start and "studio.py PROJECT state" not in start     # only a short pointer there


def test_phases_use_the_studio():
    text = skill_text()
    phase2 = section(text, "### Phase 2 ", "### Phase 3 ")
    assert "figures_shortlist.json" in phase2 and "hobbies" in phase2
    phase6 = section(text, "### Phase 6 ", "### Phase 7 ")
    for phrase in ("End flaps", "Push tab", "lid_base", "perforat", "print.perforation", "--geometry"):
        assert phrase in phase6, phrase
    phase8 = section(text, "### Phase 8 ", "### Phase 9 ")
    assert "Print tab" in phase8 and "preflight.py" in phase8


def test_figures_are_chosen_before_the_model():
    text = skill_text()
    assert text.index("### Phase 2 - Minifigures") < text.index("### Phase 3 - Model")
    phase2 = section(text, "### Phase 2 ", "### Phase 3 ")
    assert "set.mpd" not in phase2 and "into the MPD" not in phase2
    phase3 = " ".join(section(text, "### Phase 3 ", "### Phase 4 ").split())
    assert "the user chose in Phase 2" in phase3
    assert "Never put figures into the model before the user has chosen them" in phase3


def test_scene_photos_are_published_in_phase_1():
    text = skill_text()
    phase1 = section(text, "### Phase 1 ", "### Phase 2 ")
    assert "studio.py PROJECT scene-photos photos/" in phase1


def test_phase3_reviews_every_version_in_order():
    phase3 = " ".join(section(skill_text(), "### Phase 3 ", "### Phase 4 ").split())
    steps = ["notes/photo_checklist.md", "catalog.py PROJECT check", "build_check.py PROJECT", "review.py PROJECT closeups",
             "photo-compare", "Photo review", "snapshot", "differ from your photo on purpose"]
    positions = [phase3.index(s) for s in steps]
    assert positions == sorted(positions)
    assert "as seen from the photo's camera" in phase3 and "A pass is not proof" in phase3
    assert "minifig-scale table" in phase3


def test_hard_rules_against_faking_and_unasked_changes():
    rules = " ".join(section(skill_text(), "## Hard rules", "## Start of every conversation").split())
    assert "Never fake the model to make a picture look right" in rules and "Never invent, edit or wrap parts" in rules
    assert "The user's choices change only with their yes" in rules and "when one change forces another" in rules
    assert "offer it as an idea" in rules


def test_review_guide_has_the_checklist_template_and_the_sizes_exist():
    review = (SKILL_DIR / "reference" / "review.md").read_text(encoding="utf-8")
    for phrase in ("notes/photo_checklist.md", "Layout seen from above", "Different from the photo on purpose",
                   "Ideas not in the photo", "Mirror check", "review.py PROJECT closeups", "STATUS.md"):
        assert phrase in review, phrase
    modeling = (SKILL_DIR / "reference" / "modeling.md").read_text(encoding="utf-8")
    for phrase in ("## Minifig-scale sizes", "0 !HELP", "LEGOID", "73200b-f2", "review.md"):
        assert phrase in modeling, phrase
    assert "## Photo review" in (SKILL_DIR / "template" / "STATUS.md").read_text(encoding="utf-8")


def test_talking_rules_from_the_usability_review():
    talk = " ".join(section(skill_text(), "## How to talk to the user", "## Hard rules").split())
    for phrase in ("The chat cannot show pictures", "never name internal files", "Never in chat -> say instead",
                   "Never a questionnaire, in any phase", "Ask each open question once", "I went with X",
                   "Don't ask permission for the planned next step"):
        assert phrase in talk, phrase


def test_rules_for_permissions_buyability_and_forced_changes():
    text = " ".join(skill_text().split())
    rules = " ".join(section(skill_text(), "## Hard rules", "## Start of every conversation").split())
    assert 'recorded in `STATUS.md` "Permissions"' in rules and "until they withdraw it" in rules
    assert "Offer only what can be bought" in rules and "publish a Choice with pictures" in rules
    assert "Never search the disk for this skill or copies of it" in text
    phase5 = " ".join(section(skill_text(), "### Phase 5 ", "### Phase 6 ").split())
    assert "Approve the look before any final" in phase5 and "real box background" in phase5
    phase1 = section(skill_text(), "### Phase 1 ", "### Phase 2 ")
    assert '"language"' in phase1
    assert "Buyable before offered" in (SKILL_DIR / "reference" / "minifigs.md").read_text(encoding="utf-8")
    assert "Approve the look" in (SKILL_DIR / "reference" / "rendering.md").read_text(encoding="utf-8")
    status = (SKILL_DIR / "template" / "STATUS.md").read_text(encoding="utf-8")
    assert "## Permissions" in status and "{{MADE_WITH}}" in status
    assert "language" in json.loads((SKILL_DIR / "template/project.json").read_text())


def test_review_checks_composition():
    review = " ".join((SKILL_DIR / "reference" / "review.md").read_text(encoding="utf-8").split())
    for phrase in ("Composition check", "Left/right placement", "No empty or unbalanced foreground",
                   "Figures face the action", "story moment", "Props at minifig scale", "Minifig-scale sizes",
                   "Nothing floats"):
        assert phrase in review, phrase


def test_every_picture_is_reviewed_for_its_look():
    review = " ".join((SKILL_DIR / "reference" / "review.md").read_text(encoding="utf-8").split())
    for phrase in ("Looks professional", "review.py look", "grey studio void", "No seams or halos",
                   "Text readable from about 1 m", "No leftovers", "tell the user in one line what you checked"):
        assert phrase in review, phrase
    phase5 = " ".join(section(skill_text(), "### Phase 5 ", "### Phase 6 ").split())
    phase6 = " ".join(section(skill_text(), "### Phase 6 ", "### Phase 7 ").split())
    assert "review.py look" in phase5 and "Looks professional" in phase5
    assert "review.py look" in phase6 and "--box-side" in phase6


def test_the_studio_is_always_there():
    start = " ".join(section(skill_text(), "## Start of every conversation", "## Studio").split())
    assert "Make sure the project's studio runs" in start and "give the user its link once" in start
    guide = " ".join((SKILL_DIR / "reference" / "studio.md").read_text(encoding="utf-8").split())
    for phrase in ("The studio is always there", "remembers its port", "the address changed", "STUDIO_AUTOSTART=0",
                   "start.lock"):
        assert phrase in guide, phrase


def test_creative_texts_are_text_options_in_choices():
    talk = " ".join(section(skill_text(), "## How to talk to the user", "## Hard rules").split())
    assert "Creative texts are offered in Choices" in talk and '"own": true' in talk
    phase6 = " ".join(section(skill_text(), "### Phase 6 ", "### Phase 7 ").split())
    assert "text options with own wording" in phase6
    guide = " ".join((SKILL_DIR / "reference" / "studio.md").read_text(encoding="utf-8").split())
    for phrase in ("Text options (creative texts)", "box's language", "My own wording", "choices.<id>.own",
                   "own wording: \""):
        assert phrase in guide, phrase
