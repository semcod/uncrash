"""ticket-061: conversation binding, selection and terminal launch planning."""
import json
import os
import sqlite3
from datetime import datetime, timezone

import pytest

from uncrash import conversations as cv
from uncrash.store import RecoveryError

OBSERVED = datetime(2026, 12, 11, 8, 34, tzinfo=timezone.utc).timestamp()
BOOT = OBSERVED + 12 * 60


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace('+00:00', 'Z')


def touch(path, ts, text=''):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.utime(path, (ts, ts))
    return path


def proc(root, pid, start, args):
    p = root / str(pid)
    p.mkdir(parents=True)
    fields = ['S', '1'] + ['0'] * 17 + [str(start)]
    (p / 'stat').write_text(f'{pid} (x y) ' + ' '.join(fields))
    (p / 'cmdline').write_bytes(b'\0'.join(args) + b'\0')
    return p


def claude_transcript(home, config, sid, cwd, started, mtime):
    encoded = cwd.replace('/', '-')
    lines = [{'type': 'user', 'cwd': cwd, 'timestamp': iso(started)}]
    return touch(home / config / 'projects' / encoded / f'{sid}.jsonl', mtime,
                 '\n'.join(json.dumps(x) for x in lines) + '\n')


def cline_db(home, rows):
    path = home / '.cline/data/db/sessions.db'
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute('CREATE TABLE sessions (session_id TEXT PRIMARY KEY, pid INTEGER, started_at TEXT, '
                'ended_at TEXT, updated_at TEXT, cwd TEXT, messages_path TEXT, metadata_json TEXT, '
                'is_subagent INTEGER, interactive INTEGER)')
    for sid, started, ended, updated, cwd, first_id in rows:
        messages = home / '.cline/data/sessions' / sid / f'{sid}.messages.json'
        messages.parent.mkdir(parents=True, exist_ok=True)
        messages.write_text(json.dumps({'version': 1, 'sessionId': sid,
                                        'messages': [{'id': first_id, 'role': 'user', 'content': 'x'}]}))
        con.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?,0,1)',
                    (sid, 99, iso(started), ended and iso(ended), iso(updated), cwd, str(messages), '{}'))
    con.commit(); con.close()


def opencode_db(home, rows):
    path = home / '.local/share/opencode/opencode.db'
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute('CREATE TABLE session (id TEXT, directory TEXT, title TEXT, parent_id TEXT, '
                'time_archived INTEGER, time_updated INTEGER, time_created INTEGER)')
    for sid, cwd, created, updated in rows:
        con.execute('INSERT INTO session VALUES (?,?,?,NULL,NULL,?,?)', (sid, cwd, 'T', int(updated * 1000), int(created * 1000)))
    con.commit(); con.close()


class FakeStore:
    def __init__(self, manifests):
        self.manifests = manifests

    def list(self):
        return sorted(self.manifests)

    def load(self, sid):
        if sid not in self.manifests:
            raise RecoveryError('missing')
        return sid, None, None, self.manifests[sid]


def proc_root(tmp_path, boot_id='boot-new'):
    root = tmp_path / 'proc'
    (root / 'sys/kernel/random').mkdir(parents=True)
    (root / 'sys/kernel/random/boot_id').write_text(boot_id + '\n')
    (root / 'stat').write_text(f'cpu 1 2 3\nbtime {int(BOOT)}\n')
    return root


def test_claude_pid_file_binding_is_fenced_by_process_start(tmp_path):
    home = tmp_path
    (home / '.claude2/projects').mkdir(parents=True)
    touch(home / '.claude2/sessions/41.json', OBSERVED,
          json.dumps({'pid': 41, 'procStart': '777', 'sessionId': 'aaaaaaaa-1111', 'cwd': '/w'}))
    assert cv.claude_pid_binding(home, 41, '777') == ('aaaaaaaa-1111', str(home / '.claude2'), '/w')
    assert cv.claude_pid_binding(home, 41, '778') is None  # PID reused by another process


