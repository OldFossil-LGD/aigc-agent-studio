#!/usr/bin/env python3
"""Machine acceptance gate for a finished cut (站 6.7 产物门).

Replaces "看着像" with numbers: container facts via ffprobe, black frames and
silence via ffmpeg filters, hard-cut count via scene detection.

Read-only over local media. No LibTV call, no generation, no upload.

Exit codes: 0 PASS · 1 FAIL · 2 usage · 3 not_verified (no expectation given)
            4 WARN (ffmpeg/ffprobe unavailable — never judged as PASS)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from .offline_package_lint import _no_duplicate_pairs
except ImportError:
    from offline_package_lint import _no_duplicate_pairs


RC_OK, RC_FAIL, RC_USAGE, RC_EMPTY, RC_WARN = 0, 1, 2, 3, 4

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")

DURATION_TOLERANCE_SEC = 0.35


def run(cmd: list[str]) -> tuple[int, str]:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def _fingerprint(path: str) -> tuple[str, int]:
    digest = hashlib.sha256()
    byte_count = 0
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
            byte_count += len(block)
    return digest.hexdigest(), byte_count


def probe(path: str) -> dict | None:
    if not FFPROBE:
        return None
    code, out = run([FFPROBE, "-v", "error", "-protocol_whitelist", "file", "-print_format", "json",
                     "-show_format", "-show_streams", path])
    if code != 0:
        return None
    data = json.loads(out)
    streams = data.get("streams") or []
    # Match FFmpeg's 0:V:0 selection, not the album art of an audio file.
    videos = [s for s in streams if s.get("codec_type") == "video"
              and not (s.get("disposition") or {}).get("attached_pic")]
    video = videos[0] if videos else None
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    fps = 0.0
    if video and video.get("r_frame_rate", "0/0") != "0/0":
        num, _, den = video["r_frame_rate"].partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = 0.0
    return {
        "duration": float((data.get("format") or {}).get("duration") or 0.0),
        "width": int(video.get("width") or 0) if video else 0,
        "height": int(video.get("height") or 0) if video else 0,
        "fps": round(fps, 3),
        "video_streams": len(videos),
        "audio_streams": len(audio),
        "audio_codecs": [s.get("codec_name") for s in audio],
    }


def _filter(path: str, expression: str, *, audio=False, allow_empty=False) -> str:
    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-nostats", "-xerror", "-protocol_whitelist", "file", "-i", path,
           "-map", "0:a:0" if audio else "0:V:0", "-af" if audio else "-vf", expression]
    if not allow_empty:
        cmd.extend(["-abort_on", "empty_output"])
    code, out = run(cmd + ["-f", "null", "-"])
    if code:
        raise RuntimeError(f"{expression} (exit {code}): {out[-800:]}")
    return out


def _timestamp(line: str, key: str) -> float:
    match = re.search(r"\b%s:\s*([^\s|]+)" % key, line)
    if not match or not math.isfinite(value := float(match.group(1))):
        raise ValueError(f"invalid {key} in filter output")
    return value


def black_segments(path: str) -> list[dict]:
    out = _filter(path, "blackdetect=d=0.5:pix_th=0.10")
    rows = []
    for line in out.splitlines():
        if "black_start:" not in line:
            continue
        row = {key: _timestamp(line, key) for key in ("black_start", "black_end", "black_duration")}
        if row["black_end"] <= row["black_start"] or row["black_duration"] <= 0:
            raise ValueError("invalid black interval")
        rows.append(row)
    return rows


def silence_segments(path: str) -> list[dict]:
    out = _filter(path, "silencedetect=noise=-50dB:d=0.5", audio=True)
    rows, current = [], {}
    for line in out.splitlines():
        if "silence_start:" in line:
            if current:
                raise ValueError("missing silence end")
            current = {"start": _timestamp(line, "silence_start")}
        elif "silence_end:" in line:
            if not current:
                raise ValueError("missing silence start")
            current["end"] = _timestamp(line, "silence_end")
            current["duration"] = _timestamp(line, "silence_duration")
            if current["end"] <= current["start"] or current["duration"] <= 0:
                raise ValueError("invalid silence interval")
            rows.append(current)
            current = {}
    if current:
        raise ValueError("missing silence end")
    return rows


def hard_cuts(path: str) -> int:
    # No output frames is normal for a single shot.
    out = _filter(path, "select='gt(scene,0.30)',showinfo", allow_empty=True)
    return len(re.findall(r"pts_time:", out))


def _positive(value) -> float:
    number = float(value)
    if isinstance(value, bool) or not math.isfinite(number) or number <= 0:
        raise ValueError("expected a finite positive number")
    return number


def evaluate(path: str, expect: dict) -> dict:
    result = {"scope": "technical_only", "review_status": "NOT_VERIFIED", "path": path,
              "status": "FAIL", "exit_code": RC_FAIL}
    if not FFPROBE or not FFMPEG:
        return {
            **result,
            "status": "WARN",
            "exit_code": RC_WARN,
            "failures": [{"code": "FFMPEG_UNAVAILABLE", "ffmpeg": bool(FFMPEG), "ffprobe": bool(FFPROBE)}],
            "message": "ffmpeg/ffprobe 不可用 → 判 WARN（EXIT=4），不判 PASS，也不判 FAIL。",
        }
    try:
        if not Path(path).is_file():
            raise ValueError("missing local media")
        path = str(Path(path).absolute())
        initial = Path(path).stat()
        facts = probe(path)
        if facts is None:
            raise ValueError("ffprobe failed")
        if facts["video_streams"] < 1:
            if not math.isfinite(facts["duration"]):
                facts["duration"] = None
            return {**result, "facts": facts, "failures": [{"code": "NO_VIDEO_STREAM"}]}
        for key in ("width", "height", "fps", "duration"):
            _positive(facts[key])
    except (OSError, ValueError, TypeError, OverflowError, AttributeError, KeyError) as exc:
        return {**result, "failures": [{"code": "UNREADABLE_MEDIA", "detail": str(exc)}]}
    result["facts"] = facts
    if not expect:
        return {**result, "status": "NOT_VERIFIED", "exit_code": RC_EMPTY,
                "failures": [{"code": "NO_EXPECTATION_GIVEN"}]}
    try:
        if not isinstance(expect, dict) or set(expect) - {"duration", "ratio", "fps", "cuts"}:
            raise ValueError("unknown technical expectation")
        for key in ("duration", "fps"):
            if key in expect:
                _positive(expect[key])
        if "ratio" in expect:
            width, height = str(expect["ratio"]).split(":")
            want = _positive(_positive(width) / _positive(height))
        if "cuts" in expect and (type(expect["cuts"]) is not int or expect["cuts"] < 0):
            raise ValueError("cuts must be a non-negative integer")
    except (ValueError, TypeError, OverflowError) as exc:
        return {**result, "failures": [{"code": "INVALID_EXPECTATION", "detail": str(exc)}]}
    try:
        blacks = black_segments(path)
        silences = silence_segments(path) if facts["audio_streams"] else []
        cuts = hard_cuts(path)
        digest, size = _fingerprint(path)
        current = Path(path).stat()
        if not size or (initial.st_ino, initial.st_size, initial.st_mtime_ns) != (
                current.st_ino, current.st_size, current.st_mtime_ns):
            return {**result, "failures": [{"code": "MEDIA_CHANGED_DURING_QC"}]}
    except (RuntimeError, OSError, ValueError) as exc:
        return {**result, "failures": [{"code": "MEDIA_ANALYSIS_FAILED", "detail": str(exc)}]}
    failures, warnings = [], []

    expected_duration = expect.get("duration")
    if expected_duration is not None:
        delta = abs(facts["duration"] - float(expected_duration))
        if delta > DURATION_TOLERANCE_SEC:
            failures.append({"code": "DURATION_MISMATCH", "expected": expected_duration,
                             "actual": round(facts["duration"], 3), "delta": round(delta, 3),
                             "tolerance": DURATION_TOLERANCE_SEC})

    expected_ratio = expect.get("ratio")
    if expected_ratio is not None:
        actual_ratio = facts["width"] / facts["height"]
        if abs(actual_ratio - want) / want > 0.02:
            failures.append({"code": "RATIO_MISMATCH", "expected": expected_ratio,
                             "actual": round(actual_ratio, 4)})

    expected_fps = expect.get("fps")
    if expected_fps and abs(facts["fps"] - float(expected_fps)) > 0.5:
        failures.append({"code": "FPS_MISMATCH", "expected": expected_fps, "actual": facts["fps"]})

    expected_cuts = expect.get("cuts")
    if expected_cuts is not None and cuts is not None:
        if abs(cuts - int(expected_cuts)) > 1:
            failures.append({"code": "CUT_COUNT_MISMATCH", "expected": expected_cuts, "actual": cuts})

    if blacks:
        failures.append({"code": "BLACK_FRAMES", "segments": blacks,
                         "total_sec": round(sum(s.get("black_duration") or 0 for s in blacks), 3)})
    if silences:
        total = sum(s.get("duration") or 0 for s in silences)
        if total >= 1.0:
            failures.append({"code": "SILENCE", "segments": silences, "total_sec": round(total, 3)})
        else:
            warnings.append({"code": "SHORT_SILENCE", "total_sec": round(total, 3)})
    if facts["audio_streams"] == 0:
        warnings.append({"code": "NO_AUDIO_TRACK",
                         "message": "本文件无音轨，未执行静音检测。请另核对交付的声音要求。"})

    return {
        **result,
        "status": "FAIL" if failures else "PASS",
        "exit_code": RC_FAIL if failures else RC_OK,
        "media_sha256": digest,
        "media_byte_count": size,
        "cuts": cuts,
        "black_segments": blacks,
        "silence_segments": silences,
        "failures": failures,
        "warnings": warnings,
    }


def verify_review_binding(path: str, record: dict, review: dict | None = None) -> dict:
    """Check receipt integrity against local bytes, not the truth of its observations.

    The four existing review layers and six creative passes remain separate.
    No receipt, including a structurally consistent one, proves that a reviewer
    actually observed this media. This checker never enters reviewed.
    """
    failures, pending = [], []
    result = {"status": "NOT_VERIFIED", "exit_code": RC_EMPTY, "state": "generated",
              "review_status": "NOT_VERIFIED", "scope": "review_binding_only", "path": path,
              "failures": failures, "pending": pending}
    try:
        actual_hash, byte_count = _fingerprint(path)
    except OSError:
        pending.append({"code": "MEDIA_NOT_AVAILABLE"})
        return result
    if not byte_count:
        pending.append({"code": "MEDIA_NOT_AVAILABLE"})
        return result
    result["media_sha256"] = actual_hash
    result["media_byte_count"] = byte_count
    if not isinstance(record, dict):
        failures.append({"code": "INVALID_PRODUCTION_RECORD"})
        record = {}
    if record.get("state", "generated") != "generated" or record.get("review_status", "NOT_VERIFIED") != "NOT_VERIFIED":
        failures.append({"code": "INVALID_RECORD_STATE"})
    for label, data in (("record", record), ("review", review)):
        if isinstance(data, dict) and "media_byte_count" in data:
            if type(data["media_byte_count"]) is not int or data["media_byte_count"] != byte_count:
                failures.append({"code": "MEDIA_BYTE_COUNT_MISMATCH", "source": label})
    if not isinstance(record.get("record_id"), str) or not record["record_id"].strip():
        failures.append({"code": "MISSING_RECORD_ID"})
    if type(record.get("version")) is not int or record["version"] < 1:
        failures.append({"code": "INVALID_RECORD_VERSION"})
    if record.get("media_sha256") != actual_hash:
        failures.append({"code": "MEDIA_HASH_MISMATCH"})
    if review is None:
        pending.append({"code": "REVIEW_NOT_AVAILABLE"})
    elif not isinstance(review, dict):
        failures.append({"code": "INVALID_REVIEW_RECEIPT"})
    else:
        if review.get("status") in ("INCONCLUSIVE", "NOT_VERIFIED", "WARN"):
            pending.append({"code": "REVIEW_INCONCLUSIVE", "layer": "summary"})
        elif "status" in review and review["status"] != "PASS":
            failures.append({"code": "REVIEW_NOT_PASSED", "layer": "summary"})
        if review.get("record_id") != record.get("record_id"):
            failures.append({"code": "REVIEW_RECORD_MISMATCH"})
        if type(review.get("version")) is not int or review.get("version") != record.get("version"):
            failures.append({"code": "REVIEW_VERSION_MISMATCH"})
        if "source_revision" in record and (not isinstance(record["source_revision"], str)
                or not record["source_revision"].strip() or review.get("source_revision") != record["source_revision"]):
            failures.append({"code": "REVIEW_SOURCE_REVISION_MISMATCH"})
        if review.get("media_sha256") != actual_hash:
            failures.append({"code": "REVIEW_MEDIA_MISMATCH"})

        def check_item(item, label, allow_na=False):
            if not isinstance(item, dict):
                failures.append({"code": "REVIEW_LAYER_MISSING", "layer": label})
                return
            status = item.get("status")
            if status in ("INCONCLUSIVE", "NOT_VERIFIED"):
                pending.append({"code": "REVIEW_INCONCLUSIVE", "layer": label})
            elif status == "NOT_APPLICABLE" and allow_na:
                if not isinstance(item.get("reason"), str) or not item["reason"].strip():
                    failures.append({"code": "REVIEW_NA_WITHOUT_REASON", "layer": label})
            elif status != "PASS":
                failures.append({"code": "REVIEW_NOT_PASSED", "layer": label})
            elif any(not isinstance(item.get(key), str) or not item[key].strip() for key in ("evidence", "decision")):
                failures.append({"code": "REVIEW_EVIDENCE_MISSING", "layer": label})

        layers = review.get("layers") if isinstance(review.get("layers"), dict) else {}
        for name in ("structure", "instruction", "technical", "creative"):
            check_item(layers.get(name), name)
        creative = layers.get("creative") if isinstance(layers.get("creative"), dict) else {}
        passes = creative.get("passes") if isinstance(creative.get("passes"), list) else []
        numbers = [item.get("pass") for item in passes if isinstance(item, dict)]
        if len(passes) != 6 or any(type(number) is not int for number in numbers) or sorted(numbers) != list(range(1, 7)):
            failures.append({"code": "REVIEW_PASSES_INCOMPLETE"})
        for item in passes:
            check_item(item, "creative.%s" % (item.get("pass") if isinstance(item, dict) else "unknown"), allow_na=True)
        if passes and not any(isinstance(item, dict) and item.get("status") == "PASS" for item in passes):
            pending.append({"code": "NO_CREATIVE_PASS_REVIEWED"})
    if failures:
        result.update(status="FAIL", exit_code=RC_FAIL)
    elif not pending:
        result.update(status="PASS", exit_code=RC_OK)
    return result


def _make(path: Path, args: list[str]) -> bool:
    if not FFMPEG:
        return False
    code, _ = run([FFMPEG, "-y", "-v", "error"] + args + [str(path)])
    return code == 0 and path.is_file()


def self_test() -> int:
    cases = []
    if not FFMPEG or not FFPROBE:
        print(json.dumps({"self_test": "warn", "reason": "ffmpeg/ffprobe unavailable",
                          "exit_code": RC_WARN}, ensure_ascii=False))
        return RC_WARN
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        good = tmpdir / "good.mp4"
        ok_good = _make(good, ["-f", "lavfi", "-i", "testsrc=size=320x180:rate=24:duration=3",
                               "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"])
        if ok_good:
            result = evaluate(str(good), {"duration": 3, "ratio": "16:9", "fps": 24})
            cases.append(("good_clip_passes", result["status"] == "PASS"))
            cases.append(("good_clip_reports_numbers", result["facts"]["width"] == 320 and result["facts"]["audio_streams"] >= 1))
            wrong = evaluate(str(good), {"duration": 9})
            cases.append(("wrong_duration_fails", any(f["code"] == "DURATION_MISMATCH" for f in wrong["failures"])))
            blind = evaluate(str(good), {})
            cases.append(("no_expectation_not_verified", blind["exit_code"] == RC_EMPTY))

            black = tmpdir / "black.mp4"
            ok_black = _make(black, ["-f", "lavfi", "-i", "color=c=black:size=320x180:rate=24:duration=3",
                                     "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                                     "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"])
            if ok_black:
                bad = evaluate(str(black), {"duration": 3})
                codes = {f["code"] for f in bad["failures"]}
                cases.append(("black_frames_detected", "BLACK_FRAMES" in codes))
                cases.append(("silence_detected", "SILENCE" in codes))

            four_three = tmpdir / "four_three.mp4"
            if _make(four_three, ["-f", "lavfi", "-i", "testsrc=size=320x240:rate=24:duration=2",
                                  "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                                  "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"]):
                ratio_result = evaluate(str(four_three), {"ratio": "16:9"})
                cases.append(("ratio_mismatch_detected",
                              any(f["code"] == "RATIO_MISMATCH" for f in ratio_result["failures"])))

            slow = tmpdir / "slow.mp4"
            if _make(slow, ["-f", "lavfi", "-i", "testsrc=size=320x180:rate=12:duration=2",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"]):
                fps_result = evaluate(str(slow), {"fps": 24})
                cases.append(("fps_mismatch_detected",
                              any(f["code"] == "FPS_MISMATCH" for f in fps_result["failures"])))

            if ok_good:
                cut_result = evaluate(str(good), {"cuts": 6})
                cases.append(("cut_count_mismatch_detected",
                              any(f["code"] == "CUT_COUNT_MISMATCH" for f in cut_result["failures"])))
    failed = [name for name, ok in cases if not ok]
    print(json.dumps({"self_test": "pass" if not failed and cases else "fail",
                      "cases": cases, "failed": failed}, ensure_ascii=False, indent=2))
    return RC_OK if not failed and cases else RC_FAIL


def _write_report(output: Path, sources, text: str) -> None:
    output = output.resolve()
    for source in sources:
        if source is not None and (output == Path(source).resolve() or
                (output.exists() and Path(source).exists() and output.samefile(source))):
            raise ValueError("--json-out must differ from every input file")
    # Publish both successes and errors atomically, without truncating a linked input.
    tmp = tempfile.NamedTemporaryFile(dir=output.parent, mode="w", encoding="utf-8", delete=False)
    staged = Path(tmp.name)
    try:
        with tmp:
            tmp.write(text + "\n")
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video")
    parser.add_argument("--expect-duration", type=float)
    parser.add_argument("--expect-ratio")
    parser.add_argument("--expect-fps", type=float)
    parser.add_argument("--expect-cuts", type=int)
    parser.add_argument("--json-out")
    parser.add_argument("--review-record", help="Production Record JSON for offline review binding")
    parser.add_argument("--review-receipt", help="Four-layer review receipt JSON (requires --review-record)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if not args.video:
        parser.error("--video is required unless --self-test")

    expect = {}
    if args.expect_duration is not None:
        expect["duration"] = args.expect_duration
    if args.expect_ratio is not None:
        expect["ratio"] = args.expect_ratio
    if args.expect_fps is not None:
        expect["fps"] = args.expect_fps
    if args.expect_cuts is not None:
        expect["cuts"] = args.expect_cuts

    def error_report(exc):
        return {"status": "ERROR", "exit_code": RC_USAGE, "review_status": "NOT_VERIFIED",
                "scope": "review_binding_only" if args.review_record is not None else "technical_only",
                "path": args.video, "error": str(exc)}

    try:
        if args.review_receipt is not None and args.review_record is None:
            raise ValueError("--review-receipt requires --review-record")
        if args.review_record is not None and expect:
            raise ValueError("--review-record cannot be combined with --expect-*; run technical QC separately")
        if args.review_record is not None:
            record = json.loads(Path(args.review_record).read_text(encoding="utf-8-sig"),
                                object_pairs_hook=_no_duplicate_pairs)
            review = (json.loads(Path(args.review_receipt).read_text(encoding="utf-8-sig"),
                                 object_pairs_hook=_no_duplicate_pairs)
                      if args.review_receipt is not None else None)
            result = verify_review_binding(args.video, record, review)
        else:
            result = evaluate(args.video, expect)
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except (OSError, ValueError, RuntimeError) as exc:
        result = error_report(exc)
        text = json.dumps(result, ensure_ascii=False, indent=2)
        print(str(exc), file=sys.stderr)
    if args.json_out is not None:
        try:
            _write_report(Path(args.json_out), (args.video, args.review_record, args.review_receipt), text)
        except (OSError, ValueError, RuntimeError) as exc:
            result = error_report(f"--json-out not updated: {exc}")
            text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
