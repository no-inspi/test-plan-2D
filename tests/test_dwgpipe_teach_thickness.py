from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def _wall(handle, cls, layer, thickness_m):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=False, block=None, layer=layer,
                   thickness_m=thickness_m)


def test_voile_cloison_same_layer_split_by_thickness():
    exs = [_wall("1", "voile", "MUR", 0.20), _wall("2", "voile", "MUR", 0.18),
           _wall("3", "cloison", "MUR", 0.07), _wall("4", "cloison", "MUR", 0.05)]
    syn = synthesize(exs, [], TAXO)
    voile = [r for r in syn.rules if r.class_name == "voile"][0]
    cloison = [r for r in syn.rules if r.class_name == "cloison"][0]
    assert voile.discriminant == "layer" and voile.patterns == ["MUR"]
    assert cloison.discriminant == "layer" and cloison.patterns == ["MUR"]
    # seuil = milieu entre max cloison (0.07) et min voile (0.18) = 0.125
    assert abs(voile.params["min_thickness_m"] - 0.125) < 1e-6
    assert "voile" not in syn.unresolved and "cloison" not in syn.unresolved


def test_thickness_needed_but_missing_is_unresolved():
    # voile et cloison sur le même calque mais épaisseurs non mesurées (pas de
    # calibration) -> layer seul ne sépare pas -> unresolved explicite
    exs = [_wall("1", "voile", "MUR", None), _wall("2", "cloison", "MUR", None)]
    syn = synthesize(exs, [], TAXO)
    assert "voile" in syn.unresolved and "cloison" in syn.unresolved


def test_thickness_overlap_is_unresolved():
    exs = [_wall("1", "voile", "MUR", 0.08), _wall("2", "voile", "MUR", 0.20),
           _wall("3", "cloison", "MUR", 0.07), _wall("4", "cloison", "MUR", 0.10)]
    # voile min 0.08 <= cloison max 0.10 -> pas de séparation nette -> unresolved
    syn = synthesize(exs, [], TAXO)
    assert "voile" in syn.unresolved and "cloison" in syn.unresolved


def test_thickness_counter_example_invalidates_split():
    exs = [_wall("1", "voile", "MUR", 0.20), _wall("2", "voile", "MUR", 0.18),
           _wall("3", "cloison", "MUR", 0.07), _wall("4", "cloison", "MUR", 0.05)]
    # contre-exemple "pas voile" épais (0.30) tomberait côté voile (>=0.125 seuil)
    counters = [_wall("9", "voile", "MUR", 0.30)]
    syn = synthesize(exs, counters, TAXO)
    assert "voile" in syn.unresolved and "cloison" in syn.unresolved


def test_distinct_layers_do_not_trigger_thickness():
    exs = [_wall("1", "voile", "BETON", 0.20), _wall("2", "cloison", "PLACO", 0.05)]
    syn = synthesize(exs, [], TAXO)
    voile = [r for r in syn.rules if r.class_name == "voile"][0]
    assert voile.patterns == ["BETON"]
    assert "min_thickness_m" not in voile.params
