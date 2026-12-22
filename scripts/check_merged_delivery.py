"""Offline post-export check. Usage: python scripts/check_merged_delivery.py export.zip review.json
External review.json maps each prompt TXT member to an independently reviewed source
(relative to review.json) and ordered, per-segment literal evidence, e.g.
{"A.txt":{"source":"approved/A.txt","source_sha256":"<reviewed file SHA-256>","segments":[
 {"start":"段落A｜","views":1,"required":["门铃响起","放下茶杯"],"speech":"offscreen","risks":[]},
 {"start":"段落B｜","views":1,"required":["回头看门"],"speech":"sync","risks":["口型尚未拆分"]}]}}
speech: silent / offscreen / sync. An exact sync take must be isolated.
Declare all TXT files. HTML/MD require {"source_sha256":"<independently reviewed hash>"}
after testing actual copy controls separately. Never derive review evidence
from the exported ZIP. A match is not a semantic judgement or media approval.

For new merged deliveries add --require-views, declare duration_sec per TXT and
view_evidence per segment, one record per framing, in timeline order. Example:
[{"start":"杯口特写","required":["水纹消失"],"no_face":"只见杯子"},
 {"start":"店员近景","required":["店员近景"],"performance":["来电铃响","眼皮一跳","抿住嘴"]}]
Each start must occur once. Performance quotes are cue, visible change, final state.
Declare a new framing at each explicit change of view. Even silent and off-screen
segments cannot borrow evidence after a change. Budget at least 2s per segment on average.
For an individual TXT, pass its path instead of a ZIP, and use its basename as key.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import zipfile


_SWITCH = re.compile(r"(?<!不)(?<!禁止)(?<!不要)(?<!不得)(?<!无需)(?:取景换到|画面变为|下一个画面是|切换机位|换成另一个机位)")
MAX_ZIP_MEMBER_BYTES = 64 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 256 * 1024 * 1024


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate review key: " + key)
        data[key] = value
    return data


@contextmanager
def _members(archive):
    path = Path(archive)
    if path.suffix.lower() == ".txt":
        yield [path.name], lambda _: path.read_bytes()
        return
    with zipfile.ZipFile(archive) as z:
        infos = [info for info in z.infolist()
                 if info.filename.lower().endswith((".txt", ".html", ".htm", ".md"))]
        if any(info.file_size > MAX_ZIP_MEMBER_BYTES for info in infos) or (
                sum(info.file_size for info in infos) > MAX_ZIP_TOTAL_BYTES):
            raise ValueError("delivery archive exceeds safe uncompressed size limits")
        yield [info.filename for info in infos], z.read


def _check_views(row, segment, label, errors):
    views = row.get("view_evidence")
    if not isinstance(views, list) or not views or len(views) != row.get("views"):
        errors.append(f"{label}: every declared framing needs its own evidence")
        return 0
    offsets = []
    for view in views:
        marker = view.get("start") if isinstance(view, dict) else None
        if not isinstance(marker, str) or not marker.strip() or segment.count(marker) != 1:
            errors.append(f"{label}: missing or ambiguous view marker")
            return 0
        offsets.append(segment.index(marker))
    if offsets != sorted(set(offsets)):
        errors.append(f"{label}: framing order")
        return 0
    # The next view's marker can include the transition or start after it.
    # In either case, evidence from its side of the boundary cannot prove the previous view.
    boundaries = []
    for match in _SWITCH.finditer(segment):
        position = match.start()
        for view, start in zip(views, offsets):
            if start <= position < start + len(view["start"]):
                position = start
                break
        if position > 0 and segment[:position].strip():
            boundaries.append(position)
    for start, end in zip([0] + boundaries, boundaries + [len(segment)]):
        if not any(start <= offset < end for offset in offsets):
            errors.append(f"{label}: undeclared change of framing")
            return 0
    for view, start, end in zip(views, offsets, offsets[1:] + [len(segment)]):
        end = next((cut for cut in boundaries if start < cut < end), end)
        scope = segment[start:end]
        name = f"{label}/{view['start']}"
        required = view.get("required")
        if not isinstance(required, list) or not required or any(
                not isinstance(s, str) or not s.strip() or s not in scope for s in required):
            errors.append(f"{name}: missing framing evidence")
        if "no_face" in view:
            if "performance" in view or not isinstance(view["no_face"], str) or not view["no_face"].strip():
                errors.append(f"{name}: conflicting or unexplained face exemption")
            continue
        cues = view.get("performance")
        if (not isinstance(cues, list) or len(cues) != 3 or
                any(not isinstance(s, str) or not s.strip() for s in cues) or len(set(cues)) != 3):
            errors.append(f"{name}: cue, visible reaction and final state required")
            continue
        for phrase in cues:
            _, found, scope = scope.partition(phrase)
            if not found:
                errors.append(f"{name}: missing or misordered performance evidence: {phrase}")
                break
    return len(views)


def check(archive, review, *, require_views=False):
    review_bytes = Path(review).read_bytes()
    manifest = json.loads(review_bytes.decode("utf-8-sig"), object_pairs_hook=_unique)
    if not isinstance(manifest, dict) or not any(n.lower().endswith(".txt") for n in manifest):
        raise ValueError("no prompts to verify")
    errors, hashes = [], {}
    checked = 0
    with _members(archive) as (names, read):
        if len({n.replace("\\", "/").casefold() for n in names}) != len(names) or set(names) != set(manifest):
            raise ValueError("missing, duplicate or undeclared delivery text")
        for name in names:
            spec = manifest[name]
            if not isinstance(spec, dict):
                raise ValueError(f"{name}: invalid review record")
            raw = read(name)
            hashes[name] = hashlib.sha256(raw).hexdigest()
            if not name.lower().endswith(".txt"):
                if hashes[name] != spec.get("source_sha256"):
                    errors.append(f"{name}: missing or stale secondary format review")
                continue
            body = raw.decode("utf-8-sig").replace("\r\n", "\n")
            source_path = Path(review).parent / spec["source"]
            if source_path.samefile(archive):
                raise ValueError(f"{name}: the delivery cannot serve as its own approved source")
            source = source_path.read_bytes()
            if hashlib.sha256(source).hexdigest() != str(spec.get("source_sha256", "")).lower():
                errors.append(f"{name}: missing or stale review hash")
            original = source.decode("utf-8-sig").replace("\r\n", "\n")
            if not body.strip() or body != original:
                errors.append(f"{name}: reviewed source mismatch")
            rows = spec["segments"]
            if not isinstance(rows, list) or not rows:
                raise ValueError(f"{name}: no segments")
            if require_views:
                duration = spec.get("duration_sec")
                times = re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:秒|s\b)", body.partition("\n")[0], re.I)
                if (type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0
                        or len(times) != 1 or float(times[0]) != duration):
                    errors.append(f"{name}: first-line duration differs from review")
                elif duration < 2 * len(rows):
                    errors.append(f"{name}: average segment duration below 2s (segmented-shot §4)")
            marks = [row["start"] for row in rows]
            if any(not isinstance(m, str) or not m.strip() or "\n" in m for m in marks):
                raise ValueError(f"{name}: invalid segment marker")
            indices = []
            for m in marks:
                hits = list(re.finditer("^" + re.escape(m), body, re.M))
                if len(hits) != 1:
                    raise ValueError(f"{name}: missing or ambiguous {m}")
                indices.append(hits[0].start())
            if indices != sorted(set(indices)):
                raise ValueError(f"{name}: segment order")
            headers = {m.start() for m in re.finditer(
                r"^[ \t]*(?:#{1,6}[ \t]*)?(?:【|\*\*)?(?:段落|组合)[ \t]*[A-Za-zＡ-Ｚ一二三四五六七八九十\d]",
                body, re.M)}
            if headers.difference(indices):
                errors.append(f"{name}: undeclared segment")
            for row, start, end in zip(rows, indices, indices[1:] + [len(body)]):
                label = f"{name}/{row['start']}"
                required = row["required"]
                if not isinstance(required, list) or not required or any(
                    not isinstance(v, str) or not v.strip() for v in required
                ):
                    raise ValueError(f"{label}: missing evidence")
                if row["risks"] != []:
                    errors.append(f"{label}: unresolved risks {row['risks']}")
                segment = re.split(r"【\s*全局约束[^】]*】", body[start:end].partition("\n")[2], maxsplit=1)[0]
                if require_views or "view_evidence" in row:
                    checked += _check_views(row, segment, label, errors)
                if type(row.get("views")) is not int or row["views"] < 1:
                    errors.append(f"{label}: invalid framing count")
                if row.get("speech") not in ("silent", "offscreen", "sync"):
                    errors.append(f"{label}: speech policy missing")
                elif row["speech"] == "sync" and (
                    len(rows) > 1 or row.get("views") != 1
                    or _SWITCH.search(segment)
                ):
                    errors.append(f"{label}: split synchronized dialogue from merged prompt")
                for phrase in required:
                    if phrase not in segment:
                        errors.append(f"{label}: missing {phrase}")
    digest = hashlib.sha256()
    with open(archive, "rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"status": "BLOCK" if errors else "TEXT_MATCH_ONLY", "errors": errors,
            "sha256": hashes, "archive_sha256": digest.hexdigest(),
            "review_sha256": hashlib.sha256(review_bytes).hexdigest(), "views_checked": checked,
            "require_views": require_views, "media_quality_verified": False, "generation_authorized": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("review")
    parser.add_argument("--require-views", action="store_true",
                        help="核对每次取景及可见表演的段内顺序，核对首行总时长")
    args = parser.parse_args()
    try:
        result = check(args.archive, args.review, require_views=args.require_views)
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RuntimeError, zipfile.BadZipFile) as exc:
        result = {"status": "BLOCK", "errors": [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(int(result["status"] != "TEXT_MATCH_ONLY"))
