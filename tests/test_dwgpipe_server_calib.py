import ezdxf
from fastapi.testclient import TestClient
from dwgpipe.server import create_app


def _make_project(tmp_path, insunits=0):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = insunits
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def test_project_exposes_unit_scale_and_insunits(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=0)))
    body = c.get("/api/project").json()
    assert body["unit_scale"] is None       # INSUNITS=0 -> à calibrer
    assert body["insunits"] == 0


def test_project_prefills_from_insunits(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=4)))
    body = c.get("/api/project").json()
    assert abs(body["unit_scale"] - 0.001) < 1e-9


def test_post_calibration_persists_scale(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=0)))
    r = c.post("/api/calibration", json={"p1": [0, 0], "p2": [900, 0], "real_m": 0.9})
    assert r.status_code == 200
    assert abs(r.json()["unit_scale"] - 0.001) < 1e-9
    assert abs(c.get("/api/project").json()["unit_scale"] - 0.001) < 1e-9


def test_calibration_accepts_explicit_nulls(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=0)))
    # mode calibration : unit_scale explicitement null
    r1 = c.post("/api/calibration",
                json={"p1": [0, 0], "p2": [900, 0], "real_m": 0.9, "unit_scale": None})
    assert r1.status_code == 200
    assert abs(r1.json()["unit_scale"] - 0.001) < 1e-9
    # mode direct : p1/p2/real_m explicitement null
    r2 = c.post("/api/calibration",
                json={"unit_scale": 0.002, "p1": None, "p2": None, "real_m": None})
    assert r2.status_code == 200
    assert r2.json()["unit_scale"] == 0.002


def test_hit_returns_unit(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=6)))
    r = c.post("/api/hit", json={"x": 5, "y": 0, "tol": 1.0})
    ent = r.json()["entity"]
    assert ent["type"] == "entity" and ent["layer"] == "A"


def test_overview_returns_bounds_and_clusters(tmp_path):
    import ezdxf
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    for i in range(30):
        msp.add_line((i, 0), (i, 1), dxfattribs={"layer": "A"})
    for i in range(30):
        msp.add_line((1000 + i, 0), (1000 + i, 1), dxfattribs={"layer": "B"})
    doc.saveas(tmp_path / "plan.dxf")
    from dwgpipe.server import create_app
    from fastapi.testclient import TestClient
    c = TestClient(create_app(tmp_path))
    body = c.get("/api/overview").json()
    assert len(body["robust_bounds"]) == 4
    assert len(body["clusters"]) >= 2
    assert body["clusters"][0]["label"]
