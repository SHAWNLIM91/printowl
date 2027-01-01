"""Compare two new frames with reviewed examples in the same print segment. Never authorizes control."""
from datetime import datetime, timezone
from hashlib import sha256

from print_guardian import timestamp

MAX_REFERENCES = 8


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


REASONS = {
    "changed": "새 사진 두 장이 같은 정상 예시와 일치하지 않아 다시 알려요.",
    "segment": "출력 구간이 달라져 다시 확인이 필요해요.",
    "evidence": "이전 정상 사진과 비교할 근거가 부족해 다시 알려요.",
    "unavailable": "정상 사진 비교를 완료하지 못해 다시 알려요.",
    "other": "앞서 확인한 경고와 다른 종류의 이상이 의심돼요.",
}


def decision(store, device, incident, normal, reviewed_id, previous, current, now=None):
    """Only literal True defers. A reason code always allows a warning."""
    if not device or not reviewed_id or not previous or not normal or not incident:
        return "evidence"
    try:
        event = incident["detail"]
        if event.get("finding", "loose_filament") != "loose_filament":
            return "other"
        if (not current.segment or current.segment != event.get("segment")
                or previous.segment != current.segment or previous.job_key != current.job_key
                or incident["job_key"] != current.job_key):
            return "segment"
        if (incident["incident_id"] != reviewed_id or normal["incident_id"] != reviewed_id
                or not normal["detail"].get("example_saved") or previous.frame_id == current.frame_id):
            return "evidence"
        at = timestamp(normal["observed_at"])
        first, second = timestamp(previous.received_at), timestamp(current.received_at)
        if not at < first < second <= (now or datetime.now(timezone.utc)):
            return "evidence"
        ref = store.vision_example(device)
        if not ref or sha256(ref).hexdigest() != event["frame_ids"][-1]:
            return "evidence"
        if similar(ref, previous.jpeg) and similar(ref, current.jpeg):
            return True
        for older in store.reviewed_frames(device, current.job_key, current.segment, reviewed_id, MAX_REFERENCES - 1):
            if similar(older, previous.jpeg) and similar(older, current.jpeg):
                return True
        return "changed"
    except Exception:
        return "unavailable"


def defer(*args, **kwargs):
    return decision(*args, **kwargs) is True
