"""Mahjong pack extractor.

Faithful Python port of the format-agnostic response parser proven in the
original mahjong vision benchmark (score.mjs, 68 passing unit tests):
line-based section parsing + a fallback pass that recovers fields anywhere
in the text. User's rule: format doesn't matter - does it have the data?

Canonical vocabulary produced here (used by BOTH gt JSONs and model parses):
  tiles     "1m".."9m","1p".."9p","1s".."9s", red fives "0m","0p","0s",
            winds "east/south/west/north", dragons "R","G","W"
  seats     me, right, left, top
  calls     {"actions": ["chi","kan","pon"], "tiles": [distinct canonical tiles]}
"""

from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------- tile tokens

def normalize_tile_token(tok_raw: str) -> str | None:
    t = re.sub(r"\([^)]*\)", "", tok_raw.strip())
    t = re.sub(r"^[\*_`\[(<+]+", "", t)
    t = re.sub(r"[\*_`\])>.,;:!?]+$", "", t)
    if not t:
        return None
    t = re.sub(r"dora$", "", t, flags=re.I)
    t = re.sub(r"^dora[:\s]*", "", t, flags=re.I).strip()  # "1sDora" / "westDora"
    if not t:
        return None
    tl = re.sub(r"[\s_-]+", "", t.lower())
    if re.fullmatch(r"red5[msp]", tl) or re.fullmatch(r"0[msp]", tl):
        return "0" + tl[-1]
    m = re.fullmatch(r"([1-9])([msp])", tl)
    if m:
        return m.group(1) + m.group(2)
    winds = {"east": "east", "easts": "east", "e": "east",
             "south": "south", "souths": "south", "s": "south",
             "west": "west", "wests": "west", "w": "west",
             "north": "north", "norths": "north", "n": "north"}
    if tl in winds:
        return winds[tl]
    m = re.fullmatch(r"(east|south|west|north)wind?s?", tl)
    if m:
        return m.group(1)
    dragons = {"red": "R", "reddragon": "R", "chun": "R", "chunyuan": "R",
               "green": "G", "greendragon": "G", "hatsu": "G",
               "white": "W", "whitedragon": "W", "haku": "W"}
    if tl in dragons:
        return dragons[tl]
    return None


def parse_tiles(s: str | None) -> list[str]:
    """Extract canonical tile tokens from arbitrary text (order preserved)."""
    if not s:
        return []
    s = re.sub(r"[\u2010-\u2015\u2212]", "-", s)
    # pre-merge multiword tile spellings before splitting
    s = re.sub(r"red\s*5\s*([msp])", lambda m: "0" + m.group(1), s, flags=re.I)
    s = re.sub(r"\b([1-9])([msp])\s*\(\s*red[^)]*\)", lambda m: "0" + m.group(2), s, flags=re.I)
    s = re.sub(r"\b([1-9])\s*-\s*(pin|sou|man)\s*\(\s*red[^)]*\)",
               lambda m: "0" + m.group(2)[0], s, flags=re.I)
    s = re.sub(r"\b([1-9])\s*[-\s]\s*(pin|sou|man)\b",
               lambda m: m.group(1) + m.group(2)[0], s, flags=re.I)
    s = re.sub(r"\b([1-9])(pin|sou|man)\b",
               lambda m: m.group(1) + m.group(2)[0], s, flags=re.I)
    s = re.sub(r"\bred\s+([1-9])\s+(pin|sou|man)\b",
               lambda m: "0" + m.group(3)[0], s, flags=re.I)
    s = re.sub(r"(east|south|west|north)\s*wind", lambda m: m.group(1), s, flags=re.I)
    s = re.sub(r"(red|green|white)\s*dragon", lambda m: m.group(1), s, flags=re.I)
    out = []
    for tok in re.split(r"[\s,;/|\uFF5C\u00b7\u2022]+", s):
        n = normalize_tile_token(tok)
        if n:
            out.append(n)
    return out


def first_tile(s: str | None) -> str | None:
    """parse_tiles(s)[0] that returns None instead of raising on no tiles
    (JS port note: arr[0] is undefined in JS, IndexError in Python)."""
    t = parse_tiles(s)
    return t[0] if t else None


WIND_RE = re.compile(r"\b(east|south|west|north)\b", re.I)
WIND_LETTER = {"E": "east", "S": "south", "W": "west", "N": "north"}


