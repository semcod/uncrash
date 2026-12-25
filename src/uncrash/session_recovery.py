"""Read-only session store preflight aligned with wellmanifest/session-recovery 0.1.0."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.parse import quote

from .store import RecoveryError, no_links

STANDARD = "wellmanifest/session-recovery@0.1.0"
DEFAULT_MAX_BYTES = 32 * 1024 * 1024
DESCRIPTOR_KEYS = (
    "sessionId",
    "backend",
    "status",
    "storePath",
    "stepCount",
    "lastModified",
    "integrityCheckResult",
    "checksumSha256",
)
_SQLITE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
_JSONL_SUFFIXES = {".jsonl", ".ndjson"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _mtime_iso(path: Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()
    except OSError:
        return _now_iso()


def _backend_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in _SQLITE_SUFFIXES:
        return "sqlite"
    if suffix in _JSONL_SUFFIXES:
        return "jsonl"
    return "flatfile"


def _descriptor(
    path: Path,
    backend: str,
    status: str,
    step_count: int,
    last_modified: str,
    integrity: str | None,
    checksum: str | None,
) -> dict:
    return {
        "sessionId": path.stem or path.name or "session",
        "backend": backend,
        "status": status,
        "storePath": str(path),
        "stepCount": max(0, int(step_count)),
        "lastModified": last_modified,
        "integrityCheckResult": integrity,
        "checksumSha256": checksum,
    }


def _checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _inspect_sqlite(path: Path, raw: bytes, checksum: str | None, last_modified: str) -> dict:
    sidecars = [Path(str(path) + suffix) for suffix in ("-wal", "-shm", "-journal")]
    uri = "file:" + quote(str(path), safe="/") + ("?mode=ro" if any(p.exists() for p in sidecars) else "?mode=ro&immutable=1")
    connection = None
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=1.0)
        connection.execute("PRAGMA query_only=ON")
        check = connection.execute("PRAGMA quick_check(20)").fetchall()
        if check != [("ok",)]:
            detail = "; ".join(str(row[0]) for row in check if row)[:500] or "quick_check failed"
            return _descriptor(path, "sqlite", "CORRUPTED", 0, last_modified, detail, checksum)
        try:
            steps = connection.execute("SELECT count(*) FROM steps").fetchone()
            step_count = int(steps[0]) if steps else 0
        except sqlite3.Error:
            step_count = 0
        return _descriptor(path, "sqlite", "HEALTHY", step_count, last_modified, "ok", checksum)
    except sqlite3.Error as exc:
        return _descriptor(path, "sqlite", "CORRUPTED", 0, last_modified, str(exc)[:500], checksum)
    finally:
        if connection is not None:
            connection.close()


def _inspect_jsonl(path: Path, raw: bytes, checksum: str | None, last_modified: str) -> dict:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return _descriptor(path, "jsonl", "CORRUPTED", 0, last_modified, f"invalid utf-8: {exc}", checksum)
    records = 0
    for line_number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError as exc:
            return _descriptor(path, "jsonl", "CORRUPTED", 0, last_modified, f"invalid JSONL at line {line_number}: {exc.msg}", checksum)
        if not isinstance(payload, dict):
            return _descriptor(path, "jsonl", "CORRUPTED", 0, last_modified, f"JSONL line {line_number} is not an object", checksum)
        records += 1
    return _descriptor(path, "jsonl", "HEALTHY", records, last_modified, "ok", checksum)


def inspect_session_store(path: str | Path, *, max_bytes: int = DEFAULT_MAX_BYTES) -> dict:
    """Return a read-only wellmanifest/session-recovery sessionDescriptor.

    The source file is never modified, quarantined, or deleted. Symlinks are
    rejected. Missing or corrupt stores are reported as CORRUPTED rather than
    raising a parser/database exception.
    """
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise RecoveryError("max_bytes must be a positive integer")
    source = no_links(Path(path))
    backend = _backend_for(source)
    last_modified = _mtime_iso(source)
    if not source.exists() or not source.is_file():
        return _descriptor(source, backend, "CORRUPTED", 0, last_modified, "store-not-found", None)
    try:
        size = source.stat().st_size
    except OSError as exc:
        return _descriptor(source, backend, "CORRUPTED", 0, last_modified, str(exc)[:500], None)
    if size > max_bytes:
        return _descriptor(source, backend, "CORRUPTED", 0, last_modified, f"size-limit-exceeded: {size} > {max_bytes}", None)
    try:
        raw = source.read_bytes()
    except OSError as exc:
        return _descriptor(source, backend, "CORRUPTED", 0, last_modified, str(exc)[:500], None)
    checksum = _checksum(raw)
    if backend == "sqlite":
        return _inspect_sqlite(source, raw, checksum, last_modified)
    if backend == "jsonl":
        return _inspect_jsonl(source, raw, checksum, last_modified)
    return _descriptor(source, "flatfile", "HEALTHY", 0, last_modified, "not-applicable", checksum)
