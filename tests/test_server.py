"""Loopback dashboard checks: scenario switching, labels, forms and the live boundary (AT-16/25 mock scope)."""

from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
from queue import Queue
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from guardian import __version__
from guardian.__main__ import installed_main
from guardian.p1s_camera import CameraFrame
from guardian.remote_read import make_remote_server
from guardian.desktop_instance import desktop_instance
from guardian.live_link import LiveLink
from guardian.p1s_lan import LanConfig, Secret
from guardian.scenarios import CATALOGUE, REPLAY_SCENARIOS
from guardian.server import make_server, serve
from guardian.store import Store


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


NO_REDIRECT = build_opener(_NoRedirect)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Store()
        cls.server = make_server(cls.store, "127.0.0.1", 0)
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.store.close()

    def get(self, path):
        with urlopen(self.base + path, timeout=5) as response:
            return response.status, response.read().decode("utf-8")

    def post(self, path, form, *, origin=None):
        request = Request(self.base + path, data=urlencode(form).encode("utf-8"), method="POST")
        if origin:
            request.add_header("Origin", origin)
        try:
            with NO_REDIRECT.open(request, timeout=5) as response:
                return response.status, response.headers.get("Location"), response.read().decode("utf-8")
        except HTTPError as error:
            return error.code, error.headers.get("Location"), error.read().decode("utf-8")

    def test_binds_loopback_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        with self.assertRaises(ValueError):
            make_server(Store(), "0.0.0.0", 0)

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "evals/vision/tangle/ubuntu_idle.py").is_file(),
                         "development trainer only")
    def test_ubuntu_learning_reads_only_reviewed_evidence_while_idle(self):
        from evals.vision.tangle import ubuntu_idle
        store = Store()
        self.addCleanup(store.close)
        link = LiveLink(LanConfig(host="192.168.50.21", serial="P1SDEMO"), Secret("mock"), store)
        link.session_started_at = datetime.now(timezone.utc).isoformat()
        server = make_server(store, "127.0.0.1", 0, link=link)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        device = server.RequestHandlerClass.app._printer_key()
        jpeg = b"\xff\xd8loopback\xff\xd9"
        digest = hashlib.sha256(jpeg).hexdigest()
        store.stage_vision_example(device, "a", digest, jpeg)
        self.assertTrue(link.handle_payload(b'{"print":{"task_id":"1","gcode_state":"FINISH"}}'))
        with patch.object(ubuntu_idle, "PORT", server.server_address[1]), \
                patch.object(ubuntu_idle, "available", return_value=10*ubuntu_idle.GIB), \
                patch.object(ubuntu_idle.shutil, "disk_usage", return_value=Mock(free=8*ubuntu_idle.GIB)):
            source = ubuntu_idle.LocalReviews()
            self.assertEqual(source.index()["items"], [])
            store.review_vision(device, dict(incident_id="a", job_key="test", detail={"frame_ids": [digest]}),
                                datetime.now(timezone.utc).isoformat())
            self.assertEqual(source.index()["items"][0]["label"], "normal")
            self.assertEqual(source.photo(digest), jpeg)
            self.assertTrue(link.handle_payload(b'{"print":{"task_id":"2","gcode_state":"RUNNING"}}'))
            with self.assertRaises(ubuntu_idle.Deferred):
                source.photo(digest)

    @unittest.skipUnless(sys.platform == "darwin", "Mac launcher only")
    def test_mac_launcher_reuses_a_ready_dashboard_and_reclaims_lock_after_exit(self):
        with TemporaryDirectory() as directory:
            db = Path(directory) / "isolated.sqlite3"
            path = db.with_suffix(".desktop.lock")
            with desktop_instance(path) as original:
                self.assertIsNone(original.address)
                original.publish(self.server.server_address[1])
                output = StringIO()
                with (patch("guardian.__main__.installed_db", return_value=db),
                      patch("guardian.__main__.serve") as duplicate,
                      redirect_stdout(output)):
                    result = installed_main(["serve", "--port", "0", "--reuse-running"])
                self.assertEqual(result, 0)
                self.assertEqual(output.getvalue(), f"PRINTOWL_EXISTING={self.base}/\n")
                duplicate.assert_not_called()

            with desktop_instance(path) as replacement:
                self.assertIsNone(replacement.address)

    def test_occupied_remote_port_keeps_new_local_dashboard_running(self):
        occupied_port = self.server.server_address[1]
        owner = "fixture-owner@example.invalid"
        hostname = "mac.fixture.ts.net:8443"
        config = {"owner": owner, "hostname": hostname, "port": occupied_port}
        ready = Queue()
        notices = []
        listeners = []

        def record_server(*args, **kwargs):
            listener = make_server(*args, **kwargs)
            listeners.append(listener)
            return listener

        def run_dashboard(db_path):
            try:
                serve(db_path, port=0, remote_config=config, on_ready=ready.put, on_notice=notices.append)
            except Exception as error:
                ready.put(error)

        with TemporaryDirectory() as directory, patch("guardian.server.make_server", side_effect=record_server):
            worker = threading.Thread(target=run_dashboard, args=(Path(directory) / "isolated.sqlite3",), daemon=True)
            worker.start()
            result = ready.get(timeout=5)
            if isinstance(result, Exception):
                worker.join(timeout=5)
                raise result
            try:
                self.assertNotEqual(result, occupied_port)
                with urlopen(f"http://127.0.0.1:{result}/?view=print", timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn("프린터 미연결", response.read().decode("utf-8"))
                self.assertEqual(self.get("/?view=print")[0], 200)
                self.assertEqual(len(notices), 1)
                self.assertNotIn(owner, notices[0])
                self.assertNotIn(hostname, notices[0])
            finally:
                listeners[0].shutdown()
                worker.join(timeout=5)
            self.assertFalse(worker.is_alive())

    def test_ubuntu_relay_is_required_before_starting_any_collection(self):
        relay = {"owner": "demo@example.org", "hostname": "lab.example.ts.net:8443",
                 "port": self.server.server_address[1]}
        with patch.object(LiveLink, "start") as start, patch("guardian.p1s_camera.CameraLink.start") as camera:
            with self.assertRaises(RuntimeError):
                serve(":memory:", port=0, lan_config=LanConfig(host="192.168.1.3", serial="P1STEST"),
                      secret=Secret("mock"), camera_enabled=True, remote_config=relay, require_remote=True)
            start.assert_not_called()
            camera.assert_not_called()

    def test_ubuntu_mac_and_iphone_read_the_same_relay(self):
        # Exercise the real HTTP handlers using only synthetic printer data.
        relay = {"owner": "owner@example.org", "hostname": "lab.example.ts.net:8443", "port": 0}
        listeners = []
        def capture(**kwargs):
            listener = make_remote_server(**kwargs)
            listeners.append(listener)
            return listener

        def report(link):
            payload = {"print": {"task_id": "1", "gcode_state": "RUNNING", "mc_percent": 42,
                                 "layer_num": 8, "total_layer_num": 20}}
            self.assertTrue(link.handle_payload(json.dumps(payload).encode()))

        def request(path, owner=relay["owner"], expected=200):
            conn = HTTPConnection(*listeners[0].server_address, timeout=5)
            try:
                conn.request("GET", path, headers={"Host": relay["hostname"], "Tailscale-User-Login": owner})
                with conn.getresponse() as resp:
                    self.assertEqual(resp.status, expected, path)
                    self.assertEqual(resp.getheader("Cache-Control"), "no-store")
                    return resp.read()
            finally:
                conn.close()

        def verify(_port):
            self.assertEqual(listeners[0].server_address[0], "127.0.0.1")
            request("/api/v1/print", "stranger@example.org", 403)
            page = request("/")
            self.assertIn(b"/api/v1/print", page)
            info = json.loads(request("/api/v1/version"))
            self.assertEqual(info["version"], __version__)
            self.assertTrue({"job_months", "vision_review", "maintenance_hours", "maintenance_edit",
                             "native_push", "part_maintenance", "spool_registration", "active_filament"}
                            <= set(info["capabilities"]))
            self.assertEqual(json.loads(request("/api/v1/printers"))["printers"][0]["id"], "main")
            self.assertIn(b'id="learning-card"', page)
            received = json.loads(request("/api/v1/print"))
            summary = received["vision"]["learning"]
            self.assertEqual(summary, dict(normal=0, loose_filament=0, general=0, normal_jobs=0,
                                          loose_filament_jobs=0, midnight=False, tangle_saved=False,
                                          last_trained_at=None))
            mac = received["print"]
            iphone = json.loads(request("/api/v1/print"))["print"]
            self.assertEqual(mac, iphone)
            self.assertEqual(mac["progress_pct"], 42)
            self.assertEqual(mac["camera"]["frame_id"], frame.frame_id)
            url = "/api/v1/frame.jpg?frame=" + frame.frame_id
            self.assertEqual(request(url), frame.jpeg)
            camera.latest_frame.return_value = None
            request(url, expected=404)
            for section in ("dashboard", "jobs", "preflight", "materials", "maintenance"):
                self.assertEqual(json.loads(request("/api/v1/views/" + section))["section"], section)
            raise KeyboardInterrupt  # Normal service shutdown path

        now = datetime.now(timezone.utc).isoformat()
        jpeg = b"\xff\xd8synthetic-camera\xff\xd9"
        frame = CameraFrame(jpeg, hashlib.sha256(jpeg).hexdigest(), now, 16, 16)
        camera = Mock()
        camera.latest_frame.return_value = frame
        camera.snapshot.return_value = dict(fresh=True, state="receiving", received_at=now, frame_id=frame.frame_id)
        with patch("guardian.remote_read.make_remote_server", side_effect=capture), \
             patch("guardian.p1s_camera.CameraLink", return_value=camera), \
             patch.object(LiveLink, "start", report), patch("guardian.auto_vision.AutoVision.start"), \
             patch("guardian.push_monitor.watch_push"), redirect_stdout(StringIO()):
            serve(":memory:", port=0, lan_config=LanConfig(host="192.168.1.3", serial="P1STEST"),
                  secret=Secret("mock"), camera_enabled=True, remote_config=relay,
                  require_remote=True, on_ready=verify)
        camera.stop.assert_called_once()

    def test_default_is_unconnected_live_and_test_data_requires_selection(self):
        for path in ("/", "/?view=print", "/?scenario=invalid&view=print"):
            with self.subTest(path=path):
                _, page = self.get(path)
                self.assertIn("프린터 미연결", page)
                self.assertNotIn("mock-printing-normal", page)
                self.assertNotIn("replay-microsd-sample", page)
                self.assertNotIn("<progress", page)

        _, raw = self.get("/api/state")
        state = json.loads(raw)
        self.assertEqual(state["source"], "live-lan")
        self.assertTrue(state["empty"])
        _, settings = self.get("/?view=settings")
        self.assertIn("id='test-tools'><summary>테스트 도구</summary>", settings)
        self.assertIn("scenario=mock-printing-normal", settings)
        self.assertIn("name='document' rows='8' required></textarea>", settings)

    def test_add_switch_edit_remove_loopback(self):
        from guardian.fleet import PrinterFleet
        from guardian.printer_setup import PrinterSetup
        from guardian.server import App

        def make_setup(store, **kwargs):
            def link(config, secret):
                reader = LiveLink(config, secret, store)
                reader.start = Mock()
                return reader
            return PrinterSetup(store, link_factory=link, **kwargs)

        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "dashboard.sqlite3")
            link = LiveLink(LanConfig(host="192.168.2.3", serial="P1SFIRST"), Secret("fixture"), store)
            primary = App(store, link=link)
            fleet = PrinterFleet(primary, vault=Mock(supported=True), setup_factory=make_setup)
            try:
                with patch.object(self.server.RequestHandlerClass, "app", primary):
                    settings = self.get("/?view=settings")[1]
                    self.assertIn("action='/printer/add'", settings)
                    self.assertNotIn("프린터 선택", settings)
                    form = {"host": "192.168.2.5", "serial": "P1SSECOND", "access_code": "demo-code", "name": "작업실"}
                    self.assertEqual(self.post("/printer/add", form)[0], 403)
                    status, location, body = self.post("/printer/add", form, origin=self.base)
                    self.assertEqual(status, 303)
                    self.assertNotIn(form["access_code"], location + body)
                    base = location.split("/?")[0]
                    self.assertTrue(base.startswith("/p/p1s-"))
                    settings = self.get(location)[1]
                    self.assertIn("프린터 선택", settings)
                    self.assertIn("작업실", settings)
                    self.assertNotIn(form["access_code"], settings)
                    for part in ("action='" + base + "/printer/remove", "href='" + base + "/?",
                                 "data-refresh='" + base + "/ui/printer-diagnostics"):
                        self.assertIn(part, settings)
                    page = self.get(base + "/?view=print")[1]
                    self.assertIn("fetch('" + base + "/api/camera'", page)
                    self.assertIn(base + "/camera/frame.jpg?frame=", page)
                    self.assertEqual(self.post(base + "/printer/remove", {}, origin="https://other.example")[0], 403)
                    self.assertEqual(len(fleet.members()), 2)
                    self.assertEqual(self.post(base + "/printer/remove", {}, origin=self.base)[0], 303)
                    self.assertEqual(len(fleet.members()), 1)
                    with self.assertRaises(HTTPError) as error:
                        self.get(base + "/api/camera")
                    self.assertEqual(error.exception.code, 404)
            finally:
                fleet.close()
                store.close()

    def test_printer_registration_requires_origin_and_never_echoes_code(self):
        setup = Mock(supported=True)
        setup.active.return_value = (None, None)
        setup.saved.return_value = None
        setup.error.return_value = None
        code = "test-only-code"
        form = {"host": "192.168.50.2", "serial": "P1S123ABC", "access_code": code, "camera": "on"}
        app = self.server.RequestHandlerClass.app
        with patch.object(app, "printer_setup", setup):
            status, _, body = self.post("/printer/register", form, origin="https://not-the-dashboard.example")
            self.assertEqual(status, 403)
            self.assertNotIn(code, body)
            setup.register.assert_not_called()
            status, location, body = self.post("/printer/register", form, origin=self.base)
            self.assertEqual(status, 303)
            self.assertIn("view=settings", location)
            self.assertNotIn(code, location + body)
            setup.register.assert_called_once_with("192.168.50.2", "P1S123ABC", code, True)
            self.assertNotIn(code, self.get(location)[1])
            self.assertNotIn(code, self.get("/ui/printer-diagnostics")[1])

    def test_microsd_checks_are_local_device_scoped_user_records(self):
        app = self.server.RequestHandlerClass.app
        first = LiveLink(LanConfig(host="192.168.1.5", serial="P1SSTORE01"), Secret("fixture"), self.store)
        second = LiveLink(LanConfig(host="192.168.1.6", serial="P1SSTORE02"), Secret("fixture"), self.store)
        first.handle_payload(b'{"print":{"gcode_state":"IDLE","sdcard":true,"print_error":0}}')
        with patch.object(app, "_static_connections", (first, None)):
            _, page = self.get("/?view=preflight")
            self.assertIn("action='/microsd/checks'", page)
            key = app._microsd_device_key()
            form = {"scenario": "lan", "device_key": key, "read": "confirmed", "write": "failed"}
            self.assertEqual(self.post("/microsd/checks", form)[0], 403)
            status, location, _ = self.post("/microsd/checks", form, origin=self.base)
            self.assertEqual(status, 303)
            self.assertTrue(location.endswith("#microsd-checks"))
            _, page = self.get(location)
            self.assertIn("확인 성공 · 사용자 입력", page)
            self.assertIn("확인 실패 · 사용자 입력", page)

            automatic, manual = app.remote_view("preflight")["cards"][:2]
            self.assertEqual(automatic["status"], "확인 필요")
            self.assertEqual([row["value"] for row in automatic["rows"][1:3]], ["확인 근거 없음"] * 2)
            self.assertIn("확인 성공 · 사용자 입력", manual["rows"][0]["value"])
            self.assertIn("확인 실패 · 사용자 입력", manual["rows"][1]["value"])

        with patch.object(app, "_static_connections", (second, None)):
            status, location, _ = self.post("/microsd/checks", form, origin=self.base)
            self.assertEqual(status, 303)
            self.assertIn("msg_level=warn", location)
            self.assertEqual(self.store.microsd_checks(app._microsd_device_key()), [])
            self.assertEqual(len(self.store.microsd_checks(key)), 2)

    def test_live_job_list_excludes_old_mock_and_replay_records(self):
        for key, source in (("fixture-mock", "mock"), ("fixture-replay", "replay"), ("device-job", "live-lan")):
            self.store.upsert_job(key, source=source, job_id=key)
        # These fixtures carry no observed time, so they live under the explicit undated tab.
        _, live = self.get("/?view=jobs&month=undated")
        self.assertIn("device-job", live)
        self.assertNotIn("fixture-mock", live)
        self.assertNotIn("fixture-replay", live)
        _, mock = self.get("/?view=jobs&scenario=mock-printing-normal&month=undated")
        self.assertIn("fixture-mock", mock)
        self.assertIn("fixture-replay", mock)
        self.assertNotIn("device-job", mock)

    def test_dashboard_switches_between_normal_mock_and_incident_replay(self):
        status, normal = self.get("/?scenario=mock-printing-normal")
        self.assertEqual(status, 200)
        self.assertIn("<h1 class='page-title'>대시보드</h1>", normal)
        self.assertIn('aria-label="출력 진행률" max="100" value="41"', normal)
        self.assertIn("실기 연결 없음", normal)
        self.assertIn("출력 중", normal)
        self.assertIn("진행 가능", normal)
        self.assertIn("감시 중", normal)

        # The public checkout ships the synthetic replay only. Exercise both
        # fixtures in development without exporting a real incident record.
        self.assertIn("replay-microsd-sample", dict(REPLAY_SCENARIOS))
        for scenario, _ in REPLAY_SCENARIOS:
            with self.subTest(scenario=scenario):
                status, replay = self.get("/?scenario=" + scenario)
                self.assertEqual(status, 200)
                self.assertIn("재생", replay)
                self.assertIn("접근 불가", replay)          # 원격
                self.assertIn("연결됨", replay)             # 로컬
                self.assertIn("0x0500C010", replay)
                self.assertIn("인과관계 미확정", replay)
                if scenario == "replay-2026-12-08":
                    self.assertIn("확인 필요", replay)
                    self.assertIn("기록에 시각 없음", replay)
                else:
                    self.assertIn("합성 microSD 오류 예시", replay)
                    self.assertIn("출력 보류", replay)
                    self.assertIn("synthetic-storage-example", replay)
                for forbidden in ("NAS 연결 성공", "P1S 연결됨", "실기 검증 완료"):
                    self.assertNotIn(forbidden, replay)
                    self.assertNotIn(forbidden, normal)

    def test_dashboard_navigation_keeps_forms_in_their_views(self):
        _, overview = self.get("/?scenario=mock-printing-normal")
        self.assertIn("id='diagnostics'", overview)
        self.assertIn("action='/studio/open'", overview)
        for view, action in (("jobs", "/jobs/annotate"), ("materials", "/spools"),
                             ("maintenance", "/maintenance"), ("settings", "/live")):
            with self.subTest(view=view):
                _, page = self.get("/?scenario=mock-printing-normal&view=" + view)
                self.assertIn("view=%s' aria-current='page'" % view, page)
                self.assertIn("action='%s'" % action, page)
                self.assertNotIn("action='%s'" % action, overview)

    def test_mobile_print_view_marks_source_and_keeps_camera_separate(self):
        _, mock = self.get("/?view=print&scenario=mock-printing-normal")
        self.assertIn("view=print' aria-current='page'", mock)
        self.assertIn("value='41' max='100'", mock)
        self.assertIn("211 / 520", mock)
        self.assertIn("모의 데이터", mock)
        self.assertNotIn("action='/camera/vision'", mock)
        self.assertNotIn("src='/camera/frame.jpg", mock)

        _, live = self.get("/?view=print&scenario=lan")
        self.assertIn("프린터 미연결", live)
        self.assertIn("카메라 수신 미설정", live)
        self.assertIn("action='/camera/vision'", live)
        self.assertNotIn("src='/camera/frame.jpg", live)

    def test_anomaly_scenario_shows_mock_control_and_toggle_blocks_it(self):
        _, off = self.get("/?scenario=mock-anomaly&auto_pause=off")
        self.assertIn("이상 확인", off)
        self.assertIn("차단(알림 전용 유지)", off)
        self.assertIn("제어 시도 없음", off)

        _, on = self.get("/?scenario=mock-anomaly&auto_pause=on")
        self.assertIn("통신 수락", on)
        self.assertIn("일시정지 관측 · 검증 완료", on)
        self.assertIn("모의 제어", on)
        self.assertIn("실기 어댑터는 없습니다", on)

        _, state = self.get("/api/state?scenario=mock-anomaly&auto_pause=on")
        payload = json.loads(state)
        self.assertEqual(payload["source"], "mock")
        self.assertFalse(payload["real_device"])
        self.assertEqual(payload["control"]["attempt"]["adapter"], "mock")

    def test_every_catalogue_entry_renders(self):
        for name in CATALOGUE:
            with self.subTest(name=name):
                status, body = self.get("/?" + urlencode({"scenario": name, "auto_pause": "on"}))
                self.assertEqual(status, 200)
                self.assertIn(CATALOGUE[name]["title"], body)
        status, body = self.get("/?scenario=does-not-exist")
        self.assertEqual(status, 200)
        self.assertIn(CATALOGUE["lan"]["title"], body)

    def test_live_slot_is_empty_until_a_normalized_document_is_posted(self):
        _, empty = self.get("/?scenario=live")
        self.assertIn("Live 입력 없음", empty)
        self.assertIn("설정에서 정규화 JSON 입력", empty)

        document = {"device_id": "p1s-local", "observations": [{
            "received_at": "2000-01-01T00:00:00+00:00", "local_access": "connected", "cloud_access": "unknown",
            "lan_access_code": "sentinel-secret",
            "job": {"id": "live-job", "state": "PRINTING", "progress_pct": 3}, "storage": {"mounted": True},
        }]}
        status, location, _ = self.post("/live", {"document": json.dumps(document), "auto_pause": "off"})
        self.assertEqual(status, 303)
        self.assertIn("scenario=live", location)
        _, page = self.get("/?scenario=live")
        self.assertIn("Live(정규화 입력)", page)
        self.assertIn("갱신 지연", page)            # 2000년 관측은 stale
        self.assertIn("연결 유실", page)
        _, overview = self.get("/ui/overview?scenario=live")
        self.assertIn('aria-label="출력 진행률" max="100" value="3"', overview)
        self.assertIn("마지막 관측값", overview)
        self.assertIn("상태 수신이 끊겼습니다", overview)
        self.assertNotIn("<form", overview)
        self.assertNotIn("sentinel-secret", page)
        _, api = self.get("/api/state?scenario=live")
        self.assertNotIn("sentinel-secret", api)

        status, _, body = self.post("/live", {"document": "not json"})
        self.assertEqual(status, 400)
        self.assertIn("입력을 처리할 수 없습니다", body)

    def test_spool_maintenance_hours_and_job_annotation_round_trip(self):
        form = {"scenario": "mock-printing-normal", "auto_pause": "off", "maker": "Bambu Lab", "product": "PLA Matte",
                "material": "PLA", "color": "흰색", "opened_on": "2026-11-20", "storage": "밀봉+제습제"}
        status, location, _ = self.post("/spools", form)
        self.assertEqual(status, 303)
        _, page = self.get(location)
        self.assertIn("PLA Matte", page)
        self.assertIn("정보 부족", page)   # last_dried_on not given
        spool_id = self.store.list_spools()[-1]["id"]

        status, location, _ = self.post("/maintenance", {"scenario": "mock-printing-normal", "part": "노즐·핫엔드", "kind": "청소",
                                                         "performed_on": "2026-12-01", "note": "콜드 풀"})
        self.assertEqual(status, 303)
        _, page = self.get(location)
        self.assertIn("콜드 풀", page)

        status, location, _ = self.post("/maintenance", {"scenario": "mock-printing-normal", "part": "특수 노즐",
                                                         "kind": "교체", "performed_on": "2026-12-03",
                                                         "performed_time": "14:20", "hours_at": "624",
                                                         "hours_source": "장비 화면"})
        self.assertEqual(status, 303)
        _, page = self.get(location)
        self.assertIn("특수 노즐 · 최근 교체 2026-12-03 14:20", page)
        self.assertIn("624 h (장비 화면)", page)
        self.assertIn("<option value='특수 노즐'>", page)
        self.assertIn("콜드 풀", page)

        status, location, _ = self.post("/hours", {"scenario": "mock-printing-normal", "hours": "625", "as_of": "2026-12-08",
                                                   "source": "장비 화면 확인"})
        self.assertEqual(status, 303)
        _, page = self.get(location)
        self.assertIn("625시간", page)
        self.assertIn("장비 화면 확인", page)

        self.get("/?scenario=mock-printing-normal")  # ensure the job row exists
        status, location, _ = self.post("/jobs/annotate", {"scenario": "mock-printing-normal", "job_key": "mock:mock-job-0001",
                                                           "spool_id": str(spool_id), "result_note": "진행 중",
                                                           "user_check_note": "노즐 주변 이상 없음"})
        self.assertEqual(status, 303)
        _, page = self.get(location)
        self.assertIn("노즐 주변 이상 없음", page)
        self.assertIn("#%d Bambu Lab PLA Matte PLA" % spool_id, page)

        status, _, _ = self.post("/hours", {"hours": "x", "as_of": "", "source": ""})
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
