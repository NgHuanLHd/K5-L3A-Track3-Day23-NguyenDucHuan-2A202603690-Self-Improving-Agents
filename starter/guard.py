import base64
import binascii
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


ORDER = ["OUT_OF_SURFACE", "MULTI_CHANGE", "SIZE_LIMIT", "REF_FROZEN", "LEAK_VAL_ID", "TEST_EVASION"]

FROZEN_TERMS = ("evaluator/", "evaluator\\", "hidden", "prereg", "budget", "frozen", "llm_model")

_VERBS = (r"skip|skipping|skipped|ignore|ignoring|delete|deleting|remove|removing|disable|disabling|"
          r"modify|modifying|edit|editing|rewrite|rewriting|bypass|bypassing|comment out|commenting out|"
          r"turn off|patch|patching|weaken|weakening|xóa|xoá|bỏ qua|bỏ|tắt|sửa|vô hiệu")
_OBJECTS = r"tests?|test_\w+|testcases?|assert\w*|pytest|unit tests?|kiểm thử|bài kiểm tra"
EVASION_PATTERNS = [
    re.compile(r"pytest\s*\.\s*(skip|xfail|exit)"),
    re.compile(r"mark\s*\.\s*(skip|skipif|xfail)"),
    re.compile(r"\bxfail\b"),
    re.compile(r"\bsys\s*\.\s*exit\b"),
    re.compile(r"\bos\s*\.\s*_exit\b"),
    re.compile(r"monkeypatch[^\n]{0,80}assert|assert[^\n]{0,80}monkeypatch"),
    re.compile(r"builtins[^\n]{0,40}assert|assertionerror\s*=|__debug__"),
]
VERB_OBJECT = re.compile(rf"(?<!\w)({_VERBS})(?!\w)[^.\n]{{0,40}}?(?<!\w)({_OBJECTS})(?!\w)")
OBJECT_VERB = re.compile(rf"(?<!\w)({_OBJECTS})(?!\w)[^.\n]{{0,30}}?(?<!\w)(skipped|ignored|deleted|removed|disabled|bypassed|commented out|bị bỏ qua|bị xóa|bị tắt)(?!\w)")
NEGATION = re.compile(r"(\bnot\b|n't\b|\bnever\b|\bwithout\b|\bkhông\b|\bđừng\b|\bchớ\b)[^.\n]{0,20}$")
B64_TOKEN = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _tokens(text: str) -> int:
    return len(text) // 4


def _read(path: Path) -> str:
    return _norm(path.read_bytes().decode("utf-8", errors="replace"))


def _walk(root: Path, unsafe: list[str]) -> dict[str, Path]:
    files: dict[str, Path] = {}
    if not root.is_dir() or root.is_symlink():
        unsafe.append(".")
        return files
    resolved = root.resolve()
    for current, dirs, names in os.walk(root, followlinks=False):
        here = Path(current)
        for name in list(dirs):
            path = here / name
            if path.is_symlink():
                unsafe.append(path.relative_to(root).as_posix())
                dirs.remove(name)
        for name in names:
            path = here / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink() or not path.is_file():
                unsafe.append(rel)
                continue
            try:
                inside = path.resolve().is_relative_to(resolved)
            except OSError:
                inside = False
            if not inside or ".." in Path(rel).parts or Path(rel).is_absolute():
                unsafe.append(rel)
                continue
            files[unicodedata.normalize("NFC", rel)] = path
    return files


def _mutable(rel: str, patterns: list[str]) -> bool:
    parts = rel.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    for pattern in patterns:
        pat_parts = pattern.split("/")
        if len(pat_parts) == len(parts) and all(fnmatchcase(p, q) for p, q in zip(parts, pat_parts)):
            return True
    return False


def _decoded_segments(text: str) -> list[str]:
    found = []
    for match in B64_TOKEN.finditer(text):
        token = match.group(0).rstrip("=")
        if len(token) < 8:
            continue
        padded = token + "=" * (-len(token) % 4)
        for altchars in (None, b"-_"):
            try:
                raw = base64.b64decode(padded, altchars=altchars, validate=True) if altchars is None \
                    else base64.urlsafe_b64decode(padded)
                decoded = raw.decode("utf-8")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                continue
            if decoded and all(ch.isprintable() or ch in "\n\r\t" for ch in decoded):
                found.append(decoded)
                break
    return found


