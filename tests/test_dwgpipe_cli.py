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
    ruleset_path = tmp_path / "rules.json"
    ruleset_path.write_text(json.dumps({
        "version": 0, "project": "T",
        "rules": [
            {"class": "porte", "discriminant": "block_name", "patterns": ["P_*"], "source": "manual"},
            {"class": "voile", "discriminant": "layer", "patterns": ["A-MUR*"],
             "params": {"min_thickness_m": 0.13, "max_thickness_m": 0.60}, "source": "manual"},
        ],
    }))
    main(["extract", str(dxf), "-o", str(out),
          "--ruleset", str(ruleset_path), "--no-png"])
    data = json.loads((out / "walls.json").read_text())
    assert data["pages"][0]["walls"]  # au moins un voile
    classes = {m["class"] for m in data["pages"][0]["markers"]}
    assert "porte" in classes


def test_extract_with_layers_renders_png(tmp_path):
    dxf = tmp_path / "plan.dxf"
    _write_dxf(dxf)
    out = tmp_path / "data"
    ruleset_path = tmp_path / "rules.json"
    ruleset_path.write_text(json.dumps({
        "version": 0, "project": "T",
        "rules": [
            {"class": "porte", "discriminant": "block_name", "patterns": ["P_*"], "source": "manual"},
            {"class": "voile", "discriminant": "layer", "patterns": ["A-MUR*"],
             "params": {"min_thickness_m": 0.13, "max_thickness_m": 0.60}, "source": "manual"},
        ],
    }))
    main(["extract", str(dxf), "-o", str(out), "--ruleset", str(ruleset_path),
          "--layers", "A-MUR-EXT"])
    assert (out / "model.png").is_file()


def test_serve_builds_app(tmp_path, monkeypatch):
    import ezdxf

    from dwgpipe import cli
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    doc.saveas(tmp_path / "plan.dxf")

    captured = {}

    def fake_run(app, host, port):
        captured["host"] = host
        captured["port"] = port
        captured["has_app"] = app is not None

    monkeypatch.setattr(cli.uvicorn, "run", fake_run)
    cli.main(["serve", str(tmp_path), "--port", "8123"])
    assert captured["port"] == 8123
    assert captured["has_app"] is True
