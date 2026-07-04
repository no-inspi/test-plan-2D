import ezdxf

from dwgpipe.workspace import Workspace
from tests.test_dwgpipe_xref import _make_main_with_xref, _make_sub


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


# --- Bug 1: fichier cible d'xref chargé deux fois -------------------------

def test_xref_target_not_double_loaded(tmp_path):
    """sub.dxf est référencé par main.dxf ; sa ligne ne doit apparaître
    qu'UNE fois, à la position transformée (pas aussi à l'origine)."""
    _make_sub(tmp_path / "sub.dxf")  # ligne (0,0)-(2,0)
    _make_main_with_xref(tmp_path / "main.dxf", "sub", (10, 5))
    ws = Workspace.load(tmp_path)
    ents = ws.entities_in_bbox((-100, -100, 200, 200))
    lines = [e for e in ents if e["kind"] == "line"]
    assert len(lines) == 1
    pts = lines[0]["points"]
    xs = sorted(round(p[0]) for p in pts)
    ys = [round(p[1]) for p in pts]
    assert xs == [10, 12]
    assert ys == [5, 5]


# --- Bug 2: INSERT/bloc embarqué silencieusement ignoré -------------------

def _make_embedded_block(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("DOOR")
    blk.add_line((0, 0), (2, 0), dxfattribs={"layer": "BLK"})
    doc.modelspace().add_blockref("DOOR", (5, 5))
    doc.saveas(path)


def test_embedded_insert_exploded(tmp_path):
    """La ligne d'un bloc embarqué inséré à (5,5) doit être visible,
    transformée (pas droppée)."""
    _make_embedded_block(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    ents = ws.entities_in_bbox((-100, -100, 200, 200))
    lines = [e for e in ents if e["kind"] == "line"]
    assert len(lines) == 1
    pts = lines[0]["points"]
    xs = sorted(round(p[0]) for p in pts)
    ys = [round(p[1]) for p in pts]
    assert xs == [5, 7]
    assert ys == [5, 5]


# --- Bug 3: entities_in_bbox trop grossier (bbox seulement) ---------------

def _make_diagonal(path):
    doc = ezdxf.new("R2018")
    doc.modelspace().add_line((0, 0), (1000, 1000), dxfattribs={"layer": "DIAG"})
    doc.saveas(path)


def test_bbox_query_is_exact(tmp_path):
    _make_diagonal(tmp_path / "d.dxf")
    ws = Workspace.load(tmp_path)
    # Fenêtre que la bbox de la diagonale recoupe mais que la ligne évite.
    missed = ws.entities_in_bbox((0, 900, 50, 950))
    assert missed == []
    # Fenêtre que la ligne traverse réellement.
    hit = ws.entities_in_bbox((400, 400, 600, 600))
    assert len(hit) == 1


# --- Remontée des xrefs manquants ------------------------------------------

def test_missing_xrefs_surfaced(tmp_path):
    """main.dxf référence un xref fantôme (fichier absent) en plus d'une
    ligne réelle (pour que le chargement n'échoue pas) : le nom du bloc
    fantôme doit apparaître dans ws.missing_xrefs."""
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("ghost")
    blk.block.dxf.flags = 4
    blk.block.dxf.xref_path = "ghost.dxf"
    msp = doc.modelspace()
    msp.add_blockref("ghost", (0, 0))
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    doc.saveas(tmp_path / "main.dxf")

    ws = Workspace.load(tmp_path)
    assert ws.missing_xrefs == ["ghost"]
