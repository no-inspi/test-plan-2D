from tests import dwgpipe_fixtures as fx


def test_fixture_builds_wall_pair():
    doc = fx.new_doc()
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR", (0, 0), (5, 0), thickness=0.2)
    lines = [e for e in msp if e.dxftype() == "LINE"]
    assert len(lines) == 2


def test_fixture_builds_insert():
    doc = fx.new_doc()
    fx.add_block_def(doc, "P_SIMPLE")
    msp = doc.modelspace()
    fx.add_insert(msp, "P_SIMPLE", (1, 2))
    inserts = [e for e in msp if e.dxftype() == "INSERT"]
    assert len(inserts) == 1
    assert inserts[0].dxf.name == "P_SIMPLE"
