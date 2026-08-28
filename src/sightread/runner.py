"""Runner: send pack prompts + images to models, stream responses, resume safely.

Lessons baked in from the original benchmark:
  - stream ALWAYS (providers cut idle connections at ~300s; streaming defeats it)
  - resume-safe: skip (label, image, run) triples already OK in calls.jsonl
  - retry once, count failures instead of crashing
  - capture full usage for the cost engine
"""

from __future__ import annotations

import base64
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml


def load_models(models_yaml: str | Path) -> list[dict]:
    cfg = yaml.safe_load(Path(models_yaml).read_text(encoding="utf-8"))
    return cfg["models"]


def _endpoint(base_url: str) -> str:
    b = base_url.rstrip("/")
    return b if b.endswith("/chat/completions") else b + "/chat/completions"


def _image_data_url(image_path: Path) -> str:
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp"}.get(image_path.suffix.lower(), "image/png")
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _call_once(model_cfg: dict, prompt: str, image_path: Path,
               client: httpx.Client) -> dict:
    """One streaming chat/completions call. Returns an unfinished record dict."""
    content_parts: list[str] = []
    usage: dict | None = None
    headers = {"Authorization": f"Bearer {model_cfg.get('api_key', 'none')}"}
    body = {
        "model": model_cfg["model"],
        "max_tokens": model_cfg.get("max_tokens", 16384),
        "stream": True,
        "stream_options": {"include_usage": True},
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": _image_data_url(image_path)}},
            ],
        }],
        **(model_cfg.get("params") or {}),
    }
    t0 = time.monotonic()
    with client.stream("POST", _endpoint(model_cfg["base_url"]), json=body,
                       headers=headers, timeout=model_cfg.get("timeout_s", 900)) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            chunk = json.loads(payload)
            if chunk.get("usage"):
                usage = chunk["usage"]
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                piece = delta.get("content")
                if piece:
                    content_parts.append(piece)
    return {"content": "".join(content_parts), "usage": usage,
            "latency_ms": int((time.monotonic() - t0) * 1000)}


def run_pack(pack, models: list[dict], out_dir: str | Path, runs: int = 3) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    calls_file = out_dir / "calls.jsonl"

    done: set[str] = set()
    if calls_file.exists():
        for line in calls_file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if rec.get("ok"):
                    done.add(f"{rec['model_label']}|{rec['image']}|{rec['run']}")

    prompt = pack.prompt_text()
    total = len(models) * len(pack.images) * runs
    n = 0
    with calls_file.open("a", encoding="utf-8") as fh, httpx.Client() as client:
        for model_cfg in models:
            label = model_cfg["label"]
            for image in pack.images:
                for run in range(1, runs + 1):
                    n += 1
                    key = f"{label}|{image.stem}|{run}"
                    if key in done:
                        print(f"[{n}/{total}] skip (done): {key}")
                        continue
                    rec = {"provider": model_cfg.get("provider", "unknown"),
                           "local": bool(model_cfg.get("local", False)),
                           "model_label": label, "image": image.stem, "run": run}
                    for attempt in (1, 2):
                        rec.update({"ok": False, "attempt": attempt, "content": "",
                                    "usage": None, "called_at_utc":
                                    datetime.now(timezone.utc).isoformat()})
                        try:
                            r = _call_once(model_cfg, prompt, image, client)
                            rec.update(r, ok=bool(r["content"].strip()))
                        except Exception as exc:  # noqa: BLE001 - record, don't crash
                            rec["error"] = f"{type(exc).__name__}: {exc}"[:300]
                        if rec["ok"]:
                            break
                        time.sleep(2)
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    status = "ok" if rec["ok"] else "FAILED"
                    print(f"[{n}/{total}] {status}: {key} "
                          f"({rec.get('latency_ms', 0) / 1000:.0f}s, "
                          f"out={len(rec.get('content') or '')} chars)")
    return calls_file
