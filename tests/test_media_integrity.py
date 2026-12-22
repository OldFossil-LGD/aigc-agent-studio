"""Regression tests for the technical gate, review binding and shot attribution."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import film_qc_gate as gate, media_qc


class MediaIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "local.fixture"
        self.path.write_bytes(b"test fixture, no actual media")
        self.identity = {"media_sha256": hashlib.sha256(self.path.read_bytes()).hexdigest(),
                         "media_byte_count": self.path.stat().st_size}
        self.video = {"codec_type": "video", "width": 320, "height": 180, "r_frame_rate": "24/1"}
        self.audio = {"codec_type": "audio", "codec_name": "aac"}

    def inspect(self, streams, expect, broken=None, duration="4.0"):
        def command(cmd):
            if cmd[0] == "probe":
                return 0, json.dumps({"format": {"duration": duration}, "streams": streams})
            if broken and broken in " ".join(cmd):
                return 1, "decoder stopped"
            return 0, ""

        with patch.multiple(gate, FFMPEG="filter", FFPROBE="probe", run=command):
            return gate.evaluate(str(self.path), expect)

    def test_audio_file_or_cover_art_cannot_pass_as_a_movie(self):
        cover = dict(self.video, disposition={"attached_pic": 1})
        for streams in ([self.audio], [cover, self.audio], [dict(self.video, width=0)]):
            with self.subTest(streams=streams):
                self.assertEqual(self.inspect(streams, {"ratio": "16:9"})["status"], "FAIL")
        cover["width"] = 180
        actual = self.inspect([cover, self.video, self.audio], {"ratio": "16:9"})
        self.assertEqual(actual["status"], "PASS")
        self.assertEqual(actual["facts"]["video_streams"], 1)

    def test_bad_expectations_never_default_to_a_pass(self):
        for expect in ({"ratio": "abc"}, {"ratio": "0:1"}, {"ratio": "1:0"},
                       {"fps": 0}, {"fps": float("nan")}, {"duration": float("inf")},
                       {"duration": "NaN"}, {"cuts": -1}, {"cuts": 0.5}, {"cut": 3}):
            with self.subTest(expect=expect):
                result = self.inspect([self.video, self.audio], expect)
                self.assertEqual(result["status"], "FAIL")
                json.dumps(result, allow_nan=False)

    def test_unusable_probe_values_cannot_pass(self):
        for duration in ("nan", "N/A", "-1"):
            with self.subTest(duration=duration):
                result = self.inspect([self.video], {"duration": 4}, duration=duration)
                self.assertEqual(result["status"], "FAIL")
                json.dumps(result, allow_nan=False)

    def test_failed_filter_is_not_a_clean_analysis(self):
        for name in ("blackdetect", "silencedetect", "showinfo"):
            with self.subTest(name=name):
                result = self.inspect([self.video, self.audio], {"cuts": 0}, broken=name)
                self.assertEqual(result["status"], "FAIL")
                self.assertIn("decoder stopped", str(result["failures"]))

    def test_no_audio_track_keeps_warning_and_identifies_tested_bytes(self):
        result = self.inspect([self.video], {"duration": 4}, broken="silencedetect")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("NO_AUDIO_TRACK", [w["code"] for w in result["warnings"]])
        for key, value in self.identity.items():
            self.assertEqual(result.get(key), value)
        self.assertEqual(result["review_status"], "NOT_VERIFIED")

    def test_missing_receipt_and_conflicting_output_are_controlled_errors(self):
        record = self.path.with_name("record.json")
        record.write_text("{}", encoding="utf-8-sig")
        for flags in (["--review-record", str(record), "--review-receipt", str(record.with_name("missing"))],
                      ["--review-record", str(record), "--json-out", str(record)],
                      ["--json-out", str(self.path)], ["--json-out", str(self.path.parent)]):
            with self.subTest(flags=flags):
                proc = subprocess.run([sys.executable, "-B", "-X", "utf8", gate.__file__, "--video",
                                       str(self.path), *flags], capture_output=True, text=True, encoding="utf-8")
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertEqual(self.path.read_bytes(), b"test fixture, no actual media")
                self.assertEqual(record.read_text(encoding="utf-8-sig"), "{}")

    def test_bad_review_input_replaces_stale_pass_on_disk(self):
        record = self.path.with_name("record.json")
        review = self.path.with_name("review.json")
        output = self.path.with_name("report.json")
        for data, receipt in [(b"{", None), (b"{}", b"["), (b"{}", None), (b"{}", b"\xff")]:
            with self.subTest(data=data, receipt=receipt):
                record.write_bytes(data)
                review.unlink(missing_ok=True)
                if receipt is not None:
                    review.write_bytes(receipt)
                output.write_bytes(b'{"status":"PASS"}')
                proc = subprocess.run([sys.executable, "-B", "-X", "utf8", gate.__file__, "--video",
                                       str(self.path), "--review-record", str(record), "--review-receipt",
                                       str(review), "--json-out", str(output)],
                                      capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(proc.returncode, 2, proc.stderr)
                report = json.loads(output.read_text(encoding="utf-8"))
                self.assertEqual(report, json.loads(proc.stdout))
                self.assertEqual((report["status"], report["review_status"]), ("ERROR", "NOT_VERIFIED"))

    def test_error_report_cannot_replace_hard_link_to_any_input(self):
        record = self.path.with_name("record.json")
        review = self.path.with_name("review.json")
        record.write_bytes(b"{")
        review.write_bytes(b"{}")
        for source in (self.path, record, review):
            with self.subTest(source=source):
                before = source.read_bytes()
                alias = source.with_suffix(".alias")
                alias.hardlink_to(source)
                proc = subprocess.run([sys.executable, "-B", "-X", "utf8", gate.__file__, "--video",
                                       str(self.path), "--review-record", str(record), "--review-receipt",
                                       str(review), "--json-out", str(alias)],
                                      capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertIn("must differ", json.loads(proc.stdout)["error"])
                self.assertTrue(alias.samefile(source))
                self.assertEqual(source.read_bytes(), before)

    def test_ambiguous_records_and_nested_receipt_fields_are_input_errors(self):
        record = self.path.with_name("record.json")
        receipt = self.path.with_name("receipt.json")
        out = self.path.with_name("report.json")
        for malformed in (record, receipt):
            record.write_bytes(b'{"version":1}')
            receipt.write_bytes(b'{}')
            malformed.write_bytes(b'{"layers":{"technical":{"status":"FAIL","status":"PASS"}}}')
            out.write_bytes(b'{"status":"PASS"}')
            with patch.object(sys, "argv", [gate.__file__, "--video", str(self.path),
                              "--review-record", str(record), "--review-receipt", str(receipt),
                              "--json-out", str(out)]), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(gate.main(), 2)
            self.assertEqual(json.loads(out.read_bytes())["status"], "ERROR")

    def test_wrapper_rejects_incomplete_or_incorrect_media_identity(self):
        good = dict(status="PASS", path=str(self.path), failures=[], **self.identity)
        for key in ("path", "media_sha256", "media_byte_count"):
            bad = good.copy()
            del bad[key]
            with self.subTest(missing=key):
                self.assert_invalid_pass(bad)
        for change in ({"media_sha256": "0" * 64}, {"media_byte_count": 1},
                       {"media_byte_count": float(self.identity["media_byte_count"])}):
            with self.subTest(change=change):
                self.assert_invalid_pass(dict(good, **change))
        self.path.write_bytes(b"")
        self.assert_invalid_pass(dict(good, media_sha256=hashlib.sha256(b"").hexdigest(), media_byte_count=0))
        self.path.unlink()
        self.assert_invalid_pass(good)

    def assert_invalid_pass(self, payload):
        with patch.object(media_qc, "run_gate", return_value=(0, payload)), contextlib.redirect_stdout(io.StringIO()) as out:
            code = media_qc.main(["--video", str(self.path), "--repair-plan"])
        report = json.loads(out.getvalue())
        self.assertEqual((code, report["status"], report["gate_exit_code"]), (1, "ERROR", 0))
        self.assertNotIn("repair_plan", report)

    def test_wrapper_rejects_same_path_same_size_replacement(self):
        payload = self.inspect([self.video], {"duration": 4})
        self.assertEqual(payload["status"], "PASS")
        self.path.write_bytes(b"x" * self.identity["media_byte_count"])
        self.assert_invalid_pass(payload)

    def test_wrapper_rejects_replacement_during_gate_even_if_new_bytes_match_report(self):
        def swap(video, expect):
            replacement = self.path.with_suffix(".new")
            replacement.write_bytes(b"x" * self.identity["media_byte_count"])
            replacement.replace(self.path)
            return 0, self.inspect([self.video], {"duration": 4})

        with patch.object(media_qc, "run_gate", side_effect=swap), contextlib.redirect_stdout(io.StringIO()) as out:
            code = media_qc.main(["--video", str(self.path)])
        report = json.loads(out.getvalue())
        self.assertEqual((code, report["status"], report["gate_result"]["status"]), (1, "ERROR", "PASS"))

    def test_wrapper_handles_fingerprint_read_errors(self):
        payload = self.inspect([self.video], {"duration": 4})
        with patch.object(media_qc, "_fingerprint", side_effect=OSError("read failed")):
            self.assert_invalid_pass(payload)

    def test_report_write_failure_is_visible_and_cleans_staging_file(self):
        output = self.path.with_name("report.json")
        before = set(self.path.parent.iterdir())
        with patch.object(sys, "argv", [gate.__file__, "--video", str(self.path), "--json-out", str(output)]), \
                patch.object(gate, "evaluate", return_value={"status": "PASS", "exit_code": 0}), \
                patch.object(Path, "replace", side_effect=OSError("write denied")), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gate.main(), 2)
        report = json.loads(out.getvalue())
        self.assertEqual(report["status"], "ERROR")
        self.assertIn("--json-out not updated", report["error"])
        self.assertEqual(set(self.path.parent.iterdir()), before)

    def test_incomplete_silence_detection_never_reports_clean_audio(self):
        with patch.object(gate, "_filter", return_value="silence_start: 1.2"):
            result = self.inspect([self.video, self.audio], {"duration": 4})
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(result["failures"][0]["code"], "MEDIA_ANALYSIS_FAILED")

    def test_audio_only_with_invalid_duration_does_not_emit_nan(self):
        result = self.inspect([self.audio], {"duration": 4}, duration="nan")
        self.assertEqual(result["status"], "FAIL")
        json.dumps(result, allow_nan=False)

    def test_no_stale_or_failed_receipt_can_be_accepted(self):
        record = dict(record_id="S", version=1, state="generated", **self.identity)
        item = dict(status="PASS", evidence="fixture observation", decision="retain")
        layers = {k: item.copy() for k in ("structure", "instruction", "technical", "creative")}
        layers["creative"]["passes"] = [dict(item, **{"pass": n}) for n in range(1, 7)]
        review = dict(record_id="S", version=1, layers=layers, **self.identity)
        verify = gate.verify_review_binding
        self.assertEqual(verify(str(self.path), record, review)["status"], "PASS")
        for status in ("WARN", "BLOCK", "TYPO", None):
            with self.subTest(status=status):
                self.assertNotEqual(verify(str(self.path), record, dict(review, status=status))["status"], "PASS")
        for change in ({"state": "archived"}, {"state": "recovering"}, {"state": "graph_plan_ready"},
                       {"source_revision": None}, {"source_revision": " "},
                       {"media_byte_count": -1}, {"review_status": "PASS"}):
            with self.subTest(change=change):
                self.assertEqual(verify(str(self.path), dict(record, **change), review)["status"], "FAIL")
        self.assertEqual(verify(str(self.path), record, dict(review, media_byte_count=0))["status"], "FAIL")


class ShotAttributionTests(unittest.TestCase):
    def test_out_of_range_or_collapsed_shot_intervals_are_rejected(self):
        for value in ("1e9999999", "1e999", "1e-999"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                media_qc._shots({"shots": [{"shot_id": "a", "delivery": {"duration_sec": value}}]})

    def test_child_report_must_match_process_and_technical_scope(self):
        for rc, payload in [(0, {"status": "PASS", "exit_code": 1, "failures": []}),
                            (0, {"status": "PASS", "scope": "review_binding_only", "failures": []}),
                            (0, {"status": "PASS", "review_status": "PASS", "failures": []}),
                            (0, {"status": "PASS", "failures": [{"code": "X"}]}),
                            (0, {"status": "PASS"}),
                            (0, {"status": "PASS", "failures": [], "path": "other"}),
                            (1, {"status": "FAIL", "failures": [{"code": "MEDIA_ANALYSIS_FAILED"}]}),
                            (1, {"status": "FAIL", "failures": ["bad"]}),
                            (1, {"status": "FAIL", "failures": [{"code": "X", "segments": [{"start": "bad"}]}]}),
                            (1, {"status": "FAIL", "failures": [{"code": "X", "segments": [{"start": 3, "end": 1}]}]})]:
            with self.subTest(payload=payload), patch.object(media_qc, "run_gate", return_value=(rc, payload)), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                code = media_qc.main(["--video", "fixture", "--repair-plan"])
                report = json.loads(out.getvalue())
                self.assertEqual((code, report["status"], report.get("exit_code")), (1, "ERROR", 1))
                self.assertFalse(report.get("repair_plan"))

    def test_child_launch_error_is_reported(self):
        with patch.object(media_qc.subprocess, "run", side_effect=OSError("launch failed")), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = media_qc.main(["--video", __file__])
            self.assertEqual((code, json.loads(out.getvalue())["status"]), (1, "ERROR"))

    def test_missing_shot_time_never_moves_later_shots_to_zero(self):
        ir = {"shots": [{"shot_id": "a"}, {"shot_id": "b", "delivery": {"duration_sec": {"value": 3}}}]}
        with self.assertRaises(ValueError):
            media_qc._shots(ir)

    def test_decimal_boundaries_do_not_assign_previous_shot(self):
        shots = media_qc._shots({"shots": [
            {"shot_id": n, "delivery": {"duration_sec": {"value": duration}}}
            for n, duration in (("a", .1), ("b", .2), ("c", .3))]})
        self.assertEqual(media_qc.shot_at(shots, .3), "c")

    def test_declared_cut_count_reaches_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.fixture"
            path.write_bytes(b"test")
            with patch.object(media_qc.subprocess, "run") as child:
                child.return_value.stdout = "{}"
                media_qc.run_gate(str(path), {"cuts": 0})
                command = child.call_args.args[0]
                self.assertIn("--expect-cuts", command)
                self.assertEqual(command[command.index("--expect-cuts")+1], "0")

    def test_all_overlapping_shots_and_only_those_shots_are_affected(self):
        shots = [{"start": n, "end": n+1, "shot_id": str(n)} for n in range(3)]
        payload = {"failures": [
            {"code": "BLACK_FRAMES", "segments": [{"black_start": .7, "black_end": 2}]},
            {"code": "SILENCE", "segments": [{"start": 1.5, "end": 2.4}]},
            {"code": "FPS_MISMATCH"},
        ]}
        issues = media_qc.normalize(payload, shots)
        self.assertEqual([i["shot_id"] for i in issues], ["0", "1", "1", "2", None])
        self.assertEqual(len({i["issue_id"] for i in issues}), len(issues))
        for step in media_qc.repair_plan(issues, shots):
            self.assertFalse(step["auto_retry"])
            self.assertNotIn("重生成", step["action"])

    def test_successful_wrapper_keeps_warnings_and_media_identity(self):
        payload = {"status": "PASS", "failures": [], "warnings": [{"code": "SHORT_SILENCE"}],
                   "facts": {"width": 320}, "path": __file__,
                   "media_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                   "media_byte_count": Path(__file__).stat().st_size}
        with patch.object(media_qc, "run_gate", return_value=(0, payload)), contextlib.redirect_stdout(io.StringIO()) as out:
            rc = media_qc.main(["--video", __file__])
        self.assertEqual(rc, 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report.get("gate_result"), payload)
        self.assertEqual(report["scope"], "technical_only")
        self.assertEqual(report["review_status"], "NOT_VERIFIED")
