import fitz
import pytest

from detector.extract import extract_gray_paths, is_wall_fill


def test_is_wall_fill():
    assert is_wall_fill((0.5, 0.5, 0.5))
    assert is_wall_fill((0.55, 0.55, 0.55))   # tolerance
    assert not is_wall_fill((0.75, 0.75, 0.75))  # gris clair = autre chose
    assert not is_wall_fill((1.0, 0.0, 0.0))
    assert not is_wall_fill(None)


def test_extrait_seulement_les_remplissages_gris():
    doc = fitz.open()
    page = doc.new_page(width=200, height=200)
    shape = page.new_shape()
    shape.draw_rect(fitz.Rect(10, 10, 60, 14))   # mur gris
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    shape.draw_rect(fitz.Rect(10, 50, 60, 54))   # aplat rouge (zone)
    shape.finish(fill=(1, 0, 0), color=None)
    shape.draw_line(fitz.Point(0, 0), fitz.Point(100, 100))  # trait sans fill
    shape.finish(color=(0, 0, 0))
    shape.commit()

    paths = extract_gray_paths(page)
    assert len(paths) == 1
    xs = [p[0] for p in paths[0]]
    ys = [p[1] for p in paths[0]]
    assert min(xs) == pytest.approx(10) and max(xs) == pytest.approx(60)
    assert min(ys) == pytest.approx(10) and max(ys) == pytest.approx(14)
