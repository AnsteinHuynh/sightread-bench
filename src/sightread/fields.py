"""Field types and comparators (game-agnostic core).

A pack declares its fields in pack.yaml with one of these types:

  text      - normalized string equality (case/quotes/dashes/whitespace-insensitive)
  number    - numeric equality, both sides must be present
  enum      - lowercase equality against an allowed value set
  multiset  - unordered list equality (e.g. a tile hand); F1 reported separately
  sequence  - ordered list equality (e.g. chronological discard river)
  mapping   - dict equality (e.g. chess square -> piece)
  structure - normalized JSON equality (e.g. {actions: [...], tiles: [...]})

Canonicalization happens pack-side (extractors normalize both GT and model
output into the same vocabulary); the core only compares canonical values.
"""

from __future__ import annotations

import re
from typing import Any

DASH_RE = re.compile(r"[\u2010-\u2015\u00b7\u2022\u30fb]")
STRIP_RE = re.compile(r"[\"'`*_]")


def normalize_text(s: Any) -> str:
    """Case/quote/dash/whitespace-insensitive string normalization."""
    s = STRIP_RE.sub("", str(s or ""))
    s = DASH_RE.sub("-", s)
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"[-\s]+$", "", s).lower()


def text_equal(gt: Any, pred: Any) -> bool:
    g, p = normalize_text(gt), normalize_text(pred)
    return bool(g) and g == p


def multiset_equal(gt: list, pred: list) -> bool:
    if not isinstance(gt, list) or not isinstance(pred, list):
        return False
    return sorted(gt) == sorted(pred)


def sequence_equal(gt: list, pred: list) -> bool:
    if not isinstance(gt, list) or not isinstance(pred, list):
        return False
    return gt == pred


def mapping_equal(gt: dict, pred: dict) -> bool:
    if not isinstance(gt, dict) or not isinstance(pred, dict):
        return False
    return {k: str(v).lower() for k, v in gt.items()} == {k: str(v).lower() for k, v in pred.items()}


def structure_equal(gt: Any, pred: Any) -> bool:
    """JSON-structure equality with order-insensitive lists inside dicts."""

    def norm(v: Any) -> Any:
        if isinstance(v, dict):
            return {k: norm(v[k]) for k in sorted(v)}
        if isinstance(v, list):
            return sorted(norm(x) for x in v)
        if isinstance(v, str):
            return normalize_text(v)
        return v

    return norm(gt) == norm(pred)


def field_equal(field_type: str, gt: Any, pred: Any) -> bool:
    """Dispatch a single-field comparison by the pack's declared type."""
    if field_type == "text":
        return text_equal(gt, pred)
    if field_type == "number":
        return _number_equal(gt, pred)
    if field_type == "enum":
        if gt is None or pred is None:
            return False
        return str(gt).lower() == str(pred).lower()
    if field_type == "multiset":
        return multiset_equal(gt, pred)
    if field_type == "sequence":
        return sequence_equal(gt, pred)
    if field_type == "mapping":
        return mapping_equal(gt, pred)
    if field_type == "structure":
        return structure_equal(gt, pred)
    raise ValueError(f"unknown field type: {field_type}")


def _number_equal(gt: Any, pred: Any) -> bool:
    try:
        return gt is not None and pred is not None and float(gt) == float(pred)
    except (TypeError, ValueError):
        return False


def multiset_f1(gt: list, pred: list) -> float:
    """Token-level F1 between two multisets (closeness metric for hands/boards)."""
    if not isinstance(gt, list):
        gt = []
    if not isinstance(pred, list):
        pred = []
    if not gt and not pred:
        return 1.0
    gm: dict = {}
    for t in gt:
        gm[t] = gm.get(t, 0) + 1
    pm: dict = {}
    for t in pred:
        pm[t] = pm.get(t, 0) + 1
    inter = sum(min(n, pm.get(k, 0)) for k, n in gm.items())
    prec = inter / len(pred) if pred else 0.0
    rec = inter / len(gt) if gt else 0.0
    return (2 * prec * rec) / (prec + rec) if (prec + rec) else 0.0
