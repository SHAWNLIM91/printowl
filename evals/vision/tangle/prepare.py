"""Prepare the public evaluation data. Network reads require the explicit --download flag."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import struct
from urllib.request import Request, urlopen

from encode import CONFIG, HERE, SELECTION, WEIGHTS, dataset

SOURCE = ("https://huggingface.co/datasets/Alex-Ultra/3d-cli-print-monitoring-frames/"
          "resolve/4e51f01634fd54ff2a70c9d4158d6e461da83eff/")
BASE = "https://huggingface.co/Qwen/Qwen3.5-9B/resolve/c202236235762e1c871ad0ccb60c8ee5ba337b9a/"
SHARD = BASE + "model.safetensors-00004-of-00004.safetensors"
LABELS = "27f4620787256c0c48940c99c16206ac9a35fa1d1d43c9afd761948c5fe058e2"


def read(url, span=None):
    headers = {}
    if span:
        a, b = span
        headers["Range"] = f"bytes={a}-{b-1}"
    with urlopen(Request(url, headers=headers), timeout=90) as response:
        if not span:
            return response.read(8_000_000)
        data = response.read(b - a + 1)
        if (response.status != 206 or len(data) != b - a or
                not response.headers.get("Content-Range", "").startswith(f"bytes {a}-{b-1}/")):
            raise ValueError("Unexpected byte range")
        return data


def select():
    raw = read(SOURCE + "labels.jsonl")
    if hashlib.sha256(raw).hexdigest() != LABELS:
        raise ValueError("Labels differ from the frozen evaluation set")
    return "".join(json.dumps(x) + "\n" for x in map(json.loads, raw.splitlines())
                   if x["source"] == "skz-platform" and x["training_eligible"] and not x["synthetic"]
                   and x["label"] in ("spaghetti", "no_annotated_failure")).encode()


def chunks():
    # Read only the visual tensors, contiguous in this particular pinned revision.
    raw = read(SHARD, (0, 500_000))
    offset = 8 + struct.unpack("<Q", raw[:8])[0]
    header = json.loads(raw[8:offset])
    tensors = sorted((d["data_offsets"], k.removeprefix("model.visual."), d)
                     for k, d in header.items() if k.startswith("model.visual."))
    start, end = tensors[0][0][0], tensors[-1][0][1]
    if (len(tensors) != 333 or end-start != 912020960
            or any(x[0][1] != y[0][0] for x, y in zip(tensors, tensors[1:]))):
        raise ValueError("Unexpected tensor layout")
    info = {k: dict(dtype=d["dtype"], shape=d["shape"], data_offsets=[a-start, b-start])
            for (a, b), k, d in tensors}
    prefix = json.dumps(info, separators=(",", ":")).encode()
    prefix += b" " * (-len(prefix) % 8)
    yield struct.pack("<Q", len(prefix)) + prefix
    size = 24 * 1024 * 1024
    for a in range(start, end, size):
        yield read(SHARD, (offset + a, offset + min(a + size, end)))


def verify(path, digest):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Digest mismatch for {path.name}")


def prepare(download):
    def ensure(path, digest, source):
        if path.exists() or not download:
            verify(path, digest)
            return
        temp = path.with_suffix(".partial")
        with temp.open("wb") as f:
            for part in source():
                f.write(part)
        verify(temp, digest)
        temp.replace(path)

    if download:
        (HERE / "skz").mkdir(parents=True, exist_ok=True)
    ensure(HERE / "config.json", CONFIG, lambda: [read(BASE + "config.json")])
    ensure(HERE / "vision.safetensors", WEIGHTS, chunks)
    ensure(HERE / "selection.jsonl", SELECTION, lambda: [select()])

    def image(row):
        name = row["id"] + ".jpg"
        if not re.fullmatch(r"[0-9a-f]{16}\.jpg", name) or row["file"] != "external/skz-platform/frames/" + name:
            raise ValueError("Invalid dataset path")
        ensure(HERE / "skz" / name, row["sha256"], lambda: [read(SOURCE + row["file"])])

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(image, dataset()))
    print("Verified encoder, labels and images.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", help="Fetch missing pinned public files")
    prepare(parser.parse_args().download)