def wind_of(line: str) -> str | None:
    m = WIND_RE.search(line)
    if m:
        return m.group(1).lower()
    s = re.search(r"\b([ESWN])\b", line)
    return WIND_LETTER[s.group(1)] if s else None


def points_of(line: str) -> int | None:
    nums = [int(m.group(1).replace(",", "").replace(".", ""))
            for m in re.finditer(r"(\d[\d,\.]*)", line)]
    big = [n for n in nums if 1000 <= n <= 10_000_000]
    return big[0] if big else None


def canonical_call(text: str | None) -> dict:
    t = (text or "").strip()
    actions: set[str] = set()
    if re.search(r"pon|pong", t, re.I):
        actions.add("pon")
    if re.search(r"\bchi{1,2}\b|chow", t, re.I):
        actions.add("chi")
    if re.search(r"kan|kong", t, re.I):
        actions.add("kan")
    if not actions or re.match(r"^none$|^no\b|n/a|nothing", t, re.I):
        return {"actions": [], "tiles": []}
    cleaned = re.sub(r"\b(ponned|pon|pong|chi{1,2}ed|chi{1,2}|chow|kan|kong|called|shown|3|2|4)\b",
                     " ", t, flags=re.I)
    return {"actions": sorted(actions), "tiles": sorted(set(parse_tiles(cleaned)))}


def clean_val(s: Any) -> str:
    s = str(s or "")
    s = re.sub(r"^[\s\-*_`>#:]+", "", s)
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)
    s = re.sub(r"[\s\-*_`]+$", "", s)
    return s.strip()


# ---------------------------------------------------------------- response parsing

SEAT_KEYS = ("me", "right", "left", "top")
SEAT_PAT = {
    "me": re.compile(r"\b(myself|me)\b", re.I),
    "right": re.compile(r"\bright\b", re.I),
    "left": re.compile(r"\bleft\b", re.I),
    "top": re.compile(r"\b(across|top|up)\b", re.I),
}
HEAD_SKIP_RE = re.compile(
    r"tiles?\s*left|round count|dora indicator|room (information|info)|round\s*&?\s*wall|indicator tile", re.I)


def _seat_key_of(line: str) -> str | None:
    if HEAD_SKIP_RE.search(line):
        return None
    head = line[:48].lower()
    if re.search(r"\bmyself\b|(^|\W)me(\W|$)", head):
        return "me"
    if re.search(r"\bright\b", head):
        return "right"
    if re.search(r"\bleft\b", head):
        return "left"
    if re.search(r"\bacross\b|\btop\b|\bup\b", head):
        return "top"
    return None


