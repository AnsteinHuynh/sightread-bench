# TRELLIS.2 generation: mahjong red-dragon tile from PIL reference image.
# API per src\example.py (this checkout has pipeline.run, not run_multi_image).
import os
os.environ['ATTN_BACKEND'] = 'sdpa'            # BEFORE importing trellis2
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'   # BEFORE importing cv2
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
# DSH sandbox denies writes to ~\.flex_gemm -> keep autotune cache in the workspace
os.environ["FLEX_GEMM_AUTOTUNE_CACHE_PATH"] = (
    r"<repo>\trellis2\flex_gemm_autotune_cache.json")
os.environ["TRITON_CACHE_DIR"] = (
    r"<repo>\trellis2\triton_cache")
from PIL import Image
from trellis2.pipelines import Trellis2ImageTo3DPipeline
import o_voxel

OUT = r"<repo>\trellis2\outputs"

pipeline = Trellis2ImageTo3DPipeline.from_pretrained(
    "<repo>/trellis2/weights")
pipeline.cuda()
# transformers 5.x loads ZhengPeng7/BiRefNet weights as fp16 (auto torch_dtype);
# rembg feeds fp32 -> "Input type (float) and bias type (Half)" crash. Force fp32.
pipeline.rembg_model.model.float()

image = Image.open(os.path.join(OUT, "ref_red_dragon.png")).convert("RGB")
mesh = pipeline.run(image, seed=0)[0]

glb = o_voxel.postprocess.to_glb(
    vertices=mesh.vertices,
    faces=mesh.faces,
    attr_volume=mesh.attrs,
    coords=mesh.coords,
    attr_layout=mesh.layout,
    voxel_size=mesh.voxel_size,
    aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
    decimation_target=1000000,
    texture_size=4096,
    remesh=True,
    remesh_band=1,
    remesh_project=0,
    verbose=True,
)
glb_path = os.path.join(OUT, "mahjong_red_dragon.glb")
glb.export(glb_path, extension_webp=True)
print("WROTE", glb_path)

# verify immediately
import trimesh
g = trimesh.load(glb_path)
m = list(g.geometry.values())[0]
mat = m.visual.material
print("vertices", len(m.vertices), "faces", len(m.faces))
print("uv", m.visual.uv is not None)
print("material", type(mat).__name__)
print("baseColor", mat.baseColorTexture is not None)
print("metallicRoughness", getattr(mat, 'metallicRoughnessTexture', None) is not None)
