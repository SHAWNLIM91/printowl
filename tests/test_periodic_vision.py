"""AT-49: synthetic review archive, owner-only transport, repeated offline runs."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from evals.vision.tangle import periodic
from evals.vision.tangle.reviews import load_reviews, training_weights
from guardian.store import Store


def stage(store, device, job, name, label="normal", *, mismatch=False):
    jpeg = b"\xff\xd8" + name.encode() + b"\xff\xd9"
    digest = sha256(jpeg).hexdigest()
    event = dict(incident_id="alert-" + job + name, job_key=job,
                 detail=dict(frame_ids=["0" * 64 if mismatch else digest]))
    store.stage_vision_example(device, event["incident_id"], digest, jpeg)
    if label == "normal":
        store.review_vision(device, event, "2026-12-01T00:00:00Z")
    else:
        store.confirm_tangle(device, event)
    return digest, jpeg


class Archive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name) / "fixture.sqlite3")
        self.addCleanup(self.store.close)

    def test_legacy_last_example_and_general_failures_are_not_training_labels(self):
        digest, jpeg = stage(self.store, "old", "j1", "legacy")
        with self.store._conn:
            self.store._conn.execute("DROP TABLE vision_cases")
        reopened = Store(self.store.path)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.vision_example("old"), jpeg)
        self.assertFalse(reopened.case_page("old", "normal", 0)["items"][0]["eligible"])
        self.assertEqual(reopened.case_page("old", "normal", 0)["jobs"], 0)
        with patch("guardian.failure_cases.decode", return_value=jpeg), patch("guardian.failure_cases.features", return_value=None):
            reopened.register_failure("old", "general")
        self.assertEqual(reopened.training_index("old")["items"], [])
        self.assertIsNone(reopened.training_photo("old", digest))
        reopened.forget_example("old", all_cases=True)
        self.assertEqual(reopened.case_page("old", "normal", 0)["count"], 0)
        self.assertEqual(reopened.failure_count("old"), 1)

    def test_per_label_and_device_retention_duplicate_and_integrity(self):
        with patch("guardian.failure_cases.LIMIT", 2):
            old, _ = stage(self.store, "p", "j1", "a")
            stage(self.store, "p", "j1", "b")
            latest, jpeg = stage(self.store, "p", "j1", "c")
            stage(self.store, "p", "j1", "c")
            stage(self.store, "p", "j2", "incorrect", mismatch=True)
            stage(self.store, "p", "j2", "tangle", "loose_filament")
            stage(self.store, "p", "j2", "incorrect", "loose_filament", mismatch=True)
            stage(self.store, "q", "j1", "a")
        self.assertEqual(self.store.vision_example("p"), jpeg)
        self.assertIsNone(self.store.training_photo("p", old))
        self.assertIsNone(self.store.training_photo("q", latest))
        self.assertEqual(len(self.store.training_index("p")["items"]), 3)
        self.assertEqual(len(self.store.training_index("q")["items"]), 1)
        self.assertFalse(self.store.remove_case("q", "normal", latest))
        with self.store._conn:
            self.store._conn.execute("UPDATE vision_cases SET jpeg=? WHERE digest=?", (b"broken", latest))
        self.assertIsNone(self.store.training_photo("p", latest))
        self.store.forget_example("p", all_cases=True)
        self.assertIsNone(self.store.vision_example("p"))
        self.assertEqual(self.store.case_page("p", "normal", 0)["count"], 0)
        self.assertEqual(self.store.case_page("p", "loose_filament", 0)["count"], 1)
        self.assertEqual(self.store.case_page("q", "normal", 0)["count"], 1)


class Transport(unittest.TestCase):
    def test_only_private_owner_url_and_printer_path(self):
        for bad in ("http://a.b.ts.net", "https://user@a.b.ts.net", "https://a.b.ts.net:1234",
                    "https://a.b.ts.net/path", "https://a.b.ts.net.invalid", "https://a.b.ts.net?q=1"):
            with self.assertRaises(ValueError):
                periodic.OwnerReviews(bad)
        server = "https://a.b.ts.net:8443"
        with self.assertRaises(ValueError):
            periodic.OwnerReviews(server, "../main")
        key = "p1s-" + "e"*16
        client = periodic.OwnerReviews(server + "/", key)
        with patch.object(periodic.http.client, "HTTPSConnection") as connection:
            conn = connection.return_value
            resp = conn.getresponse.return_value
            resp.status = 200
            resp.headers.get_content_type.return_value = "application/json"
            resp.read.return_value = b'{"photo":"eA=="}'
            self.assertEqual(client.photo("a"*64), b"x")
            self.assertEqual(conn.request.call_args.args, ("POST", "/p/" + key + "/api/v1/vision/failure"))
            self.assertEqual(conn.request.call_args.kwargs["headers"]["Origin"], server)
            conn.close.assert_called_once()
            resp.status = 302
            with self.assertRaises(ValueError):
                client.index()
            self.assertEqual(conn.request.call_count, 2)

    def test_generation_does_not_connect_or_register(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(periodic.http.client, "HTTPSConnection") as conn:
            path = periodic.weekly_plist(periodic.OwnerReviews("https://a.b.ts.net"), Path(folder))
            agent = plistlib.loads(path.read_bytes())
            self.assertEqual(agent["ProgramArguments"][0], sys.executable)
            self.assertEqual(agent["StartCalendarInterval"], {"Weekday": 0, "Hour": 3, "Minute": 0})
            self.assertNotIn("RunAtLoad", agent)
            conn.assert_not_called()


@unittest.skipIf(sys.platform == "win32", "macOS / Unix lock")
class Periodic(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store()
        self.addCleanup(self.store.close)
        self.source = Mock()
        self.source.index.side_effect = lambda: self.store.training_index("printer")
        self.data = {}
        self.source.photo.side_effect = self.data.__getitem__
        self.fit = Mock(side_effect=self.simulate)

    def add(self, job, label="normal"):
        digest, jpeg = stage(self.store, "printer", job, str(len(self.data)), label)
        self.data[digest] = jpeg
        return digest

    def ready(self):
        for label in periodic.LABELS:
            for i in range(2):
                self.add(label + str(i), label)

    def simulate(self, manifest, target):
        reviews = load_reviews(manifest, [])
        self.assertAlmostEqual(sum(training_weights(reviews["train"])), 1)
        target.mkdir()
        models = {"baseline": {}}
        for name in ("replay", "reviewed", "anchored"):
            content = name.encode()
            (target / (name + ".safetensors")).write_bytes(content)
            models[name] = {"sha256": sha256(content).hexdigest()}
        (target / "report.json").write_text(json.dumps({
            "models": models,
            "manifest_sha256": sha256(manifest.read_bytes()).hexdigest()}))

    def check(self, **kwargs):
        with redirect_stdout(StringIO()):
            return periodic.run_once(self.source, self.root, self.fit, **kwargs)

    def test_normal_only_public_fallback_never_splits_a_print(self):
        self.add("first")
        self.add("first")
        self.assertEqual(self.check(public_replay=True, preview=True), "waiting")
        self.add("second")
        self.assertEqual(self.check(preview=True), "waiting")
        self.assertEqual(self.check(public_replay=True, preview=True), "ready")
        index = self.source.index()["items"]
        assignment = periodic.plan(index, {}, public_replay=True)
        self.assertEqual(set(assignment.values()), {"train","holdout"})
        self.assertEqual(len(assignment), 2)
        self.assertEqual(periodic.plan(index, assignment, public_replay=True), assignment)
        self.source.photo.assert_not_called()

    def test_public_replay_filters_held_out_and_repeated_groups(self):
        from evals.vision.tangle.reviews import positive_replay
        def row(k, split="train"):
            return dict(group=k, label="spaghetti", training_eligible=True, split=split)
        rows = [row("a"),row("a"),row("b"),row("b","test"),row("c","validation"),
                dict(row("d"),training_eligible=False),dict(row("e"),label="normal")]
        self.assertEqual(positive_replay(rows), [row("a")])
        with self.assertRaises(ValueError):
            positive_replay(rows[2:])

    def test_learning_plan_messages_are_fixed_and_private(self):
        from evals.vision.tangle import ubuntu_idle
        from guardian.remote_read import _project_learning
        self.add("first")
        key = self.source.index()["device"]
        with patch.object(Path, "home", return_value=self.root):
            ubuntu_idle.publish_summary(key, self.root)
            self.assertEqual(self.store.learning_summary("printer")["plan"], "need_normal")
            self.add("second")
            current = self.store.learning_summary("printer")
            self.assertEqual(current["plan"], "public_replay")
            public = _project_learning(dict(current, plan_message="secret"))
            self.assertNotIn("secret", str(public))
            self.assertIn("공개", public["learning"]["plan_message"])
            ubuntu_idle.publish_summary(key, self.root, result="not_idle")
            self.assertEqual(self.store.learning_summary("printer")["plan"], "not_idle")

    def test_wait_without_fetching_for_repeated_same_job(self):
        for _ in range(5):
            self.add("job-1")
        self.add("job-2", "loose_filament")
        self.add("job-3", "loose_filament")
        self.assertEqual(self.check(), "waiting")
        self.add("job-4")
        self.assertEqual(self.check(preview=True), "ready")
        self.source.photo.assert_not_called()
        self.fit.assert_not_called()

    def test_train_once_and_keep_splits_after_change(self):
        self.ready()
        self.assertEqual(self.check(), "trained")
        state = next(self.root.rglob("latest.json"))
        jobs = json.loads(state.read_text())["jobs"]
        self.assertEqual(self.check(), "unchanged")
        self.assertEqual(self.source.photo.call_count, 4)
        self.add("normal0")
        self.add("new")
        self.assertEqual(self.check(), "trained")
        current = json.loads(state.read_text())["jobs"]
        self.assertTrue(jobs.items() <= current.items())
        self.assertEqual(len(current), 5)
        self.assertEqual(self.fit.call_count, 2)
        self.assertFalse(list(self.root.rglob("*.jpg")))
        self.assertFalse(list(self.root.rglob("reviews.json")))

    @unittest.skipIf(sys.platform == "win32", "Ubuntu status publication")
    def test_midnight_summary_is_per_printer_and_counts_only_completed_training(self):
        from evals.vision.tangle import ubuntu_idle
        from guardian.remote_read import _project_snapshot
        self.ready()
        self.add("failure", "loose_filament")
        key = self.store.training_index("printer")["device"]
        with patch.object(Path, "home", return_value=self.root):
            ubuntu_idle.publish_summary(key, self.root)
            info = self.store.learning_summary("printer", "alert-failure4")
            self.assertEqual((info["normal"], info["loose_filament"], info["general"]), (2, 3, 0))
            self.assertTrue(info["tangle_saved"] and info["midnight"])
            self.assertIsNone(info["last_trained_at"])
            self.assertEqual(self.check(), "trained")
            ubuntu_idle.publish_summary(key, self.root)
            updated = self.store.learning_summary("printer")
            self.assertIsNotNone(updated["last_trained_at"])
            self.assertNotIn(key, json.dumps(updated))
            other = self.store.learning_summary("other")
            self.assertFalse(other["midnight"])
            self.assertIsNone(other["last_trained_at"])
            projected = _project_snapshot({"print": {}, "vision": {"learning": dict(updated, token="secret")}})
            self.assertEqual(projected["vision"]["learning"], updated)
            self.assertNotIn("learning", _project_snapshot({"print": {}, "vision": {"learning": {"normal": -1}}})["vision"])
            self.assertEqual(self.check(), "unchanged")
            digest = self.store.training_index("printer")["items"][-1]["digest"]
            self.store.remove_case("printer", "loose_filament", digest)
            self.assertEqual(self.check(), "unchanged")
            self.add("new")
            self.assertEqual(self.check(), "trained")
            self.assertEqual(self.fit.call_count, 2)

    def test_missing_candidate_and_concurrent_run(self):
        self.ready()
        def locked(manifest, target):
            self.assertEqual(self.check(), "busy")
            self.simulate(manifest, target)
            (target / "anchored.safetensors").unlink()
        self.fit.side_effect = locked
        with self.assertRaises(ValueError):
            self.check()
        self.assertFalse(list(self.root.rglob("latest.json")))
        self.assertFalse(list(self.root.rglob("*.jpg")))

    def test_mixed_job_never_crosses_the_boundary(self):
        for job in ("a", "b"):
            for label in periodic.LABELS:
                self.add(job, label)
        self.assertEqual(self.check(), "trained")
        state = json.loads(next(self.root.rglob("latest.json")).read_text())
        self.assertEqual(sorted(state["jobs"].values()), ["holdout", "train"])

    def test_reject_duplicates_corruption_and_non_review_entries(self):
        self.ready()
        index = self.source.index()
        index["items"].append(index["items"][0])
        with self.assertRaises(ValueError):
            periodic.validate(index)
        index["items"][-1]["label"] = "failed"
        with self.assertRaises(ValueError):
            periodic.validate(index)
        self.data[next(iter(self.data))] = b"\xff\xd8changed\xff\xd9"
        with self.assertRaises(ValueError):
            self.check()
        self.fit.assert_not_called()
        self.assertFalse(list(self.root.rglob("*.jpg")))

    def test_reject_change_or_error_mid_run_without_committing(self):
        self.ready()
        def changed(manifest, target):
            self.simulate(manifest, target)
            self.store.remove_case("printer", "normal", next(iter(self.data)))
        self.fit.side_effect = changed
        self.assertEqual(self.check(), "changed")
        self.add("replacement")
        self.fit.side_effect = RuntimeError("training unavailable")
        with self.assertRaises(RuntimeError):
            self.check()
        for pattern in ("*.jpg", "latest.json", "report.json"):
            self.assertFalse(list(self.root.rglob(pattern)))
        self.fit.side_effect = self.simulate
        self.assertEqual(self.check(), "trained")