def test_bind_session_hosts_uses_pid_files_hub_index_and_resume_argv(tmp_path):
    home = tmp_path / 'home'
    (home / '.claude/projects').mkdir(parents=True)
    touch(home / '.claude/sessions/10.json', OBSERVED,
          json.dumps({'pid': 10, 'procStart': '100', 'sessionId': 'claude-session-1'}))
    cline_db(home, [('cline_live_1', OBSERVED - 600, None, OBSERVED, '/w/a', 'm1'),
                    ('cline_ended_1', OBSERVED - 900, OBSERVED - 60, OBSERVED - 60, '/w/a', 'm2')])
    root = proc_root(tmp_path)
    proc(root, 30, 300, [b'opencode', b'-s', b'ses_abcdef123'])
    proc(root, 31, 310, [b'opencode', b'-s', b'$(rm -rf ~)'])
    hosts = {'observed_at': iso(OBSERVED), 'processes': [
        {'pid': 10, 'start_ticks': '100', 'provider': 'claude', 'role': 'client', 'cwd': '/w'},
        {'pid': 20, 'start_ticks': '200', 'provider': 'cline', 'role': 'client', 'cwd': '/w/a'},
        {'pid': 21, 'start_ticks': '210', 'provider': 'cline', 'role': 'server', 'cwd': '/w'},
        {'pid': 30, 'start_ticks': '300', 'provider': 'opencode', 'role': 'client', 'cwd': '/w/o'},
        {'pid': 31, 'start_ticks': '310', 'provider': 'opencode', 'role': 'client', 'cwd': '/w/o'}]}
    cv.bind_session_hosts(hosts, home, proc_root=root)
    rows = {r['pid']: r for r in hosts['processes']}
    assert (rows[10]['conversation_id'], rows[10]['conversation_binding']) == ('claude-session-1', 'exact-pid-file')
    assert (rows[20]['conversation_id'], rows[20]['conversation_binding']) == ('cline_live_1', 'hub-session-cwd')
    assert (rows[30]['conversation_id'], rows[30]['conversation_binding']) == ('ses_abcdef123', 'exact-argv')
    assert rows[31].get('conversation_id') is None  # unsafe argv value is never kept
    ids = {(c['provider'], c['id']) for c in hosts['conversations']}
    assert ids == {('claude', 'claude-session-1'), ('cline', 'cline_live_1'), ('opencode', 'ses_abcdef123')}


def test_restart_selects_live_window_and_inferred_conversations(tmp_path):
    home = tmp_path / 'home'
    root = proc_root(tmp_path)
    # Claude: active in the window; one started only after the boot; one stale.
    claude_transcript(home, '.claude', 'claude-in-window', '/w', OBSERVED - 3600, OBSERVED - 120)
    claude_transcript(home, '.claude2', 'claude-alt-config', '/w/u', OBSERVED - 3600, BOOT + 600)
    claude_transcript(home, '.claude', 'claude-after-boot', '/w', BOOT + 60, BOOT + 120)
    claude_transcript(home, '.claude', 'claude-stale-old', '/w', OBSERVED - 90000, OBSERVED - 86400)
    # Cline: a session resumed after a hub restart supersedes its parent.
    cline_db(home, [('cline_parent', OBSERVED - 90000, OBSERVED - 400, OBSERVED - 400, '/w', 'same-first'),
                    ('cline_child', OBSERVED - 500, None, OBSERVED - 10, '/w', 'same-first'),
                    ('cline_other', OBSERVED - 9000, OBSERVED - 420, OBSERVED - 420, '/w/m', 'other')])
    opencode_db(home, [('ses_window01', '/w/m', OBSERVED - 7200, OBSERVED - 300)])
    # Codex: idle client, last written the day before -> inferred from its directory.
    rollout = home / '.codex/sessions/2026/12/10/rollout-x.jsonl'
    touch(rollout, OBSERVED - 40000, json.dumps({'timestamp': iso(OBSERVED - 50000),
          'payload': {'id': '01a20ef8-b4dc-7c13', 'cwd': '/w/m'}}) + '\n')
    manifest = {'id': 's-old', 'session_hosts': {'boot_id': 'boot-old', 'observed_at': iso(OBSERVED), 'processes': [
        {'pid': 5, 'provider': 'cline', 'role': 'server', 'cwd': '/w'},
        {'pid': 6, 'provider': 'codex', 'role': 'client', 'terminal': '/dev/pts/16', 'cwd': '/w/m'}]}}
    newer = {'id': 's-new', 'session_hosts': {'boot_id': 'boot-new', 'observed_at': iso(BOOT + 60), 'processes': []}}
    store = FakeStore({'s-old': manifest, 's-new': newer})

    plan = cv.select_conversations(store, home=home, proc_root=root, include_open=True, now=BOOT + 900)
    got = {(c.provider, c.id): c for c in plan['conversations']}
    assert set(got) == {('claude', 'claude-in-window'), ('claude', 'claude-alt-config'), ('cline', 'cline_child'),
                        ('cline', 'cline_other'), ('opencode', 'ses_window01'), ('codex', '01a20ef8-b4dc-7c13')}
    assert plan['basis']['snapshot'] == 's-old'
    assert got[('cline', 'cline_child')].binding == 'live'
    assert got[('codex', '01a20ef8-b4dc-7c13')].binding == 'inferred'
    assert cv.resume_command(got[('claude', 'claude-alt-config')]) == \
        f"CLAUDE_CONFIG_DIR={home / '.claude2'} claude --resume claude-alt-config"

    only = cv.select_conversations(store, providers=['opencode'], home=home, proc_root=root,
                                   include_open=True, now=BOOT + 900)
    assert [c.id for c in only['conversations']] == ['ses_window01']


