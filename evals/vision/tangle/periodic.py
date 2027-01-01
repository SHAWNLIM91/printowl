"""Opt-in owner pull and periodic offline training. No service or model installation."""
import argparse
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone

if __package__:
    from .reviews import LABELS
else:
    from reviews import LABELS


ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / "build" / "vision-periodic"
DNS = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
HEX = re.compile("[0-9a-f]{64}")
SPLITS = ("train", "holdout")


class OwnerReviews:
    """Fixed owner route, with TLS verification and no redirects or credentials in URLs."""
    def __init__(self, server, printer="main"):
        if not re.fullmatch(rf"https://{DNS}\.{DNS}\.ts\.net(?::8443)?/?", server):
            raise ValueError("Use the printowl Tailscale HTTPS address")
        if not re.fullmatch("main|p1s-[a-f0-9]{16}", printer):
            raise ValueError("Invalid printer")
        self.origin = server.rstrip("/")
        self.printer = printer
        self.path = ("" if printer == "main" else "/p/" + printer) + "/api/v1/vision/failure"

    def _post(self, data, limit):
        connection = http.client.HTTPSConnection(self.origin[8:], timeout=30)
        try:
            connection.request("POST", self.path, body=json.dumps(data).encode(),
                               headers={"Content-Type": "application/json", "Origin": self.origin})
            response = connection.getresponse()
            if response.status != 200 or response.headers.get_content_type() != "application/json":
                raise ValueError("Owner endpoint unavailable or server needs updating")
            body = response.read(limit + 1)
            if len(body) > limit:
                raise ValueError("Oversized response")
            return json.loads(body)
        finally:
            connection.close()

    def index(self):
        return self._post({"training_index": True}, 256 * 1024)

    def photo(self, digest):
        result = self._post({"training_photo": digest}, 12 * 1024 * 1024)
        return base64.b64decode(result["photo"], validate=True)


def valid_hash(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def validate(index):
    if (not isinstance(index, dict) or not valid_hash(index.get("device")) or not isinstance(index.get("items"), list)
            or len(index["items"]) > 600):
        raise ValueError("Invalid printer index")
    seen = set()
    for item in index["items"]:
        if (not isinstance(item, dict) or set(item) != {"label", "digest", "job"}
                or item["label"] not in LABELS or not valid_hash(item["job"])
                or not valid_hash(item["digest"]) or item["digest"] in seen):
            raise ValueError("Invalid or duplicate review")
        seen.add(item["digest"])
    return index


def plan(items, previous, *, public_replay=False):
    """Keep the complete job on its original side, including later reviews and reappearances."""
    groups = defaultdict(set)
    for item in items:
        groups[item["job"]].add(item["label"])
    assigned = dict(previous)
    if any(not valid_hash(job) or split not in SPLITS for job, split in assigned.items()):
        raise ValueError("Invalid split history")
    counts = Counter()
    # Count fixed groups first, then allocate any mixed-label jobs before single-label jobs.
    for job in sorted(groups, key=lambda key: (key not in assigned, -len(groups[key]))):
        if job not in assigned:
            def priority(split):
                missing = sum(counts[split, label] == 0 for label in groups[job])
                return missing, -(counts[split] * (4 if split == "holdout" else 1))
            assigned[job] = max(SPLITS, key=priority)
        counts[assigned[job]] += 1
        for label in groups[job]:
            counts[assigned[job], label] += 1
    required = ("normal",) if public_replay else LABELS
    if not all(counts[split, label] for split in SPLITS for label in required):
        return None
    return assigned


def train(manifest, target):
    subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("feedback.py")), str(manifest), str(target)],
                   cwd=ROOT, check=True)


def complete(target, manifest_hash):
    """Do not mark an interrupted or damaged experiment as successfully learned."""
    try:
        report = json.loads((target / "report.json").read_text())
        candidates = {"replay", "reviewed", "anchored"}
        return (valid_hash(manifest_hash) and report["manifest_sha256"] == manifest_hash
                and set(report["models"]) == candidates | {"baseline"}
                and all(hashlib.sha256((target / (name + ".safetensors")).read_bytes()).hexdigest()
                        == report["models"][name]["sha256"] for name in candidates))
    except (OSError, KeyError, ValueError, TypeError):
        return False


