import json
from dataclasses import replace
from datetime import date

import pytest

from temps import config, user_config
from temps.user_config import ConfigError

# Same structure as a real config file written by temps 1.0, including a key temps does not know
LEGACY_FILE = {
    "name": "Test User (ABC) [123]",
    "start_date": "2025-05-01",
    "weekly_work_minutes": 2400.0,
    "work_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    "daily_break_minutes": 45,
    "retirement_date": "2066-05-01",
    "expected_daily_total_minutes": 525.0,
}


def write(data) -> None:
    config.data_dir().mkdir(parents=True)
    config.user_config_path().write_text(json.dumps(data, indent=4), encoding="utf-8")


def test_legacy_file_loads_and_roundtrips_unchanged():
    write(LEGACY_FILE)
    cfg = user_config.load()
    assert cfg.start_date == date(2025, 5, 1)
    assert cfg.expected_daily_total_minutes == 525
    assert cfg.extra == {"retirement_date": "2066-05-01"}
    user_config.save(cfg)
    saved = json.loads(config.user_config_path().read_text(encoding="utf-8"))
    assert saved == LEGACY_FILE
    assert list(saved) == list(LEGACY_FILE)  # same key order
    assert [path.name for path in config.data_dir().iterdir()] == [config.USER_CONFIG_FILE_NAME]  # no temp files


def test_editing_keeps_unknown_keys():
    # Editing the config used to drop keys it did not know (e.g. retirement_date)
    write(LEGACY_FILE)
    user_config.save(replace(user_config.load(), daily_break_minutes=30))
    saved = json.loads(config.user_config_path().read_text(encoding="utf-8"))
    assert saved["retirement_date"] == "2066-05-01"
    assert saved["expected_daily_total_minutes"] == 510


def test_missing_fields_are_reported():
    write({key: value for key, value in LEGACY_FILE.items() if key != "work_days"})
    with pytest.raises(ConfigError, match="work_days"):
        user_config.load()


@pytest.mark.parametrize(
    "changes",
    [{"start_date": "01.05.2025"}, {"work_days": []}, {"work_days": ["Funday"]}, {"weekly_work_minutes": "x"}],
)
def test_invalid_values_are_reported(changes):
    write(LEGACY_FILE | changes)
    with pytest.raises(ConfigError):
        user_config.load()


def test_invalid_json_is_reported():
    config.data_dir().mkdir(parents=True)
    config.user_config_path().write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid JSON"):
        user_config.load()


def test_work_days_are_kept_in_week_order():
    write(LEGACY_FILE | {"work_days": ["Friday", "Monday"]})
    assert user_config.load().work_days == ["Monday", "Friday"]


def test_accent_color_roundtrip():
    write(LEGACY_FILE | {"accent_color": "#8B5CF6"})
    cfg = user_config.load()
    assert cfg.accent_color == "#8b5cf6" and "accent_color" not in cfg.extra
    user_config.save(cfg)
    saved = json.loads(config.user_config_path().read_text(encoding="utf-8"))
    assert saved["accent_color"] == "#8b5cf6" and saved["retirement_date"] == "2066-05-01"


def test_invalid_accent_color_is_reported():
    write(LEGACY_FILE | {"accent_color": "orange"})
    with pytest.raises(ConfigError, match="accent color"):
        user_config.load()
