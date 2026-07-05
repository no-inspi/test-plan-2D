import ezdxf
from dwgpipe.units import prefill_unit_scale


def _doc(insunits):
    d = ezdxf.new("R2018")
    d.header["$INSUNITS"] = insunits
    return d


def test_prefill_meters():
    assert prefill_unit_scale(_doc(6)) == 1.0


def test_prefill_mm():
    assert prefill_unit_scale(_doc(4)) == 0.001


def test_prefill_unknown_returns_none():
    assert prefill_unit_scale(_doc(0)) is None
