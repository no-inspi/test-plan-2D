from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def test_same_ref_two_classes_is_conflict():
    exs = [
        Example(ref={"file": "f", "handle": "7"}, class_name="porte",
                is_insert=True, block="P", layer="L"),
        Example(ref={"file": "f", "handle": "7"}, class_name="fenetre",
                is_insert=True, block="P", layer="L"),
    ]
    syn = synthesize(exs, [], TAXO)
    assert len(syn.conflicts) == 1
    c = syn.conflicts[0]
    assert c["ref"] == {"file": "f", "handle": "7"}
    assert sorted(c["classes"]) == ["fenetre", "porte"]
