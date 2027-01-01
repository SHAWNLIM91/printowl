"""Bounded recheck for a recently reviewed P1S frame. Never authorizes control."""
from datetime import datetime, timezone
from hashlib import sha256

from print_guardian import timestamp

RECHECK_SECONDS = 90


def similar(reference, candidate):
    """Compare bed coverage and new localized detail. Unknown input fails open."""
    import cv2
    import numpy as np

    def describe(data):
        if not 16 <= len(data) <= 1024 * 1024 or not data.startswith(b"\xff\xd8"):
            raise ValueError("invalid frame")
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None or min(image.shape[:2]) < 160:
            raise ValueError("unreadable frame")
        view = cv2.resize(image, (320, 180), interpolation=cv2.INTER_AREA)[62:170, 10:310]
        gray = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
        if gray.std() < 10:
            raise ValueError("low contrast")
        _, sat, value = cv2.split(cv2.cvtColor(view, cv2.COLOR_BGR2HSV))
        return image.shape, gray, (sat > 100) & (value > 95)

    sa, a, color_a = describe(reference)
    sb, b, color_b = describe(candidate)
    if sa != sb:
        return False
    delta = cv2.absdiff(a, b)
    if delta.mean() > 25 or (delta > 40).mean() > .30:
        return False
    # Do not mute new thin strands just because most of the background still matches.
    def novel(old, new, width):
        return new & (cv2.dilate(old.astype('uint8'), np.ones((width, width), 'uint8')) == 0)

    edges_a = cv2.Canny(a, 55, 130) != 0
    edges_b = cv2.Canny(b, 55, 130) != 0
    extra = novel(edges_a, edges_b, 7)
    if extra.sum() > 460 or cv2.blur(extra.astype('float32'), (20, 20)).max() > .18:
        return False
    if min(color_a.sum(), color_b.sum()) < 120:
        return delta.mean() <= 4 and cv2.blur(delta, (16, 16)).max() < 22
    # Moving light and the tool head can hide part of a bright footprint.
    # Require overlap with the smaller footprint and independently bound growth.
    small, large = sorted((color_a.sum(), color_b.sum()))
    if large > 1.8 * small:
        return False
    overlap = (color_a & color_b).sum() / small
    growth = novel(color_a, color_b, 11)
    return bool(overlap >= .85 and growth.sum() <= 135 and
                cv2.blur(growth.astype('float32'), (20, 20)).max() <= .18)


def defer(store, device, incident, normal, reviewed_id, previous, current, now=None):
    if not device or not reviewed_id or not previous or not normal or not incident:
        return False
    try:
        event = incident["detail"]
        if (incident["incident_id"] != reviewed_id or normal["incident_id"] != reviewed_id
                or not normal["detail"].get("example_saved")
                or event.get("finding", "loose_filament") != "loose_filament"
                or not current.segment or current.segment != event.get("segment")
                or previous.segment != current.segment or previous.job_key != current.job_key
                or incident["job_key"] != current.job_key or previous.frame_id == current.frame_id):
            return False
        at = timestamp(normal["observed_at"])
        first, second = timestamp(previous.received_at), timestamp(current.received_at)
        now = now or datetime.now(timezone.utc)
        if not (at < first < second <= now and (now - at).total_seconds() < RECHECK_SECONDS):
            return False
        ref = store.vision_example(device)
        if not ref or sha256(ref).hexdigest() != event["frame_ids"][-1]:
            return False
        return similar(ref, previous.jpeg) and similar(ref, current.jpeg)
    except Exception:
        # Missing optional dependencies or evidence must never disable the alert path.
        return False
