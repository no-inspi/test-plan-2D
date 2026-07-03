import fitz

from detector.doors import iter_subpaths


def test_decoupe_deux_souschemins():
    # un tracé qui saute (deux polylignes disjointes) doit donner 2 sous-chemins
    doc = fitz.open()
    page = doc.new_page(width=200, height=200)
    shape = page.new_shape()
    shape.draw_polyline([(10, 10), (20, 10), (20, 20), (10, 20)])
    shape.draw_polyline([(50, 50), (60, 50), (60, 60), (50, 60)])
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()

    subs = list(iter_subpaths(page))
    assert len(subs) == 2
    assert all(len(s) >= 4 for s in subs)
    xs = [p[0] for p in subs[0]]
    assert min(xs) == 10 and max(xs) == 20


def test_ignore_souschemins_trop_courts():
    doc = fitz.open()
    page = doc.new_page(width=100, height=100)
    shape = page.new_shape()
    shape.draw_line((0, 0), (10, 10))  # 2 points seulement
    shape.finish(color=(0, 0, 0))
    shape.commit()
    assert list(iter_subpaths(page)) == []
