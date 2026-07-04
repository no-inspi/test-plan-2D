from dwgpipe.project import (DEFAULT_TAXONOMY, Project, Zone, add_zone,
                             load_project, save_project)


def test_default_project_roundtrip(tmp_path):
    path = tmp_path / "project.json"
    proj = Project(source_dir="dce", zones=[], taxonomy=list(DEFAULT_TAXONOMY))
    save_project(proj, path)
    loaded = load_project(path)
    assert loaded.source_dir == "dce"
    assert loaded.taxonomy == DEFAULT_TAXONOMY
    assert loaded.zones == []


def test_add_zone_assigns_id_and_persists(tmp_path):
    path = tmp_path / "project.json"
    proj = Project(source_dir="dce", zones=[], taxonomy=list(DEFAULT_TAXONOMY))
    save_project(proj, path)
    z = add_zone(path, name="R+1", bbox=[0, 0, 10, 10])
    assert z.name == "R+1"
    assert z.id
    reloaded = load_project(path)
    assert len(reloaded.zones) == 1
    assert reloaded.zones[0].name == "R+1"
    assert reloaded.zones[0].bbox == [0, 0, 10, 10]


def test_add_second_zone_unique_ids(tmp_path):
    path = tmp_path / "project.json"
    save_project(Project("dce", [], list(DEFAULT_TAXONOMY)), path)
    z1 = add_zone(path, "RDC", [0, 0, 1, 1])
    z2 = add_zone(path, "R+1", [0, 0, 1, 1])
    assert z1.id != z2.id
