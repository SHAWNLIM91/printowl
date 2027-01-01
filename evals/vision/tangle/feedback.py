"""Offline comparison of a frozen baseline, public replay and reviewed examples."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import torch
from safetensors.torch import load_file, save_file
from torch.nn import functional as F

from check import verify
from encode import HERE, dataset, encoder, extract_pixels, pixels, feature_buffer
from prepare import prepare
from reviews import LABELS, FileReview, load_reviews, positive_replay, training_weights
from tune import Detector, MODEL, TARGET, SEED, confusion, samples


EPOCHS = 3
LR = 0.00002
REVIEW_WEIGHT = 0.25
ANCHOR_WEIGHT = 0.05
IDLE_TRAINING = os.environ.get("PRINTOWL_IDLE_TRAINING") == "1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def features(net, cases):
    # Avoid holding both a full set of single-frame tensors and a stacked copy.
    for index, case in enumerate(cases):
        frame, projection = extract_pixels(net, pixels(case.data, case.roi))
        if index == 0:
            h = feature_buffer(frame, len(cases))
            z = feature_buffer(projection, len(cases))
        h[index], z[index] = frame, projection
    return h, z, torch.tensor([LABELS.index(r.label) for r in cases]).float()


def check_inputs(cases, rows):
    # Match decoded, resized pixels too. Two screenshots may wrap the same frame.
    seen = set()
    for r in cases:
        key = hashlib.sha256(pixels(r.data, r.roi)).digest()
        if key in seen:
            raise ValueError("Repeated camera input")
        seen.add(key)
    for row in rows:
        image = (HERE / "skz" / (row["id"] + ".jpg")).read_bytes()
        if hashlib.sha256(pixels(image)).digest() in seen:
            raise ValueError("A reviewed frame also occurs in public data")


def continue_fit(start, public, reviewed=None, *, anchored=False):
    """Rehearse public boxes and labels. A review supervises only its whole frame."""
    model = copy.deepcopy(start).train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
    h, z, masks = public
    pos = ((masks.numel() - masks.sum()) / masks.sum()).clamp(max=25)
    if anchored:
        with torch.no_grad():
            teacher = start(h, z)[1]
    order = torch.Generator().manual_seed(SEED)
    for _ in range(EPOCHS):
        for ix in torch.randperm(len(masks), generator=order).split(16):
            optimizer.zero_grad(set_to_none=True)
            patch, logit = model(h[ix], z[ix])
            if anchored:
                # Preserve the original decision scale on public training images.
                loss = ANCHOR_WEIGHT * F.mse_loss(logit, teacher[ix])
            else:
                loss = F.binary_cross_entropy_with_logits(patch, masks[ix], pos_weight=pos)
                loss += F.binary_cross_entropy_with_logits(logit, masks[ix].amax(1))
            if reviewed is not None:
                rh, rz, y, weight = reviewed
                # Accumulate the entire weighted review term before a single optimizer step.
                size = 16 if IDLE_TRAINING else len(y)
                for start_index in range(0, len(y), size):
                    part = slice(start_index, start_index + size)
                    logits = model(rh[part], rz[part])[1]
                    per_frame = F.binary_cross_entropy_with_logits(logits, y[part], reduction="none")
                    term = (1.0 if anchored else REVIEW_WEIGHT) * (weight[part] * per_frame).sum()
                    if start_index + size < len(y):
                        term.backward()
                    else:
                        loss += term
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2., error_if_nonfinite=True)
            optimizer.step()
    return model.eval()


MARGIN_EPOCHS = 24


def fit_margin(start, public, reviewed):
    """Optional offline experiment. Keep the head fixed and penalize lost positive evidence."""
    model = copy.deepcopy(start).train()
    model.head.requires_grad_(False)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
    h, z, masks = public
    rh, rz, labels, weight = reviewed
    with torch.no_grad():
        teacher = start(h, z)[1]
    order = torch.Generator().manual_seed(SEED)
    for _ in range(MARGIN_EPOCHS):
        for ix in torch.randperm(len(masks), generator=order).split(16):
            optimizer.zero_grad(set_to_none=True)
            drift = model(h[ix], z[ix])[1] - teacher[ix]
            loss = ANCHOR_WEIGHT * drift.square().mean()
            loss += 0.3 * (F.relu(-drift).square() * masks[ix].amax(1)).mean()
            local = model(rh, rz)[1]
            negative = F.relu(local + 2.7).square()
            positive = F.relu(-local).square()
            loss += (weight * torch.where(labels > 0, positive, negative)).sum()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2., error_if_nonfinite=True)
            optimizer.step()
    return model.eval()


@torch.no_grad()
def evaluate(model, batch, threshold, *, show_scores=False):
    h, z, y = batch
    if y.ndim == 2:
        y = y.amax(1)
    logits = (torch.cat([model(hh, zz)[1] for hh, zz in zip(h.split(16), z.split(16))])
              if IDLE_TRAINING else model(h, z)[1])
    if not torch.isfinite(logits).all():
        raise ValueError("Invalid frame scores")
    scores = logits.sigmoid()
    result = confusion(scores, y, threshold)
    result["bce"] = float(F.binary_cross_entropy_with_logits(logits, y))
    if show_scores:
        result["cases"] = [{"label": LABELS[int(label)], "score": float(score),
                            "prediction": LABELS[int(score >= threshold)]}
                           for label, score in zip(y, scores)]
    return result


def run(manifest, output, *, margin=False, public_replay=False):
    if margin and IDLE_TRAINING:
        raise ValueError("Use a separate offline run for the margin experiment")
    build = Path("build").resolve()
    if build not in output.resolve().parents or output.exists():
        raise ValueError("Choose a new directory under build/ for this private experiment")
    prepare(download=False)
    rows = dataset()
    reviews = load_reviews(manifest, rows, lazy=IDLE_TRAINING, public_replay=public_replay)
    check_inputs(reviews["train"] + reviews["holdout"], rows)
    local_count = len(reviews["train"])
    replay_count = 0
    if public_replay and any(not any(r.label == "loose_filament" for r in part)
                             for part in reviews.values()):
        for row in positive_replay(rows):
            path = HERE / "skz" / (row["id"] + ".jpg")
            reviews["train"].append(FileReview("public:" + str(row["group"]), "loose_filament",
                                               path, row["sha256"]))
            replay_count += 1
    meta = json.loads((HERE / "results.json").read_text())["lora"]
    source = HERE / "lora.safetensors"
    if digest(source) != meta["sha256"]:
        raise ValueError("Unexpected starting adapter")
    threshold = meta["threshold"]
    baseline = Detector(True)
    baseline.load_state_dict(load_file(source))
    baseline.eval()
    torch.use_deterministic_algorithms(True)
    net = encoder()
    trained_cases = features(net, reviews["train"])
    weights = torch.tensor(training_weights(reviews["train"]))
    public = samples([r for r in rows if r["split"] == "train"])
    result = {"purpose": "offline experiment only", "manifest_sha256": digest(manifest),
              "parent": meta["sha256"], "threshold": threshold, "epochs": EPOCHS,
              "seed": SEED, "learning_rate": LR, "review_weight": REVIEW_WEIGHT,
              "anchor_weight": ANCHOR_WEIGHT,
              "local_train_count": local_count, "public_positive_replay": replay_count,
              "private_holdout_has_tangles": any(r.label == "loose_filament" for r in reviews["holdout"]), "local_holdout_count": len(reviews["holdout"]),
              "models": {}}
    output.mkdir(mode=0o700, parents=True)
    models = {"baseline": baseline}
    variants = ["replay", "reviewed", "anchored"]
    if margin:
        variants.append("margin")
        result["margin_epochs"] = MARGIN_EPOCHS
    for name in variants:
        extra = None if name == "replay" else (*trained_cases, weights)
        if name == "margin":
            model = fit_margin(baseline, public, extra)
        else:
            model = continue_fit(baseline, public, extra, anchored=name == "anchored")
        path = output / (name + ".safetensors")
        save_file(model.state_dict(), path, metadata={"base": MODEL, "target": TARGET,
                  "parent": meta["sha256"], "threshold": str(threshold), "use": "offline only"})
        restored = Detector(True)
        restored.load_state_dict(load_file(path))
        for k, value in model.state_dict().items():
            torch.testing.assert_close(value, restored.state_dict()[k], rtol=0, atol=0)
        models[name] = restored.eval()
    for name in variants[1:]:
        if any(torch.equal(models[ref].lora_A.weight, models[name].lora_A.weight)
               for ref in ("replay", "baseline")):
            raise ValueError("Review supervision did not change the adapter")

    del public
    # No model or threshold selection after this point.
    validation = samples([r for r in rows if r["split"] == "validation"])
    for name, model in models.items():
        path = source if name == "baseline" else output / (name + ".safetensors")
        result["models"][name] = {"sha256": digest(path), "merge": verify(net, path),
                                   "validation": evaluate(model, validation, threshold)}
    held = features(net, reviews["holdout"])
    test = samples([r for r in rows if r["split"] == "test"])
    for name, model in models.items():
        metrics = result["models"][name]
        metrics["public_test"] = evaluate(model, test, threshold)
        metrics["holdout"] = evaluate(model, held, threshold, show_scores=True)
        metrics["training_diagnostic"] = evaluate(model, trained_cases, threshold, show_scores=True)
    if digest(source) != result["parent"]:
        raise ValueError("Starting adapter changed during the experiment")
    (output / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print("Completed offline comparison. No changes to the running monitor.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--margin", action="store_true", help="also compare a frozen-head adapter offline")
    parser.add_argument("--public-replay", action="store_true", help="supplement missing tangle groups from public training data")
    args = parser.parse_args()
    run(args.manifest, args.output, margin=args.margin, public_replay=args.public_replay)