def parse_response(text: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    lines = (text or "").splitlines()
    section = "seats"
    seat_done: set[str] = set()
    pending_hand = False
    pending_room = False

    for raw in lines:
        line = raw.strip().replace("|", " ")  # markdown tables -> word lines
        if not line or re.fullmatch(r"[\s\-*_:]+", line):
            continue

        # ---- hand (tiles may be on this line or the next)
        if pending_hand:
            if re.search(r"discard|pon|chii|meld|dora|round|room (information|info)", line, re.I):
                pending_hand = False
            else:
                tiles = parse_tiles(line)
                if len(tiles) >= 10:
                    out["hand"] = tiles
                    pending_hand = False
                continue
        if (re.search(r"\bhand\b", line, re.I) and not _seat_key_of(line)
                and not re.search(r"discard|pon|chii|meld|dora|round|room|player|seat|point", line, re.I)):
            tiles = parse_tiles(re.sub(r"^.*?hand\b[\s:]-*", "", line, flags=re.I))
            if len(tiles) >= 10:
                out["hand"] = tiles
            elif len(line.split()) <= 7:
                pending_hand = True  # label-like; tiles follow
            section = "seats"
            continue

        # ---- section headers
        if re.search(r"discard", line, re.I) and not _seat_key_of(line):
            section = "discard"
            continue
        if re.search(r"pon|chii|meld|\bcalls?\b", line, re.I) and not _seat_key_of(line):
            section = "calls"
            continue

        # ---- room info (value may be on same or next line)
        if re.search(r"room (information|info)", line, re.I) and not _seat_key_of(line):
            m = re.search(r":\s*(.+)$", line)
            v = clean_val(m.group(1) if m else re.sub(r"^.*?room (information|info)\b", "", line, flags=re.I))
            if v:
                out["room"] = v
            else:
                pending_room = True
            continue
        if pending_room:
            if _seat_key_of(line) or raw.strip().startswith("#"):
                pending_room = False
            else:
                v = clean_val(line)
                if v:
                    out["room"] = v
                    pending_room = False
                continue

        # ---- dora
        if re.match(r"^[\s\-*_#>]*dora indicator", line, re.I):
            after = re.sub(r"^.*dora indicator[^:]*:\s*", "", line, flags=re.I)
            if after.strip():
                parts = re.split(r"→|->|⇒|dora is", after, flags=re.I)
                ind = first_tile(parts[0])
                if ind is None and parts:
                    ind = wind_of(parts[0])
                val_part = parts[-1] if parts else ""
                val = first_tile(val_part)
                if val is None:
                    val = wind_of(val_part)
                if ind is not None:
                    out.setdefault("dora_indicator", ind)
                if val is not None:
                    out.setdefault("dora_value", val)
            continue
        if re.search(r"dora is", line, re.I):
            parts = re.split(r"dora is", line, flags=re.I)
            val_part = parts[-1]
            val = first_tile(val_part)
            if val is None:
                val = wind_of(val_part)
            head = re.sub(r"^.*?indicator( tile)?[^a-z0-9]*", "", parts[0], flags=re.I) if parts else ""
            ind = first_tile(parts[0] if parts else "")
            if ind is None:
                ind = wind_of(head)
            if val is not None:
                out.setdefault("dora_value", val)
            if ind is not None:
                out.setdefault("dora_indicator", ind)
            continue

        # ---- round info (may be split across lines)
        if re.search(r"tiles?\s*(left|remaining)|in the wall", line, re.I) and not _seat_key_of(line):
            xm = re.search(r"[x×][\s*]*(\d{1,3})", line)
            nums = [int(m.group(1)) for m in re.finditer(r"(\d{1,3})", line)]
            tiles = int(xm.group(1)) if xm else (nums[-1] if nums else None)
            if tiles is not None and (tiles > 130 or re.search(
                    r"not (clearly )?(visible|displayed)|unclear|appears? (full|complete)|can'?t (see|read)", line, re.I)):
                tiles = None
            if tiles is not None and "tiles_left" not in out:
                out["tiles_left"] = tiles
            if "round_wind" not in out:
                w = wind_of(line)
                if w:
                    out["round_wind"] = w
            if "round_num" not in out:
                rn = next((n for n in nums if 1 <= n <= 4 and n != tiles), None)
                if rn is not None:
                    out["round_num"] = rn
            if tiles is not None:
                continue
        if re.search(r"\bround\b", line, re.I) and not re.search(r"room", line, re.I) and not _seat_key_of(line):
            after = re.sub(r"^.*?:\s*", "", line)
            w = wind_of(after) or wind_of(line)
            if w and "round_wind" not in out:
                out["round_wind"] = w
            rest = re.sub(re.escape(w), "", line, count=1, flags=re.I) if w else line
            nums = [int(m.group(1)) for m in re.finditer(r"(\d{1,3})", rest)]
            if "round_num" not in out:
                rn = next((n for n in nums if 1 <= n <= 4), None)
                if rn is not None:
                    out["round_num"] = rn
            continue

        # ---- seat-labelled content (seats / discards / calls by current section)
        key = _seat_key_of(line)
        if not key:
            continue
        after = re.sub(r"^[^:]*:\s*", "", line)

        if section == "seats":
            if key in seat_done:
                continue
            seat_done.add(key)
            out[f"seat_{key}_wind"] = wind_of(after) or wind_of(line)
            out[f"seat_{key}_points"] = points_of(after) or points_of(line)
        elif section == "discard":
            out[f"disc_{key}"] = [] if re.search(
                r"no tile|none|nothing|not shown|empty", after, re.I) else parse_tiles(after)
        elif section == "calls":
            out[f"call_{key}"] = canonical_call(after)

    fallback_fill(text, out)
    return out


# ---------------------------------------------------------------- fallback pass

def fallback_fill(text: str | None, out: dict) -> None:
    """Format-agnostic recovery: find any still-missing field anywhere in the text."""
    if not text:
        return
    flat_lines = [l.replace("|", " ").strip() for l in text.splitlines()]
    flat = text.replace("\n", " ")

    # HAND: the line carrying the most tiles anywhere (real hands are 13-14)
    if "hand" not in out:
        best: list[str] = []
        for l in flat_lines:
            t = parse_tiles(l)
            if len(t) > len(best):
                best = t
        if len(best) >= 11:
            out["hand"] = best

    # SEATS: any mention of the seat; wind + points on that line or the next
    for key in SEAT_KEYS:
        if f"seat_{key}_wind" in out and f"seat_{key}_points" in out:
            continue
        for i, l in enumerate(flat_lines):
            if not SEAT_PAT[key].search(l) or re.search(r"round count|tiles left|wall", l, re.I):
                continue
            nxt = flat_lines[i + 1] if i + 1 < len(flat_lines) else ""
            if f"seat_{key}_wind" not in out:
                w = wind_of(l) or wind_of(nxt)
                if w:
                    out[f"seat_{key}_wind"] = w
            if f"seat_{key}_points" not in out:
                p = points_of(l) or points_of(nxt)
                if p:
                    out[f"seat_{key}_points"] = p
            if f"seat_{key}_wind" in out and f"seat_{key}_points" in out:
                break

    # DORA
    if "dora_value" not in out:
        m = re.search(r"dora\s+is\s+([^.,;\n]+)", flat, re.I)
        if m:
            v = parse_tiles(m.group(1))
            out["dora_value"] = v[0] if v else wind_of(m.group(1))
    if "dora_indicator" not in out:
        m = re.search(r"indicator\b[^→]{0,80}?(?:→|->)", flat, re.I)
        if m:
            v = parse_tiles(m.group(0))
            out["dora_indicator"] = v[0] if v else wind_of(re.sub(r"indicator\b", "", m.group(0), flags=re.I))

    # ROUND + TILES
    if "round_wind" not in out or "round_num" not in out:
        m = (re.search(r"\b(east|south|west|north)\b[^.\n]{0,12}?\bhand?\s*([1-4])\b", flat, re.I)
             or re.search(r"\b(east|south|west|north)\s*[-,]?\s*([1-4])\b", flat, re.I))
        if m:
            out.setdefault("round_wind", m.group(1).lower())
            out.setdefault("round_num", int(m.group(2)))
    if "tiles_left" not in out:
        m = re.search(r"[x×][\s*]*(\d{1,3})\b", flat) or re.search(r"(\d{1,3})\s*tiles\s+(?:left|remaining)", flat, re.I)
        if m:
            out["tiles_left"] = int(m.group(1))

    # ROOM
    if "room" not in out:
        m = re.search(r"friendly\s+match[^|;\u2022\n*]{0,60}", flat, re.I)
        if m:
            out["room"] = clean_val(m.group(0))

    # DISCARDS: seat mentions within the discard region
    if any(f"disc_{k}" not in out for k in ("right", "left", "top")):
        d_idx = next((i for i, l in enumerate(flat_lines) if re.search(r"discard", l, re.I)), -1)
        if d_idx >= 0:
            p_idx = next((i for i, l in enumerate(flat_lines) if i > d_idx and re.search(r"pon|chii|meld", l, re.I)), -1)
            region = flat_lines[d_idx:p_idx if p_idx > d_idx else None]
            for key in ("right", "left", "top"):
                if f"disc_{key}" in out:
                    continue
                line = next((l for l in region if SEAT_PAT[key].search(l) and not re.search(r"hand", l, re.I)), None)
                if line:
                    out[f"disc_{key}"] = [] if re.search(
                        r"no tile|none|nothing|not shown|empty|no tiles", line, re.I) else \
                        parse_tiles(re.sub(r"^[^:]*:\s*", "", line))

    # CALLS: seat mentions within the calls region
    if any(f"call_{k}" not in out for k in SEAT_KEYS):
        p_idx = next((i for i, l in enumerate(flat_lines) if re.search(r"pon|chii|meld", l, re.I)), -1)
        if p_idx >= 0:
            for key in SEAT_KEYS:
                if f"call_{key}" in out:
                    continue
                line = next((l for l in flat_lines[p_idx:] if SEAT_PAT[key].search(l)), None)
                if line:
                    out[f"call_{key}"] = canonical_call(re.sub(r"^[^:]*:\s*", "", line))
        # blanket statement ("None for any player") carries data for every seat
        if any(f"call_{k}" not in out for k in SEAT_KEYS) and re.search(
                r"no (?:pon|chi|chii|melds?|calls?|naki)[^.]{0,40}(?:anyone|any|player|seat|all|table)"
                r"|no one (?:has|made|called)|none (?:for|from|shown|visible)|no melds? (?:on|are)", flat, re.I):
            for key in SEAT_KEYS:
                out.setdefault(f"call_{key}", {"actions": [], "tiles": []})

    # DISCARDS: blanket "no discards yet / rivers are empty" carries data too
    if any(f"disc_{k}" not in out for k in ("right", "left", "top")) and re.search(
            r"no (?:tiles? )?discards?|nothing (?:discarded|in the river)"
            r"|rivers? (?:are|all) empty|discard[^.]{0,40}(?:none|empty)", flat, re.I):
        for key in ("right", "left", "top"):
            out.setdefault(f"disc_{key}", [])


# ---------------------------------------------------------------- ground truth import

def build_ground_truth(answers_md: str) -> dict[str, dict]:
    """Parse the hand-verified answers.md format into per-image GT states
    (same canonical vocabulary as parse_response, so scoring is symmetric)."""
    gt: dict[str, dict] = {}
    cur: dict | None = None
    section = "seats"
    for raw in answers_md.splitlines():
        line = raw.strip()
        if not line:
            continue
        img = re.match(r"^(\S+\.png)$", line)
        if img:
            cur = {}
            gt[img.group(1)] = cur
            section = "seats"
            continue
        if cur is None:
            continue

        if re.match(r"^dora indicator", line, re.I):
            after = re.sub(r"^dora indicator[^:]*:\s*", "", line, flags=re.I)
            parts = re.split(r"→|->|⇒|dora is", after, flags=re.I)
            ind = parse_tiles(parts[0])
            cur["dora_indicator"] = ind[0] if ind else None
            val_part = parts[-1] if parts else ""
            vals = parse_tiles(val_part)
            cur["dora_value"] = vals[0] if vals else wind_of(val_part)
            continue
        if re.match(r"^round count", line, re.I):
            after = re.sub(r"^round count[^:]*:\s*", "", line, flags=re.I)
            w = wind_of(after)
            rest = re.sub(re.escape(w), "", after, count=1, flags=re.I) if w else after
            nums = [int(m.group(1)) for m in re.finditer(r"(\d{1,5})", rest)]
            cur["round_wind"] = w
            cur["round_num"] = nums[0] if nums else None
            tiles = next((n for n in nums if n <= 200 and n != cur["round_num"]),
                         next((n for n in nums if n <= 200), None))
            cur["tiles_left"] = tiles
            continue
        if re.match(r"^room information", line, re.I):
            cur["room"] = re.sub(r'^"+|"+$', "", re.sub(r"^room information[^:]*:\s*", "", line, flags=re.I)).strip()
            continue
        if re.match(r"^hand\s*:", line, re.I):
            cur["hand"] = parse_tiles(re.sub(r"^hand\s*:\s*", "", line, flags=re.I))
            section = "seats"
            continue
        if re.match(r"^discard", line, re.I):
            section = "discard"
            continue
        if re.match(r"^(pon|chii|chi\b)", line, re.I):
            section = "calls"
            continue

        seat = re.match(r"^(me myself|person to the right|person to the left|person to the up|person to the top)", line, re.I)
        if seat:
            s1 = seat.group(1).lower()
            key = "me" if "myself" in s1 else "right" if "right" in s1 else "left" if "left" in s1 else "top"
            if section == "seats":
                if f"seat_{key}_wind" in cur:
                    continue
                cur[f"seat_{key}_wind"] = wind_of(line)
                cur[f"seat_{key}_points"] = points_of(line)
            elif section == "discard":
                after = re.sub(r"^[^:]*:\s*", "", line)
                cur[f"disc_{key}"] = [] if re.search(r"no tile|none|nothing|not shown|empty", after, re.I) else parse_tiles(after)
            else:
                cur[f"call_{key}"] = canonical_call(re.sub(r"^[^:]*:\s*", "", line))
    return gt
