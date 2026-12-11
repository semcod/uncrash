import sqlite3
from contextlib import closing

import pytest

import uncrash.store as store_module
from uncrash.store import Store


@pytest.fixture
def plain(tmp_path, monkeypatch):
    source = tmp_path/'source'; source.mkdir()
    with closing(sqlite3.connect(source/'chat.db')) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE messages (text TEXT)')
        db.execute("INSERT INTO messages VALUES ('first')")
        db.commit()
    store = Store(tmp_path/'store', 'fixture-origin')
    config = {'encrypt': False, 'snapshot_engine': 'python',
        'profiles': [{'id': 'app', 'state_dir': str(source), 'argv': [], 'sqlite_backup_globs': ['*.db']}]}
    backups = []
    real = store_module.sqlite_snapshot
    def counting(path, file_limit, **kwargs):
        backups.append(path.name)
        return real(path, file_limit, **kwargs)
    monkeypatch.setattr(store_module, 'sqlite_snapshot', counting)
    return source, store, config, backups


def record(store, sid):
    _, _, _, manifest = store.load(sid)
    return next(f for f in manifest['profiles'][0]['files'] if f['path'] == 'chat.db')


def test_unchanged_database_is_linked_without_a_backup(plain, tmp_path, monkeypatch):
    _, store, config, backups = plain
    monkeypatch.setattr(store_module, 'SQLITE_RACY_NS', 0)
    first = store.capture(config)['snapshot']
    assert backups == ['chat.db'] and record(store, first)['source_signature']
    second = store.capture(config)['snapshot']
    assert backups == ['chat.db']
    reused = record(store, second)
    assert reused['copy_method'] == 'cached-unchanged-sqlite'
    assert reused['sha256'] == record(store, first)['sha256']
    assert (store.snapshots/second/reused['blob']).stat().st_ino == (store.snapshots/first/reused['blob']).stat().st_ino
    store.restore(second, config, tmp_path/'restored')
    with closing(sqlite3.connect(tmp_path/'restored/app/chat.db')) as db:
        assert db.execute('SELECT text FROM messages').fetchall() == [('first',)]


def test_commit_into_the_wal_forces_a_new_backup(plain, tmp_path, monkeypatch):
    source, store, config, backups = plain
    monkeypatch.setattr(store_module, 'SQLITE_RACY_NS', 0)
    store.capture(config)
    connection = sqlite3.connect(source/'chat.db')
    try:
        connection.execute("INSERT INTO messages VALUES ('second')"); connection.commit()
        assert (source/'chat.db-wal').stat().st_size > 0
        sid = store.capture(config)['snapshot']
    finally:
        connection.close()
    assert backups == ['chat.db', 'chat.db'] and record(store, sid)['copy_method'] == 'python-write'
    store.restore(sid, config, tmp_path/'restored')
    with closing(sqlite3.connect(tmp_path/'restored/app/chat.db')) as db:
        assert db.execute('SELECT text FROM messages ORDER BY rowid').fetchall() == [('first',), ('second',)]


def test_recently_written_database_records_no_reusable_signature(plain):
    _, store, config, backups = plain
    first = store.capture(config)['snapshot']
    assert 'source_signature' not in record(store, first)
    store.capture(config)
    assert backups == ['chat.db', 'chat.db']


def test_tampered_previous_blob_is_not_reused(plain, monkeypatch):
    _, store, config, backups = plain
    monkeypatch.setattr(store_module, 'SQLITE_RACY_NS', 0)
    first = store.capture(config)['snapshot']
    blob = store.snapshots/first/record(store, first)['blob']
    blob.chmod(0o600); blob.write_bytes(blob.read_bytes()[:-1])
    second = store.capture(config)['snapshot']
    assert backups == ['chat.db', 'chat.db'] and record(store, second)['copy_method'] == 'python-write'
