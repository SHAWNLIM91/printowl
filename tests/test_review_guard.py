"""AT-53/54. Synthetic inputs only, no printer or outbound traffic."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from guardian.auto_vision import AutoVision, VisionSample
from guardian import review_guard as guard
from guardian.ntfy_push import NtfyPush
from guardian.remote_read import _project_notifications
from guardian.store import Store


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.ref = b"normal example"
        self.digest = sha256(self.ref).hexdigest()
        self.store = Mock()
        self.store.vision_example.return_value = self.ref
        self.event = dict(job_key="job", incident_id="i", detail=dict(segment="A", frame_ids=["a", self.digest]))
        self.normal = dict(incident_id="i", observed_at=self.now.isoformat(), detail={"example_saved": True})

    def sample(self, second, segment="A"):
        raw = b"\xff\xd8" + str(second).encode() + b"\xff\xd9"
        return VisionSample("job", sha256(raw).hexdigest(), (self.now+timedelta(seconds=second)).isoformat(),raw,segment)

    def check(self, age=20, previous=1, segment="A"):
        return guard.defer(self.store, "device", self.event, self.normal, "i",
                           self.sample(previous), self.sample(9, segment), self.now+timedelta(seconds=age))

    def test_exact_normal_throughout_same_print(self):
        with patch.object(guard, "similar", return_value=True):
            self.assertTrue(self.check())
            self.assertTrue(self.check(age=90))
            self.assertTrue(self.check(age=211, previous=3))
            self.assertTrue(self.check(age=7200))
            self.assertFalse(self.check(previous=-1))
            self.assertFalse(self.check(previous=9))
            self.assertFalse(self.check(segment="B"))
            self.event["detail"]["finding"]="bed_lift"
            self.assertFalse(self.check())
            self.event["detail"]["finding"]="loose_filament"
            self.store.vision_example.return_value = None
            self.assertFalse(self.check())
            self.store.vision_example.return_value = b"replacement"
            self.assertFalse(self.check())

    def test_late_frames_and_alternate_reference(self):
        self.store.reviewed_frames.return_value = [b"older"]
        def compare(ref, frame):
            return ref == b"older"
        with patch.object(guard, "similar", side_effect=compare):
            self.assertIs(guard.decision(self.store, "device", self.event, self.normal, "i",
                          self.sample(201), self.sample(209), self.now+timedelta(seconds=211)), True)
        with patch.object(guard, "similar", side_effect=[True,False,False]):
            self.assertEqual(guard.decision(self.store, "device", self.event, self.normal, "i",
                             self.sample(201), self.sample(209), self.now+timedelta(seconds=211)), "changed")
        with patch.object(guard, "similar", side_effect=ValueError):
            self.assertEqual(guard.decision(self.store, "device", self.event, self.normal, "i",
                             self.sample(201), self.sample(209), self.now+timedelta(seconds=211)), "unavailable")

    def test_archived_normal_examples_are_scoped_and_deletable(self):
        db = Store()
        self.addCleanup(db.close)
        for i, (job, seg) in enumerate([("job","A"), ("other","A"), ("job","B"), ("job","A")]):
            buf = self.sample(i).jpeg
            digest = sha256(buf).hexdigest()
            at = self.now.isoformat()
            ident = "alert-" + str(i)
            db.record_live_vision_alert(job, dict(id=ident, received_at=at, segment=seg,
                                                  frame_ids=["start",digest]))
            db.stage_vision_example("p",ident,digest,buf)
            db.review_vision("p", db.list_events(incident_id=ident)[0], at)
        def available():
            return list(db.reviewed_frames("p","job","A","alert-3",7))
        self.assertEqual(available(), [self.sample(0).jpeg])
        self.assertEqual(list(db.reviewed_frames("other","job","A","alert-3",7)), [])
        db.remove_case("p","normal",self.sample(0).frame_id)
        self.assertEqual(available(), [])

    def test_comparison_failure_or_change_allows_alarm(self):
        for results in ([False], [True,False], [ImportError()], [ValueError()]):
            with patch.object(guard, "similar", side_effect=results):
                self.assertFalse(self.check())

    def test_changed_frame_breaks_delay_without_waiting_for_another_pair(self):
        now = datetime.now(timezone.utc)-timedelta(seconds=6)
        self.now = now
        sample = self.sample(1)
        saved, decide = Mock(return_value=True), Mock(side_effect=[True, False])
        def classify(jpeg):
            return dict(finding="loose_filament", quality="ok", observation="mock",
                        frame_id=sha256(jpeg).hexdigest(), error=None)
        clock = [0]
        engine = AutoVision(lambda:sample, saved, analyze=classify, monotonic=lambda:clock[0], defer_repeat=decide)
        engine.step()
        engine.resume_after_review("job","i")
        for n in (2,3,4):
            clock[0]+=11
            sample=self.sample(n)
            engine.step()
            self.assertEqual(saved.call_count, int(n == 4))
        self.assertEqual(decide.call_count, 2)
        self.assertEqual(saved.call_args.args[1]["frame_ids"],[self.sample(n).frame_id for n in (3,4)])

    def test_visible_growth_in_synthetic_bed(self):
        try:
            import cv2
            import numpy as np
        except ImportError:
            self.skipTest("optional OpenCV")
        img = np.zeros((360,640,3),dtype=np.uint8)
        img[140:275,130:355]=(15,200,240)
        def jpeg():
            return cv2.imencode('.jpg',img)[1].tobytes()
        before = jpeg()
        img[155:161,216:222] = (10,201,242)
        self.assertTrue(guard.similar(before,jpeg()))
        cv2.polylines(img, [np.array([[180,160],[440,290],[510,160],[340,200],[490,260]])],
                      False,(15,200,240),5)
        self.assertFalse(guard.similar(before,jpeg()))


class HistoryTests(unittest.TestCase):
    def test_printer_topic_filter_and_no_identifiers(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store()
            self.addCleanup(store.close)
            path=Path(d)/"test.sqlite3"
            ntfy=NtfyPush("printowl-"+"0"*32,path,clock=lambda:1960000000)
            for n in (1,2):
                job="job"+str(n)
                store.upsert_job(job, source="live-lan",device_id=str(n))
                key="vision-loose-"+str(n)*24
                store.record_live_vision_alert(job,dict(id=key,received_at=datetime.now(timezone.utc).isoformat()))
                ntfy._claim(key,1)
            selected=store.recent_warning_ids("1")
            self.assertEqual(selected, ("vision-loose-"+"1"*24,))
            rows=ntfy.history(selected)
            self.assertEqual(rows,[{"at":1960000000,"slot":1,"result":"unknown"}])
            self.assertEqual(NtfyPush("printowl-"+"3"*32,path).history(selected),[])
            info=_project_notifications(dict(configured=True,topic="secret",recent=[
                dict(rows[0],token="secret"), dict(rows[0],slot=9),dict(rows[0],at=True)]))
            self.assertEqual(info["notifications"]["recent"], rows)
            self.assertNotIn("secret",str(info))
            self.assertEqual(_project_notifications(None),{})
