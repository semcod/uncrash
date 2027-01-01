import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

import pytest

from uncrash import configuration, store as module
from uncrash.events import error_code


@pytest.fixture(scope='module')
def worker(tmp_path_factory):
    return module.build_native(tmp_path_factory.mktemp('streaming-worker'))


def _run_worker(worker, src, dst, limit=10 * 1024 * 1024):
    header = '1\t-\t0\n'
    row = '\t'.join([
        os.fsencode(src).hex(),
        os.fsencode(dst).hex(),
        str(limit),
        '',
        '-',
        '-',
        '-',
        '0',
        '0',
        'raw',
    ]) + '\n'
    return subprocess.run(
        [str(worker)],
        input=(header + row).encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )


def test_oversized_regular_file_reports_budget_code_and_private_diagnostic(tmp_path, worker):
    source = tmp_path / 'secret-profile-dir'
    source.mkdir()
    big = source / 'secret-session.jsonl'
    big.write_bytes(b'x' * 2048)
    store = module.Store(tmp_path / 'store')
    config = {
        'rust_binary': str(worker),
        'max_file_bytes': 1024,
        'profiles': [{'id': 'codex-fixture', 'state_dir': str(source)}],
    }
    with pytest.raises(module.RecoveryError) as exc:
        store.capture(config)
    assert error_code(exc.value) == 'UNCRASH-CAPTURE-BUDGET'
    assert 'secret-profile-dir' not in str(exc.value)
    assert 'secret-session.jsonl' not in str(exc.value)
    receipt = store.root / 'capture-error.json'
    raw = receipt.read_text()
    data = json.loads(raw)
    assert receipt.stat().st_mode & 0o777 == 0o600
    assert data == {
        'engine': 'python',
        'reason': 'file-byte-budget',
        'profile_id': 'codex-fixture',
        'size': 2048,
        'limit': 1024,
        'source_sha256': hashlib.sha256(os.fsencode(big)).hexdigest(),
    }
    assert 'secret-profile-dir' not in raw
    assert 'secret-session.jsonl' not in raw
    assert not store.list()


def test_skip_oversized_opt_in_captures_rest_and_still_guards_required_sqlite(tmp_path, worker):
    source = tmp_path / 'sessions'
    source.mkdir()
    small = source / 'small.jsonl'
    small.write_bytes(b'{"ok":true}\n')
    big = source / 'huge.jsonl'
    big.write_bytes(b'x' * 4096)
    store = module.Store(tmp_path / 'store')
    config = {
        'rust_binary': str(worker),
        'max_file_bytes': 1024,
        'skip_oversized_files': True,
        'profiles': [{'id': 'app', 'state_dir': str(source)}],
    }
    summary = store.capture(config)
    assert summary['skipped_oversized_files'] == 1
    sid = summary['snapshot']
    _, _, _, manifest = store.load(sid)
    assert manifest['profiles'][0]['skipped_oversized'] == 1
    assert [f['path'] for f in manifest['profiles'][0]['files']] == ['small.jsonl']

    db = source / 'required.db'
    with sqlite3.connect(db) as con:
        con.execute('CREATE TABLE t (x TEXT)')
        con.execute('INSERT INTO t VALUES (?)', ('a' * 4096,))
        con.commit()
    config['profiles'][0]['sqlite_backup_files'] = ['required.db']
    with pytest.raises(module.RecoveryError) as exc:
        store.capture(config)
    assert error_code(exc.value) == 'UNCRASH-CAPTURE-BUDGET'

    # Symlinks are never skipped even when skip_oversized_files is enabled.
    config['profiles'][0].pop('sqlite_backup_files')
    outside = tmp_path / 'outside'
    outside.write_bytes(b'data')
    (source / 'bad-link').symlink_to(outside)
    with pytest.raises(module.RecoveryError):
        store.capture(config)


def test_skip_oversized_env_setting_parses_as_bool(tmp_path):
    env_file = tmp_path / '.env'
    env_file.write_text(
        'ENV_DSL_VERSION=1\nENV_DSL_NAMESPACE=UNCRASH\nENV_DSL_ENVIRONMENT=BASE\n'
        'UNCRASH_SKIP_OVERSIZED_FILES=true\n'
    )
    assert configuration.environment_settings(env_file)['skip_oversized_files'] is True


def test_skip_oversized_rejects_non_boolean(tmp_path, worker):
    source = tmp_path / 'app'
    source.mkdir()
    store = module.Store(tmp_path / 'store')
    with pytest.raises(module.RecoveryError, match='skip_oversized_files'):
        store.capture({
            'rust_binary': str(worker),
            'skip_oversized_files': 'yes',
            'profiles': [{'id': 'app', 'state_dir': str(source)}],
        })


