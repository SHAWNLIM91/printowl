"""Fit a frame-level tangle detector, with and without a last-vision-layer LoRA."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F
from safetensors.torch import load_file, save_file

from encode import CACHE, HEIGHT, HERE, WEIGHTS, WIDTH, dataset, encoder, extract, feature_buffer

RANK, SEED = 8, 1228
TARGET = "model.visual.blocks.26.mlp.linear_fc2"
MODEL = "Qwen/Qwen3.5-9B@c202236235762e1c871ad0ccb60c8ee5ba337b9a"
SPLITS = ("train", "validation", "test")


def labels(row):
    # Normalized YOLO boxes, class 3 is spaghetti. Give tiny boxes a nearest cell.
    w, h = WIDTH // 32, HEIGHT // 32
    y = torch.zeros(h, w)
    xx, yy = (torch.arange(w) + .5) / w, (torch.arange(h) + .5) / h
    for cls, x, cy, bw, bh in row["boxes"]:
        if cls == 3:
            rows = (yy - cy).abs() <= bh / 2
            cols = (xx - x).abs() <= bw / 2
            rows[(yy - cy).abs().argmin()] = True
            cols[(xx - x).abs().argmin()] = True
            y[rows[:, None] & cols] = 1
    if y.any().item() != (row["label"] == "spaghetti"):
        raise ValueError("Unexpected label or mapping")
    return y.flatten()


def samples(rows):
    for i, row in enumerate(rows):
        item = load_file(CACHE / (row["sha256"] + ".safetensors"))
        if i == 0:
            h = feature_buffer(item["h"], len(rows))
            z = feature_buffer(item["z"], len(rows))
        h[i], z[i] = item["h"], item["z"]
    return h, z, torch.stack([labels(r) for r in rows])


class Detector(nn.Module):
    def __init__(self, adapt):
        super().__init__()
        self.head = nn.Linear(1152, 1)
        self.adapt = adapt
        if adapt:
            self.lora_A = nn.Linear(4304, RANK, bias=False)
            self.lora_B = nn.Linear(RANK, 1152, bias=False)
            nn.init.zeros_(self.lora_B.weight)

    def forward(self, h, z=None):
        if self.adapt and z is not None:
            h = h + self.lora_B(self.lora_A(z))  # alpha / rank = 1
        # Compress activation outliers. No statistics from other frames are used.
        patches = self.head(torch.asinh(h / 10)).squeeze(-1)
        return patches, patches.topk(2, dim=-1).values.mean(-1)


def confusion(scores, y, cutoff):
    p = scores >= cutoff
    a = y.bool()
    return {"tp": int((p & a).sum()), "fn": int((~p & a).sum()),
            "tn": int((~p & ~a).sum()), "fp": int((p & ~a).sum())}


def choose_cutoff(scores, y):
    # Choose only on validation. Prefer fewer false positives at the same balanced accuracy.
    s = sorted(set(scores.tolist()))
    thresholds = [(a + b) / 2 for a, b in zip([0.] + s, s + [1.])]
    def key(t):
        c = confusion(scores, y, t)
        return (c["tp"] * int((1-y).sum()) + c["tn"] * int(y.sum()), -c["fp"], -abs(.5 - t))
    return max(thresholds, key=key)


def fit(train, validation, adapt):
    torch.manual_seed(SEED)
    model = Detector(adapt)
    params = [{"params": model.head.parameters(), "lr": 0.002}]
    if adapt:
        params.append({"params": [model.lora_A.weight, model.lora_B.weight], "lr": 0.001})
    opt = torch.optim.AdamW(params, weight_decay=0.01)
    h, z, masks = train
    vh, vz, vm = validation
    vy = vm.amax(1)
    pos_weight = ((masks.numel() - masks.sum()) / masks.sum()).clamp(max=25)
    order = torch.Generator().manual_seed(SEED)
    best_loss = float("inf")
    for epoch in range(1, 17):
        for ix in torch.randperm(len(masks), generator=order).split(16):
            opt.zero_grad(set_to_none=True)
            patch, frame = model(h[ix], z[ix])
            seg = F.binary_cross_entropy_with_logits(patch, masks[ix], pos_weight=pos_weight)
            loss = seg + F.binary_cross_entropy_with_logits(frame, masks[ix].amax(1))
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 2.)
            opt.step()
        with torch.no_grad():
            logits = model(vh, vz)[1]
            val_loss = float(F.binary_cross_entropy_with_logits(logits, vy))
            if val_loss < best_loss:
                best_loss = val_loss
                best_epoch = epoch
                best = copy.deepcopy(model)
                scores = logits.sigmoid()
    cutoff = choose_cutoff(scores, vy)
    return best.eval(), {"epoch": best_epoch, "validation_bce": best_loss,
                          "threshold": cutoff, "validation": confusion(scores, vy, cutoff)}


def run():
    data = dataset()
    rows = {s: [x for x in data if x["split"] == s] for s in SPLITS}
    if ([len(rows[s]) for s in SPLITS] != [191, 49, 26] or len(data) != 266
            or any(len({r[k] for r in data}) != 266 for k in ("sha256", "pixel_sha256", "id"))
            or not all(r["source"] == "skz-platform" and not r["synthetic"]
                       and r["training_eligible"] and r["license"] == "CC-BY-SA-4.0"
                       and r["label"] in ("spaghetti", "no_annotated_failure") for r in data)
            or sum(len({r["group"] for r in group}) for group in rows.values()) != len({r["group"] for r in data})):
        raise ValueError("Unexpected dataset or non-disjoint splits")
    train, validation = samples(rows["train"]), samples(rows["validation"])
    results = {}
    for mode in ("head_only", "lora"):
        model, metrics = fit(train, validation, mode == "lora")
        path = HERE / (mode + ".safetensors")
        save_file(model.state_dict(), path, metadata={
            "base": MODEL, "encoder_sha256": WEIGHTS, "projection": TARGET,
            "rank": str(RANK if model.adapt else 0), "scale": "1",
            "threshold": repr(metrics["threshold"]), "classes": "spaghetti vs no_annotated_failure",
        })
        metrics["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        results[mode] = metrics
        print(mode, metrics)
    # Both models and cutoffs have been frozen. Evaluate the test split last.
    h, z, y = samples(rows["test"])
    for mode, metrics in results.items():
        net = Detector(mode == "lora")
        net.load_state_dict(load_file(HERE / (mode + ".safetensors")))
        with torch.no_grad():
            scores = net(h, z)[1].sigmoid()
        metrics["test"] = confusion(scores, y.amax(1), metrics["threshold"])
        metrics["test_scores"] = {r["id"]: float(s) for r, s in zip(rows["test"], scores)}
        print(mode, metrics["test"])
    (HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")


@torch.no_grad()
def predict(data, base, mode="lora"):
    path = HERE / (mode + ".safetensors")
    info = json.loads((HERE / "results.json").read_text())[mode]
    if hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
        raise ValueError("Checkpoint digest mismatch")
    model = Detector(mode == "lora")
    model.load_state_dict(load_file(path))
    h, z = extract(base, data)
    score = float(model(h, z)[1].sigmoid())
    return {"score": score, "threshold": info["threshold"], "spaghetti": score >= info["threshold"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--train", action="store_true")
    action.add_argument("--image", type=Path)
    args = parser.parse_args()
    if args.train:
        run()
    else:
        print(json.dumps(predict(args.image.read_bytes(), encoder())))
