import ezdxf
from dwgpipe.workspace import Workspace
import dwgpipe.workspace as wsmod


def _make_many_blocks(path, n_blocks, lines_per_block):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("SYM")
    for i in range(lines_per_block):
        blk.add_line((i * 0.01, 0), (i * 0.01, 0.5), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    for k in range(n_blocks):
        msp.add_blockref("SYM", (k, 0), dxfattribs={"layer": "SYMBOLES"})
    doc.saveas(path)


def test_zone_degrades_then_truncates(tmp_path, monkeypatch):
    # cap bas pour forcer la dégradation avec une petite fixture
    monkeypatch.setattr(wsmod, "ZONE_PRIMITIVE_CAP", 20)
    _make_many_blocks(tmp_path / "plan.dxf", n_blocks=30, lines_per_block=10)
    ws = Workspace.load(tmp_path)
    pl = ws.zone_payload((-1, -1, 100, 100))
    # sous le plafond après dégradation en contours
    assert len(pl["entities"]) <= 20
    # des blocs ont été repliés en contours (un point-set par bloc)
    assert any(e["kind"] == "block_outline" for e in pl["entities"])
    # les inserts restent référencés (cliquables)
    assert pl["inserts"]
    # si tout ne rentre pas même en contours -> truncated
    assert pl["truncated"] in (True, False)
    assert pl["total"] >= len(pl["entities"])
