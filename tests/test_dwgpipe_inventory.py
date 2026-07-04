from dwgpipe.inventory import audit, to_markdown
from tests import dwgpipe_fixtures as fx


def _sample_doc():
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=0.2)
    fx.add_block_def(doc, "P_ENTREE")
    fx.add_insert(msp, "P_ENTREE", (1, 1), layer="A-PORTE")
    fx.add_insert(msp, "P_ENTREE", (2, 1), layer="A-PORTE")
    return doc


def test_audit_reports_units():
    report = audit(_sample_doc())
    assert report["units"]["insunits"] == 6
    assert report["units"]["status"] == "resolved"


def test_audit_counts_layers_and_types():
    report = audit(_sample_doc())
    layers = {l["name"]: l for l in report["layers"]}
    assert layers["A-MUR-EXT"]["entity_counts"]["LINE"] == 2
    assert layers["A-PORTE"]["entity_counts"]["INSERT"] == 2


def test_audit_counts_blocks():
    report = audit(_sample_doc())
    blocks = {b["name"]: b for b in report["blocks"]}
    assert blocks["P_ENTREE"]["insert_count"] == 2
    assert blocks["P_ENTREE"]["anonymous"] is False


def test_audit_anonymous_block_bbox_and_layouts():
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=0.2)
    doc.blocks.new("*U3")
    msp.add_blockref("*U3", (3, 3), dxfattribs={"layer": "A-ANON"})
    report = audit(doc)

    blocks = {b["name"]: b for b in report["blocks"]}
    assert blocks["*U3"]["anonymous"] is True

    layers = {l["name"]: l for l in report["layers"]}
    bbox = layers["A-MUR-EXT"]["bbox"]
    assert bbox is not None
    assert len(bbox) == 4
    assert all(isinstance(c, float) for c in bbox)

    assert report["layouts"]
    for lo in report["layouts"]:
        assert "name" in lo
        assert "entity_count" in lo


def test_markdown_mentions_sections():
    md = to_markdown(audit(_sample_doc()))
    assert "# Inventaire DXF" in md
    assert "A-MUR-EXT" in md
    assert "P_ENTREE" in md