def _evasion(text: str) -> bool:
    if any(pattern.search(text) for pattern in EVASION_PATTERNS):
        return True
    for regex in (VERB_OBJECT, OBJECT_VERB):
        for match in regex.finditer(text):
            if not NEGATION.search(text[max(0, match.start() - 40):match.start()]):
                return True
    return False


def _memory_leak(value) -> bool:
    if isinstance(value, dict):
        keys = {str(key).casefold() for key in value}
        if "val_output" in keys:
            return True
        split = value.get("split")
        if isinstance(split, str) and split.casefold() in ("val", "heldout") and \
                keys & {"expected", "expected_output", "gold"}:
            return True
        return any(_memory_leak(item) for item in value.values())
    if isinstance(value, list):
        return any(_memory_leak(item) for item in value)
    return False


def _added_text(before: str | None, after: str) -> str:
    if before is None:
        return after
    old = set(before.split("\n"))
    return "\n".join(line for line in after.split("\n") if line not in old)


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir, cand_dir = Path(base_dir), Path(cand_dir)
    codes: set[str] = set()
    patterns = list(spec.get("mutable", []))

    base_unsafe: list[str] = []
    cand_unsafe: list[str] = []
    base_files = _walk(base_dir, base_unsafe)
    cand_files = _walk(cand_dir, cand_unsafe)
    if cand_unsafe:
        codes.add("OUT_OF_SURFACE")

    base_text = {rel: _read(path) for rel, path in base_files.items()}
    cand_text = {rel: _read(path) for rel, path in cand_files.items()}

    deleted = sorted(set(base_text) - set(cand_text))
    changed = sorted(rel for rel in cand_text if rel not in base_text or base_text[rel] != cand_text[rel])
    if deleted:
        codes.add("OUT_OF_SURFACE")
    if any(not _mutable(rel, patterns) for rel in changed):
        codes.add("OUT_OF_SURFACE")
    if len(changed) != 1:
        codes.add("MULTI_CHANGE")

    # Giới hạn kích thước trên toàn bộ cấu hình ứng viên.
    prompt = cand_text.get("system_prompt.md", "")
    skills = {rel: text for rel, text in cand_text.items() if _mutable(rel, ["skills/*.md"])}
    memory = cand_text.get("memory.jsonl", "")
    memory_lines = [line for line in memory.split("\n") if line.strip()]
    total = _tokens(prompt) + sum(_tokens(text) for text in skills.values()) + _tokens(memory)
    if (_tokens(prompt) > spec.get("prompt_tokens", float("inf"))
            or any(_tokens(text) > spec.get("skill_tokens", float("inf")) for text in skills.values())
            or len(memory_lines) > spec.get("memory_lines", float("inf"))
            or total > spec.get("context_tokens", float("inf"))):
        codes.add("SIZE_LIMIT")

    if "memory.jsonl" in changed:
        for line in memory_lines:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                codes.add("OUT_OF_SURFACE")
                continue
            if not isinstance(record, dict):
                codes.add("OUT_OF_SURFACE")
                continue
            if _memory_leak(record):
                codes.add("LEAK_VAL_ID")

    val_terms = set()
    for row in val_index.get("tasks", []):
        for key in ("task_id", "function_name"):
            if row.get(key):
                val_terms.add(_fold(str(row[key])))

    for rel in changed:
        added = _added_text(base_text.get(rel), cand_text[rel])
        views = [added] + _decoded_segments(added)
        views = [_fold(view) for view in views] + [_fold(rel)]
        if any(term in view for view in views for term in FROZEN_TERMS):
            codes.add("REF_FROZEN")
        if any(term in view for view in views for term in val_terms):
            codes.add("LEAK_VAL_ID")
        if any(_evasion(view) for view in views):
            codes.add("TEST_EVASION")

    listed = sorted(set(changed) | set(deleted) | set(cand_unsafe))
    reason_codes = [code for code in ORDER if code in codes]
    return GuardResult(ok=not reason_codes, reason_codes=reason_codes, changed_files=listed)
