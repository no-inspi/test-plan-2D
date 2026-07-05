from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def _line(handle, cls, layer):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=False, block=None, layer=layer, thickness_m=None)


def _ins(handle, cls, block, layer):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=True, block=block, layer=layer, thickness_m=None)


def test_direct_entities_yield_layer_rule():
    exs = [_line("1", "poteau", "POTEAUX"), _line("2", "poteau", "POTEAUX")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "poteau"][0]
    assert rule.discriminant == "layer"
    assert rule.patterns == ["POTEAUX"]


def test_block_name_fails_descends_to_layer():
    # exemples INSERT de blocs différents SANS préfixe commun mais même calque:
    # block_name donnerait la liste exacte, or on veut généraliser -> descente
    # se produit quand block_name ne couvre pas (blocs anonymes).
    exs = [_ins("1", "porte", "*U12", "PORTES"), _ins("2", "porte", "*U34", "PORTES")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert rule.discriminant == "layer"   # anonymes -> pas de block_name
    assert rule.patterns == ["PORTES"]


def test_layer_counter_example_forces_descent_to_unresolved():
    # un seul calque, mais un contre-exemple sur ce même calque -> layer échoue
    exs = [_line("1", "cloison", "MUR")]
    counters = [_line("9", "cloison", "MUR")]
    syn = synthesize(exs, counters, TAXO)
    assert "cloison" in syn.unresolved
    assert not any(r.class_name == "cloison" for r in syn.rules)
