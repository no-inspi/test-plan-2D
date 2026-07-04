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


def test_xref_file_loaded_once_for_multiple_inserts(tmp_path, monkeypatch):
    """Même bloc xref inséré deux fois : le fichier référencé ne doit être
    chargé (ezdxf.readfile) qu'UNE fois, mais chaque INSERT doit produire sa
    propre géométrie transformée."""
    _make_sub(tmp_path / "sub.dxf")  # ligne (0,0)-(2,0)

    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("sub")
    blk.block.dxf.flags = 4
    blk.block.dxf.xref_path = "sub.dxf"
    msp = doc.modelspace()
    msp.add_blockref("sub", (10, 5))
    msp.add_blockref("sub", (50, 50))
    doc.saveas(tmp_path / "main.dxf")

    import dwgpipe.xref as xref_module

    calls = []
    orig_readfile = xref_module.ezdxf.readfile

    def counting_readfile(path):
        calls.append(path)
        return orig_readfile(path)

    monkeypatch.setattr(xref_module.ezdxf, "readfile", counting_readfile)

    entities, missing = resolve_xrefs(doc, tmp_path, convert_fn=lambda p, d: p)

    assert missing == []
    assert len(calls) == 1  # chargé une seule fois malgré 2 inserts

    lines = [e for e in entities if e.dxftype() == "LINE"]
    assert len(lines) == 2
    starts = {(round(l.dxf.start.x), round(l.dxf.start.y)) for l in lines}
    ends = {(round(l.dxf.end.x), round(l.dxf.end.y)) for l in lines}
    assert starts == {(10, 5), (50, 50)}
    assert ends == {(12, 5), (52, 50)}
