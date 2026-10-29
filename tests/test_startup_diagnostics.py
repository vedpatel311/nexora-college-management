"""Startup failure locations must be useful without disclosing exception data."""
import logging

import pytest

from app.startup_diagnostics import log_failure


def test_exception_chain_locations_exclude_messages_locals_and_source(caplog):
    secret = 'SYNTHETIC_PRIVATE_VALUE_DO_NOT_LOG'
    with caplog.at_level(logging.ERROR):
        try:
            try:
                raise TypeError(secret)
            except TypeError as cause:
                raise RuntimeError(secret) from cause
        except RuntimeError as exc:
            log_failure(exc, 'database-migrations')
    assert 'stage=database-migrations' in caplog.text
    assert 'TypeError' in caplog.text and 'RuntimeError' in caplog.text
    assert 'test_startup_diagnostics:' in caplog.text
    assert secret not in caplog.text
    assert 'raise TypeError' not in caplog.text


def test_runtime_failure_reports_migration_location_without_message(monkeypatch, caplog):
    import sys
    from app import runtime, migrate
    monkeypatch.setattr(sys, 'argv', ['runtime', 'render-web'])
    monkeypatch.setattr(runtime, 'validate_production', lambda: None)
    monkeypatch.setattr('app.settings.production', lambda: True)
    monkeypatch.setattr('app.settings.platform', lambda: 'render')
    def fail():
        raise TypeError('SYNTHETIC_PRIVATE_DATABASE_URL')
    monkeypatch.setattr(migrate, 'upgrade', fail)
    with caplog.at_level(logging.ERROR), pytest.raises(SystemExit) as result:
        runtime.main()
    assert result.value.code == 1
    assert 'stage=database-migrations exception=TypeError' in caplog.text
    assert 'function=fail' in caplog.text
    assert 'SYNTHETIC_PRIVATE_DATABASE_URL' not in caplog.text
