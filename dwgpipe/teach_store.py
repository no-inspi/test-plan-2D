"""Persistance des exemples cliqués et des rulesets versionnés.

.dwgpipe/examples.json   -> source de vérité des clics (exemples + contre-ex)
.dwgpipe/rulesets/<stamp>.json + current.json -> chaque synthèse horodatée.
"""

import json
from pathlib import Path


def _examples_path(dwgpipe_dir):
    return Path(dwgpipe_dir) / "examples.json"


def load_examples(dwgpipe_dir):
    p = _examples_path(dwgpipe_dir)
    if not p.exists():
        return [], []
    raw = json.loads(p.read_text(encoding="utf-8"))
    return raw.get("examples", []), raw.get("counter_examples", [])


def _save_examples(dwgpipe_dir, examples, counters):
    Path(dwgpipe_dir).mkdir(parents=True, exist_ok=True)
    _examples_path(dwgpipe_dir).write_text(
        json.dumps({"examples": examples, "counter_examples": counters},
                   ensure_ascii=False, indent=1))


def _key(ref, cls):
    return (ref["file"], ref["handle"], cls)


def _add(dwgpipe_dir, ref, cls, bucket):
    examples, counters = load_examples(dwgpipe_dir)
    target = examples if bucket == "examples" else counters
    keys = {_key(e["ref"], e["class"]) for e in target}
    if _key(ref, cls) not in keys:
        target.append({"ref": ref, "class": cls})
    _save_examples(dwgpipe_dir, examples, counters)
    return examples, counters


def add_example(dwgpipe_dir, ref, cls):
    return _add(dwgpipe_dir, ref, cls, "examples")


def add_counter_example(dwgpipe_dir, ref, cls):
    return _add(dwgpipe_dir, ref, cls, "counter_examples")


def _ruleset_to_dict(ruleset):
    return {"version": ruleset.version, "project": ruleset.project,
            "rules": [{"class": r.class_name, "discriminant": r.discriminant,
                       "patterns": r.patterns, "params": r.params,
                       "source": r.source} for r in ruleset.rules]}


def write_ruleset(dwgpipe_dir, ruleset, stamp):
    rules_dir = Path(dwgpipe_dir) / "rulesets"
    rules_dir.mkdir(parents=True, exist_ok=True)
    data = json.dumps(_ruleset_to_dict(ruleset), ensure_ascii=False, indent=1)
    stamped = rules_dir / f"{stamp}.json"
    stamped.write_text(data)
    (rules_dir / "current.json").write_text(data)
    return stamped
