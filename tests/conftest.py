"""Keep the test suite independent of the developer's live uncrash settings.

Without an explicit UNCRASH_ENV_FILE, configuration falls back to
~/.config/uncrash/.env and reads UNCRASH_* from the process. On 2026-12-11 a
live interval change (300 -> 1800 s) made daemon cadence tests fail on the
workstation while passing in clean CI. Tests that need settings set them
explicitly through monkeypatch, which overrides this default.
"""
import os

import pytest


@pytest.fixture(autouse=True)
def isolated_uncrash_environment(tmp_path_factory, monkeypatch):
    for name in [name for name in os.environ if name.startswith('UNCRASH_')]:
        monkeypatch.delenv(name)
    monkeypatch.setenv('UNCRASH_ENV_FILE', str(tmp_path_factory.mktemp('uncrash-env') / 'absent.env'))
