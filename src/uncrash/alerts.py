"""Desktop alert when snapshot captures keep failing.

The daemon stays ``active`` while every capture fails, so systemd alone never
reports a missing backup (2026-12-01..10: nine days of UNCRASH-CAPTURE-BUDGET).
This tracker raises one alert after ``threshold`` consecutive failures and one
recovery notice after the next success. Messages carry only the stable code
and counts, never paths, application data or exception text.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import uuid

ALERT_AFTER_FAILURES = 3
ALERT_STATE_FILE = 'capture-alert-state.json'
STATE_SCHEMA = 'uncrash.capture-alert-state/v1'
MAX_STATE_BYTES = 16384
RUNBOOK = 'errors/runbooks/{code}.md'


def _load_state(path: Path) -> tuple[int, bool]:
    """Read persisted (failures, alerted) safely; fail safe to (0, False)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return 0, False
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_STATE_BYTES:
            return 0, False
        raw = os.read(fd, MAX_STATE_BYTES + 1)
    except OSError:
        return 0, False
    finally:
        os.close(fd)
    if len(raw) > MAX_STATE_BYTES:
        return 0, False
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 0, False
    if not isinstance(data, dict) or data.get('schema') != STATE_SCHEMA:
        return 0, False
    failures = data.get('failures')
    alerted = data.get('alerted')
    if type(failures) is not int or failures < 0 or type(alerted) is not bool:
        return 0, False
    return failures, alerted


def _save_state(path: Path, failures: int, alerted: bool, last_code: str | None) -> None:
    """Persist only stable alert code and counts atomically with mode 0600."""
    payload = json.dumps(
        {'schema': STATE_SCHEMA, 'failures': failures, 'alerted': alerted, 'last_code': last_code},
        sort_keys=True,
    ).encode('utf-8')
    tmp = path.parent / f'.{path.name}.{uuid.uuid4().hex}'
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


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

    def __init__(self, threshold=ALERT_AFTER_FAILURES, notify=desktop_notify, state_path=None):
        if not isinstance(threshold, int) or threshold < 1:
            raise ValueError('Alert threshold must be a positive integer')
        self.threshold = threshold
        self.notify = notify
        self.state_path = Path(state_path) if state_path is not None else None
        self.failures, self.alerted = _load_state(self.state_path) if self.state_path else (0, False)

    def failed(self, code):
        """Record one failed capture; return the alert event when it fires."""
        self.failures += 1
        if self.alerted or self.failures < self.threshold:
            if self.state_path is not None:
                _save_state(self.state_path, self.failures, self.alerted, code)
            return None
        self.alerted = True
        if self.state_path is not None:
            _save_state(self.state_path, self.failures, self.alerted, code)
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
        if self.state_path is not None and (failures or alerted):
            _save_state(self.state_path, 0, False, None)
        if not alerted:
            return None
        shown = self.notify(
            'uncrash: snapshots recovered',
            f'A snapshot completed after {failures} failed captures.')
        return {'event': 'capture-recovered', 'previous_failures': failures,
                'notified': bool(shown)}
