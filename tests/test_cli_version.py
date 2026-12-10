"""ticket-055: both CLI entry points expose three-fact --version introspection."""
import contextlib
import io
from pathlib import Path

import pytest

from uncrash import cli


@pytest.mark.parametrize('entry', [cli.main, cli.main_pycharm])
def test_version_flag_reports_installed_source_and_parity(entry):
    with contextlib.redirect_stdout(io.StringIO()) as out, pytest.raises(SystemExit) as stop:
        entry(['--version'])
    assert stop.value.code == 0
    text = out.getvalue()
    source = (Path(__file__).resolve().parent.parent / 'VERSION').read_text().strip()
    assert text.startswith('uncrash ')
    assert f'source VERSION: {source}' in text
    assert 'installed metadata:' in text and 'parity:' in text


def test_version_parity_flags_a_mismatch(monkeypatch):
    import importlib.metadata
    monkeypatch.setattr(importlib.metadata, 'version', lambda name: '0.0.0-other')
    assert 'parity: MISMATCH' in cli.version_report()
