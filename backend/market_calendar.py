"""Small adapter for the optional XNYS exchange calendar."""
from __future__ import annotations

import datetime as dt
from functools import lru_cache
from zoneinfo import ZoneInfo


@lru_cache(maxsize=1)
def _calendar():
    import exchange_calendars
    return exchange_calendars.get_calendar('XNYS')


def sessions_between(start, end):
    """Return saved-market-session dates and whether holiday coverage is verified."""
    try:
        first = dt.date.fromisoformat(str(start))
        last = dt.date.fromisoformat(str(end))
        if first.isoformat() != str(start) or last.isoformat() != str(end) or last < first:
            return [], 'unavailable', False
        sessions = _calendar().sessions_in_range(first.isoformat(), last.isoformat())
        return sorted({str(session)[:10] for session in sessions}), 'XNYS', True
    except (ImportError, ModuleNotFoundError):
        return [], 'unavailable', False
    except Exception:
        # Calendar bounds and optional package versions vary; never guess at a holiday.
        return [], 'unavailable', False


def completed_sessions_since(start, moment):
    """Count completed XNYS sessions strictly after a saved bar date.

    Return ``(None, 'unavailable')`` rather than substituting weekdays when
    the optional calendar cannot verify the range. Session close timestamps
    come from the exchange calendar, including early closes.
    """
    try:
        if not isinstance(moment, dt.datetime) or moment.tzinfo is None:
            return None, 'unavailable'
        first = dt.date.fromisoformat(str(start))
        if first.isoformat() != str(start):
            return None, 'unavailable'
        calendar = _calendar()
        if not calendar.is_session(first.isoformat()):
            return None, 'unavailable'
        today = moment.astimezone(ZoneInfo('America/New_York')).date()
        if today < first:
            return None, 'unavailable'
        sessions = calendar.sessions_in_range(first.isoformat(), today.isoformat())
        completed = 0
        for session in sessions:
            if str(session)[:10] <= first.isoformat():
                continue
            close = calendar.session_close(session)
            if hasattr(close, 'to_pydatetime'):
                close = close.to_pydatetime()
            if not isinstance(close, dt.datetime) or close.tzinfo is None:
                return None, 'unavailable'
            if moment.astimezone(dt.timezone.utc) >= close.astimezone(dt.timezone.utc):
                completed += 1
        return completed, 'XNYS'
    except (ImportError, ModuleNotFoundError):
        return None, 'unavailable'
    except Exception:
        # Optional dependency bounds and API versions vary. Never infer sessions.
        return None, 'unavailable'


