# How to Install TRELLIS.2 on Windows (RTX 4090, CUDA 12.4)

Complete, verified recipe for running [microsoft/TRELLIS.2](https://github.com/microsoft/TRELLIS.2)
natively on Windows — compiled from a successful install on Windows 11 + RTX 4090 24 GB
(2026-02). Everything below was actually executed and verified end-to-end:
`sample.glb` (960k faces, PBR baseColor + metallicRoughness textures) was generated from
`assets/example_image/T.png`.

TRELLIS.2 is Linux-tested only upstream. This guide contains **every patch and workaround**
needed — there are exactly eight, and each one is small. Total effort after reading this:
~1 hour, most of it builds and downloads.

---

## 0. What you need before starting

| Component | Version used / verified | Notes |
|---|---|---|
| Windows | 11 x64 | |
| GPU | RTX 4090 24 GB (`sm_89`, Ada) | `TORCH_CUDA_ARCH_LIST=8.9` below |
| Visual Studio Build Tools 2022 | MSVC 14.44 | C++ workload required |
| CUDA Toolkit | **12.4** (`C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4`) | Must match torch cu124. Machine may have 11.8/12.6/13.0 too — **pin CUDA_HOME explicitly**, PATH default may be a different one |
| Miniconda | any recent | env created below |
| Git | any | with working `sh.exe` (Git for Windows) for submodules |
| Free disk | ~45 GB | 16.3 GB weights + ~7 GB env + builds + outputs |

> **No flash-attn, no xformers, no Triton needed on Windows.** We replace all of them with
> torch's built-in SDPA attention (see §5). This is the single biggest simplification of the
> Windows port.

---

## 1. Lay out the tree

Working root used throughout (adjust to taste, keep the relative layout):

```
<repo>\trellis2\
├── src\                  # clone of microsoft/TRELLIS.2
├── extensions\           # nvdiffrast, nvdiffrec, CuMesh, FlexGEMM
├── weights\              # TRELLIS.2-4B snapshot (16.3 GB)
├── outputs\              # generated assets
├── logs\                 # build/run logs
├── build_extensions.ps1  # §4 of this guide, as a script
└── test_gen.py           # smoke test, §7
```

Clone everything **`--depth 1 --recursive`** — the submodules matter:

```powershell
cd <repo>\trellis2
git clone https://github.com/microsoft/TRELLIS.2.git src
# eigen submodule inside o-voxel is REQUIRED for the o-voxel build
cd src\o-voxel
git submodule update --init --recursive
cd ..\..

mkdir extensions; cd extensions
git clone https://github.com/NVlabs/nvdiffrast.git --depth 1 --recursive
git clone https://github.com/NVlabs/nvdiffrec.git --branch renderutils --depth 1 --recursive
git clone https://github.com/msauty/CuMesh.git --depth 1 --recursive
git clone https://github.com/JumpWalker/FlexGEMM.git --depth 1 --recursive
```

> Repo URLs: verify against `src\setup.sh` — upstream may move. The four extensions are the
> ones `setup.sh` clones on Linux.

---

## 2. Conda environment

```powershell
conda create -n trellis2 python=3.10 -y
```

Install torch first (matching cu124), then the rest of upstream `setup.sh`'s requirements
**minus `xformers` / `flash-attn` / `triton`** (no Windows wheels, not needed — §5):

```powershell
$py = "<miniconda3>\envs\trellis2\python.exe"
& $py -m pip install --retries 10 --timeout 60 torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
& $py -m pip install --retries 10 --timeout 60 -r <requirements transcribed from src/setup.sh, minus xformers/flash-attn/triton>
```

Key pins and why (from hard-won experience):

| Package | Pin | Reason |
|---|---|---|
| `torch` | 2.6.0+cu124 | matches CUDA 12.4; SDPA backend solid |
| `opencv-python-headless` | **<5** (4.14 verified) | OpenCV 5 wheels dropped OpenEXR (`OpenEXR: NO` in `cv2.getBuildInformation()`) → `forest.exr` HDRI fails to load with `!_src.empty()`. 4.14 reads it fine with `OPENCV_IO_ENABLE_OPENEXR=1` set before `import cv2` |
| `einops` | any | required by ZhengPeng7/BiRefNet remote code; missing from upstream setup.sh |
| `transformers` | 5.16.1 works | needs two small source patches (§5.2) |
| `xformers`, `flash-attn`, `triton` | **DO NOT INSTALL** | no Windows wheels; replaced by SDPA |

Network flakiness on big wheels was common — the `--retries 10 --timeout 60` flags fixed
every "no matching distribution" that wasn't a real pin error.

Quick sanity check:

```powershell
& $py -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
# torch 2.6.0+cu124 True NVIDIA GeForce RTX 4090
```

---

## 3. Source patches BEFORE building (three small ones)

These are MSVC strictness / nvcc-parser issues; GCC tolerates all of them upstream.

### 3.1 o-voxel `setup.py` — MSVC compiler flags

Add a Windows branch to the extension build (mirror what CuMesh's own setup.py already
does). In `src\o-voxel\setup.py`:

```python
import platform
IS_WINDOWS = platform.system() == "Windows"
if IS_WINDOWS:
    cxx_flags = ["/O2", "/std:c++17", "/EHsc", "/permissive-", "/Zc:__cplusplus"]
    nvcc_flags = ["-O3", "-std=c++17", "--expt-relaxed-constexpr",
                  "-Xcompiler=/std:c++17", "-Xcompiler=/EHsc", "-Xcompiler=/permissive-",
                  "-Xcompiler=/Zc:__cplusplus", "-allow-unsupported-compiler"]
else:
    ...  # original flags
```

> **Careful: `-std=c++17` (equals sign), NOT `-std:c++17`.** A colon there produces
> `nvcc fatal : Unknown option '-std:c++17'` that is easy to misread. (Yes, this bit me.)

### 3.2 FlexGEMM `sparse_neighbor_map.cu` — nvcc/MSVC can't parse dependent `data_ptr<T>()`

File: `extensions\FlexGEMM\flex_gemm\kernels\cuda\spconv\sparse_neighbor_map.cu`.
Inside a C++20 templated lambda (`[&]<typename T>`-style), calls like
`tensor.data_ptr<T>()` fail with `error: type name is not allowed` — the nvcc EDG frontend
(in MSVC mode) misparses the dependent explicit template argument. Concrete `int64_t` /
`int32_t` versions parse fine; that's the tell.

**Fix: hoist to a local with a plain cast —** `static_cast<T*>(x.data_ptr())` has no
template parse at all. All 4 occurrences in the file (`hashmap_keys`, `valid_key`,
`expanded_keys`, `valid_keys`) follow this pattern:

```cpp
T* expanded_keys_ptr = static_cast<T*>(expanded_keys.data_ptr());  // MSVC/nvcc hoist
...
some_kernel<<<grid, block>>>(..., expanded_keys_ptr, ...);   // pass the pointer, not the call
```

> Hoisting with `expanded_keys.data_ptr<T>()` still fails in the templated-lambda sites —
> use the `static_cast` form everywhere in this file.

### 3.3 o-voxel C++ sources — MSVC narrowing + GCC-only literal suffixes

MSVC errors (C2398) where GCC only warns, on braced init lists narrowing `size_t` →
`int64_t`. Cast explicitly:

- `src\o-voxel\src\io\filter_neighbor.cpp` — `torch::zeros({N, C}, ...)` →
  `torch::zeros({static_cast<int64_t>(N), static_cast<int64_t>(C)}, ...)` (2 sites)
- `src\o-voxel\src\io\filter_parent.cpp` — same pattern for `{N_leaf, C}` (2 sites)
- `src\o-voxel\src\io\svo.cpp` — `torch::from_blob(x.data(), {x.size()}, ...)` →
  `{static_cast<int64_t>(x.size())}` (2 sites)

GCC accepts `1e-6d` / `0.0d` double-literal suffixes (GNU extension); MSVC rejects with
`error C3688: invalid literal suffix 'd'`. In `src\o-voxel\src\convert\flexible_dual_grid.cpp`
(lines ~307, ~337): drop the `d` → `1e-6`, `0.0`.

MSVC stops at the first bad file per package, so expect to iterate patch → rebuild two or
three times for o-voxel. All errors you will hit are in this section.

---

## 4. Building the five extensions

The build needs the **VS dev environment + CUDA 12.4 + three env vars**, all in the same
shell. This is `build_extensions.ps1`, kept verbatim because the incantation is fiddly:

```powershell
$py = "<miniconda3>\envs\trellis2\python.exe"
$devcmd = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\Tools\VsDevCmd.bat'

# Import the VsDevCmd environment into this pwsh session
cmd /c "call `"$devcmd`" -arch=x64 && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { Set-Item -Path "env:$($Matches[1])" -Value $Matches[2] }
}

