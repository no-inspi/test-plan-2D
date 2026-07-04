from dwgpipe.viewer_export import ModelBox, build_page_json, model_to_pixel


def test_model_to_pixel_corners():
    box = ModelBox(0, 0, 10, 5)
    to_px = model_to_pixel(box, width_px=200, height_px=100)
    assert to_px(0, 0) == (0.0, 100.0)      # bas-gauche modele -> bas-gauche image (Y flip)
    assert to_px(10, 5) == (200.0, 0.0)     # haut-droite modele -> haut image
    assert to_px(5, 2.5) == (100.0, 50.0)   # centre


def test_build_page_json_maps_coords():
    box = ModelBox(0, 0, 10, 10)
    walls = [{"id": "w0", "class": "voile",
              "centerline": [[0, 0], [10, 0]], "thickness_m": 0.2,
              "length_m": 10.0, "polygon": [[0, 0], [10, 0], [10, 1], [0, 1]]}]
    markers = [{"id": "m0", "class": "porte", "block_name": "P", "x": 5, "y": 5,
                "rotation": 0, "anonymous": False}]
    page = build_page_json(
        num=0, label="Model", image="model.png",
        width_px=100, height_px=100, box=box, walls=walls, markers=markers,
    )
    assert page["width_pt"] == 100 and page["height_pt"] == 100
    # centerline mappee en pixels (Y flip)
    assert page["walls"][0]["centerline"][0] == [0.0, 100.0]
    assert page["markers"][0]["x"] == 50.0 and page["markers"][0]["y"] == 50.0
    assert page["markers"][0]["class"] == "porte"
