import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from uncrash.session_recovery import DESCRIPTOR_KEYS, STANDARD, inspect_session_store
from uncrash.store import RecoveryError


def assert_descriptor_shape(descriptor):
    assert set(descriptor) == set(DESCRIPTOR_KEYS)
    assert descriptor["sessionId"]
    assert descriptor["backend"] in {"sqlite", "jsonl", "flatfile", "proto", "memory"}
    assert descriptor["status"] in {"HEALTHY", "DEGRADED", "CORRUPTED", "QUARANTINED", "SALVAGED"}
    assert descriptor["stepCount"] >= 0
    assert descriptor["lastModified"]
    if descriptor["checksumSha256"] is not None:
        assert len(descriptor["checksumSha256"]) == 64
        int(descriptor["checksumSha256"], 16)


def test_standard_identity():
    assert STANDARD == "wellmanifest/session-recovery@0.1.0"


def test_healthy_sqlite_descriptor_is_read_only_and_counts_steps(tmp_path):
    path = tmp_path / "session.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE steps (id INTEGER PRIMARY KEY, body TEXT)")
        connection.executemany("INSERT INTO steps (body) VALUES (?)", [("a",), ("b",), ("c",)])
    before = path.read_bytes()
    descriptor = inspect_session_store(path)
    assert_descriptor_shape(descriptor)
    assert descriptor["backend"] == "sqlite"
    assert descriptor["status"] == "HEALTHY"
    assert descriptor["stepCount"] == 3
    assert descriptor["integrityCheckResult"] == "ok"
    assert descriptor["checksumSha256"] == hashlib.sha256(before).hexdigest()
    assert path.read_bytes() == before


def test_corrupt_sqlite_is_reported_without_raising(tmp_path):
    path = tmp_path / "broken.sqlite"
    path.write_bytes(b"not a sqlite database")
    descriptor = inspect_session_store(path)
    assert_descriptor_shape(descriptor)
    assert descriptor["backend"] == "sqlite"
    assert descriptor["status"] == "CORRUPTED"
    assert descriptor["stepCount"] == 0
    assert descriptor["integrityCheckResult"]


def test_healthy_jsonl_descriptor(tmp_path):
    path = tmp_path / "session.jsonl"
    path.write_text('{"type":"start"}\n\n{"type":"step","n":1}\n', encoding="utf-8")
    descriptor = inspect_session_store(path)
    assert_descriptor_shape(descriptor)
    assert descriptor["backend"] == "jsonl"
    assert descriptor["status"] == "HEALTHY"
    assert descriptor["stepCount"] == 2


def test_malformed_jsonl_reports_line_without_raising(tmp_path):
    path = tmp_path / "session.jsonl"
    path.write_text('{"type":"start"}\nnot-json\n', encoding="utf-8")
    descriptor = inspect_session_store(path)
    assert_descriptor_shape(descriptor)
    assert descriptor["status"] == "CORRUPTED"
    assert "line 2" in descriptor["integrityCheckResult"]


def test_missing_store_is_corrupted_descriptor(tmp_path):
    descriptor = inspect_session_store(tmp_path / "missing.jsonl")
    assert_descriptor_shape(descriptor)
    assert descriptor["status"] == "CORRUPTED"
    assert descriptor["integrityCheckResult"] == "store-not-found"
    assert descriptor["checksumSha256"] is None


def test_size_budget_is_enforced_without_reading_unbounded_file(tmp_path):
    path = tmp_path / "session.jsonl"
    path.write_text('{"type":"start"}\n', encoding="utf-8")
    descriptor = inspect_session_store(path, max_bytes=4)
    assert_descriptor_shape(descriptor)
    assert descriptor["status"] == "CORRUPTED"
    assert "size-limit-exceeded" in descriptor["integrityCheckResult"]
    assert descriptor["checksumSha256"] is None


def test_flatfile_descriptor(tmp_path):
    path = tmp_path / "session.txt"
    path.write_text("opaque transcript", encoding="utf-8")
    descriptor = inspect_session_store(path)
    assert_descriptor_shape(descriptor)
    assert descriptor["backend"] == "flatfile"
    assert descriptor["status"] == "HEALTHY"


def test_symlink_is_rejected(tmp_path):
    target = tmp_path / "real.jsonl"
    target.write_text('{"type":"start"}\n', encoding="utf-8")
    link = tmp_path / "link.jsonl"
    link.symlink_to(target)
    with pytest.raises(RecoveryError):
        inspect_session_store(link)


def test_cli_session_check_reports_health_and_corruption(tmp_path, capsys):
    from uncrash import cli

    healthy = tmp_path / "cli-session.jsonl"
    healthy.write_text('{"type":"start"}\n', encoding="utf-8")
    assert cli.main(["session-check", str(healthy)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["status"] == "HEALTHY" and output["backend"] == "jsonl"

    corrupt = tmp_path / "cli-broken.jsonl"
    corrupt.write_text("not-json\n", encoding="utf-8")
    assert cli.main(["session-check", str(corrupt)]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["status"] == "CORRUPTED"
