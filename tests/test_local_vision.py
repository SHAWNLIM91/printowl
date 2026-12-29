"""Offline checks for the local Vision transport and model response boundary."""

import base64
import hashlib
import json
from http import client
import unittest
from unittest.mock import MagicMock, patch

from guardian.local_vision import MODEL, analyze_frame


JPEG = b"\xff\xd8mock-frame\xff\xd9"
LOCAL_MODEL = {"details": {"format": "gguf"}, "capabilities": ["vision"]}


def reply(finding, quality, observation="출력판 위에 필라멘트가 보입니다."):
    return {"done": True, "done_reason": "stop", "message": {"content": json.dumps({
        "finding": finding, "quality": quality, "observation": observation,
    })}}


class TestLocalVision(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(client, "HTTPConnection")
        self.addCleanup(patcher.stop)
        self.http = patcher.start()
        self.responses = self.http.return_value.getresponse

    def respond(self, payload, status=200):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = status
        response.read.return_value = json.dumps(payload).encode()
        return response

    def test_only_the_checked_local_model_gets_an_in_memory_frame(self):
        self.responses.side_effect = [self.respond(LOCAL_MODEL), self.respond(reply("loose_filament", "ok"))]

        with patch("guardian.local_vision.platform", "darwin"):
            result = analyze_frame(JPEG)

        self.assertEqual(result["model"], MODEL)
        self.assertEqual(result["finding"], "loose_filament")
        self.assertEqual(result["frame_id"], hashlib.sha256(JPEG).hexdigest())
        self.assertIsNone(result["error"])
        self.http.assert_called_once_with("127.0.0.1", 11434, timeout=60)
        requests = self.http.return_value.request.call_args_list
        self.assertEqual([call.args[:2] for call in requests], [("POST", "/api/show"), ("POST", "/api/chat")])
        self.assertEqual(json.loads(requests[0].args[2]), {"model": MODEL})
        body = json.loads(requests[1].args[2])
        self.assertNotIn("tools", body)
        self.assertEqual(base64.b64decode(body["messages"][0]["images"][0]), JPEG)

    def test_reviewed_reference_is_first_and_never_replaces_current_frame(self):
        self.responses.side_effect = [self.respond(LOCAL_MODEL), self.respond(reply("loose_filament", "ok"))]
        previous = b"\xff\xd8previous\xff\xd9"
        result = analyze_frame(JPEG, reference=previous)
        body = json.loads(self.http.return_value.request.call_args_list[-1].args[2])
        self.assertEqual(list(map(base64.b64decode, body["messages"][0]["images"])), [previous, JPEG])
        self.assertEqual(result["finding"], "loose_filament")
        self.assertEqual(result["frame_id"], hashlib.sha256(JPEG).hexdigest())

    def test_failure_and_comparison_keep_their_roles_and_only_current_evidence(self):
        failure = b"\xff\xd8old-tangle\xff\xd9"
        other = b"\xff\xd8comparison\xff\xd9"
        for role, instruction, finding, observation in (
            ("reference", "Similarity alone never proves normality", "normal", "중앙에 규칙적인 격자가 보입니다."),
            ("reference", "Check for new loose strands", "loose_filament", "격자 위에 불규칙한 실뭉치가 있습니다."),
            ("earlier", "Align plate landmarks", "unknown", "플레이트 기준점이 가려져 있습니다."),
        ):
            with self.subTest(role=role, finding=finding), patch("guardian.local_vision.platform", "darwin"):
                self.responses.side_effect = [self.respond(LOCAL_MODEL), self.respond(reply(finding, "ok", observation))]
                result = analyze_frame(JPEG, failure=failure, **{role: other})
                body = json.loads(self.http.return_value.request.call_args_list[-1].args[2])
                msg = body["messages"][0]
                self.assertEqual(list(map(base64.b64decode, msg["images"])), [failure, other, JPEG])
                self.assertIn("Image 1 is a past FAILURE", msg["content"])
                self.assertIn("Image 2 is", msg["content"])
                self.assertIn(instruction, msg["content"])
                self.assertIn("final image (image 3)", msg["content"])
                self.assertEqual(result["frame_id"], hashlib.sha256(JPEG).hexdigest())
                self.assertEqual(result["finding"], finding)
                self.assertEqual(result["observation"], observation)

    def test_windows_waits_longer_for_local_vision_and_honors_an_explicit_timeout(self):
        for options, expected in (({}, 180), ({"timeout": 75}, 75)):
            with self.subTest(options=options), patch("guardian.local_vision.platform", "win32"):
                self.http.reset_mock()
                self.responses.side_effect = [self.respond(LOCAL_MODEL), self.respond(reply("normal", "ok"))]
                self.assertEqual(analyze_frame(JPEG, **options)["finding"], "normal")
                self.http.assert_called_once_with("127.0.0.1", 11434, timeout=expected)

    def test_cloud_metadata_redirect_and_bad_frame_do_not_send_image(self):
        result = analyze_frame(b"not a JPEG")
        self.assertIsNotNone(result["error"])
        self.http.assert_not_called()
        for response in (self.respond({**LOCAL_MODEL, "remote_host": "https://example.com"}),
                         self.respond({}, status=307)):
            with self.subTest(status=response.status):
                self.http.reset_mock()
                self.responses.return_value = response
                result = analyze_frame(JPEG)
                self.assertEqual(result["finding"], "unknown")
                self.assertIsNotNone(result["error"])
                self.assertEqual(self.http.return_value.request.call_count, 1)
                self.assertEqual(self.http.return_value.request.call_args.args[1], "/api/show")

    def test_low_quality_cannot_turn_into_a_positive_or_normal_finding(self):
        for quality, expected in (("low", "unreadable"), ("unknown", "unknown")):
            with self.subTest(quality=quality):
                self.responses.side_effect = [self.respond(LOCAL_MODEL),
                                              self.respond(reply("loose_filament", quality))]
                result = analyze_frame(JPEG)
                self.assertEqual(result["finding"], expected)
                self.assertIsNone(result["error"])

    def test_incomplete_or_command_shaped_results_are_unknown(self):
        incomplete = reply("normal", "ok")
        incomplete["done_reason"] = "length"
        tool_output = reply("normal", "ok")
        tool_output["message"]["tool_calls"] = [{"function": {"name": "something"}}]
        for payload in (incomplete, tool_output, reply("forbidden", "ok")):
            with self.subTest(payload=payload):
                self.responses.side_effect = [self.respond(LOCAL_MODEL), self.respond(payload)]
                result = analyze_frame(JPEG)
                self.assertEqual(result["finding"], "unknown")
                self.assertEqual(result["observation"], "")
                self.assertIsNotNone(result["error"])


if __name__ == "__main__":
    unittest.main()
