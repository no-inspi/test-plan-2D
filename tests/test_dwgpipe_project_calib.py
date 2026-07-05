from dwgpipe.project import Project, save_project, load_project, set_calibration


def test_roundtrip_unit_scale_and_calibration(tmp_path):
    p = tmp_path / "project.json"
    save_project(Project("dce", [], ["voile"], unit_scale=0.001,
                         calibration={"p1": [0, 0], "p2": [900, 0], "real_m": 0.9}),
                 p)
    proj = load_project(p)
    assert proj.unit_scale == 0.001
    assert proj.calibration["real_m"] == 0.9


def test_defaults_none(tmp_path):
    p = tmp_path / "project.json"
    save_project(Project("dce", [], ["voile"]), p)
    proj = load_project(p)
    assert proj.unit_scale is None
    assert proj.calibration is None


def test_set_calibration_computes_scale(tmp_path):
    p = tmp_path / "project.json"
    save_project(Project("dce", [], ["voile"]), p)
    scale = set_calibration(p, p1=[0, 0], p2=[900, 0], real_m=0.9)
    assert abs(scale - 0.001) < 1e-9
    assert abs(load_project(p).unit_scale - 0.001) < 1e-9
