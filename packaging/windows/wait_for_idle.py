"""Optional Windows updater gate. Never send a command to a printer."""
from contextlib import closing
from datetime import datetime, timezone
from http import client
import json
import time


def read(path):
    with closing(client.HTTPConnection("127.0.0.1", 8765, timeout=4)) as conn:
        conn.request("GET", path)
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError("Unable to verify printer status")
            return json.loads(response.read(512 * 1024))


def idle_report(fetch=read):
    """Require fresh, terminal reports from every registered printer."""
    printers = fetch("/api/printers")["printers"]
    if not printers or not all(p["state"] in ("IDLE", "COMPLETED", "FAILED") for p in printers):
        return None
    if not any(p["id"] == "main" for p in printers):
        return None
    stamps = {}
    for printer in printers:
        key = printer["id"]
        if not key.isascii() or not key.replace("-", "").isalnum() or key in stamps:
            return None
        path = "" if key == "main" else "/p/" + key
        data = fetch(path + "/api/live-link")
        snapshot = data["snapshot"]
        report = data["last_report"]
        raw = snapshot["values"]["raw_state"]
        if (data["connection"]["state"] != "receiving" or report["freshness"] != "fresh"
                or not raw or raw["value"] not in ("IDLE", "FINISH", "FAILED")):
            return None
        stamp = datetime.fromisoformat(report["received_at"])
        last_state = datetime.fromisoformat(raw["updated_at"])
        if (not 0 <= (datetime.now(timezone.utc) - stamp).total_seconds() <= 60
                or not 0 <= (stamp - last_state).total_seconds() <= 60):
            return None
        stamps[key] = stamp
    return stamps


def wait(check=idle_report, sleep=time.sleep, attempts=5760):
    previous = None
    print("Waiting for print completion and two fresh idle reports. Keep this window open.", flush=True)
    for _ in range(attempts):
        try:
            current = check()
        except (OSError, client.HTTPException, ValueError, TypeError, AttributeError, KeyError):
            current = None
        if current and previous and current.keys() == previous.keys() and all(
                current[k] > previous[k] for k in current):
            print("No active print. Updating printowl.", flush=True)
            return True
        previous = current
        sleep(15)
    return False


if __name__ == "__main__":
    if not wait():
        raise SystemExit("No confirmed idle window. The running service was left unchanged.")
