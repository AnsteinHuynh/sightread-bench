# TRELLIS.2 low-poly mahjong tile — recommended preset

## Winner: H_512_s12_tx1024

| Setting | Value |
|---|---|
| pipeline_type | `512` (NOT `1024_cascade`) |
| sparse_structure / shape / tex sampler steps | **12** each |
| texture_size | **1024** |
| decimation_target (to_glb, vertex target) | 2500 → ~2.4k faces |
| remesh | False |
| seed | 42 |

Measured (RTX 4090, warm): **27.8 s**, peak VRAM **3.24 GB**, 2405 faces,
1024x1024 baseColor + metallicRoughness. Renders read cleanly at game-camera
distance (see `renders/H_512_s12_tx1024.png`).

## Sweep results (seed 42, reference_tile.png)

| Config | Steps | Tex | Time | Faces | VRAM | Verdict |
|---|---|---|---|---|---|---|
| A_512 | 4 | 512 | 38.3 s* | 2435 | 3.17 GB | engraving washed out |
| B_512 | 8 | 512 | 19.2 s | 2459 | 3.18 GB | blocky texture |
| G_512 | 8 | 1024 | 32.7 s | 2454 | 3.03 GB | still blocky — texture SLat steps are the lever, not output size |
| H_512 | 12 | 1024 | 27.8 s | 2405 | 3.24 GB | **clean — preset** |
| F_1024_cascade | 4 | 512 | 354.4 s | 2481 | 13.54 GB | worst image, 18x cost — cascade eliminated |
(*includes first-use warm-up)

## Key learnings

1. Texture quality is governed by the **texture sampler step count** (needs 12);
   texture_size 512→1024 alone changes nothing visible.
2. Geometry is fine at even 4 steps; 12 costs almost nothing extra.
3. The 1024_cascade pipeline is strictly worse for small props.
4. Pipeline load is ~113 s per process → **batch all tile designs in ONE process**.
   At ~28 s/design, all 34 mahjong tile types ≈ 16 min + load, one command.

## Known limitation of image-to-3D (not fixable by settings)

Single-view input gives a cube-ish shape (no depth info) and the face design
wraps around all sides (back never seen). Fix is architectural, not a knob:
**build the tile mesh in Blender (exact proportions) and use TRELLIS.2
shape-conditioned texturing (`example_texturing.py`) to paint it.** The texture
step findings above (12 steps) transfer directly to the texturing pipeline.

## Environment gotchas (Windows / DSH sandbox)

- Set BEFORE importing trellis2: `ATTN_BACKEND=sdpa`,
  `TRITON_CACHE_DIR` + `TMP`/`TEMP` + `TORCHINDUCTOR_CACHE_DIR` → workspace dir,
  `FLEX_GEMM_AUTOTUNE_CACHE_PATH` → workspace file (flex_gemm needs it at import;
  forgetting it = PermissionError on `~/.flex_gemm`).
- Under DSH workspace-write sandbox, temp-file usage during mesh export is denied
  → run generation with full file access (same false-failure class as the test suite).
- `to_glb(decimation_target=...)` is a VERTEX target: 2500 verts ≈ 5k faces.

## Repro

`trellis2/outputs/sweep/scripts/run_sweep.py` (CONFIGS trimmed to the winner
path) → `python run_sweep.py` in the trellis2 conda env.
Renders: `blender.exe -b -P scripts/render_compare.py`.
