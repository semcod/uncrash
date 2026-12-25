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


# ticket-069: agy (Antigravity CLI)

A1 = '11111111-aaaa-4aaa-8aaa-111111111111'
A2 = '22222222-aaaa-4aaa-8aaa-222222222222'
A3 = '33333333-aaaa-4aaa-8aaa-333333333333'


def agy_store(home, prompts, summaries=()):
    root = home / cv.AGY_ROOT
    (root / 'presence').mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({'display': 'secret prompt', 'timestamp': int(ts * 1000), 'workspace': cwd,
                         'conversationId': sid}) for sid, cwd, ts in prompts]
    (root / 'history.jsonl').write_text('not json\n[]\n' + '\n'.join(lines) + '\n')
    con = sqlite3.connect(root / 'conversation_summaries.db')
    con.execute('CREATE TABLE conversation_summaries (conversation_id TEXT, title TEXT, last_modified_time TEXT)')
    con.executemany('INSERT INTO conversation_summaries VALUES (?,?,?)',
                    [(sid, title, datetime.fromtimestamp(ts, timezone.utc).isoformat(' ')) for sid, title, ts in summaries])
    con.commit(); con.close()


def agy_proc(root, home, pid, start, held, args=(b'agy',)):
    p = proc(root, pid, start, list(args))
    (p / 'fd').mkdir()
    (p / 'fd/9').symlink_to(home / cv.AGY_ROOT / 'log/cli.log')
    for number, sid in enumerate(held, 10):
        (p / f'fd/{number}').symlink_to(home / cv.AGY_ROOT / 'presence' / f'{sid}.lock')
    return p


def agy_row(pid, start, cwd='/w', **extra):
    return {'provider': 'agy', 'role': 'client', 'pid': pid, 'start_ticks': str(start), 'cwd': cwd,
            'terminal': f'/dev/pts/{pid}', **extra}


def test_agy_presence_lock_binding_is_exact_and_fenced(tmp_path):
    home, root = tmp_path / 'home', tmp_path / 'proc'
    agy_store(home, [(A1, '/w', OBSERVED)])
    agy_proc(root, home, 5, 77, [A1])
    agy_proc(root, home, 6, 78, [A1, A2])  # A2 has no interactive prompt
    agy_proc(root, home, 7, 79, [A2, A3])  # ambiguous
    agy_proc(root, home, 8, 80, [])
    assert cv.agy_pid_binding(home, 5, '77', root) == A1
    assert cv.agy_pid_binding(home, 5, '76', root) is None
    assert cv.agy_pid_binding(home, 6, '78', root) == A1
    assert cv.agy_pid_binding(home, 7, '79', root) is None
    assert cv.agy_pid_binding(home, 8, '80', root) is None
    assert cv.agy_pid_binding(home, 999, '1', root) is None
    # A lock of the same name elsewhere is not a presence lock.
    other = proc(root, 9, 81, [b'agy'])
    (other / 'fd').mkdir()
    (other / 'fd/3').symlink_to(tmp_path / 'elsewhere' / f'{A1}.lock')
    assert cv.agy_pid_binding(home, 9, '81', root) is None


def test_agy_capture_prefers_the_lock_and_falls_back_to_argv(tmp_path):
    home, root = tmp_path / 'home', tmp_path / 'proc'
    agy_store(home, [(A1, '/w', OBSERVED), (A2, '/w', OBSERVED)])
    # Started with A2, then switched to A1 inside the TUI.
    agy_proc(root, home, 5, 77, [A1], (b'agy', b'--conversation', A2.encode()))
    agy_proc(root, home, 6, 78, [], (b'agy', b'--conversation', A3.encode()))
    hosts = {'observed_at': iso(OBSERVED), 'processes': [agy_row(5, 77), agy_row(6, 78)]}
    cv.bind_session_hosts(hosts, home, root)
    assert [(r['conversation_id'], r['conversation_binding']) for r in hosts['processes']] == [
        (A1, 'exact-presence-lock'), (A3, 'exact-argv')]
    assert {(c['provider'], c['id'], c['resume_command']) for c in hosts['conversations']} == {
        ('agy', A1, f'agy --conversation {A1}'), ('agy', A3, f'agy --conversation {A3}')}
    assert 'secret prompt' not in json.dumps(hosts)


def test_agy_history_window_uses_last_change_and_skips_print_runs(tmp_path):
    home = tmp_path / 'home'
    old = OBSERVED - 3 * 3600
    agy_store(home, [(A1, '/old', old), (A1, '/w', old + 60), (A2, '/w', old)],
              [(A1, 'Long answer', OBSERVED), (A2, 'Idle', old), (A3, 'Print run', OBSERVED)])
    (found,) = cv.agy_conversations(home, OBSERVED - 900, BOOT)
    assert (found.id, found.cwd, found.title, found.started) == (A1, '/w', 'Long answer', old)
    assert found.last_activity == pytest.approx(OBSERVED, abs=1)
    (home / cv.AGY_ROOT / 'conversation_summaries.db').write_bytes(b'broken')
    assert list(cv.agy_conversations(home, OBSERVED - 900, BOOT)) == []
    assert {c.id for c in cv.agy_conversations(home, old - 1, BOOT)} == {A1, A2}
    assert list(cv.agy_conversations(tmp_path / 'none', 0, BOOT)) == []


def test_restart_plan_restores_agy_and_names_what_it_cannot(tmp_path):
    home, root = tmp_path / 'home', proc_root(tmp_path)
    old = OBSERVED - 6 * 3600
    agy_store(home, [(A1, '/a', old), (A2, '/b', old)])
    manifest = {'id': 's1', 'session_hosts': {
        'boot_id': 'boot-old', 'observed_at': iso(OBSERVED),
        'conversations': [cv.Conversation('agy', A1, '/a', OBSERVED, 'exact').to_dict()],
        'processes': [agy_row(5, 1, '/a', conversation_id=A1), agy_row(6, 1, '/b', conversation_id=None),
                      agy_row(7, 1, '/lost', conversation_id=None),
                      agy_row(8, 1, '/lost', conversation_id=None),
                      {**agy_row(9, 1, '/x'), 'provider': 'newtool'},
                      {**agy_row(10, 1, '/x'), 'provider': 'codex'},
                      {**agy_row(11, 1, '/x'), 'role': 'server', 'terminal': None}]}}
    plan = cv.select_conversations(FakeStore({'s1': manifest}), providers=('agy',), home=home, proc_root=root, now=BOOT)
    assert [(c.id, c.binding) for c in plan['conversations']] == [(A1, 'exact'), (A2, 'inferred')]
    assert plan['unrestored'] == [{'provider': 'agy', 'cwd': '/lost', 'count': 2},
                                  {'provider': 'newtool', 'cwd': '/x', 'count': 1}]
    # An open conversation counts as restored, also when argv does not name it.
    agy_proc(root, home, 50, 5, [A1])
    again = cv.select_conversations(FakeStore({'s1': manifest}), providers=('agy',), home=home, proc_root=root, now=BOOT)
    assert again['skipped_open'] == [A1]
    assert [c.id for c in again['conversations']] == [A2]
    assert again['unrestored'] == plan['unrestored']