$env:CUDA_HOME = 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4'
$env:PATH = "$env:CUDA_HOME\bin;$env:PATH"
$env:TORCH_CUDA_ARCH_LIST = '8.9'          # RTX 4090 / Ada
$env:DISTUTILS_USE_SDK = '1'               # REQUIRED: without it torch cpp_extension
                                           # refuses to build ("DISTUTILS_USE_SDK is not set")

& $py -m pip install --no-build-isolation extensions\nvdiffrast
& $py -m pip install --no-build-isolation extensions\nvdiffrec       # branch renderutils -> module nvdiffrec_render
& $py -m pip install --no-build-isolation extensions\CuMesh
& $py -m pip install --no-build-isolation extensions\FlexGEMM       # needs patch 3.2 first
& $py -m pip install --no-build-isolation src\o-voxel               # needs patches 3.1 + 3.3 first
```

Log each build to a file (`*> logs\flexgemm.log`); grep failures with
`Select-String -Path log -Pattern 'error C|error:|FAILED:|nvcc fatal'`.

Verify:

```powershell
& $py -c "import nvdiffrast, nvdiffrec_render, cumesh, flex_gemm, o_voxel; print('ALL OK')"
```

Build notes:
- 1–5 min per package; nvdiffrast, nvdiffrec_render, cumesh build clean with no patches.
- The eigen submodule (`src\o-voxel\third_party\eigen`, §1) is on the o-voxel include path;
  a missing submodule shows up as `Eigen/Dense: no such file`.

---

## 5. Runtime patches — attention backend + transformers 5.16

### 5.1 SDPA instead of flash-attn (the big one)

TRELLIS.2's **sparse** attention (`src\trellis2\modules\sparse\attention\`) supports only
`xformers` / `flash_attn` / `flash_attn_3` upstream, and its `config.py` silently filters
unknown backend names out of `ATTN_BACKEND`, leaving `flash_attn` as the default. Symptom
if unpatched: `ModuleNotFoundError: No module named 'flash_attn'` mid-generation, even with
`ATTN_BACKEND=sdpa` set. Add a real `sdpa` backend:

1. **New file** `src\trellis2\modules\sparse\attention\sdpa_backend.py` — a padded varlen
   SDPA: scatter ragged `[T,H,C]` features into `[N,max_len,H,C]` blocks using
   `repeat_interleave` row/col indices, run `F.scaled_dot_product_attention` with a key
   padding mask, gather valid outputs back. ~60 lines. Verified numerically against a
   per-sequence reference: max diff 7e-3 in bf16.

   ```python
   def varlen_sdpa(q, k, v, q_seqlen, kv_seqlen):
       # q: [TQ,H,Cq], k: [TKV,H,Ck], v: [TKV,H,Cv] -> [TQ,H,Cv]
       device = q.device
       qlens = torch.as_tensor(q_seqlen, device=device, dtype=torch.long)
       kvlens = torch.as_tensor(kv_seqlen, device=device, dtype=torch.long)
       N = qlens.shape[0]; Mq = int(qlens.max()); Mk = int(kvlens.max())
       TQ, TKV = q.shape[0], k.shape[0]
       H, Cq = q.shape[-2], q.shape[-1]; Cv = v.shape[-1]
       q_row = torch.repeat_interleave(torch.arange(N, device=device), qlens)
       kv_row = torch.repeat_interleave(torch.arange(N, device=device), kvlens)
       q_col = torch.arange(TQ, device=device) - (torch.cumsum(qlens, 0) - qlens)[q_row]
       kv_col = torch.arange(TKV, device=device) - (torch.cumsum(kvlens, 0) - kvlens)[kv_row]
       Q = torch.zeros(N, Mq, H, Cq, dtype=q.dtype, device=device)
       K = torch.zeros(N, Mk, H, k.shape[-1], dtype=k.dtype, device=device)
       V = torch.zeros(N, Mk, H, Cv, dtype=v.dtype, device=device)
       Q[q_row, q_col] = q; K[kv_row, kv_col] = k; V[kv_row, kv_col] = v
       key_valid = torch.arange(Mk, device=device)[None, :] < kvlens[:, None]
       out = F.scaled_dot_product_attention(
           Q.transpose(1, 2), K.transpose(1, 2), V.transpose(1, 2),
           attn_mask=key_valid[:, None, None, :])
       out = out.transpose(1, 2).reshape(N, Mq, H, Cv)
       return out[q_row, q_col]
   ```

2. **`full_attn.py`** (same dir): add a branch before the final `else`:
   ```python
   elif config.ATTN == 'sdpa':
       from .sdpa_backend import varlen_sdpa
       if num_all_args == 1:
           q, k, v = qkv.unbind(dim=1)
       elif num_all_args == 2:
           k, v = kv.unbind(dim=1)
       out = varlen_sdpa(q, k, v, q_seqlen, kv_seqlen)
   ```

3. **`windowed_attn.py`** (same dir): three additions —
   - in `calc_window_partition`: `elif config.ATTN == 'sdpa': attn_func_args = {}`
     (otherwise the variable stays unbound → NameError)
   - self-attn fn:
     ```python
     elif config.ATTN == 'sdpa':
         from .sdpa_backend import varlen_sdpa
         q, k, v = qkv_feats.unbind(dim=1)
         out = varlen_sdpa(q, k, v, seq_lens.tolist(), seq_lens.tolist())
     ```
   - cross-attn fn:
     ```python
     elif config.ATTN == 'sdpa':
         from .sdpa_backend import varlen_sdpa
         k, v = kv_feats.unbind(dim=1)
         out = varlen_sdpa(q_feats, k, v, q_seq_lens.tolist(), kv_seq_lens.tolist())
     ```

4. **`config.py`** (same dir, in `__from_env`): add `'sdpa'` to the whitelist:
   `in ['xformers', 'flash_attn', 'flash_attn_3', 'sdpa']`.

Then set **`ATTN_BACKEND=sdpa`** before running. The console prints
`[SPARSE] Conv backend: flex_gemm; Attention backend: sdpa` — check that line; if it says
`flash_attn`, the env var didn't reach the process.

### 5.2 transformers 5.16 vs DINOv3 (two one-liners, two files)

- Top-level `from transformers import DINOv3ViTModel` **no longer exported** → import from
  the submodule. In BOTH `src\trellis2\modules\image_feature_extractor.py` and
  `src\trellis2\trainers\flow_matching\mixins\image_conditioned.py`:
  ```python
  from transformers.models.dinov3_vit.modeling_dinov3_vit import DINOv3ViTModel
  ```
- The ViT layer stack is now nested: the model's children are
  `['embeddings', 'rope_embeddings', 'model', 'norm']` where `.model` is the
  `DINOv3ViTEncoder` holding `.layer`. In `DinoV3FeatureExtractor.extract_features`
  (both files):
  ```python
  for i, layer_module in enumerate(self.model.model.layer):   # was self.model.layer
  ```

Standalone sanity probe before the full run: load the DINOv3 checkpoint, run
embeddings → rope → layers → layernorm on `torch.rand(1,3,512,512).cuda()`; expect output
`(1, 1029, 1024)` (1024 patches + CLS + 4 register tokens, ViT-L width).

---

## 6. Weights and conditioning models

### 6.1 TRELLIS.2-4B weights (16.3 GB)

```powershell
hf download microsoft/TRELLIS.2-4B --local-dir weights
```

Verify ~22 files: `pipeline.json`, `texturing_pipeline.json`, 5 flow DiT safetensors
(~2.4 GB each), VAE enc/dec pairs. The pipeline loads via
`Trellis2ImageTo3DPipeline.from_pretrained(".../weights")`, which checks
`{path}/pipeline.json` first — a local dir just works.

### 6.2 Sparse structure decoder (public, auto-downloads)

`weights\pipeline.json` references
`microsoft/TRELLIS-image-large/ckpts/ss_dec_conv3d_16l8_fp16` — a **file pair**
(`.json` + `.safetensors`) in that repo, NOT a directory (a `--include "dir/*"` fetch gets
0 files). It auto-downloads from the hub on first run, or pre-fetch:

```powershell
hf download microsoft/TRELLIS-image-large "ckpts/ss_dec_conv3d_16l8_fp16.json" "ckpts/ss_dec_conv3d_16l8_fp16.safetensors"
```

### 6.3 Image conditioner: DINOv3 (upstream: GATED Meta repo)

`pipeline.json`'s `image_cond_model` points at `facebook/dinov3-vitl16-pretrain-lvd1689m`
— a **license-gated** HF repo (browser click-through, only the account owner can accept).
Workaround without a gate click: point at a local transformers-format copy:

```json
"image_cond_model": {
    "name": "DinoV3FeatureExtractor",
    "args": { "model_name": "I:/Models/dinov3-vitl16-pretrain-lvd1689m" }
}
```

A local copy needs exactly `config.json` + `model.safetensors` (~1.16 GB, ViT-L).
`preprocessor_config.json` is NOT needed — the extractor class does its own normalization.
Use forward slashes in the JSON path.

Note: `/api/models/<id>` metadata returning 200 does NOT prove gate acceptance; only a
`/resolve/main/<file>` request with the token does.

### 6.4 Background removal: BiRefNet (upstream: gated Bria repo)

`pipeline.json`'s `rembg_model` points at `briaai/RMBG-2.0` — also gated. Swap to the
public repo that upstream's own `BiRefNet.py` defaults to:

```json
"rembg_model": {
    "name": "BiRefNet",
    "args": { "model_name": "ZhengPeng7/BiRefNet" }
}
```

Loads via `AutoModelForImageSegmentation.from_pretrained(..., trust_remote_code=True)`,
needs `einops` (§2), downloads ~1 GB once. Quality is near-identical (RMBG-2.0 *is* a
BiRefNet).

---

## 7. The smoke test

Minimal `test_gen.py` (adapted from upstream `example.py`):

```python
import os
os.environ['ATTN_BACKEND'] = 'sdpa'            # BEFORE importing trellis2
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'   # BEFORE importing cv2
from PIL import Image
from trellis2.pipelines import Trellis2ImageTo3DPipeline

