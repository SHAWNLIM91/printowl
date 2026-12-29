"""AT-47 configuration and collector tests. No devices or network."""
from contextlib import redirect_stdout
from datetime import datetime, timezone, timedelta
from io import StringIO
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

from guardian.__main__ import installed_main
from guardian.server import App, _camera_monitors
from guardian.store import Store

ROOT = Path(__file__).resolve().parents[1]


class UbuntuTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.base = Path(root.name).resolve()
        self.config, self.data = self.base / "cfg", self.base / "data"
        for directory in (self.config, self.data):
            directory.mkdir(mode=0o700)
        self.write("printer.env", "PRINTOWL_P1S_HOST=192.168.2.11\nPRINTOWL_P1S_SERIAL=PRINTERFIXTURE")
        self.write("access-code", "SECRET-SENTINEL")
        self.write("remote.json", json.dumps({"owner": "owner@example.org", "hostname": "lab.example.ts.net:8443"}))
        self.opts = ["--config-dir", str(self.config), "--data-dir", str(self.data)]
        tls = patch("guardian.ubuntu.build_tls_context")
        self.tls = tls.start()
        self.addCleanup(tls.stop)
        console = redirect_stdout(StringIO())
        self.output = console.__enter__()
        self.addCleanup(console.__exit__, None, None, None)

    def write(self, name, value):
        path = self.config / name
        path.write_text(value)
        path.chmod(0o600)
        return path

    def test_check_is_passive_and_serve_requires_both_loopback_ports(self):
        with patch("guardian.server.serve") as serve, patch("socket.socket", side_effect=AssertionError):
            self.assertEqual(installed_main(["ubuntu", "check", *self.opts]), 0)
            serve.assert_not_called()
            self.tls.assert_called_once_with(self.config / "printer.cer")
            self.assertFalse(list(self.data.iterdir()))
            self.assertEqual(installed_main(["ubuntu", "serve", *self.opts]), 0)
            kw = serve.call_args.kwargs
            self.assertEqual((kw["host"], kw["port"]), ("127.0.0.1", 8765))
            self.assertTrue(kw["require_remote"] and kw["camera_enabled"])
            self.assertTrue(kw["wait_for_layer"])
            self.assertIsNone(kw["scout_model"])
            self.assertIsNone(kw["recording_dir"])
            self.assertEqual(kw["remote_config"]["hostname"], "lab.example.ts.net:8443")
        for private in ("SECRET-SENTINEL", "PRINTERFIXTURE", "owner@example.org", "192.168.2.11"):
            self.assertNotIn(private, self.output.getvalue())

    def test_unsafe_files_and_unknown_options_stop_before_collection(self):
        with patch("guardian.server.serve") as serve:
            for name, value in (("monitor.json", '{"record":"true"}'),
                                ("monitor.json", '{"send":true}'),
                                ("monitor.json", '{"scout":true}'),
                                ("monitor.json", '{"record":true}'),
                                ("remote.json", '{"owner":"me","hostname":"example.org"}'),
                                ("remote.json", '{"owner":"me","hostname":"lab.example.ts.net","port":8765}'),
                                ("printer.env", "PRINTOWL_P1S_HOST=127.0.0.1\nPRINTOWL_P1S_SERIAL=DEVICE1")):
                with self.subTest(name=name, value=value):
                    path = self.config / name
                    previous = path.read_text() if path.exists() else None
                    self.write(name, value)
                    with self.assertRaises(SystemExit):
                        installed_main(["ubuntu", "serve", *self.opts])
                    if previous is None:
                        path.unlink()
                    else:
                        self.write(name, previous)
            code = self.config / "access-code"
            code.chmod(0o644)
            with self.assertRaises(SystemExit):
                installed_main(["ubuntu", "serve", *self.opts])
            code.unlink()
            code.symlink_to(self.config / "printer.env")
            with self.assertRaises(SystemExit):
                installed_main(["ubuntu", "serve", *self.opts])
            serve.assert_not_called()

    def test_monitor_choices_and_private_recording_location(self):
        folder = self.data / "videos"
        folder.mkdir(mode=0o700)
        self.write("monitor.json", '{"record":true}')
        store = Store()
        self.addCleanup(store.close)
        app = App(store)
        with patch("guardian.server.serve") as serve, patch("guardian.server.sys.platform", "linux"):
            installed_main(["ubuntu", "serve", *self.opts])
            self.assertEqual(serve.call_args.kwargs["recording_dir"], folder)
            _camera_monitors(app, folder, self.data / "obico.onnx")
            self.assertEqual(app.scout.model_path, self.data / "obico.onnx")
            self.assertEqual(app.auto_vision.interval, 300)
            self.assertEqual(app.recorder.root, folder)
            self.assertEqual(app.auto_vision.report, app.recorder.report)
            self.assertFalse(app.pause_enabled)
            folder.chmod(0o755)
            with self.assertRaises(SystemExit):
                installed_main(["ubuntu", "check", *self.opts])

    def test_linux_cpu_vision_uses_extended_timeout(self):
        from guardian import local_vision
        with patch.object(local_vision, "platform", "linux"), patch.object(local_vision.client, "HTTPConnection") as http:
            http.side_effect = OSError
            local_vision.analyze_frame(b"\xff\xd8image\xff\xd9")
            http.assert_called_once_with("127.0.0.1", 11434, timeout=180)

    def test_ubuntu_waits_for_actual_layer_even_without_scout(self):
        store = Store()
        self.addCleanup(store.close)
        now = datetime.now(timezone.utc)
        link, camera = Mock(), Mock()
        link.active_print.return_value = ("job", now)
        link.layer_started.return_value = False
        camera.latest_frame.return_value = Mock(received_at=now.isoformat(), frame_id="a" * 64, jpeg=b"fixture")
        app = App(store, link=link, camera=camera)
        app.wait_for_layer = True
        self.assertIsNone(app._vision_sample())
        self.assertIsNotNone(app._vision_sample(recording=True))
        link.layer_started.return_value = True
        self.assertIsNotNone(app._vision_sample())

    def test_template_runs_same_checked_profile(self):
        unit = (ROOT / "packaging/linux/printowl.service").read_text()
        self.assertIn("/venv/bin/printowl ubuntu serve", unit)
        self.assertIn("UMask=0077", unit)
        self.assertNotIn("ACCESS_CODE", unit)
        self.assertNotIn("0.0.0.0", unit)


class WindowsUpdateGuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = runpy.run_path(str(ROOT / "packaging/windows/wait_for_idle.py"))

    def test_idle_requires_fresh_raw_state_on_all_printers(self):
        stamp = datetime.now(timezone.utc)
        directory = [{"id": "main", "state": "COMPLETED"}]
        raw = {"updated_at": stamp.isoformat(), "value": "FINISH"}
        report = {"connection": {"state": "receiving"}, "last_report": {"freshness": "fresh",
                  "received_at": stamp.isoformat()}, "snapshot": {"values": {"raw_state": raw}}}
        def read(path):
            return {"printers": directory} if path == "/api/printers" else report
        self.assertEqual(self.guard["idle_report"](read), {"main": stamp})
        for value in ("RUNNING", "PAUSE", "PREPARE", "UNKNOWN", "SLICING"):
            raw["value"] = value
            self.assertIsNone(self.guard["idle_report"](read))
        raw["value"] = "IDLE"
        raw["updated_at"] = (stamp - timedelta(minutes=4)).isoformat()
        self.assertIsNone(self.guard["idle_report"](read))
        raw["updated_at"] = stamp.isoformat()
        directory.append({"id": "extra", "state": "PRINTING"})
        self.assertIsNone(self.guard["idle_report"](read))
        directory.pop()
        report["last_report"]["freshness"] = "stale"
        self.assertIsNone(self.guard["idle_report"](read))

    def test_no_restart_on_repeated_timeout_or_interrupted_read(self):
        for readings, allowed in (([1, 1], False), ([1, None, 2], False), ([1, 2], True)):
            fetch = Mock(side_effect=[{"main": x} if x else OSError() for x in readings])
            with redirect_stdout(StringIO()):
                self.assertEqual(self.guard["wait"](fetch, Mock(), len(readings)), allowed)
