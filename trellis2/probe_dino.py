from transformers.models.dinov3_vit.modeling_dinov3_vit import DINOv3ViTModel
import inspect
import torch
import torch.nn.functional as F

m = DINOv3ViTModel.from_pretrained(r"I:/Models/dinov3-vitl16-pretrain-lvd1689m").cuda().eval()
print("type(m.model):", type(m.model).__name__)
print("m.model.layer len:", len(m.model.layer))
print("embeddings sig:", inspect.signature(m.embeddings.forward))
print("rope sig:", inspect.signature(m.rope_embeddings.forward))

# replicate trellis2 extract_features with the nested-module fix
img = torch.rand(1, 3, 512, 512).cuda()
with torch.no_grad():
    hidden_states = m.embeddings(img, bool_masked_pos=None)
    position_embeddings = m.rope_embeddings(img)
    for layer_module in m.model.layer:
        hidden_states = layer_module(hidden_states, position_embeddings=position_embeddings)
    out = F.layer_norm(hidden_states, hidden_states.shape[-1:])
print("extract_features OK, shape:", tuple(out.shape))
