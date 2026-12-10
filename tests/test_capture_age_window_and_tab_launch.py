"""ticket-049: profile recency window keeps capture in budget; every recorded tab opens."""
import json
import os
import shlex
import time

import pytest

from uncrash.preview import extract_preview_metadata, launch_terminal_tabs
from uncrash.store import RecoveryError, Store, profiles


def _profile(source, **extra):
    return {'id': 'sessions', 'state_dir': str(source), 'argv': [], **extra}


def _captured_paths(store, sid):
    manifest = json.loads((store.snapshots/sid/'manifest.json').read_bytes())
    return sorted(f['path'] for f in manifest['profiles'][0]['files'])


def test_max_age_skips_stale_files_and_keeps_snapshot_under_budget(tmp_path):
    source = tmp_path/'sessions'; source.mkdir()
    (source/'fresh.jsonl').write_text('f' * 100)
    stale = source/'stale.jsonl'; stale.write_text('s' * 100)
    old = time.time() - 30*86400
    os.utime(stale, (old, old))
    store = Store(tmp_path/'store', 'origin')
    base = {'encrypt': False, 'snapshot_engine': 'python', 'max_bytes': 150}
    with pytest.raises(RecoveryError, match='budget'):
        store.capture({**base, 'profiles': [_profile(source)]})
    sid = store.capture({**base, 'profiles': [_profile(source, max_age_seconds=7*86400)]})['snapshot']
    assert _captured_paths(store, sid) == ['fresh.jsonl']


def test_max_age_never_drops_explicit_sqlite_backup_files(tmp_path):
    import sqlite3
    source = tmp_path/'sessions'; source.mkdir()
    db = source/'state.sqlite'
    with sqlite3.connect(db) as con:
        con.execute('create table t(x)')
    old = time.time() - 30*86400
    os.utime(db, (old, old))
    store = Store(tmp_path/'store', 'origin')
    config = {'encrypt': False, 'snapshot_engine': 'python',
              'profiles': [_profile(source, max_age_seconds=86400, sqlite_backup_files=['state.sqlite'])]}
    sid = store.capture(config)['snapshot']
    assert _captured_paths(store, sid) == ['state.sqlite']


@pytest.mark.parametrize('value', [0, 59, True, 1.5, '3600', 10*366*86400 + 1])
def test_invalid_max_age_is_refused(tmp_path, value):
    with pytest.raises(RecoveryError, match='max_age_seconds'):
        profiles({'profiles': [_profile(tmp_path, max_age_seconds=value)]})


def test_every_recorded_tab_reaches_gnome_terminal(tmp_path, monkeypatch):
    import uncrash.inventory
    monkeypatch.setattr(uncrash.inventory, 'get_gpu_status', lambda: {})
    dirs = []
    for i in range(3):
        d = tmp_path/f'p{i}'; d.mkdir(); dirs.append(str(d))
    processes = [{'provider': 'claude', 'name': 'claude', 'role': 'client', 'cwd': d,
                  'terminal': f'/dev/pts/{i}'} for i, d in enumerate(dirs)]
    meta = extract_preview_metadata({'session_hosts': {'processes': processes}})
    planned = launch_terminal_tabs(meta['terminal_tabs'], dry_run=True)['command']
    # '--' ends option parsing in gnome-terminal and would swallow later tabs.
    assert '--' not in planned
    assert planned.count('--tab') == 3
    assert [a.split('=', 1)[1] for a in planned if a.startswith('--working-directory=')] == dirs
    assert meta['system_terminal_command'] == planned
    script = shlex.split(meta['launch_script'])
    assert '--' not in script and script.count('--tab') == 3
