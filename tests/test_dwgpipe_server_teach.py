import ezdxf
from fastapi.testclient import TestClient
from dwgpipe.server import create_app


def _make_project(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "PORTES"})
    msp.add_blockref("PORTE_90", (7, 5), dxfattribs={"layer": "PORTES"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def _client_with_zone(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path)))
    zid = c.post("/api/zones", json={"name": "RDC", "bbox": [-1, -1, 20, 20]}).json()["id"]
    return c, zid


def test_teach_block_class_classifies_zone(tmp_path):
    c, zid = _client_with_zone(tmp_path)
    hit = c.post("/api/hit", json={"x": 5, "y": 5, "tol": 0.5}).json()["entity"]
    assert hit["type"] == "insert"
    r = c.post("/api/teach", json={"zone_id": zid, "class": "porte",
                                   "ref": {"file": hit["source_file"],
                                           "handle": hit["handle"]},
                                   "kind": "example"})
    body = r.json()
    assert body["metre"]["counts"]["porte"] == 2   # la règle capte les 2 portes
    assert "porte" not in body["unresolved"]
    cl = c.get(f"/api/zones/{zid}/classified").json()
    assert cl["metre"]["counts"]["porte"] == 2


def test_classified_before_teach_is_empty(tmp_path):
    c, zid = _client_with_zone(tmp_path)
    cl = c.get(f"/api/zones/{zid}/classified").json()
    assert cl["metre"]["counts"] == {}