def test_last_duration_window_and_already_open_conversations(tmp_path):
    home = tmp_path / 'home'
    now = BOOT + 3600
    claude_transcript(home, '.claude', 'claude-recent-1', '/w', now - 5000, now - 600)
    claude_transcript(home, '.claude', 'claude-recent-2', '/w', now - 5000, now - 900)
    claude_transcript(home, '.claude', 'claude-too-old', '/w', now - 99999, now - 3 * 3600)
    root = proc_root(tmp_path)
    proc(root, 77, 1, [b'claude', b'--resume', b'claude-recent-2'])
    plan = cv.select_conversations(FakeStore({}), last='2h', home=home, proc_root=root, now=now)
    assert [c.id for c in plan['conversations']] == ['claude-recent-1']
    assert plan['skipped_open'] == ['claude-recent-2']
    with pytest.raises(RecoveryError):
        cv.select_conversations(FakeStore({}), last='yesterday', home=home, proc_root=root, now=now)
    with pytest.raises(RecoveryError):
        cv.select_conversations(FakeStore({}), providers=['vim'], last='2h', home=home, proc_root=root, now=now)


def test_restart_without_an_earlier_boot_snapshot_is_refused(tmp_path):
    store = FakeStore({'s': {'id': 's', 'session_hosts': {'boot_id': 'boot-new', 'observed_at': iso(BOOT)}}})
    with pytest.raises(RecoveryError):
        cv.select_conversations(store, home=tmp_path, proc_root=proc_root(tmp_path), now=BOOT + 10)


def conversation(provider, sid, cwd='/w'):
    return cv.Conversation(provider, sid, cwd, OBSERVED)


def test_unsafe_ids_never_reach_a_command():
    with pytest.raises(RecoveryError):
        cv.resume_command(conversation('claude', 'x; rm -rf ~'))
    assert cv.resume_command(conversation('cline', '1796977736937_u83d5')) == 'cline -i --id 1796977736937_u83d5'
    assert cv.resume_command(conversation('codex', '01a20ef8-b4dc')) == 'codex resume 01a20ef8-b4dc'
    assert cv.resume_command(conversation('opencode', 'ses_d9bc0fde6ffe')) == 'opencode -s ses_d9bc0fde6ffe'


def test_tab_script_retries_only_an_early_failure():
    script = cv.tab_script(conversation('opencode', 'ses_d9bc0fde6ffe', "/w/it's"))
    assert script.startswith("cd '/w/it'\"'\"'s' || exit 1;")
    assert f'[ $((SECONDS-start)) -lt {cv.EARLY_EXIT_SECONDS} ]' in script
    assert script.count('opencode -s ses_d9bc0fde6ffe') == 2
    assert script.endswith('exec bash')


@pytest.mark.parametrize('open_as,modes', [
    ('tab', ['--window', '--tab', '--tab']),
    ('window', ['--window', '--window', '--window']),
    ('project', ['--window', '--tab', '--window']),
])
def test_open_as_groups_tabs_into_windows(open_as, modes):
    convs = [conversation('claude', 'claude-a1', '/w/a'), conversation('cline', 'cline-a2', '/w/a'),
             conversation('codex', 'codex-b1', '/w/b')]
    plan = cv.launch_plan(convs, open_as)
    assert [c['argv'][1] for c in plan] == modes
    assert all(c['argv'][-3:-1] == ['bash', '-ic'] for c in plan)
    with pytest.raises(RecoveryError):
        cv.launch_plan(convs, 'split')


def test_launch_staggers_providers_sharing_one_sqlite_store(monkeypatch):
    monkeypatch.setattr(cv.shutil, 'which', lambda name: '/usr/bin/' + name)
    started, slept = [], []
    convs = [conversation('opencode', f'ses_000000{i}') for i in range(3)] + [conversation('cline', 'cline_000001')]
    result = cv.launch(cv._dedupe(convs), popen=lambda argv, **_: started.append(argv), sleep=slept.append)
    assert result['status'] == 'launched' and len(started) == 4
    assert slept == [cv.DEFAULT_DELAY, cv.SHARED_STORE_DELAY['opencode'], cv.SHARED_STORE_DELAY['opencode']]
    assert cv.launch(convs, dry_run=True, popen=None)['status'] == 'planned'
