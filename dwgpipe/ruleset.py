"""Ruleset JSON v0 : mapping classe -> discriminant. Fondation de l'etage 2."""

import fnmatch
import json
from dataclasses import dataclass, field
from pathlib import Path

VALID_DISCRIMINANTS = {"block_name", "layer"}


@dataclass
class Rule:
    class_name: str
    discriminant: str
    patterns: list
    params: dict = field(default_factory=dict)
    source: str = "manual"


@dataclass
class Ruleset:
    version: int
    project: str
    rules: list


def match_pattern(name, patterns):
    """Vrai si `name` matche un des `patterns` (glob, insensible a la casse)."""
    name = name.lower()
    return any(fnmatch.fnmatch(name, p.lower()) for p in patterns)


def rules_for(ruleset, discriminant, class_names=None):
    """Regles filtrees par discriminant (et optionnellement par classe)."""
    out = [r for r in ruleset.rules if r.discriminant == discriminant]
    if class_names is not None:
        out = [r for r in out if r.class_name in class_names]
    return out


def load_ruleset(path):
    """Charge et valide un ruleset JSON."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rules = []
    for r in raw.get("rules", []):
        disc = r["discriminant"]
        if disc not in VALID_DISCRIMINANTS:
            raise ValueError(
                f"discriminant inconnu '{disc}' "
                f"(attendus : {sorted(VALID_DISCRIMINANTS)})"
            )
        rules.append(
            Rule(
                class_name=r["class"],
                discriminant=disc,
                patterns=list(r["patterns"]),
                params=r.get("params", {}),
                source=r.get("source", "manual"),
            )
        )
    return Ruleset(version=int(raw.get("version", 0)),
                   project=raw.get("project", ""), rules=rules)
