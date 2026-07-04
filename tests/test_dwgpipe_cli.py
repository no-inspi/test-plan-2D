import json

from dwgpipe.cli import main
from tests import dwgpipe_fixtures as fx


def _write_dxf(path):
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=0.2)
    fx.add_block_def(doc, "P_ENTREE")
    fx.add_insert(msp, "P_ENTREE", (1, 1), layer="A-PORTE")
    doc.saveas(path)


def test_inventory_writes_reports(tmp_path):
    dxf = tmp_path / "plan.dxf"
    _write_dxf(dxf)
    out = tmp_path / "out"
    main(["inventory", str(dxf), "-o", str(out)])
    assert (out / "inventory.json").is_file()
    assert (out / "inventory.md").is_file()
    report = json.loads((out / "inventory.json").read_text())
    assert report["units"]["status"] == "resolved"


def test_extract_writes_viewer_json(tmp_path):
    dxf = tmp_path / "plan.dxf"
    _write_dxf(dxf)
    out = tmp_path / "data"
    main(["extract", str(dxf), "-o", str(out),
          "--ruleset", "rules.json", "--no-png"])
    data = json.loads((out / "walls.json").read_text())
    assert data["pages"][0]["walls"]  # au moins un voile
    classes = {m["class"] for m in data["pages"][0]["markers"]}
    assert "porte" in classes
