"""Local, explicitly labelled print samples for the offline tangle experiment."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path


LABELS = ("normal", "loose_filament")


@dataclass(frozen=True)
class Review:
    job: str
    label: str
    data: bytes = field(repr=False)
    roi: tuple | None = None


@dataclass(frozen=True)
class FileReview:
    job: str
    label: str
    path: Path = field(repr=False)
    digest: str = field(repr=False)
    roi: tuple | None = None

    @property
    def data(self):
        if self.path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Oversized camera input")
        data = self.path.read_bytes()
        if hashlib.sha256(data).hexdigest() != self.digest:
            raise ValueError("Camera input changed during training")
        return data


def load_reviews(path, public_rows, *, lazy=False, public_replay=False):
    """Require a job split and immutable labels. Never infer labels from alert events."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of human reviews")
    groups = {}
    digests = {row["sha256"] for row in public_rows}
    splits = {"train": [], "holdout": []}
    for index, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or row.get("confirmed") is not True
                or row.get("label") not in LABELS or row.get("split") not in ("train", "holdout")
                or not isinstance(row.get("job"), str) or not row["job"].strip()
                or not isinstance(row.get("file"), str) or not row["file"]):
            raise ValueError(f"Invalid review or missing confirmation on row {index}")
        split, job = row["split"], row["job"].strip()
        if groups.setdefault(job, split) != split:
            raise ValueError("A print job cannot be used in both splits")
        roi = row.get("roi")
        if roi is not None:
            if (not isinstance(roi, list) or len(roi) != 4 or any(type(v) is not int for v in roi)
                    or not 0 <= roi[0] < roi[2] or not 0 <= roi[1] < roi[3]):
                raise ValueError(f"Invalid camera region on row {index}")
            roi = tuple(roi)
        image = path.parent / Path(row["file"])
        if not image.is_file() or not 0 < image.stat().st_size <= 8 * 1024 * 1024:
            raise ValueError(f"Invalid local file on row {index}")
        data = image.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if row.get("sha256") != digest or digest in digests:
            raise ValueError(f"Changed or duplicate image on row {index}")
        digests.add(digest)
        case = FileReview(job, row["label"], image, digest, roi) if lazy else Review(job, row["label"], data, roi)
        splits[split].append(case)
    for split, cases in splits.items():
        if not set(("normal",) if public_replay else LABELS).issubset(r.label for r in cases):
            raise ValueError(f"Both labels are required in {split}")
    return splits


def positive_replay(rows, limit=13):
    """One positive per public training group. Exclude all evaluation groups."""
    excluded = {r["group"] for r in rows if r["split"] != "train"}
    selected = {}
    for row in rows:
        if (row["split"] == "train" and row["label"] == "spaghetti"
                and row["training_eligible"] and row["group"] not in excluded):
            selected.setdefault(row["group"], row)
            if len(selected) == limit:
                break
    if not selected:
        raise ValueError("Public training positives unavailable")
    return list(selected.values())


def training_weights(cases):
    """Equal class mass, then equal mass per job within each class."""
    counts = Counter((r.label, r.job) for r in cases)
    jobs = Counter(label for label, job in counts)
    return [1 / (len(LABELS) * jobs[r.label] * counts[r.label, r.job]) for r in cases]
