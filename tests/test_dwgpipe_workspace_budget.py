import ezdxf
from dwgpipe.workspace import Workspace, BLOCK_EXPLODE_BUDGET


def _make_heavy_block(path, n):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("HEAVY")
    for i in range(n):
        blk.add_line((i, 0), (i, 1), dxfattribs={"layer": "BLK"})
    doc.modelspace().add_blockref("HEAVY", (0, 0), dxfattribs={"layer": "DETAIL"})
    doc.saveas(path)


def test_over_budget_block_becomes_clickable_outline(tmp_path):
    _make_heavy_block(tmp_path / "plan.dxf", BLOCK_EXPLODE_BUDGET + 100)
    ws = Workspace.load(tmp_path)
    outlines = [r for r in ws._records if r.kind == "block_outline"]
    assert len(outlines) == 1
    o = outlines[0]
    assert o.insert_ref["block"] == "HEAVY"
    assert o.insert_ref["layer"] == "DETAIL"
    assert o.handle == o.insert_ref["handle"]
    # aucun éclaté fidèle émis pour ce bloc
    assert not any(r.kind == "line" and r.insert_ref
                   and r.insert_ref["block"] == "HEAVY" for r in ws._records)
    # cliquable : le hit remonte l'unité INSERT
    hit = ws.hit(o.points[0][0], o.points[0][1], tol=0.5)
    assert hit["type"] == "insert" and hit["block"] == "HEAVY"


def test_explode_capped_is_lazy():
    import dwgpipe.workspace as ws

    consumed = {"n": 0}

    class _FakeDxf:
        name = "X"
        handle = "1"
        layer = "L"

    class _FakeSub:
        def dxftype(self):
            return "LINE"

    class _FakeInsert:
        dxf = _FakeDxf()

        def dxftype(self):
            return "INSERT"

        def virtual_entities(self):
            while True:
                consumed["n"] += 1
                yield _FakeSub()

    subs, over = ws._explode_capped(_FakeInsert(), set(), 200)
    assert over is True
    assert consumed["n"] <= 202  # borné : ne consomme pas le générateur infini


def test_iter_drawable_survives_midstream_error():
    import dwgpipe.workspace as ws

    class _FakeDxf:
        name = "X"
        handle = "1"
        layer = "L"

    class _FakeSub:
        def dxftype(self):
            return "LINE"

    class _FakeInsert:
        dxf = _FakeDxf()

        def dxftype(self):
            return "INSERT"

        def virtual_entities(self):
            yield _FakeSub()
            yield _FakeSub()
            raise RuntimeError("proxy cassé au milieu")

    # ne doit PAS propager : on garde les 2 premières, on s'arrête proprement
    out = list(ws._iter_drawable(_FakeInsert(), set()))
    assert len(out) == 2
    assert all(sub.dxftype() == "LINE" for sub, ctx in out)


def test_under_budget_block_stays_exploded(tmp_path):
    _make_heavy_block(tmp_path / "plan.dxf", BLOCK_EXPLODE_BUDGET - 50)
    ws = Workspace.load(tmp_path)
    assert not any(r.kind == "block_outline" for r in ws._records)
    exploded = [r for r in ws._records if r.insert_ref
                and r.insert_ref["block"] == "HEAVY"]
    assert len(exploded) == BLOCK_EXPLODE_BUDGET - 50
