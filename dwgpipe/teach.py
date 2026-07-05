"""Synthèse déterministe de règles à partir d'exemples cliqués.

Échelle de discriminants du plus riche au plus pauvre (block_name -> layer ->
layer+épaisseur). Une règle candidate n'est retenue que si elle couvre tous
les exemples de sa classe et n'attrape aucun contre-exemple. Sinon descente ;
sinon la classe est déclarée `unresolved` (jamais de devinette silencieuse).
"""

import fnmatch
from dataclasses import dataclass

from .ruleset import Rule

_MIN_PREFIX = 3


@dataclass
class Example:
    ref: dict
    class_name: str
    is_insert: bool
    block: str = None
    layer: str = ""
    thickness_m: float = None


@dataclass
class Synthesis:
    rules: list
    unresolved: list
    conflicts: list


def _common_prefix(values):
    if not values:
        return ""
    s1, s2 = min(values), max(values)
    i = 0
    while i < len(s1) and i < len(s2) and s1[i] == s2[i]:
        i += 1
    return s1[:i]


def _matches_any(value, patterns):
    v = value.lower()
    return any(fnmatch.fnmatch(v, p.lower()) for p in patterns)


def _candidate_patterns(values):
    """Du plus général au plus spécifique : littéral commun, glob de préfixe,
    liste exacte."""
    uniq = sorted(set(values))
    out = []
    if len(uniq) == 1:
        out.append([uniq[0]])
    prefix = _common_prefix(uniq)
    if len(prefix) >= _MIN_PREFIX and len(uniq) > 1:
        out.append([prefix + "*"])
    out.append(uniq)  # liste exacte : dernier recours (n'attrape rien d'autre)
    return out


def _pick(values, counter_values):
    """Premier jeu de patterns couvrant `values` sans attraper un contre-ex."""
    for pats in _candidate_patterns(values):
        if all(_matches_any(v, pats) for v in values) and \
                not any(_matches_any(cv, pats) for cv in counter_values):
            return pats
    return None


def _block_name_rule(cls, exs, counters):
    if not all(e.is_insert and e.block and not e.block.startswith("*") for e in exs):
        return None
    values = [e.block for e in exs]
    cvals = [c.block for c in counters if c.is_insert and c.block]
    pats = _pick(values, cvals)
    if pats is None:
        return None
    return Rule(class_name=cls, discriminant="block_name", patterns=pats,
                params={}, source="learned")


def _layer_rule(cls, exs, counters):
    values = [e.layer for e in exs if e.layer]
    if len(values) != len(exs):
        return None
    cvals = [c.layer for c in counters if c.layer]
    pats = _pick(values, cvals)
    if pats is None:
        return None
    return Rule(class_name=cls, discriminant="layer", patterns=pats,
                params={}, source="learned")


def synthesize(examples, counter_examples, taxonomy):
    # conflits : même ref dans deux classes
    by_ref = {}
    for e in examples:
        key = (e.ref["file"], e.ref["handle"])
        by_ref.setdefault(key, set()).add(e.class_name)
    conflicts = [{"ref": {"file": f, "handle": h}, "classes": sorted(cs)}
                 for (f, h), cs in by_ref.items() if len(cs) > 1]

    rules, unresolved = [], []
    for cls in taxonomy:
        exs = [e for e in examples if e.class_name == cls]
        if not exs:
            continue
        counters = [c for c in counter_examples if c.class_name == cls]
        rule = (_block_name_rule(cls, exs, counters)
                or _layer_rule(cls, exs, counters))
        if rule is None:
            unresolved.append(cls)
            continue
        rules.append(rule)
    return Synthesis(rules=rules, unresolved=unresolved, conflicts=conflicts)
