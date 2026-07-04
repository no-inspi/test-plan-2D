import json

import pytest

from dwgpipe.ruleset import load_ruleset, match_pattern, rules_for


def test_match_pattern_glob():
    assert match_pattern("P_ENTREE", ["P_*"])
    assert match_pattern("A-MUR-EXT", ["A-MUR-*"])
    assert not match_pattern("FENETRE_1", ["P_*"])


def test_match_pattern_is_case_insensitive():
    assert match_pattern("p_entree", ["P_*"])


def test_load_and_filter(tmp_path):
    data = {
        "version": 0,
        "project": "T",
        "rules": [
            {"class": "porte", "discriminant": "block_name", "patterns": ["P_*"], "source": "manual"},
            {"class": "voile", "discriminant": "layer", "patterns": ["A-MUR-*"],
             "params": {"min_thickness_m": 0.13}, "source": "manual"},
        ],
    }
    path = tmp_path / "r.json"
    path.write_text(json.dumps(data))
    rs = load_ruleset(path)
    assert rs.version == 0
    assert len(rs.rules) == 2
    block_rules = rules_for(rs, "block_name")
    assert len(block_rules) == 1
    assert block_rules[0].class_name == "porte"
    voile = rules_for(rs, "layer", class_names=["voile"])[0]
    assert voile.params["min_thickness_m"] == 0.13


def test_load_rejects_unknown_discriminant(tmp_path):
    data = {"version": 0, "project": "T",
            "rules": [{"class": "x", "discriminant": "color", "patterns": ["1"], "source": "manual"}]}
    path = tmp_path / "r.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="discriminant"):
        load_ruleset(path)
