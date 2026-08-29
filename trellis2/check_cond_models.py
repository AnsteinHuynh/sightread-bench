import sys
import torch

dino_path = r"I:/Models/dinov3-vitl16-pretrain-lvd1689m"
print("loading DINOv3 from", dino_path, flush=True)
from transformers.models.dinov3_vit.modeling_dinov3_vit import DINOv3ViTModel
m = DINOv3ViTModel.from_pretrained(dino_path)
print("DINOv3 OK:", type(m).__name__, "params:", sum(p.numel() for p in m.parameters()) // 1_000_000, "M", flush=True)

print("loading BiRefNet ZhengPeng7 (public hub)...", flush=True)
from transformers import AutoModelForImageSegmentation
b = AutoModelForImageSegmentation.from_pretrained("ZhengPeng7/BiRefNet", trust_remote_code=True)
print("BiRefNet OK:", type(b).__name__, flush=True)
print("BOTH LOAD CLEAN")
