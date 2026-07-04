from dwgpipe.units import resolve_unit_scale
from tests import dwgpipe_fixtures as fx


def test_metres():
    doc = fx.new_doc(insunits=6)
    scale, status = resolve_unit_scale(doc)
    assert scale == 1.0
    assert status == "resolved"


def test_millimetres():
    doc = fx.new_doc(insunits=4)
    scale, status = resolve_unit_scale(doc)
    assert scale == 0.001
    assert status == "resolved"


def test_unitless_is_assumed():
    doc = fx.new_doc(insunits=0)
    scale, status = resolve_unit_scale(doc)
    assert status == "assumed"
    assert scale == 1.0  # defaut, a confirmer via --unit-scale
