import ezdxf

from dwgpipe.xref import resolve_xrefs


def _make_sub(path):
    """Fichier référencé : une ligne à (0,0)-(2,0)."""
    doc = ezdxf.new("R2018")
    doc.modelspace().add_line((0, 0), (2, 0), dxfattribs={"layer": "SUBLAYER"})
    doc.saveas(path)


def _make_main_with_xref(path, xref_name, insert_at, rotation=0):
    """Fichier principal : bloc xref + un INSERT de ce bloc."""
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new(xref_name)
    blk.block.dxf.flags = 4  # bit xref
    blk.block.dxf.xref_path = f"{xref_name}.dxf"
    doc.modelspace().add_blockref(xref_name, insert_at,
                                  dxfattribs={"rotation": rotation})
    doc.saveas(path)
    return doc


def test_resolves_xref_with_translation(tmp_path):
    _make_sub(tmp_path / "sub.dxf")
    doc = _make_main_with_xref(tmp_path / "main.dxf", "sub", (10, 5))
    entities, missing = resolve_xrefs(doc, tmp_path, convert_fn=lambda p, d: p)
    assert missing == []
    lines = [e for e in entities if e.dxftype() == "LINE"]
    assert len(lines) == 1
    s, e = lines[0].dxf.start, lines[0].dxf.end
    assert (round(s.x), round(s.y)) == (10, 5)
    assert (round(e.x), round(e.y)) == (12, 5)


def test_missing_xref_reported_not_raised(tmp_path):
    doc = _make_main_with_xref(tmp_path / "main.dxf", "ghost", (0, 0))
    entities, missing = resolve_xrefs(doc, tmp_path, convert_fn=lambda p, d: p)
    assert entities == []
    assert "ghost" in missing