def run_once(source, root=PRIVATE, fit=train, *, preview=False, public_replay=False):
    import fcntl
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "busy"
        index = validate(source.index())
        items = index["items"]
        folder = root / index["device"]
        folder.mkdir(mode=0o700, exist_ok=True)
        state = folder / "latest.json"
        last = json.loads(state.read_text()) if state.exists() else {"jobs": {}}
        counts = [len({i["job"] for i in items if i["label"] == label}) for label in LABELS]
        print(f"{datetime.now():%Y-%m-%d %H:%M} · 확인 사진 {len(items)}장 · 정상 {counts[0]}개 출력 · 엉킴 {counts[1]}개 출력",
              flush=True)
        version = hashlib.sha256(json.dumps(sorted(items, key=lambda i: i["digest"]),
                                            sort_keys=True).encode()).hexdigest()
        # A deletion by itself is not a new review. Keep the historical split assignments.
        signatures = sorted(hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest() for row in items)
        if (version == last.get("version") or ("reviews" in last and set(signatures) <= set(last["reviews"]))):
            if complete(folder / last["run"], last.get("manifest")):
                return "unchanged"
        jobs = plan(items, last["jobs"], public_replay=public_replay)
        if jobs is None:
            return "waiting"
        if preview:
            return "ready"
        with tempfile.TemporaryDirectory(dir=folder) as work:
            stage = Path(work)
            manifest = stage / "reviews.json"
            target = stage / "candidate"
            rows = []
            for item in items:
                digest = item["digest"]
                data = source.photo(digest)
                if (not 4 < len(data) <= 8 * 1024 * 1024 or not data.startswith(b"\xff\xd8")
                        or not data.endswith(b"\xff\xd9") or hashlib.sha256(data).hexdigest() != digest):
                    raise ValueError("Changed or invalid photo")
                image = stage / (digest + ".jpg")
                image.write_bytes(data)
                rows.append(dict(confirmed=True, label=item["label"], job=item["job"], sha256=digest,
                                 file=image.name, split=jobs[item["job"]]))
            manifest.write_text(json.dumps(rows))
            manifest_hash = hashlib.sha256(manifest.read_bytes()).hexdigest()
            if index != source.index():
                return "changed"
            fit(manifest, target)
            if not complete(target, manifest_hash):
                raise ValueError("Incomplete training results")
            if index != source.index():
                return "changed"
            now = datetime.now(timezone.utc)
            run = now.strftime("run-%Y%m%dT%H%M%SZ-") + stage.name
            receipt = stage / "latest.json"
            receipt.write_text(json.dumps(dict(jobs=jobs, version=version, run=run, manifest=manifest_hash, reviews=signatures,
                                               completed_at=now.isoformat()), indent=2))
            target.rename(folder / run)
            os.replace(receipt, state)
            print(f"후보 비교 결과 · {folder / run / 'report.json'}")
        return "trained"


def weekly_plist(source, root=PRIVATE):
    """Generate a user-installable macOS LaunchAgent without registering it."""
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    label = "local.printowl.reviews." + source.printer
    path = root / (label + ".plist")
    options = dict(Label=label, WorkingDirectory=str(ROOT),
                   ProgramArguments=[sys.executable, "-B", str(Path(__file__).resolve()),
                                     "--server", source.origin, "--printer", source.printer],
                   StartCalendarInterval=dict(Weekday=0, Hour=3, Minute=0),
                   LowPriorityIO=True, ProcessType="Background",
                   StandardOutPath=str(root / "weekly.log"), StandardErrorPath=str(root / "weekly-error.log"))
    path.write_bytes(plistlib.dumps(options))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True)
    parser.add_argument("--printer", default="main")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--preview", action="store_true", help="Check counts only, without downloading photos")
    actions.add_argument("--weekly-plist", action="store_true", help="Generate schedule only, without connecting")
    args = parser.parse_args()
    source = OwnerReviews(args.server, args.printer)
    if args.weekly_plist:
        print(weekly_plist(source))
        return
    result = run_once(source, preview=args.preview)
    print({"waiting": "대기 · 정상과 실제 엉킴에 각각 학습용과 평가용 출력이 필요합니다.",
           "unchanged": "이전 학습과 같은 자료입니다.", "trained": "학습 완료 · 운영에는 적용하지 않았습니다.",
           "changed": "학습 중 사례가 바뀌어 결과를 폐기했습니다.", "busy": "다른 학습이 실행 중입니다.",
           "ready": "학습 가능한 사례가 있습니다."}[result])


if __name__ == "__main__":
    main()
