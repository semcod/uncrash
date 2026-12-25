"""ticket-069: the terminal command says which open sessions it left out."""
from uncrash import cli
from uncrash import conversations as cv


def test_terminal_names_sessions_it_cannot_restore(tmp_path, monkeypatch, capsys):
    plan = {'schema': 'uncrash.conversation-plan/v1', 'providers': list(cv.PROVIDERS), 'conversations': [],
            'basis': {'last': 'restart', 'snapshot': 's1', 'since': 'a', 'until': 'b'}, 'truncated': 0,
            'skipped_open': [], 'unrestored': [{'provider': 'agy', 'cwd': '/w', 'count': 2}]}
    monkeypatch.setattr(cv, 'select_conversations', lambda *a, **k: plan)
    assert cli.main(['--state', str(tmp_path / 'state'), 'terminal', 'all', '--dry-run']) == 0
    assert 'NOT RESTORED: 2 open agy session(s) in /w' in capsys.readouterr().out
