import ezdxf
from dwgpipe.workspace import Workspace


def _make_block_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (2, 0), dxfattribs={"layer": "BLK"})
    blk.add_line((2, 0), (2, 1), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "menuiserie-INT"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})  # entité directe
    doc.saveas(path)


def test_exploded_subentities_carry_insert_ref(tmp_path):
    _make_block_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    recs = ws._records
    block_recs = [r for r in recs if r.insert_ref is not None]
    assert len(block_recs) == 2  # les 2 lignes du bloc
    for r in block_recs:
        assert r.insert_ref["block"] == "PORTE_90"
        assert r.insert_ref["layer"] == "menuiserie-INT"  # calque de l'INSERT
        assert r.insert_ref["handle"]  # non vide
        assert r.handle == r.insert_ref["handle"]  # handle de l'unité = INSERT parent
        assert r.source_file == "plan"


def test_direct_entities_have_no_insert_ref(tmp_path):
    _make_block_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    direct = [r for r in ws._records if r.insert_ref is None]
    assert len(direct) == 1
    assert direct[0].layer == "MUR"
    assert direct[0].insert_ref is None
    assert direct[0].handle  # propre handle non vide
    assert direct[0].source_file == "plan"


def test_xref_entity_source_file_is_resolved_file_stem(tmp_path):
    import ezdxf
    # fichier référencé réel : "realfloor.dxf"
    sub = ezdxf.new("R2018")
    sub.modelspace().add_line((0, 0), (2, 0), dxfattribs={"layer": "WALL"})
    sub.saveas(tmp_path / "realfloor.dxf")
    # doc principal : bloc xref nommé "XREFBLK" pointant vers realfloor.dxf
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("XREFBLK")
    blk.block.dxf.flags = 4
    blk.block.dxf.xref_path = "realfloor.dxf"
    doc.modelspace().add_blockref("XREFBLK", (10, 5))
    doc.saveas(tmp_path / "main.dxf")

    ws = Workspace.load(tmp_path)
    xref_recs = [r for r in ws._records if r.source == "xref"]
    assert xref_recs, "aucune entité xref chargée"
    assert all(r.source_file == "realfloor" for r in xref_recs)
