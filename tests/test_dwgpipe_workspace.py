import ezdxf

from dwgpipe.workspace import Workspace


def _make_folder(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    msp.add_line((100, 100), (110, 100), dxfattribs={"layer": "B"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def test_load_and_bounds(tmp_path):
    ws = Workspace.load(_make_folder(tmp_path))
    xmin, ymin, xmax, ymax = ws.bounds()
    assert xmin == 0 and ymin == 0
    assert xmax == 110 and ymax == 100


def test_entities_in_bbox_filters(tmp_path):
    ws = Workspace.load(_make_folder(tmp_path))
    near_origin = ws.entities_in_bbox((-1, -1, 20, 20))
    layers = {e["layer"] for e in near_origin}
    assert "A" in layers
    assert "B" not in layers


def test_hit_returns_nearest(tmp_path):
    ws = Workspace.load(_make_folder(tmp_path))
    hit = ws.hit(5, 0, tol=1.0)
    assert hit is not None
    assert hit["layer"] == "A"
    assert ws.hit(50, 50, tol=1.0) is None


def test_load_empty_folder_raises(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="aucun"):
        Workspace.load(tmp_path)
