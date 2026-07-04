import math

from dwgpipe.tessellate import tessellate_entity
from tests import dwgpipe_fixtures as fx


def test_line():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_line((0, 0), (3, 4))
    out = tessellate_entity(e, "e0")
    assert out["id"] == "e0"
    assert out["kind"] == "line"
    assert out["points"] == [[0.0, 0.0], [3.0, 4.0]]


def test_lwpolyline_explodes_to_points():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_lwpolyline([(0, 0), (2, 0), (2, 2)], dxfattribs={"layer": "L"})
    out = tessellate_entity(e, "e1")
    assert out["kind"] == "polyline"
    assert out["layer"] == "L"
    assert out["points"] == [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0]]


def test_circle_sampled_closed():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_circle((0, 0), radius=1.0)
    out = tessellate_entity(e, "e2")
    assert out["kind"] == "circle"
    pts = out["points"]
    assert len(pts) >= 8
    assert math.isclose(math.dist(pts[0], pts[-1]), 0.0, abs_tol=1e-6)
    assert all(math.isclose(math.hypot(x, y), 1.0, abs_tol=0.02) for x, y in pts)


def test_arc_sampled():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_arc((0, 0), radius=1.0, start_angle=0, end_angle=90)
    out = tessellate_entity(e, "e3")
    assert out["kind"] == "arc"
    pts = out["points"]
    assert math.isclose(pts[0][0], 1.0, abs_tol=0.02)
    assert math.isclose(pts[-1][1], 1.0, abs_tol=0.02)


def test_text_not_tessellated():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_text("hello").set_placement((0, 0))
    assert tessellate_entity(e, "e4") is None
