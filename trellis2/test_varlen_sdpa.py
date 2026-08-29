import torch
import torch.nn.functional as F
from trellis2.modules.sparse.attention.sdpa_backend import varlen_sdpa

torch.manual_seed(0)
device = 'cuda'

# ragged case: 5 sequences, unequal lens, cross-attn style q_len != kv_len, kv shorter than padded
q_lens = [7, 1, 33, 5, 16]
kv_lens = [7, 3, 33, 2, 9]
H, Cq, Cv = 4, 64, 48
TQ, TKV = sum(q_lens), sum(kv_lens)
q = torch.randn(TQ, H, Cq, device=device, dtype=torch.bfloat16)
k = torch.randn(TKV, H, Cq, device=device, dtype=torch.bfloat16)
v = torch.randn(TKV, H, Cv, device=device, dtype=torch.bfloat16)

out = varlen_sdpa(q, k, v, q_lens, kv_lens)
assert out.shape == (TQ, H, Cv), out.shape

# reference: plain SDPA per sequence
qs = torch.split(q, q_lens)
ks = torch.split(k, kv_lens)
vs = torch.split(v, kv_lens)
ref = []
for qi, ki, vi in zip(qs, ks, vs):
    o = F.scaled_dot_product_attention(
        qi.transpose(0, 1).float().unsqueeze(0),
        ki.transpose(0, 1).float().unsqueeze(0),
        vi.transpose(0, 1).float().unsqueeze(0),
    )
    ref.append(o.squeeze(0).transpose(0, 1))
ref = torch.cat(ref, dim=0)

diff = (out.float() - ref).abs().max().item()
print("max abs diff vs per-seq reference:", diff)
assert diff < 2e-2, "varlen_sdpa mismatch"
print("VARLEN SDPA CORRECT")