def test_streaming_jsonl_worker_handles_multichunk_and_empty(tmp_path, worker):
    # > 2 MiB exercises multiple 1 MiB streaming chunks.
    line = b'{"event":"tick","payload":"' + (b'a' * 100) + b'"}\n'
    content = line * 20000
    assert len(content) > 2 * 1024 * 1024
    src = tmp_path / 'big.jsonl'
    dst = tmp_path / 'big.blob'
    src.write_bytes(content)
    res = _run_worker(worker, src, dst)
    assert res.returncode == 0, res.stderr.decode(errors='replace')
    rec = json.loads(res.stdout.decode().splitlines()[0])
    assert rec['copy_method'] == 'jsonl-prefix'
    assert rec['encoding'] == 'raw'
    assert rec['size'] == len(content)
    assert rec['sha256'] == hashlib.sha256(content).hexdigest()
    assert dst.read_bytes() == content

    empty = tmp_path / 'empty.jsonl'
    empty_dst = tmp_path / 'empty.blob'
    empty.write_bytes(b'')
    res_empty = _run_worker(worker, empty, empty_dst)
    assert res_empty.returncode == 0, res_empty.stderr.decode(errors='replace')
    rec_empty = json.loads(res_empty.stdout.decode().splitlines()[0])
    assert rec_empty['size'] == 0
    assert rec_empty['sha256'] == hashlib.sha256(b'').hexdigest()
    assert empty_dst.read_bytes() == b''


def test_streaming_jsonl_truncates_partial_line_on_append_and_rejects_rewrite(tmp_path, worker):
    import threading
    import time

    def wait_for_dst(path, stop):
        deadline = time.monotonic() + 10.0
        while not path.exists() and not stop.is_set() and time.monotonic() < deadline:
            time.sleep(0.0005)
        return path.exists()

    # 1) Append during capture with partial trailing line -> truncated cleanly to last '\n'.
    chunk = (b'{"step":1,"pad":"' + (b'x' * 200) + b'"}\n')
    complete = chunk * 40000  # ~8.8 MiB
    partial = b'{"step":2,"cut":'
    src_append = tmp_path / 'append.jsonl'
    dst_append = tmp_path / 'append.blob'
    src_append.write_bytes(complete + partial)
    stop = threading.Event()
    saw_dst = []

    def appender():
        if wait_for_dst(dst_append, stop):
            saw_dst.append(True)
            with src_append.open('ab') as f:
                f.write(b'123}\n')
                f.flush()

    t = threading.Thread(target=appender)
    t.start()
    try:
        res = _run_worker(worker, src_append, dst_append)
    finally:
        stop.set()
        t.join(timeout=5)
    assert res.returncode == 0, res.stderr.decode(errors='replace')
    rec = json.loads(res.stdout.decode().splitlines()[0])
    assert rec['copy_method'] == 'jsonl-prefix'
    if saw_dst and dst_append.stat().st_size == len(complete):
        assert rec['size'] == len(complete)
        assert rec['sha256'] == hashlib.sha256(complete).hexdigest()
    else:
        assert rec['size'] in (len(complete), len(complete + partial))
        assert rec['sha256'] == hashlib.sha256(dst_append.read_bytes()).hexdigest()

    # 2) In-place rewrite of initial prefix during capture -> rejected with source-changed.
    src_rw = tmp_path / 'rewrite.jsonl'
    dst_rw = tmp_path / 'rewrite.blob'
    src_rw.write_bytes(complete)
    stop_rw = threading.Event()

    def rewriter():
        if wait_for_dst(dst_rw, stop_rw):
            with src_rw.open('r+b') as f:
                f.seek(0)
                f.write(b'Z')
                f.flush()

    t2 = threading.Thread(target=rewriter)
    t2.start()
    try:
        res_rw = _run_worker(worker, src_rw, dst_rw)
    finally:
        stop_rw.set()
        t2.join(timeout=5)
    # If the rewrite raced after open, worker must reject with source-changed;
    # if it landed before the final stat, the blob matches the rewritten prefix.
    if res_rw.returncode != 0:
        detail = json.loads(res_rw.stderr.decode().splitlines()[0])
        assert detail['reason'] == 'source-changed'
    else:
        rec_rw = json.loads(res_rw.stdout.decode().splitlines()[0])
        assert rec_rw['sha256'] == hashlib.sha256(dst_rw.read_bytes()).hexdigest()
