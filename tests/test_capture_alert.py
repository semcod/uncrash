import json

import pytest

from uncrash import alerts, runtime
from uncrash.alerts import CaptureAlert
from uncrash.store import RecoveryError


class Notifier:
    def __init__(self, shown=True):
        self.calls, self.shown = [], shown

    def __call__(self, summary, body, *, urgency='normal'):
        self.calls.append((summary, body, urgency))
        return self.shown


def test_alert_fires_once_at_threshold_and_recovers_once():
    notify = Notifier()
    alert = CaptureAlert(threshold=3, notify=notify)
    assert alert.failed('UNCRASH-CAPTURE-BUDGET') is None
    assert alert.failed('UNCRASH-CAPTURE-BUDGET') is None
    raised = alert.failed('UNCRASH-CAPTURE-BUDGET')
    assert raised == {'event': 'capture-alert', 'code': 'UNCRASH-CAPTURE-BUDGET',
                      'consecutive_failures': 3, 'notified': True}
    assert alert.failed('UNCRASH-CAPTURE-BUDGET') is None
    assert len(notify.calls) == 1 and notify.calls[0][2] == 'critical'
    assert 'errors/runbooks/UNCRASH-CAPTURE-BUDGET.md' in notify.calls[0][1]
    assert alert.succeeded() == {'event': 'capture-recovered', 'previous_failures': 4,
                                 'notified': True}
    assert alert.succeeded() is None and len(notify.calls) == 2


def test_success_before_threshold_resets_without_notice():
    notify = Notifier()
    alert = CaptureAlert(threshold=2, notify=notify)
    alert.failed('UNCRASH-SOURCE-CHANGED')
    assert alert.succeeded() is None
    assert alert.failed('UNCRASH-SOURCE-CHANGED') is None and notify.calls == []


def test_missing_desktop_reports_not_notified(monkeypatch):
    monkeypatch.setattr(alerts.shutil, 'which', lambda name: None)
    alert = CaptureAlert(threshold=1)
    assert alert.failed('UNCRASH-STORAGE-FULL')['notified'] is False


@pytest.mark.parametrize('threshold', [0, -1, 1.5, '3'])
def test_invalid_threshold_is_refused(threshold):
    with pytest.raises(ValueError):
        CaptureAlert(threshold=threshold)


def test_daemon_alerts_after_consecutive_failures_without_private_text(tmp_path, capsys):
    outcomes = iter([RecoveryError('Snapshot byte budget exceeded: PRIVATE/path')] * 3 + [None])

    class Store:
        root = tmp_path
        def capture(self, config):
            outcome = next(outcomes)
            if outcome is not None:
                raise outcome
            return {'snapshot': 'synthetic'}

    class Stop:
        rounds = 0
        def is_set(self): return self.rounds >= 4
        def wait(self, seconds): self.rounds += 1

    notify = Notifier()
    runtime.run_daemon(Store(), {}, stop=Stop(), alert=CaptureAlert(threshold=3, notify=notify))
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{')]
    kinds = [event['event'] for event in events]
    assert kinds == ['capture-failed', 'capture-failed', 'capture-failed', 'capture-alert',
                     'snapshot', 'capture-recovered']
    assert len(notify.calls) == 2
    assert all('PRIVATE' not in summary + body for summary, body, _ in notify.calls)


def test_alert_state_persists_across_restarts_with_0600_mode(tmp_path):
    state_file = tmp_path / 'capture-alert-state.json'
    notify = Notifier()

    first = CaptureAlert(threshold=3, notify=notify, state_path=state_file)
    assert first.failed('UNCRASH-CAPTURE-BUDGET') is None
    assert first.failed('UNCRASH-CAPTURE-BUDGET') is None
    assert (state_file.stat().st_mode & 0o777) == 0o600
    assert json.loads(state_file.read_text())['failures'] == 2

    restarted = CaptureAlert(threshold=3, notify=notify, state_path=state_file)
    raised = restarted.failed('UNCRASH-CAPTURE-BUDGET')
    assert raised == {'event': 'capture-alert', 'code': 'UNCRASH-CAPTURE-BUDGET',
                      'consecutive_failures': 3, 'notified': True}

    restarted_again = CaptureAlert(threshold=3, notify=notify, state_path=state_file)
    assert restarted_again.failed('UNCRASH-CAPTURE-BUDGET') is None
    assert len(notify.calls) == 1

    recovered = CaptureAlert(threshold=3, notify=notify, state_path=state_file).succeeded()
    assert recovered == {'event': 'capture-recovered', 'previous_failures': 4, 'notified': True}
    assert json.loads(state_file.read_text()) == {
        'schema': alerts.STATE_SCHEMA, 'failures': 0, 'alerted': False, 'last_code': None}


def test_corrupt_or_symlink_alert_state_fails_safe(tmp_path):
    corrupt = tmp_path / 'corrupt.json'
    corrupt.write_text('{not json')
    a = CaptureAlert(threshold=2, notify=Notifier(), state_path=corrupt)
    assert (a.failures, a.alerted) == (0, False)

    wrong_schema = tmp_path / 'wrong.json'
    wrong_schema.write_text(json.dumps({'schema': 'other', 'failures': 9, 'alerted': True}))
    b = CaptureAlert(threshold=2, notify=Notifier(), state_path=wrong_schema)
    assert (b.failures, b.alerted) == (0, False)

    target = tmp_path / 'target.json'
    target.write_text(json.dumps({'schema': alerts.STATE_SCHEMA, 'failures': 5, 'alerted': True}))
    link = tmp_path / 'link.json'
    link.symlink_to(target)
    c = CaptureAlert(threshold=2, notify=Notifier(), state_path=link)
    assert (c.failures, c.alerted) == (0, False)


def test_run_daemon_persists_alert_state_in_store_root(tmp_path, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(alerts.shutil, 'which', lambda name: '/usr/bin/notify-send')

    class _Result:
        returncode = 0

    def fake_run(cmd, **kw):
        calls.append(next(arg.split('=', 1)[1] for arg in cmd if arg.startswith('--urgency=')))
        return _Result()

    monkeypatch.setattr(alerts.subprocess, 'run', fake_run)

    def run_batch(outcomes):
        it = iter(outcomes)
        class Store:
            root = tmp_path
            def capture(self, config):
                out = next(it)
                if out is not None:
                    raise out
                return {'snapshot': 'synthetic'}
        class Stop:
            rounds = 0
            def is_set(self): return self.rounds >= len(outcomes)
            def wait(self, seconds): self.rounds += 1
        monkeypatch.setattr(runtime, 'recover_at_startup', lambda *a, **kw: None)
        runtime.run_daemon(Store(), {'interval_seconds': 5}, stop=Stop())

    run_batch([RecoveryError('Snapshot byte budget exceeded')] * 2)
    assert calls == []
    state = json.loads((tmp_path / alerts.ALERT_STATE_FILE).read_text())
    assert state['failures'] == 2 and state['alerted'] is False

    run_batch([RecoveryError('Snapshot byte budget exceeded'), None])
    events = [json.loads(line)['event'] for line in capsys.readouterr().out.splitlines() if line.startswith('{')]
    assert 'capture-alert' in events and 'capture-recovered' in events
    assert calls == ['critical', 'normal']
