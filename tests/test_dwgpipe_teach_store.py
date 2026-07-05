from dwgpipe.teach_store import (load_examples, add_example, add_counter_example,
                                 write_ruleset)
from dwgpipe.ruleset import Ruleset, Rule


def test_add_and_load_examples(tmp_path):
    d = tmp_path / ".dwgpipe"
    add_example(d, {"file": "f", "handle": "1"}, "porte")
    add_example(d, {"file": "f", "handle": "2"}, "porte")
    add_counter_example(d, {"file": "f", "handle": "3"}, "porte")
    ex, counters = load_examples(d)
    assert len(ex) == 2 and len(counters) == 1
    assert ex[0]["class"] == "porte"


def test_write_ruleset_creates_timestamped_and_current(tmp_path):
    d = tmp_path / ".dwgpipe"
    rs = Ruleset(0, "p", [Rule("porte", "layer", ["PORTES"], {}, "learned")])
    path = write_ruleset(d, rs, stamp="2026-07-05T10-00-00")
    assert path.exists()
    assert path.name == "2026-07-05T10-00-00.json"
    current = d / "rulesets" / "current.json"
    assert current.exists()
    import json
    assert json.loads(current.read_text())["rules"][0]["class"] == "porte"


def test_duplicate_example_not_added_twice(tmp_path):
    d = tmp_path / ".dwgpipe"
    add_example(d, {"file": "f", "handle": "1"}, "porte")
    add_example(d, {"file": "f", "handle": "1"}, "porte")
    ex, _ = load_examples(d)
    assert len(ex) == 1