def market_session_status(moment):
    """Describe the current/next XNYS session and U.S. equity clock window."""
    try:
        if not isinstance(moment, dt.datetime) or moment.tzinfo is None:
            return {'exchange': 'XNYS', 'state': 'unavailable', 'checked_at': None,
                    'session_date': None, 'open_at': None, 'close_at': None}
        now_utc = moment.astimezone(dt.timezone.utc)
        local_now = moment.astimezone(ZoneInfo('America/New_York'))
        today = local_now.date()
        calendar = _calendar()
        if calendar.is_session(today.isoformat()):
            session = today.isoformat()
            open_at = calendar.session_open(session)
            close_at = calendar.session_close(session)
            if hasattr(open_at, 'to_pydatetime'):
                open_at = open_at.to_pydatetime()
            if hasattr(close_at, 'to_pydatetime'):
                close_at = close_at.to_pydatetime()
            if not isinstance(open_at, dt.datetime) or not isinstance(close_at, dt.datetime):
                raise ValueError('Invalid XNYS session timestamp')
            if open_at.tzinfo is None or close_at.tzinfo is None:
                raise ValueError('XNYS session timestamps must be timezone-aware')
            open_utc = open_at.astimezone(dt.timezone.utc)
            close_utc = close_at.astimezone(dt.timezone.utc)
            local_clock = local_now.time()
            if now_utc < open_utc:
                # Most U.S. equity venues begin pre-market trading at 04:00 ET.
                state = 'pre_market' if local_clock >= dt.time(4, 0) else 'closed'
            elif now_utc < close_utc:
                state = 'open'
            elif local_clock < dt.time(20, 0):
                # Show the broad post-close clock window without claiming every
                # venue or the user's provider supports extended-hours quotes.
                state = 'after_hours'
            else:
                state = 'closed'
            if state != 'closed' or (now_utc < open_utc and local_clock < dt.time(4, 0)):
                return {'exchange': 'XNYS', 'state': state, 'checked_at': now_utc.isoformat(),
                        'session_date': session, 'open_at': open_at.isoformat(), 'close_at': close_at.isoformat()}
        start = (today + dt.timedelta(days=1)).isoformat()
        end = (today + dt.timedelta(days=14)).isoformat()
        next_sessions = calendar.sessions_in_range(start, end)
        if len(next_sessions) == 0:
            raise ValueError('No bounded future XNYS session')
        session = next_sessions[0]
        open_at = calendar.session_open(session)
        close_at = calendar.session_close(session)
        if hasattr(open_at, 'to_pydatetime'):
            open_at = open_at.to_pydatetime()
        if hasattr(close_at, 'to_pydatetime'):
            close_at = close_at.to_pydatetime()
        if not isinstance(open_at, dt.datetime) or not isinstance(close_at, dt.datetime) or open_at.tzinfo is None or close_at.tzinfo is None:
            raise ValueError('Invalid XNYS session timestamps')
        return {'exchange': 'XNYS', 'state': 'closed', 'checked_at': now_utc.isoformat(),
                'session_date': str(session)[:10], 'open_at': open_at.isoformat(), 'close_at': close_at.isoformat()}
    except (ImportError, ModuleNotFoundError):
        return {'exchange': 'XNYS', 'state': 'unavailable', 'checked_at': moment.astimezone(dt.timezone.utc).isoformat() if isinstance(moment, dt.datetime) and moment.tzinfo else None,
                'session_date': None, 'open_at': None, 'close_at': None}
    except Exception:
        return {'exchange': 'XNYS', 'state': 'unavailable', 'checked_at': moment.astimezone(dt.timezone.utc).isoformat() if isinstance(moment, dt.datetime) and moment.tzinfo else None,
                'session_date': None, 'open_at': None, 'close_at': None}


_NY = ZoneInfo('America/New_York')


def session_detail(moment, status=None, calendar=None):
    """UI-ready session state built on market_session_status.

    phase: open | pre_market | after_hours | closed | unavailable. The extended-hours
    windows (04:00-09:30 and 16:00-20:00 New York) are the usual U.S. venue hours, not
    an exchange-calendar fact; open/close times and early closes do come from the calendar.
    """
    status = status or market_session_status(moment)
    out = {**status, 'phase': status['state'], 'early_close': None, 'next_open_at': None, 'extended_hours_note': None}
    if status['state'] == 'unavailable' or not status.get('close_at'):
        out['phase'] = 'unavailable'
        return out
    now_utc = moment.astimezone(dt.timezone.utc)
    today = now_utc.astimezone(_NY).date()
    close_at = dt.datetime.fromisoformat(status['close_at'])
    out['early_close'] = close_at.astimezone(_NY).time() < dt.time(16, 0)
    if status['state'] == 'open':
        return out
    out['next_open_at'] = status['open_at']
    if status['state'] == 'pre_market':
        out['phase'] = 'pre_market' if now_utc >= dt.datetime.combine(today, dt.time(4, 0), _NY) else 'closed'
    else:
        # After a session closes the status describes the NEXT session, so look up today's own close.
        try:
            calendar = calendar or _calendar()
            if calendar.is_session(today.isoformat()):
                today_close = calendar.session_close(today.isoformat())
                today_close = today_close.to_pydatetime() if hasattr(today_close, 'to_pydatetime') else today_close
                if today_close <= now_utc < dt.datetime.combine(today, dt.time(20, 0), _NY):
                    out['phase'] = 'after_hours'
                    out['early_close'] = today_close.astimezone(_NY).time() < dt.time(16, 0)
                    out['closed_at'] = today_close.isoformat()
        except Exception:
            pass  # without a verified calendar, stay 'closed' rather than guess
    if out['phase'] in ('pre_market', 'after_hours'):
        out['extended_hours_note'] = 'Extended-hours windows are typical venue hours (04:00-09:30 and 16:00-20:00 New York), not calendar facts.'
    return out
