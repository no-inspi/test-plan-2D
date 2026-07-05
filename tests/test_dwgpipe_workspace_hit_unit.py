import ezdxf
from dwgpipe.workspace import Workspace


def _make_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (2, 0), dxfattribs={"layer": "BLK"})
    blk.add_line((2, 0), (2, 1), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "menuiserie-INT"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})
    doc.saveas(path)


def test_hit_on_block_returns_insert_unit(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    hit = ws.hit(5, 5, tol=0.3)  # sur une ligne du bloc
    assert hit["type"] == "insert"
    assert hit["block"] == "PORTE_90"
    assert hit["layer"] == "menuiserie-INT"
    assert hit["handle"]
    assert len(hit["member_ids"]) == 2  # les 2 lignes du bloc
    assert len(hit["bbox"]) == 4


def test_hit_on_direct_line_returns_entity(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    hit = ws.hit(4.5, 0, tol=0.3)  # sur la ligne MUR directe
    assert hit["type"] == "entity"
    assert hit["layer"] == "MUR"
    assert hit["handle"]
    assert "source_file" in hit


def test_hit_miss_returns_none(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    assert ws.hit(500, 500, tol=0.3) is None
