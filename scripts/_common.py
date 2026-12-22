# -*- coding: utf-8 -*-
"""脚本公共原语层（2026-09-15 新建；2026-12-19 扩展为统一 I/O 与摘要入口）。

只放**无业务语义的公共原语**：读/写 UTF-8 文本与 JSON、错误行、稳定摘要、
文件 SHA-256、代码围栏切分、数值/表格辅助。各入口脚本仍可独立执行：
包内导入用相对导入，直接运行时回退到同目录导入。

纪律：同名同义的实现只保留这一份；迁移后必须保持既有退出码、输出格式和
安全边界不变，并让目标脚本的 --self-test 通过数与迁移前一致。
"""
import hashlib
import io
import json
import os
import sys
import re
import stat
import tempfile
import contextlib

# ---------- 退出码（原本四个文件各写一遍，取值一致，统一到这里） ----------
RC_OK = 0      # 通过
RC_FAIL = 1    # 未过门禁
RC_USAGE = 2   # 用法错误
RC_EMPTY = 3   # 扫不到可校验的内容（**正常**，不是失败）
RC_WARN = 4    # 结构没坏，但有 WARN 待人工定性


# ---------- 读文件 ----------
def read(path):
    """按 UTF-8 读文本的单一实现。"""
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def read_json(path):
    """按 UTF-8 读 JSON 的单一实现。"""
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


@contextlib.contextmanager
def atomic_write_stream(path, mode="wb"):
    """Yield a write handle whose completed content is atomically moved into place."""
    if mode not in ("w", "wt", "wb"):
        raise ValueError("atomic_write_stream supports write-only modes")
    open_mode = mode
    target = os.fspath(path)
    parent = os.path.dirname(os.path.abspath(target)) or "."
    if not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    if os.path.exists(target) and not os.access(target, os.W_OK):
        raise PermissionError("target is not writable: %s" % target)
    try:
        file_mode = stat.S_IMODE(os.stat(target).st_mode)
    except OSError:
        file_mode = None
    tmp = None
    fd = None
    for _ in range(10):
        # Short fixed-width basename: stays under the legacy Windows path limit even for deep output dirs.
        candidate = os.path.join(parent, ".t%s" % os.urandom(4).hex())
        try:
            fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
            tmp = candidate
            break
        except FileExistsError:
            continue
    if tmp is None:
        raise OSError("cannot allocate a temporary file for %s" % target)
    if open_mode == "wb":
        handle = os.fdopen(fd, open_mode)
    else:
        handle = os.fdopen(fd, open_mode, encoding="utf-8", newline="\n")
    replaced = False
    try:
        yield handle
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        if file_mode is not None:
            os.chmod(tmp, file_mode)
        os.replace(tmp, target)
        replaced = True
    finally:
        try:
            handle.close()
        except Exception:
            pass
        if not replaced:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _atomic_write(path, data):
    """Atomically replace *path* with bytes *data*; preserve an existing mode."""
    with atomic_write_stream(path, "wb") as handle:
        handle.write(data)


def write_text(path, text):
    """原子写 UTF-8 文本；自动建立父目录，保留既有文件权限位。"""
    _atomic_write(path, text.encode("utf-8"))


def write_json(path, doc):
    """原子写确定性 JSON（排序键、缩进 2、末尾 LF）。"""
    payload = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    _atomic_write(path, payload.encode("utf-8"))


def write_bytes(path, data):
    """原子写二进制数据；自动建立父目录。"""
    _atomic_write(path, data)


def wants_help(argv):
    """Return True when a CLI argument list explicitly asks for help."""
    return any(arg in ("-h", "--help") for arg in (argv or ()))


class MissingOptionalDependency(ImportError):
    """Raised when an optional dependency is needed at call time but is unavailable."""


def require_modules(dependencies):
    """Raise MissingOptionalDependency with an install hint when an entry is None."""
    missing = [name for name, module in dependencies if module is None]
    if missing:
        raise MissingOptionalDependency(
            "缺少可选依赖：%s；请运行 pip install %s（或 pip install -e '.[media]'）"
            % ("、".join(missing), " ".join(missing)))