pipeline = Trellis2ImageTo3DPipeline.from_pretrained(
    "<repo>/trellis2/weights")
pipeline.cuda()

image = Image.open("<repo>/trellis2/src/assets/example_image/T.png")
outputs = pipeline.run_multi_image(
    [image],
    seed=0,
    formats=["glb", "neural_video"],
    image_guidance_strength=7.5,
    slat_guidance_strength=7.5,
    texture_guidance_strength=1.0,
    render_video=True,
)
outputs['neural_video'][0].save("outputs/sample.mp4")
outputs['glb'][1].save("outputs/sample.glb")
```

Run:

```powershell
$env:PYTHONPATH = "<repo>\trellis2\src"
& <miniconda3>\envs\trellis2\python.exe test_gen.py
```

Success looks like: rembg mask → DINOv3 features → sparse-structure flow (12 steps) →
shape SLAT flow (512→1024 cascade) → texture SLAT flow → xatlas UV unwrap →
`wrote ...sample.glb`. ~15 min end-to-end on the 4090.

Verify the GLB (trimesh is in the env):

```python
import trimesh
g = trimesh.load("outputs/sample.glb")
m = list(g.geometry.values())[0]
print(len(m.vertices), len(m.faces), m.visual.uv is not None)   # ~761696 ~959145 True
print(type(m.visual.material).__name__)                          # PBRMaterial
print(m.visual.material.baseColorTexture is not None)            # True
print(m.visual.material.metallicRoughnessTexture is not None)    # True
```

---

## 8. Gotchas checklist (each one cost real time)

1. **`DISTUTILS_USE_SDK=1` missing** → torch refuses to build extensions with a confusing
   `UserWarning: ... DISTUTILS_USE_SDK is not set`. Set it in the same shell as the build.
2. **`-std:c++17` vs `-std=c++17`** in nvcc flags → `nvcc fatal: Unknown option`. Equals sign.
3. **CUDA_HOME must point at 12.4** even if other toolkits are installed; PATH alone will
   silently pick the wrong `nvcc` for a torch-cu124 build.
4. **OpenCV 5 has no OpenEXR** → `cv2.error: ... !_src.empty()` on `assets/hdri/forest.exr`.
   Pin `opencv-python-headless<5` AND set `OPENCV_IO_ENABLE_OPENEXR=1` before `import cv2`.
5. **`ATTN_BACKEND=sdpa` silently ignored** before patching the sparse `config.py`
   whitelist — the `[SPARSE] ... Attention backend:` console line is the only honest signal.
6. **HF 403 "gated repo"** for dinov3 / RMBG-2.0 → §6.3/§6.4 swaps.
7. **transformers 5.16 `DINOv3ViTModel`** import + `.model.layer` nesting → §5.2.
8. **Env var ordering**: `ATTN_BACKEND` before importing trellis2, `OPENCV_IO_ENABLE_OPENEXR`
   before importing cv2 — both are read at import time.
9. **pwsh + nested braces in inline `python -c`** breaks — write a real `.py` file instead.
10. **Clones/builds under the DSH sandbox**: Git-for-Windows `sh.exe` subprocess
    (CreateFileMapping) can be denied under restricted tokens — run with full file access.
11. **`hf download` include filters**: they match exact repo paths — `ckpts/ss_dec...fp16` is
    a file pair, not a directory; `--include "dir/*"` fetches 0 files silently.

## 9. Patch manifest (for re-applying after a re-clone)

| # | File | Change |
|---|---|---|
| 1 | `src\o-voxel\setup.py` | Windows MSVC/nvcc flag branch (§3.1) |
| 2 | `extensions\FlexGEMM\...\sparse_neighbor_map.cu` | 4× `data_ptr<T>()` → `static_cast<T*>(x.data_ptr())` locals (§3.2) |
| 3 | `src\o-voxel\src\io\filter_neighbor.cpp`, `filter_parent.cpp`, `svo.cpp` | 6× `static_cast<int64_t>` in braced sizes (§3.3) |
| 4 | `src\o-voxel\src\convert\flexible_dual_grid.cpp` | drop `d` literal suffixes, 2 sites (§3.3) |
| 5 | `src\trellis2\modules\sparse\attention\sdpa_backend.py` | NEW file (§5.1) |
| 6 | `...\attention\full_attn.py`, `windowed_attn.py` | add `sdpa` branches (§5.1) |
| 7 | `...\sparse\config.py` | `'sdpa'` in backend whitelist (§5.1) |
| 8 | `modules\image_feature_extractor.py`, `trainers\...\image_conditioned.py` | DINOv3 import path + `.model.layer` (§5.2) |
| 9 | `weights\pipeline.json` | local DINOv3 path + ZhengPeng7/BiRefNet (§6) |

Everything else — env, weights, run command — is stock.
