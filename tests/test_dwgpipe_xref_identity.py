import ezdxf
from dwgpipe.workspace import Workspace


def _make_xref_walls(tmp_path):
    # fichier référencé : une paire de murs // à 0.2 sur MUR
    sub = ezdxf.new("R2018"); sub.header["$INSUNITS"] = 6
    m = sub.modelspace()
    m.add_line((0, 0), (10, 0), dxfattribs={"layer": "MUR"})
    m.add_line((0, 0.2), (10, 0.2), dxfattribs={"layer": "MUR"})
    sub.saveas(tmp_path / "floor.dxf")
    # fichier principal : bloc xref -> floor.dxf inséré à l'origine
    doc = ezdxf.new("R2018"); doc.header["$INSUNITS"] = 6
    blk = doc.blocks.new("XF"); blk.block.dxf.flags = 4
    blk.block.dxf.xref_path = "floor.dxf"
    doc.modelspace().add_blockref("XF", (0, 0))
    doc.saveas(tmp_path / "main.dxf")
    return tmp_path


def test_xref_records_have_distinct_handles(tmp_path):
    _make_xref_walls(tmp_path)
    ws = Workspace.load(tmp_path)
    xrecs = [r for r in ws._records if r.source == "xref" and r.insert_ref is None]
    assert len(xrecs) == 2
    handles = {r.handle for r in xrecs}
    assert len(handles) == 2      # distincts, PAS tous ""
    assert all(h for h in handles)  # non vides


def test_xref_wall_thickness_measurable(tmp_path):
    _make_xref_walls(tmp_path)
    ws = Workspace.load(tmp_path)
    xrecs = [r for r in ws._records if r.source == "xref" and r.insert_ref is None]
    r0 = xrecs[0]
    is_insert, block, layer, seg = ws.unit_descriptor(r0.source_file, r0.handle)
    assert seg is not None
    t = ws.measure_thickness(layer, seg, r0.handle, r0.source_file)
    assert t is not None and abs(t - 0.2) < 1e-6   # PAS None (collapse évité)
