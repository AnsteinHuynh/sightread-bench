"""Scoring engine: compare parsed model states to ground truth per pack fields."""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from typing import Any

from .fields import field_equal, multiset_f1


@dataclass
class FieldSpec:
    name: str
    type: str
    f1: bool = False          # report multiset/component F1 for this field
    weight: float = 1.0       # optional weighting inside state accuracy
    values: list | None = None  # enum constraint (documentation + validation)


@dataclass
class CallScore:
    ok: bool
    scores: dict[str, int] = dc_field(default_factory=dict)
    correct: int = 0
    total: int = 0
    f1s: dict[str, float] = dc_field(default_factory=dict)
    issues: list[str] = dc_field(default_factory=list)
    grounding_flags: list[str] = dc_field(default_factory=list)  # decoy echoes etc.


def score_call(specs: list[FieldSpec], gt: dict[str, Any], parsed: dict[str, Any],
               grounding_traps: list[dict] | None = None) -> CallScore:
    """Score one parsed response against one ground-truth state.

    grounding_traps: [{"field": "hand", "canonical": [...], "flag": "copied_example_hand"}]
    A parsed field exactly matching a trap means the model echoed the prompt's
    example instead of reading the image - the flagship SightRead grounding signal.
    """
    if not parsed:
        return CallScore(ok=False, issues=["parse-failed-or-empty"])

    cs = CallScore(ok=True)
    for spec in specs:
        g, p = gt.get(spec.name), parsed.get(spec.name)
        eq = p is not None and field_equal(spec.type, g, p)
        cs.scores[spec.name] = 1 if eq else 0
        cs.correct += 1 if eq else 0
        cs.total += 1
        if spec.f1:
            cs.f1s[spec.name] = multiset_f1(g if isinstance(g, list) else [],
                                            p if isinstance(p, list) else [])
        if p is None:
            cs.issues.append(f"missing:{spec.name}")

    for trap in grounding_traps or []:
        val = parsed.get(trap["field"])
        ftype = next((s.type for s in specs if s.name == trap["field"]), "multiset")
        if val is not None and field_equal(ftype, trap["canonical"], val):
            cs.grounding_flags.append(trap.get("flag", "grounding_trap"))
    return cs


def state_accuracy(cs: CallScore) -> float:
    return cs.correct / cs.total if cs.total else 0.0
