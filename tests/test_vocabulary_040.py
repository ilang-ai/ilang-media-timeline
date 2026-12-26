"""0.4.0: the 25 archetype card templates and the launch vocabulary ship with the engine.

Every card in templates/ takes the engine's placeholders and nothing else; the vocabulary's 28 archetypes map onto the
25 cards plus the three footage layouts; the 330 scene cards are complete and their measured windows lie inside the
clip; the two proof blueprints parse, name only cards that exist, and their records say the cards were HTML cards."""
import csv, io, json, os, re

import pytest

from ilang_media_timeline import blueprint, providers

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOCAB = os.path.join(ROOT, "vocabulary")
PROOF = os.path.join(ROOT, "examples", "cards-proof")
KEYS = {"txt", "bg", "accent", "fg", "sbj", "mdm", "items_html"} | {"item%d" % i for i in range(1, 7)}
FOOTAGE_ONLY = {"host_split", "corner_picture", "cutout_stage"}
SCENE_COLUMNS = ["own_name", "source_ref", "family", "category", "purpose", "beat", "entry", "exit", "text_slots", "image_slots",
                 "duration_s", "canvas", "light_or_dark", "theme_vars", "signature_move", "entry_ends_s", "exit_holds_s"]
ARCHETYPE_COLUMNS = ["own_name", "members", "role", "typical_duration_range", "canvas_set", "slot_pattern", "signature_move"]
FORBIDDEN = re.compile(r"skillry|launchmotion|creatormotion|hyperframes|heygen|\bbs-[a-z0-9-]+", re.I)


def _rows(name, columns):
    with io.open(os.path.join(VOCAB, name), encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        assert r.fieldnames == columns, r.fieldnames
        return list(r)


def _snake(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def test_templates_take_only_the_engine_placeholders():
    names = sorted(f[:-5] for f in os.listdir(providers.TEMPLATES) if f.endswith(".html"))
    assert len(names) == 28, names
    for name in names:
        html = io.open(os.path.join(providers.TEMPLATES, name + ".html"), encoding="utf-8").read()
        used = set(re.findall(r"\{\{(\w+)\}\}", html))
        assert used <= KEYS, (name, used - KEYS)
        assert "txt" in used and "bg" in used, name                          # every card prints its text on the palette ground
        rendered = providers.render_html(name, providers.template_vars({"txt": "x", "pal": ""}, {"items": "a;b;c"}))
        assert "{{" not in rendered, name
        assert not FORBIDDEN.search(html), name


def test_archetypes_map_onto_the_cards_and_sum_to_the_scenes():
    arche = _rows("archetypes.csv", ARCHETYPE_COLUMNS)
    scenes = _rows("scene-cards.csv", SCENE_COLUMNS)
    assert len(arche) == 28 and len(scenes) == 330
    assert sum(int(a["members"]) for a in arche) == len(scenes)
    cards = {f[:-5] for f in os.listdir(providers.TEMPLATES) if f.endswith(".html")}
    with_card = [a for a in arche if _snake(a["own_name"]) in cards]
    without = {_snake(a["own_name"]) for a in arche} - cards
    assert len(with_card) == 25 and without == FOOTAGE_ONLY, without
    assert len({a["own_name"] for a in arche}) == 28


def test_scene_cards_are_complete_and_their_windows_lie_inside_the_clip():
    scenes = _rows("scene-cards.csv", SCENE_COLUMNS)
    assert len({s["own_name"] for s in scenes}) == 330
    assert {s["family"] for s in scenes} == {"launch", "creator"}
    for s in scenes:
        for c in SCENE_COLUMNS:
            assert s[c].strip(), (s["own_name"], c)
        d, e, x = float(s["duration_s"]), float(s["entry_ends_s"]), float(s["exit_holds_s"])
        assert 0 < e <= d * 0.45 + 1e-9 and 0 < x < d, (s["own_name"], d, e, x)
        assert e + x <= d + 1e-9, s["own_name"]                               # the opening and the final hold may meet, never overlap
        assert not FORBIDDEN.search(" ".join(s.values())), s["own_name"]
    for column in ("entry", "exit", "signature_move"):
        assert len({s[column] for s in scenes}) == 330, column                 # no two scenes share a sentence


def test_the_two_books_are_whole_ilang_books():
    for name in ("SHOT-ARCHETYPES.ilang.md", "LAUNCH-FILM-GRAMMAR.ilang.md"):
        text = io.open(os.path.join(VOCAB, name), encoding="utf-8").read()
        assert text.startswith("::ILANG::v5.0::ENGINEERING_BOOK\n"), name
        assert text.rstrip().endswith("::ILANG::v5.0::ENGINEERING_BOOK"), name
        assert not FORBIDDEN.search(text), name


@pytest.mark.parametrize("orientation", ["vertical", "landscape"])
def test_proof_blueprints_name_every_card_once_and_were_rendered_as_html_cards(orientation):
    folder = os.path.join(PROOF, orientation)
    text = io.open(os.path.join(folder, "blueprint.ilang.md"), encoding="utf-8").read()
    bp = blueprint.parse_text(text, os.path.join(folder, "blueprint.ilang.md"))
    cards = {f[:-5] for f in os.listdir(providers.TEMPLATES) if f.endswith(".html")}
    named = [t.meta.get("template", "hook_banner") for t in bp.take_list() if t.kind == "card"]
    assert set(named) >= cards - {"hook_banner", "ranking_or_product_card", "badge"}, sorted(cards - set(named))
    assert all(n in cards for n in named), named
    record = json.load(io.open(os.path.join(folder, "record.json"), encoding="utf-8"))
    assert record["cards"] == "mode0-html-card"
    assert os.path.getsize(os.path.join(folder, "sheet.png")) > 100_000
