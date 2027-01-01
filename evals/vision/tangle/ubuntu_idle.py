"""FR-51. Low-priority, owner-operated training on the existing Ubuntu collector."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

if __package__:
    from . import periodic
else:
    import periodic

GIB = 1024**3
BASE = periodic.ROOT
PORT = 8765


class Deferred(Exception):
    pass


def request(path, data=None):
    connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=4)
    try:
        if data is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, body=json.dumps(data).encode(),
                               headers={"Origin": f"http://127.0.0.1:{PORT}", "Content-Type": "application/json"})
        reply = connection.getresponse()
        if reply.status != 200 or reply.headers.get_content_type() != "application/json":
            raise Deferred("collector")
        raw = reply.read(12 * 1024 * 1024 + 1)
        if len(raw) > 12 * 1024 * 1024:
            raise Deferred("response")
        return json.loads(raw)
    finally:
        connection.close()


def idle(link, now):
    """A fresh delta can omit gcode_state. Only use the current connection's state."""
    try:
        report = link["last_report"]
        connection = link["connection"]
        raw = link["snapshot"]["values"]["raw_state"]
        stamp = datetime.fromisoformat(report["received_at"])
        start = datetime.fromisoformat(connection["session_started_at"])
        observed = datetime.fromisoformat(raw["updated_at"])
        return (connection["state"] == "receiving" and report["freshness"] == "fresh"
                and 0 <= (now - stamp).total_seconds() <= 60 and start <= observed <= stamp
                and raw["value"] in ("FINISH", "IDLE"))
    except (KeyError, TypeError, ValueError):
        return False


def available():
    for row in Path("/proc/meminfo").read_text().splitlines():
        if row.startswith("MemAvailable:"):
            return int(row.split()[1]) * 1024
    raise Deferred("memory_unknown")


def check_idle(*, before_training=False):
    try:
        link = request("/api/live-link")
        now = datetime.now(timezone.utc)
        if not idle(link, now):
            raise Deferred("not_idle")
        if before_training and link["snapshot"].get("status_query", {}).get("enabled"):
            # A stream of temperature deltas must not make an old FINISH a midnight confirmation.
            observed = datetime.fromisoformat(link["snapshot"]["values"]["raw_state"]["updated_at"])
            if (now - observed).total_seconds() > 90:
                raise Deferred("job_state_not_refreshed")
    except (OSError, http.client.HTTPException, ValueError):
        raise Deferred("collector") from None


def resources(start=False):
    if available() < (4 if start else 1.5) * GIB:
        raise Deferred("memory")
    if shutil.disk_usage(BASE).free < (4 if start else 2) * GIB:
        raise Deferred("disk")
    check_idle()


class LocalReviews:
    def index(self):
        check_idle()
        index = periodic.validate(request("/vision/failure", {"training_index": True}))
        if hasattr(self, "device") and index["device"] != self.device:
            raise Deferred("device_changed")
        self.device = index["device"]
        return index

    def photo(self, digest):
        resources()
        result = request("/vision/failure", {"training_photo": digest})
        return base64.b64decode(result["photo"], validate=True)


def supervised(manifest, target):
    resources(start=True)
    env = dict(os.environ, PRINTOWL_IDLE_TRAINING="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    child = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("feedback.py")),
                              str(manifest), str(target), "--public-replay"], cwd=BASE, env=env, stdin=subprocess.DEVNULL)
    try:
        while True:
            try:
                code = child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                resources()
                continue
            if code:
                raise RuntimeError("offline trainer failed")
            check_idle()
            return
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def fixture_test():
    """Run the same trainer on four synthetic inputs, with no access to reviewed images."""
    resources(start=True)
    photos = {}
    items = []
    for i in range(4):
        data = (BASE / "fixtures" / f"input-{i}.jpg").read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        photos[digest] = data
        items.append(dict(digest=digest, label=periodic.LABELS[i // 2],
                          job=hashlib.sha256(f"fixture-{i}".encode()).hexdigest()))

    class Fixtures:
        def index(self):
            check_idle()
            return dict(device="f"*64, items=items)

        def photo(self, digest):
            return photos[digest]

    with tempfile.TemporaryDirectory(dir=BASE / "build") as folder:
        for expected in ("trained", "unchanged"):
            if periodic.run_once(Fixtures(), Path(folder), supervised) != expected:
                raise RuntimeError("synthetic comparison failed")
    return "smoke_passed"


def publish_summary(device, root=periodic.PRIVATE, directory=None, *, result=None):
    """Publish only the timestamp of a verified run for the same printer. Never publish temporary trials."""
    if not periodic.valid_hash(device):
        raise ValueError("invalid device")
    directory = directory or Path.home()/".local/state/printowl/learning"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
        raise ValueError("non-private status folder")
    target = directory / (device + ".json")
    stamp = None
    folder = root / device
    latest = folder / "latest.json"
    if latest.exists():
        state = json.loads(latest.read_bytes())
        run = state["run"]
        if (not isinstance(run, str) or not run.startswith("run-") or Path(run).name != run
                or not periodic.complete(folder / run, state.get("manifest"))):
            raise ValueError("incomplete result")
        when = datetime.fromisoformat(state["completed_at"])
        if when.tzinfo is None:
            raise ValueError("missing time zone")
        stamp = when.astimezone(timezone.utc).isoformat(timespec="seconds")
    with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as temp:
        json.dump(dict(device=device, last_trained_at=stamp, schedule="00:00", public_replay=True,
                       result=result, checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds")), temp)
    os.replace(temp.name, target)


def report_problem(source, root, reason):
    device = getattr(source, "device", None)
    if device is None:
        # A busy collector is checked before reading its index. Only a single
        # previously enrolled local collector can be identified in that case.
        directory = Path.home()/".local/state/printowl/learning"
        existing = [p for p in directory.glob("*.json") if periodic.valid_hash(p.stem) and not p.is_symlink()]
        if len(existing) != 1:
            return
        device = existing[0].stem
    publish_summary(device, root, result=reason)


def run(root=periodic.PRIVATE, *, publish=False):
    source = LocalReviews()
    try:
        state = periodic.run_once(source, root, preview=True, public_replay=True)
        if state == "ready":
            resources(start=True)
            if publish:
                check_idle(before_training=True)
            state = periodic.run_once(source, root, fit=supervised, public_replay=True)
    except Deferred as exc:
        if publish:
            report_problem(source, root, str(exc))
        raise
    except Exception:
        if publish:
            report_problem(source, root, "failed")
        raise
    if publish and hasattr(source, "device"):
        publish_summary(source.device, root, result=state)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    def interrupted(*_):
        raise Deferred("interrupted")

    signal.signal(signal.SIGTERM, interrupted)
    try:
        status = fixture_test() if args.smoke else run(publish=True)
    except Deferred as exc:
        print("printowl deferred", str(exc), flush=True)
        return 2 if args.smoke else 0
    print("printowl", status, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
