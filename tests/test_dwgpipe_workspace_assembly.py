import ezdxf
from dwgpipe.workspace import Workspace


def _make_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("P1")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("P1", (5, 5), dxfattribs={"layer": "PORTES"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})
    doc.saveas(path)


def test_assembly_preserves_inserts_and_lines(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    asm = ws.assembly()
    inserts = list(asm.query("INSERT"))
    assert len(inserts) == 1
    assert inserts[0].dxf.name == "P1"
    lines = [e for e in asm if e.dxftype() == "LINE"]
    assert len(lines) == 1  # la ligne directe (le bloc N'EST PAS éclaté ici)
