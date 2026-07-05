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


def test_teach_voile_cloison_split_by_thickness(tmp_path):
    import ezdxf
    from fastapi.testclient import TestClient
    from dwgpipe.server import create_app
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    # voile : 2 lignes // à 0.2 sur MUR, autour de y=0
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "MUR"})
    msp.add_line((0, 0.2), (10, 0.2), dxfattribs={"layer": "MUR"})
    # cloison : 2 lignes // à 0.08 sur MUR, éloignées (autour de y=50).
    # 0.08 est franchement au-dessus du plancher d'épaisseur de extract_walls
    # (0.05) et sous le seuil voile (0.125) -> classée cloison sans ambiguïté.
    # (0.05 pile tomberait sur la borne basse : rejet par epsilon flottant.)
    msp.add_line((0, 50), (10, 50), dxfattribs={"layer": "MUR"})
    msp.add_line((0, 50.08), (10, 50.08), dxfattribs={"layer": "MUR"})
    doc.saveas(tmp_path / "plan.dxf")
    c = TestClient(create_app(tmp_path))
    zid = c.post("/api/zones", json={"name": "RDC",
                 "bbox": [-1, -1, 100, 100]}).json()["id"]

    def teach(cls, x, y):
        h = c.post("/api/hit", json={"x": x, "y": y, "tol": 0.3}).json()["entity"]
        return c.post("/api/teach", json={"zone_id": zid, "class": cls,
                      "ref": {"file": h["source_file"], "handle": h["handle"]},
                      "kind": "example"}).json()

    teach("voile", 5, 0)      # clic sur la ligne du bas du voile
    body = teach("cloison", 5, 50)  # clic sur la ligne du bas de la cloison
    # après avoir enseigné les deux, ni voile ni cloison ne doit être unresolved
    assert "voile" not in body["unresolved"]
    assert "cloison" not in body["unresolved"]
    assert body["metre"]["voile_ml"] > 0
    assert body["metre"]["cloison_ml"] > 0
