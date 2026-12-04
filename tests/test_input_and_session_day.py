"""Round 18: late-evening quotes keep their New York session day; non-text input is a 400, not a 500."""
import pytest

from backend import rounds
from backend.store import Store, parse_time


def test_day_uses_new_york_date_for_timestamps():
    assert rounds._day('2026-11-21T00:30:00Z') == '2026-11-20'   # 7:30pm ET
    assert rounds._day('2026-11-20T20:55:00Z') == '2026-11-20'
    assert rounds._day('2026-11-20') == '2026-11-20'
    assert rounds._day('not a time at all') == 'not a time'
    assert rounds._day(None) == ''


def test_day_pct_matches_across_utc_midnight():
    late = {'quote': {'date': '2026-11-21T00:30:00Z'}, 'indicators': {'daily_pct': 3.9}}
    early = {'quote': {'date': '2026-11-20T20:55:00Z'}, 'indicators': {'daily_pct': 1.98}}
    day = rounds._latest_day([late, early])
    assert day == '2026-11-20'
    assert rounds.day_pct(late, day) == 3.9 and rounds.day_pct(early, day) == 1.98


@pytest.mark.parametrize('bad', [None, 5, ['x']])
def test_parse_time_rejects_non_text(bad):
    with pytest.raises(ValueError):
        parse_time(bad)


@pytest.mark.parametrize('payload', [{'symbol': None, 'name': 'x'}, {'symbol': 'ABC', 'name': None}, {'symbol': 'ABC', 'name': ['x']}])
def test_instrument_rejects_non_text(tmp_path, payload):
    with pytest.raises(ValueError):
        Store(str(tmp_path / 'f.sqlite3')).save_instrument(payload)
