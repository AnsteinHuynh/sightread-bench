"""Smoke-test TRELLIS.2 image-to-3D on Windows with local weights.

Adapted from the repo's example.py: local weights dir, ATTN_BACKEND=sdpa
(no flash-attn/xformers needed), output to trellis2/outputs.

Usage (from repo root):
  <miniconda3>/envs/trellis2/python.exe trellis2/test_gen.py [--image PATH]
"""

import os
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"  # saves GPU mem
os.environ["ATTN_BACKEND"] = "sdpa"          # torch built-in attention - Windows-safe

import sys
import argparse
from pathlib import Path

import cv2
import imageio
import torch
from PIL import Image

HERE = Path(__file__).resolve().parent          # .../trellis2
SRC = HERE / "src"
sys.path.insert(0, str(SRC))

from trellis2.pipelines import Trellis2ImageTo3DPipeline  # noqa: E402
from trellis2.utils import render_utils                    # noqa: E402
from trellis2.renderers import EnvMap                      # noqa: E402
import o_voxel                                             # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default=str(SRC / "assets" / "example_image" / "T.png"))
    ap.add_argument("--weights", default=str(HERE / "weights"))
    ap.add_argument("--out", default=str(HERE / "outputs"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print(f"torch {torch.__version__} | cuda available: {torch.cuda.is_available()}")
    print(f"device: {torch.cuda.get_device_name(0)}")

    # 1. Environment map for PBR visualization
    envmap = EnvMap(torch.tensor(
        cv2.cvtColor(cv2.imread(str(SRC / 'assets' / 'hdri' / 'forest.exr'),
                                  cv2.IMREAD_UNCHANGED), cv2.COLOR_BGR2RGB),
        dtype=torch.float32, device='cuda'
    ))

    # 2. Pipeline from LOCAL weights (no second download)
    print(f"loading weights from {args.weights} ...")
    pipeline = Trellis2ImageTo3DPipeline.from_pretrained(args.weights)
    pipeline.cuda()

    # 3. Generate
    image = Image.open(args.image)
    print(f"generating from {args.image} ...")
    mesh = pipeline.run(image)[0]
    mesh.simplify(16777216)  # nvdiffrast limit
    print(f"mesh: {len(mesh.vertices)} verts, {len(mesh.faces)} faces")

    # 4. PBR turntable video
    video = render_utils.make_pbr_vis_frames(render_utils.render_video(mesh, envmap=envmap))
    mp4 = out / "sample.mp4"
    imageio.mimsave(mp4, video, fps=15)
    print(f"wrote {mp4}")

    # 5. GLB with PBR textures
    glb = o_voxel.postprocess.to_glb(
        vertices=mesh.vertices,
        faces=mesh.faces,
        attr_volume=mesh.attrs,
        coords=mesh.coords,
        attr_layout=mesh.layout,
        voxel_size=mesh.voxel_size,
        aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
        decimation_target=1_000_000,
        texture_size=4096,
        remesh=True,
        remesh_band=1,
        remesh_project=0,
        verbose=True,
    )
    glb_path = out / "sample.glb"
    glb.export(str(glb_path), extension_webp=True)
    print(f"wrote {glb_path}")
    print("SMOKE TEST COMPLETE")


if __name__ == "__main__":
    main()
