"""TRELLIS.2 low-poly mahjong tile quality sweep.

Loads the pipeline ONCE, then runs a tight grid of configs sequentially.
For each: wall time, peak VRAM, face count, texture size -> results.json.
All configs use seed=42 and the same reference image.
"""
import os, sys, json, time

os.environ['ATTN_BACKEND'] = 'sdpa'            # BEFORE importing trellis2
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'   # BEFORE importing cv2
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

ROOT = r"<repo>\trellis2"
# keep triton + tempfile inside the workspace (sandbox denies ~/.triton and job temp dirs)
_local_tmp = os.path.join(ROOT, "outputs", "sweep", "tmp")
os.makedirs(_local_tmp, exist_ok=True)
os.environ["TRITON_CACHE_DIR"] = _local_tmp
os.environ["TMP"] = _local_tmp
os.environ["TEMP"] = _local_tmp
os.environ["TORCHINDUCTOR_CACHE_DIR"] = _local_tmp
os.environ["FLEX_GEMM_AUTOTUNE_CACHE_PATH"] = os.path.join(
    ROOT, "outputs", "sweep", "flexgemm_autotune_cache.json")
sys.path.insert(0, os.path.join(ROOT, "src"))
OUT = os.path.join(ROOT, "outputs", "sweep")

import torch
from PIL import Image
from trellis2.pipelines import Trellis2ImageTo3DPipeline
import o_voxel

SEED = 42
DECIMATION = 2500          # to_glb decimation_target is a VERTEX target -> ~5k faces
IMAGE_PATH = os.path.join(OUT, "reference_tile.png")

def sp(steps, **kw):
    """sampler param override dict: defaults from pipeline.json, steps overridden"""
    d = {"steps": steps}
    d.update(kw)
    return d

# name -> config. sampler params default to pipeline.json values except where given.
CONFIGS = [
    {
        "name": "G_512_s8_tx1024",
        "pipeline_type": "512",
        "ss": sp(8), "shape": sp(8), "tex": sp(8),
        "texture_size": 1024, "remesh": False,
    },
    {
        "name": "H_512_s12_tx1024",
        "pipeline_type": "512",
        "ss": sp(12), "shape": sp(12), "tex": sp(12),
        "texture_size": 1024, "remesh": False,
    },
]

def main():
    image = Image.open(IMAGE_PATH)
    print("loading pipeline ...", flush=True)
    t0 = time.time()
    pipeline = Trellis2ImageTo3DPipeline.from_pretrained(os.path.join(ROOT, "weights"))
    pipeline.cuda()
    print(f"pipeline loaded in {time.time()-t0:.1f}s", flush=True)

    results = []
    for cfg in CONFIGS:
        name = cfg["name"]
        print(f"\n===== {name} =====", flush=True)
        torch.cuda.reset_peak_memory_stats()
        t0 = time.time()
        try:
            meshes = pipeline.run(
                image,
                seed=SEED,
                sparse_structure_sampler_params=cfg["ss"],
                shape_slat_sampler_params=cfg["shape"],
                tex_slat_sampler_params=cfg["tex"],
                pipeline_type=cfg["pipeline_type"],
                max_num_tokens=cfg.get("max_num_tokens", 49152),
            )
            mesh = meshes[0]
            glb = o_voxel.postprocess.to_glb(
                vertices=mesh.vertices,
                faces=mesh.faces,
                attr_volume=mesh.attrs,
                coords=mesh.coords,
                attr_layout=mesh.layout,
                voxel_size=mesh.voxel_size,
                aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
                decimation_target=DECIMATION,
                texture_size=cfg["texture_size"],
                remesh=cfg["remesh"],
                verbose=True,
            )
            glb_path = os.path.join(OUT, f"{name}.glb")
            glb.export(glb_path, extension_webp=True)
            dt = time.time() - t0
            vram_gb = torch.cuda.max_memory_allocated() / 1e9
            n_faces = len(glb.faces)
            base_tex = glb.visual.material.baseColorTexture.size \
                if glb.visual.material.baseColorTexture is not None else None
            mr = glb.visual.material.metallicRoughnessTexture is not None
            rec = dict(cfg, seconds=round(dt, 1), peak_vram_gb=round(vram_gb, 2),
                       faces=n_faces, verts=len(glb.vertices),
                       base_color_tex=base_tex, mr_tex=mr, glb=glb_path)
            print(f"RESULT {name}: {dt:.1f}s, {n_faces} faces, tex {base_tex}", flush=True)
        except Exception as e:
            import traceback; traceback.print_exc()
            rec = dict(cfg, error=str(e)[:500])
            print(f"FAILED {name}: {e}", flush=True)
        results.append(rec)
        with open(os.path.join(OUT, "results.json"), "w") as f:
            json.dump(results, f, indent=2)
    print("\nsweep done", flush=True)

if __name__ == "__main__":
    main()
