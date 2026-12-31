"""Offline extraction for Qwen3.5-9B's last vision MLP. No network calls."""
import copy
import hashlib
import tempfile
import json
import os
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from safetensors import safe_open
from safetensors.torch import load_file, save_file

HERE = Path(os.environ.get("PRINTOWL_EVAL_DIR", "build/vision-1228")).resolve()
CACHE = HERE / "features"
WEIGHTS = "3ae96b3e89d08cc65a84d0ec2cf0f47ee81e3b18599369ed56e336ccc2c25697"
CONFIG = "d0883072e01861ed0b2d47be3c16c36a8e81c224c7ffaa310c6558fb3f932b05"
SELECTION = "c0f61c0ee20a4d88f16c6c95cda31c547951f7d524cefb9a93bba9617ef5bc4a"
WIDTH, HEIGHT = 448, 256
IDLE = os.environ.get("PRINTOWL_IDLE_TRAINING") == "1"
torch.set_num_threads(1 if IDLE else 5)


def dataset():
    raw = (HERE / "selection.jsonl").read_bytes()
    if hashlib.sha256(raw).hexdigest() != SELECTION:
        raise ValueError("Unexpected evaluation split")
    return list(map(json.loads, raw.splitlines()))


def feature_buffer(tensor, count):
    if not IDLE or count <= 16:
        return tensor.new_empty((count, *tensor.shape))
    # Unlink the work file once mapped. The OS can reclaim its pages and
    # the last process releasing the mapping also releases the storage.
    with tempfile.NamedTemporaryFile(dir=HERE.parent) as tmp:
        result = torch.from_file(tmp.name, shared=True, size=count*tensor.numel(), dtype=tensor.dtype)
        return result.view(count, *tensor.shape)


class _StreamBlock(torch.nn.Module):
    """One immutable block at a time, reusing one FP32 workspace in serial inference."""
    def __init__(self, work, path, index):
        super().__init__()
        self.work = work
        self.path = path
        self.prefix = f"blocks.{index}."

    def forward(self, *args, **kwargs):
        if torch.is_grad_enabled() or self.training:
            raise RuntimeError("The streamed encoder requires serial inference")
        with safe_open(self.path, framework="pt", device="cpu") as source:
            self.work.load_state_dict({k: source.get_tensor(self.prefix+k) for k in self.work.state_dict()},
                                      strict=True)
        return self.work(*args, **kwargs)


def streamed_encoder(cls, cfg, path):
    # The last block remains resident, including its hook and the in-memory
    # LoRA merge used to verify each candidate. Earlier blocks stay frozen.
    depth = cfg.depth
    if depth != 27:
        raise ValueError("Unexpected encoder depth")
    cfg.depth = 1
    try:
        model = cls(cfg)
    finally:
        cfg.depth = depth
    final = model.blocks[0]
    with safe_open(path, framework="pt", device="cpu") as source:
        model.load_state_dict({k: source.get_tensor(k.replace("blocks.0.", f"blocks.{depth-1}."))
                               for k in model.state_dict()}, strict=True)
    work = copy.deepcopy(final)
    model.blocks = torch.nn.ModuleList([_StreamBlock(work, path, i) for i in range(depth-1)] + [final])
    return model.requires_grad_(False).eval()


def encoder():
    from transformers.models.qwen3_5.modeling_qwen3_5 import Qwen3_5VisionConfig, Qwen3_5VisionModel

    config = (HERE / "config.json").read_bytes()
    path = HERE / "vision.safetensors"
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != WEIGHTS:
            raise ValueError("Unexpected encoder weights")
    if hashlib.sha256(config).hexdigest() != CONFIG:
        raise ValueError("Unexpected model configuration")
    cfg = Qwen3_5VisionConfig(**json.loads(config)["vision_config"])
    cfg._attn_implementation = "sdpa"
    if IDLE:
        return streamed_encoder(Qwen3_5VisionModel, cfg, path)
    model = Qwen3_5VisionModel(cfg)
    model.load_state_dict(load_file(path), strict=True)
    return model.requires_grad_(False).eval()


def pixels(data, roi=None):
    with Image.open(BytesIO(data)) as src:
        if roi is not None and (roi[2] > src.width or roi[3] > src.height):
            raise ValueError("Camera region outside the source image")
        region = src.crop(roi) if roi is not None else src
        im = region.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)
        return np.asarray(im)


def extract(model, data):
    return extract_pixels(model, pixels(data))


@torch.no_grad()
def extract_pixels(model, image):
    arr = image.astype(np.float32) / 127.5 - 1
    # Each group has 2 x 2 patches in row-major order. Duplicate the single frame
    # along Qwen's two-frame temporal dimension, before flattening each patch.
    grid = torch.tensor([[1, HEIGHT // 16, WIDTH // 16]])
    x = torch.from_numpy(arr).reshape(HEIGHT // 32, 2, 16, WIDTH // 32, 2, 16, 3)
    x = x.permute(0, 3, 1, 4, 6, 2, 5).unsqueeze(-3)
    x = x.expand(-1, -1, -1, -1, -1, 2, -1, -1).reshape(-1, 3 * 2 * 16 * 16)
    inputs = []
    handle = model.blocks[-1].mlp.linear_fc2.register_forward_pre_hook(
        lambda _, args: inputs.append(args[0])
    )
    try:
        out = model(x, grid_thw=grid)
    finally:
        handle.remove()
    # Pooling is linear, so the last projection's LoRA update commutes with it.
    h = out.last_hidden_state.reshape(-1, 4, 1152).mean(1)
    z = inputs.pop().reshape(-1, 4, 4304).mean(1)
    if not (h.isfinite().all() and z.isfinite().all()):
        raise ValueError("Non-finite features")
    return h, z


if __name__ == "__main__":
    start = time.monotonic()
    net = encoder()
    print("Vision encoder ready", time.monotonic() - start)
    CACHE.mkdir(exist_ok=True)
    for i, item in enumerate(dataset()):
        file = CACHE / (item["sha256"] + ".safetensors")
        if file.exists():
            continue
        data = (HERE / "skz" / (item["id"] + ".jpg")).read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("Image digest mismatch")
        h, z = extract(net, data)
        temp = file.with_suffix(".tmp")
        save_file({"h": h, "z": z}, temp)
        temp.replace(file)
        if i % 20 == 0 or i == 265:
            print(i + 1, round(time.monotonic() - start, 2), h.std().item(), z.std().item())
