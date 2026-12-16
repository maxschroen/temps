from datetime import date

import pytest

from temps import config, tui
from temps.user_config import UserConfig


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never read or write the real database / user config (res/) during tests."""
    home = tmp_path / "home"
    monkeypatch.setenv("TEMPS_HOME", str(home))
    assert config.PROJECT_DIR not in config.db_path().parents
    assert config.PROJECT_DIR not in config.user_config_path().parents
    return home


@pytest.fixture(autouse=True)
def default_accent(monkeypatch):
    """The accent color is module state: restore it after every test."""
    monkeypatch.setattr(tui, "ACCENT", config.DEFAULT_ACCENT_COLOR)


@pytest.fixture
def user_cfg() -> UserConfig:
    """40h / 5 days and 45 min break -> 525 expected minutes per work day (same shape as a real config)."""
    return UserConfig(
        name="Test User",
        start_date=date(2025, 5, 1),
        weekly_work_minutes=2400.0,
        work_days=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
        daily_break_minutes=45,
    )
