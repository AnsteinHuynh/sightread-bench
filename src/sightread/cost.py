"""Cost engine: token usage -> USD, with promo windows and cache awareness.

Ported from the mahjong benchmark's costOf(); pricing is data, edit freely.
A model entry marked local=True costs $0 (own GPU).
"""

from __future__ import annotations

from datetime import datetime, timezone

PRICING: dict = {
    # USD per 1M tokens
    "deepseek": {
        "regimes": {
            "peak": {  # Mon-Fri 01-04 & 06-10 UTC
                "when": lambda d: d.weekday() < 5 and (1 <= d.hour < 4 or 6 <= d.hour < 10),
                "input": 0.44, "input_cache_hit": 0.014, "output": 1.32,
            },
            "off-peak": {
                "when": lambda d: True,
                "input": 0.22, "input_cache_hit": 0.007, "output": 0.66,
            },
        }
    },
    "glm": {
        "promo_until": "2026-09-10T00:00:00+08:00",  # GLM flash promo window
        "promo": {"input": 0.15, "input_cache_hit": 0.075, "output": 0.50},
        "list": {"input": 0.30, "input_cache_hit": 0.15, "output": 1.00},
    },
    "glm5v": {"input": 1.2, "input_cache_hit": 0.24, "output": 4.0},
    "qwen": {"input": 0.50, "input_cache_hit": 0.10, "output": 3.00},
}


def _deepseek_peak(d: datetime) -> bool:
    return d.weekday() < 5 and (1 <= d.hour < 4 or 6 <= d.hour < 10)


def cost_of(provider: str, usage: dict | None, called_at_iso: str | None,
            local: bool = False) -> dict:
    """Returns {"usd": float|None, "regime": str}."""
    if local:
        return {"usd": 0.0, "regime": "local-gpu"}
    if not usage:
        return {"usd": None, "regime": "no-usage"}
    table = PRICING.get(provider)
    if not table:
        return {"usd": None, "regime": "unpriced"}

    out = usage.get("completion_tokens") or 0
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or \
             usage.get("prompt_cache_hit_tokens") or 0
    total_in = usage.get("prompt_tokens") or 0

    if provider == "deepseek":
        miss = usage.get("prompt_cache_miss_tokens")
        if miss is None:
            miss = max(0, total_in - cached)
        d = _parse_dt(called_at_iso)
        regime = "peak" if _deepseek_peak(d) else "off-peak"
        r = table["regimes"][regime]
        usd = (miss * r["input"] + cached * r["input_cache_hit"] + out * r["output"]) / 1e6
        return {"usd": usd, "regime": regime}

    if provider == "glm":
        promo_end = datetime.fromisoformat(table["promo_until"])
        d = _parse_dt(called_at_iso)
        promo = d < promo_end
        r = table["promo" if promo else "list"]
        usd = ((total_in - cached) * r["input"] + cached * r["input_cache_hit"] + out * r["output"]) / 1e6
        return {"usd": usd, "regime": "promo" if promo else "list"}

    r = table  # flat providers (qwen, glm5v, ...)
    usd = ((total_in - cached) * r["input"] + cached * r["input_cache_hit"] + out * r["output"]) / 1e6
    return {"usd": usd, "regime": "standard"}


def _parse_dt(iso: str | None) -> datetime:
    if not iso:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
