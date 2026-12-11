"""Desktop alert when snapshot captures keep failing.

The daemon stays ``active`` while every capture fails, so systemd alone never
reports a missing backup (2026-12-01..10: nine days of UNCRASH-CAPTURE-BUDGET).
This tracker raises one alert after ``threshold`` consecutive failures and one
recovery notice after the next success. Messages carry only the stable code
and counts, never paths, application data or exception text.
"""
from __future__ import annotations

import shutil
import subprocess

ALERT_AFTER_FAILURES = 3
RUNBOOK = 'errors/runbooks/{code}.md'


def desktop_notify(summary, body, *, urgency='normal'):
    """Best-effort desktop notification; returns False when none can be shown."""
    command = shutil.which('notify-send')
    if command is None:
        return False
    try:
        result = subprocess.run(
            [command, '--app-name=uncrash', f'--urgency={urgency}', summary, body],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


class CaptureAlert:
    """Edge-triggered alert state for consecutive capture failures."""

    def __init__(self, threshold=ALERT_AFTER_FAILURES, notify=desktop_notify):
        if not isinstance(threshold, int) or threshold < 1:
            raise ValueError('Alert threshold must be a positive integer')
        self.threshold = threshold
        self.notify = notify
        self.failures = 0
        self.alerted = False

    def failed(self, code):
        """Record one failed capture; return the alert event when it fires."""
        self.failures += 1
        if self.alerted or self.failures < self.threshold:
            return None
        self.alerted = True
        shown = self.notify(
            'uncrash: snapshots are failing',
            f'{self.failures} consecutive captures failed with {code}. '
            f'No new recovery point exists. See {RUNBOOK.format(code=code)}.',
            urgency='critical')
        return {'event': 'capture-alert', 'code': code,
                'consecutive_failures': self.failures, 'notified': bool(shown)}

    def succeeded(self):
        """Record a successful capture; return the recovery event after an alert."""
        failures, alerted = self.failures, self.alerted
        self.failures, self.alerted = 0, False
        if not alerted:
            return None
        shown = self.notify(
            'uncrash: snapshots recovered',
            f'A snapshot completed after {failures} failed captures.')
        return {'event': 'capture-recovered', 'previous_failures': failures,
                'notified': bool(shown)}