def err(code, message, level="fail", **where):
    """构造脚本通用的错误/诊断行；None 位置字段不写入。"""
    row = {"code": code, "level": level, "message": message}
    row.update({k: v for k, v in where.items() if v is not None})
    return row


def stable_digest(value):
    """对 JSON 可序列化对象做确定性 SHA-256（排序键、紧凑分隔、拒绝 NaN）。"""
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sha256_file(path):
    """分块读取文件并返回 SHA-256；path 可为 str 或 pathlib.Path。"""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def format_timestamp(seconds):
    """把秒数格式化为 `mm:ss.xx`（分镜联系表/字幕带共用）。"""
    minutes, secs = divmod(seconds, 60)
    return f"{int(minutes):02d}:{secs:05.2f}"


# ---------- 报错退出（★ 这里修掉了一处真缺陷） ----------
def die(msg, rc=RC_USAGE, to_stderr=True):
    """报错并退出。

    ★ 原实现不一致（真缺陷）：
      `audit_prompt.py`   → `die(msg, code=RC_USAGE)` 写 **stderr**
      `shotlist_lint.py`  → `die(msg, rc)`（**无默认值**）写 **stdout**
    统一后：**默认写 stderr、默认 RC_USAGE**；
    需要保持旧行为的调用处显式传 `to_stderr=False`（迁移时按脚本逐个对）——
    这样"改一处不改行为"，而不是一次性全改。
    """
    if to_stderr:
        sys.stderr.write(msg + "\n")
    else:
        print(msg)
    sys.exit(rc)


# ---------- 跑一个 cmd 并把它的输出收回来（用于 --self-test） ----------
def run(cmd_fn, text, suffix=".md"):
    """把 text 写进临时文件、跑 cmd_fn(path)，返回 (退出码, 捕获到的 stdout)。

    四脚本原本各有一份等价实现（临时文件 + 重定向 stdout + finally 删除）。
    """
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    try:
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(text)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cmd_fn(path)
        return rc, buf.getvalue()
    finally:
        os.unlink(path)


# ---------- 代码围栏切分（★ 三份同名不同义，这里**分开命名**） ----------
def blocks_with_flags(text):
    """返回 ([块文本…], 围栏是否成对)。

    ← 对应 `ai_smell_check.split_blocks` 的语义（不收行号）。
    """
    blocks, cur, in_block = [], [], False
    for line in text.split("\n"):
        if line.strip().startswith("```"):
            if in_block:
                blocks.append("\n".join(cur))
                cur = []
            in_block = not in_block
            continue
        if in_block:
            cur.append(line)
    if in_block:
        blocks.append("\n".join(cur))
    return blocks, (not in_block)


def blocks_with_lineno(text):
    """返回 ([(起始行号, 块内容)…], 是否停在未闭合的围栏里)。

    ← 对应 `audit_prompt._split_blocks` 的语义（**要行号**）。
    """
    blocks, cur, start, in_block = [], [], 0, False
    for i, line in enumerate(text.split("\n"), 1):
        if line.strip().startswith("```"):
            if not in_block:
                in_block, start, cur = True, i + 1, []
            else:
                blocks.append((start, "\n".join(cur)))
                in_block = False
            continue
        if in_block:
            cur.append(line)
    return blocks, in_block


# ---------- 数值与区间解析 ----------
NUM = r"\d+(?:\.\d+)?"


def to_float(s, default=None):
    """把含数字的字符串取成 float；取不到返回 default。

    ← 对应 `shotlist_lint._to_float` 与 `audit_prompt._to_seconds` 的公共部分
      （后者额外处理 `mm:ss`，见下）。
    """
    m = re.search(NUM, s or "")
    return float(m.group(0)) if m else default


def to_seconds(s, default=None):
    """把 `2.5` / `2.5s` / `00:04` 取成秒。"""
    s = (s or "").strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    return to_float(s, default)


# ---------- 表格行 ----------
def cells(line):
    """把一行 Markdown 表格切成单元格（去首尾竖线与空白）。"""
    s = (line or "").strip()
    if not s.startswith("|"):
        return []
    return [c.strip() for c in s.strip("|").split("|")]
