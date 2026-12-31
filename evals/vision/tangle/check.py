"""Confirm the cached low-rank update against an explicit merge, in memory only."""
import torch
from safetensors.torch import load_file

from encode import CACHE, HERE, encoder, extract, dataset
from tune import Detector


@torch.no_grad()
def verify(net, checkpoint=HERE / "lora.safetensors"):
    model = Detector(True)
    model.load_state_dict(load_file(checkpoint))
    layer = net.blocks[26].mlp.linear_fc2
    update = model.lora_B.weight @ model.lora_A.weight
    if not (update.norm().isfinite() and update.norm().item() > 0):
        raise ValueError("Expected a finite, nonzero weight update")
    original = layer.weight.clone()
    try:
        layer.weight.add_(update)
        delta = 0
        for label in ("spaghetti", "no_annotated_failure"):
            item = next(r for r in dataset() if r["label"] == label and r["split"] == "validation")
            cached = load_file(CACHE / (item["sha256"] + ".safetensors"))
            raw = (HERE / "skz" / (item["id"] + ".jpg")).read_bytes()
            h, _ = extract(net, raw)
            x = model(cached["h"], cached["z"])[1]
            y = model(h)[1]
            torch.testing.assert_close(x, y, atol=1e-4, rtol=1e-4)
            delta = max(delta, abs(float(x - y)))
        return {"max_logit_error": delta, "update_norm": float(update.norm())}
    finally:
        layer.weight.copy_(original)


if __name__ == "__main__":
    print(verify(encoder()))
