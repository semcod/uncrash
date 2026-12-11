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
