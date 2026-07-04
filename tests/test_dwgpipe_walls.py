import math

from dwgpipe.ruleset import Rule, Ruleset
from dwgpipe.walls import extract_walls, iter_segments
from tests import dwgpipe_fixtures as fx


def _ruleset(min_thick=0.13, max_thick=0.60):
    return Ruleset(version=0, project="T", rules=[
        Rule("voile", "layer", ["A-MUR*"],
             {"min_thickness_m": min_thick, "max_thickness_m": max_thick}, "manual"),
    ])


def test_iter_segments_explodes_lwpolyline():
    doc = fx.new_doc()
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (2, 0), (2, 2)], dxfattribs={"layer": "A-MUR"})
    segs = list(iter_segments(msp, ["A-MUR"]))
    assert len(segs) == 2  # deux segments


def test_extracts_wall_from_parallel_pair():
    doc = fx.new_doc(insunits=6)  # metres
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=0.2)
    walls = extract_walls(msp, _ruleset(), unit_scale=1.0)
    assert len(walls) == 1
    w = walls[0]
    assert w["class"] == "voile"
    assert math.isclose(w["length_m"], 5.0, abs_tol=0.05)
    assert math.isclose(w["thickness_m"], 0.2, abs_tol=0.02)


def test_thin_pair_is_cloison(monkeypatch):
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-INT", (0, 0), (3, 0), thickness=0.07)
    rs = Ruleset(version=0, project="T", rules=[
        Rule("voile", "layer", ["A-MUR*"],
             {"min_thickness_m": 0.13, "max_thickness_m": 0.60}, "manual"),
        Rule("cloison", "layer", ["A-MUR*"], {"min_thickness_m": 0.05}, "manual"),
    ])
    walls = extract_walls(msp, rs, unit_scale=1.0)
    assert len(walls) == 1
    assert walls[0]["class"] == "cloison"


def test_cloison_at_declared_min_thickness_is_detected():
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    # epaisseur pile au min cloison declare (0.05), sous le plancher voile*0.4
    fx.add_wall_pair(msp, "A-MUR-INT", (0, 0), (3, 0), thickness=0.05)
    rs = Ruleset(version=0, project="T", rules=[
        Rule("voile", "layer", ["A-MUR*"],
             {"min_thickness_m": 0.13, "max_thickness_m": 0.60}, "manual"),
        Rule("cloison", "layer", ["A-MUR*"], {"min_thickness_m": 0.05}, "manual"),
    ])
    walls = extract_walls(msp, rs, unit_scale=1.0)
    assert len(walls) == 1
    assert walls[0]["class"] == "cloison"


def test_far_apart_lines_not_paired():
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    # 1 m d'ecart : au-dela de max_thickness => pas un mur
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=1.0)
    assert extract_walls(msp, _ruleset(), unit_scale=1.0) == []
