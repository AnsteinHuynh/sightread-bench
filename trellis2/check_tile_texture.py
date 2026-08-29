# Inspect the generated GLB texture: how much red paint ended up on the tile?
import numpy as np
import trimesh
from PIL import Image

g = trimesh.load(r"<repo>\trellis2\outputs\mahjong_red_dragon.glb")
m = list(g.geometry.values())[0]
mat = m.visual.material
img = mat.baseColorTexture
if hasattr(img, "read"):
    img = Image.open(img)
tex = np.asarray(img.convert("RGB")).astype(np.float32) / 255.0
r, gg, b = tex[..., 0], tex[..., 1], tex[..., 2]
red = (r > 0.30) & (r > 1.5 * gg) & (r > 1.5 * b)
ivory = (r > 0.65) & (gg > 0.6) & (r >= b)
print("texture shape", tex.shape)
print("red frac %.4f  ivory frac %.4f  mean %.3f" % (red.mean(), ivory.mean(), tex.mean()))
ys, xs = np.where(red)
if len(xs):
    print("red bbox x[%d,%d] y[%d,%d]" % (xs.min(), xs.max(), ys.min(), ys.max()))
mr = np.asarray(Image.open(mat.metallicRoughnessTexture.file).convert("RGB"))
print("mr texture", mr.shape)
