"""ticket-069: a self-update replaces the program file under a running agent."""
import json
import subprocess

import pytest

from uncrash import diagnostics as d
from uncrash.store import build_native


@pytest.mark.parametrize('exe, expected', [
    ('/home/u/.local/bin/agy', 'agy'),
    ('/home/u/.local/bin/agy (deleted)', 'agy'),
    ('/home/u/.local/share/claude/versions/2.1.341 (deleted)', 'claude'),
    ('/usr/bin/other (deleted)', None),
    ('/home/u/agy (deleted)/other', None),
])
def test_replaced_program_keeps_its_provider(exe, expected):
    assert d.executable_provider(exe) == expected


def test_both_scanners_see_an_agent_after_its_self_update(tmp_path, monkeypatch):
    root = tmp_path / 'proc'
    (root / 'sys/kernel/random').mkdir(parents=True)
    (root / 'sys/kernel/random/boot_id').write_text('boot\n')
    p = root / '21'
    (p / 'fd').mkdir(parents=True)
    (p / 'ns').mkdir()
    (p / 'stat').write_text('21 (agy) S 1 21 21 34816 ' + '0 ' * 14 + '500 0 0\n')
    (p / 'comm').write_text('agy\n')
    (p / 'cmdline').write_bytes(b'agy\0')
    (p / 'environ').write_bytes(b'')
    (p / 'exe').symlink_to('/home/u/.local/bin/agy (deleted)')
    (p / 'cwd').symlink_to('/w')
    (p / 'fd/0').symlink_to('/dev/pts/3')
    (p / 'ns/pid').symlink_to('pid:[1]')
    worker = build_native(tmp_path / 'worker')
    run = subprocess.run([str(worker), '--session-hosts', str(root)], capture_output=True, text=True, timeout=30)
    native = json.loads(run.stdout)['processes']
    monkeypatch.setattr(d, 'native_session_hosts', lambda *a, **k: None)
    pure = d.session_hosts(root)['processes']
    assert native == pure
    assert [(r['pid'], r['provider'], r['role'], r['terminal']) for r in pure] == [(21, 'agy', 'client', '/dev/pts/3')]
