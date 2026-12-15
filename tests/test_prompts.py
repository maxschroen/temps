from temps import prompts


def test_clock_out_must_be_after_clock_in():
    assert prompts.valid_clock_out("17:00", "08:00")
    assert not prompts.valid_clock_out("08:00", "08:00")
    assert not prompts.valid_clock_out("25:00", "08:00")
    assert not prompts.valid_clock_out("17:00", "not a time")


def test_break_limit_matches_message():
    # 40h on 5 days = 8h work per day -> up to 16h break still fit into the day
    maximum = prompts.max_daily_break_minutes(2400, 5)
    assert maximum == 960
    assert prompts.valid_break("0", maximum) and prompts.valid_break("960", maximum)
    assert not prompts.valid_break("961", maximum)
    assert not prompts.valid_break("-5", maximum) and not prompts.valid_break("x", maximum)


def test_names_allow_unicode():
    assert prompts.valid_name("Jörg Müller (ABC) [123]")
    assert not prompts.valid_name("   ")
    assert not prompts.valid_name("x" * 51)
