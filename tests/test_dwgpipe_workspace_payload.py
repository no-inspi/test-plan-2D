import ezdxf
from dwgpipe.workspace import Workspace


def _make_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("P1")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    blk.add_line((1, 0), (1, 1), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("P1", (2, 2), dxfattribs={"layer": "PORTES"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})
    doc.saveas(path)


def test_zone_payload_factors_inserts(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    pl = ws.zone_payload((-1, -1, 10, 10))
    assert pl["truncated"] is False
    assert pl["total"] == len(pl["entities"])
    with_iref = [e for e in pl["entities"] if "iref" in e]
    assert len(with_iref) == 2
    handle = with_iref[0]["iref"]
    assert handle in pl["inserts"]
    assert pl["inserts"][handle]["block"] == "P1"
    assert pl["inserts"][handle]["layer"] == "PORTES"
    assert pl["inserts"][handle]["source_file"] == "plan"
    direct = [e for e in pl["entities"] if "iref" not in e]
    assert any(e["layer"] == "MUR" for e in direct)
