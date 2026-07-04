import ezdxf
from fastapi.testclient import TestClient

from dwgpipe.server import create_app


def _make_project(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    msp.add_line((100, 100), (110, 100), dxfattribs={"layer": "B"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def _client(tmp_path):
    return TestClient(create_app(_make_project(tmp_path)))


def test_get_project(tmp_path):
    r = _client(tmp_path).get("/api/project")
    assert r.status_code == 200
    body = r.json()
    assert body["taxonomy"][0] == "voile"
    assert body["zones"] == []
    assert len(body["bounds"]) == 4
    assert body["missing_xrefs"] == []


def test_create_and_list_zone(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/zones", json={"name": "R+1", "bbox": [-1, -1, 20, 20]})
    assert r.status_code == 200
    zid = r.json()["id"]
    assert c.get("/api/project").json()["zones"][0]["name"] == "R+1"
    ents = c.get(f"/api/zones/{zid}/entities").json()["entities"]
    layers = {e["layer"] for e in ents}
    assert "A" in layers and "B" not in layers


def test_hit(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/hit", json={"x": 5, "y": 0, "tol": 1.0})
    assert r.json()["entity"]["layer"] == "A"
    r2 = c.post("/api/hit", json={"x": 50, "y": 50, "tol": 1.0})
    assert r2.json()["entity"] is None


def test_zone_not_found(tmp_path):
    r = _client(tmp_path).get("/api/zones/nope/entities")
    assert r.status_code == 404
