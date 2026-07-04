from dwgpipe.blocks import extract_blocks
from dwgpipe.ruleset import Rule, Ruleset
from tests import dwgpipe_fixtures as fx


def _ruleset():
    return Ruleset(version=0, project="T", rules=[
        Rule("porte", "block_name", ["P_*"], source="manual"),
        Rule("poteau", "layer", ["A-POTEAU*"], source="manual"),
    ])


def test_matches_block_name():
    doc = fx.new_doc()
    fx.add_block_def(doc, "P_ENTREE")
    msp = doc.modelspace()
    fx.add_insert(msp, "P_ENTREE", (3, 4), rotation=90)
    out = extract_blocks(msp, _ruleset(), unit_scale=1.0)
    portes = [b for b in out if b["class"] == "porte"]
    assert len(portes) == 1
    assert portes[0]["x"] == 3 and portes[0]["y"] == 4
    assert portes[0]["rotation"] == 90


def test_matches_by_layer():
    doc = fx.new_doc()
    fx.add_block_def(doc, "GENERIC")
    msp = doc.modelspace()
    fx.add_insert(msp, "GENERIC", (0, 0), layer="A-POTEAU-BA")
    out = extract_blocks(msp, _ruleset(), unit_scale=1.0)
    assert [b["class"] for b in out] == ["poteau"]


def test_unmatched_insert_ignored():
    doc = fx.new_doc()
    fx.add_block_def(doc, "TABLE")
    msp = doc.modelspace()
    fx.add_insert(msp, "TABLE", (0, 0), layer="MOBILIER")
    assert extract_blocks(msp, _ruleset(), unit_scale=1.0) == []


def test_anonymous_flagged():
    doc = fx.new_doc()
    fx.add_block_def(doc, "*U5")
    msp = doc.modelspace()
    fx.add_insert(msp, "*U5", (0, 0), layer="A-POTEAU")
    out = extract_blocks(msp, _ruleset(), unit_scale=1.0)
    assert out[0]["anonymous"] is True
    assert out[0]["class"] == "poteau"  # matche via le calque


def test_wall_class_rules_do_not_produce_markers():
    doc = fx.new_doc()
    fx.add_block_def(doc, "SYMB")
    msp = doc.modelspace()
    fx.add_insert(msp, "SYMB", (0, 0), layer="DF-2-CLOISONS")
    rs = Ruleset(version=0, project="T", rules=[
        Rule("cloison", "layer", ["DF-2-CLOISON*"], {"min_thickness_m": 0.05}, "manual"),
        Rule("voile", "layer", ["*BETON*"], {"min_thickness_m": 0.13}, "manual"),
    ])
    out = extract_blocks(msp, rs, unit_scale=1.0)
    assert out == []  # les classes murs ne produisent jamais de marker
