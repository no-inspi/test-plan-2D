from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def _ex(handle, cls, block, layer="menuiserie"):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=True, block=block, layer=layer, thickness_m=None)


def test_two_inserts_same_block_yields_literal_block_rule():
    exs = [_ex("1", "porte", "PORTE_90"), _ex("2", "porte", "PORTE_90")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert rule.discriminant == "block_name"
    assert rule.patterns == ["PORTE_90"]
    assert rule.source == "learned"
    assert syn.unresolved == []


def test_common_prefix_yields_glob():
    exs = [_ex("1", "porte", "PORTE_90"), _ex("2", "porte", "PORTE_120")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert rule.patterns == ["PORTE_*"]


def test_no_common_prefix_yields_exact_list():
    exs = [_ex("1", "porte", "AAA"), _ex("2", "porte", "BBB")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert sorted(rule.patterns) == ["AAA", "BBB"]


def test_counter_example_forces_exact_list_over_glob():
    exs = [_ex("1", "porte", "PORTE_90"), _ex("2", "porte", "PORTE_120")]
    counters = [_ex("9", "porte", "PORTE_TECH")]  # ne doit pas matcher
    syn = synthesize(exs, counters, TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    # PORTE_* matcherait PORTE_TECH -> repli sur liste exacte
    assert sorted(rule.patterns) == ["PORTE_120", "PORTE_90"]
