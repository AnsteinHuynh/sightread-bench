"""Pack loading: a pack = pack.yaml + gt/*.json + extract.py + prompt.md + images/.

The pack is the unit of contribution: adding a game to SightRead means adding
a directory, not touching core. See docs/adding-a-game.md.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from .scoring import FieldSpec

REQUIRED_META = ("game", "version", "prompt")


@dataclass
class Pack:
    path: Path
    meta: dict
    specs: list[FieldSpec]
    grounding_traps: list[dict]
    images: list[Path]
    gt: dict[str, dict]                      # image stem -> field values
    module: object                           # pack's extract.py (parse_response, hooks)

    @property
    def name(self) -> str:
        return self.meta["game"]

    def prompt_text(self) -> str:
        return (self.path / self.meta["prompt"]).read_text(encoding="utf-8")

    def gt_for(self, image_stem: str) -> dict | None:
        return self.gt.get(image_stem)


def load_pack(pack_dir: str | Path) -> Pack:
    path = Path(pack_dir).resolve()
    meta_file = path / "pack.yaml"
    if not meta_file.exists():
        raise FileNotFoundError(f"{meta_file} not found - is this a pack directory?")
    meta = yaml.safe_load(meta_file.read_text(encoding="utf-8"))
    for key in REQUIRED_META:
        if key not in meta:
            raise ValueError(f"pack.yaml missing required key: {key}")

    specs = [FieldSpec(
        name=f["name"], type=f["type"],
        f1=bool(f.get("f1", False)), weight=float(f.get("weight", 1.0)),
        values=f.get("values"),
    ) for f in meta["fields"]]
    names = [s.name for s in specs]
    if len(names) != len(set(names)):
        raise ValueError("duplicate field names in pack.yaml")
    traps = meta.get("grounding_traps", [])

    ext_file = path / meta.get("extract", "extract.py")
    if not ext_file.exists():
        raise FileNotFoundError(f"pack extractor not found: {ext_file}")
    spec = importlib.util.spec_from_file_location(f"sightread_pack_{path.name}", ext_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    images = sorted(p for p in (path / "images").glob("*")
                    if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})

    gt: dict[str, dict] = {}
    gt_dir = path / "gt"
    for gtf in sorted(gt_dir.glob("*.json")):
        gt[gtf.stem] = json.loads(gtf.read_text(encoding="utf-8"))

    return Pack(path=path, meta=meta, specs=specs, grounding_traps=traps,
                images=images, gt=gt, module=module)


def check_pack(pack: Pack) -> list[str]:
    """Consistency report: GT completeness, image presence, enum values."""
    problems: list[str] = []
    field_names = {s.name for s in pack.specs}

    if not pack.gt:
        problems.append("gt/: no ground-truth JSON files found")
    for stem, state in pack.gt.items():
        missing = field_names - set(state)
        if missing:
            problems.append(f"gt/{stem}.json missing fields: {sorted(missing)}")
        nulls = sorted(k for k, v in state.items() if v is None)
        if nulls:
            problems.append(f"gt/{stem}.json null fields: {nulls}")

    if not pack.images:
        problems.append("images/: no screenshots found (add them locally; they are "
                        "gitignored - platform screenshots are copyrighted)")
    gt_stems, img_stems = set(pack.gt), {p.stem for p in pack.images}
    for stem in sorted(gt_stems - img_stems):
        problems.append(f"gt/{stem} has no matching image in images/")

    for spec in pack.specs:
        if spec.type == "enum" and spec.values:
            for stem, state in pack.gt.items():
                v = state.get(spec.name)
                if v is not None and str(v).lower() not in {str(x).lower() for x in spec.values}:
                    problems.append(f"gt/{stem}.{spec.name}={v!r} not in enum {spec.values}")
    return problems
