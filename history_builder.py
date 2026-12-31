"""History Builder: daily observation windows with explicit alignment."""
import csv
import io
from bisect import bisect_left, bisect_right
from datetime import date, datetime, timezone
from math import isfinite
from pathlib import Path
from stat import S_IMODE
from tempfile import NamedTemporaryFile

_BASE_FIELDS = ('date', 'name', 'category', 'source', 'note')
FIELDS = _BASE_FIELDS + ('major', 'country', 'market')


def day(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    value = str(value).strip()
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("Use YYYY-MM-DD")
    return value


def _timestamp(value):
    if not isinstance(value, datetime):
        value = str(value)
        if value.endswith('Z'):
            value = value[:-1] + '+00:00'
        value = datetime.fromisoformat(value)
    if value.utcoffset() is None:
        raise ValueError("Timestamps need an explicit UTC offset")
    return value


def _labels(value):
    return tuple(label.strip() for label in (value or '').split('|') if label.strip())


def event(row):
    result = {k: str(row.get(k) or '').strip() for k in _BASE_FIELDS}
    result['date'] = day(result['date'])
    if not result['name']:
        raise ValueError("Missing event name")
    major = row.get('major')
    if major is not None and str(major).strip():
        value = str(major).strip().casefold()
        if value not in ('yes', 'no', 'true', 'false', '1', '0'):
            raise ValueError("Use yes or no for major")
        result['major'] = 'yes' if value in ('yes', 'true', '1') else 'no'
    for field in ('country', 'market'):
        labels = _labels(row.get(field))
        if labels:
            result[field] = '|'.join(labels)
    return result


def read_events(text):
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff'), newline=''), strict=True)
    fields = reader.fieldnames or []
    if not {'date', 'name'} <= set(fields) or len(fields) != len(set(fields)) or set(fields)-set(FIELDS):
        raise ValueError("Expected date,name with optional columns: " + ','.join(FIELDS[2:]))
    rows = []
    for row in reader:
        if None in row:
            raise ValueError("Extra fields at line %s" % reader.line_num)
        rows.append(event(row))
    return rows


def load_events(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return read_events(f.read())


def write_events(stream, rows):
    """Write events as CSV, including fields used for selection."""
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(map(event, rows))


def register_event(path, row):
    """Add one event to a CSV. Return False if the same event is already there."""
    path = Path(path).resolve()
    new = event(row)
    lock = path.with_name(path.name + '.lock')
    with lock.open('x'):
        pass
    try:
        existing = path.exists()
        rows = load_events(path) if existing else []
        if new in rows:
            return False
        temporary = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', newline='',
                                    dir=path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                write_events(stream, [*rows, new])
            if existing:
                temporary.chmod(S_IMODE(path.stat().st_mode))
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return True
    finally:
        lock.unlink()


def select_events(rows, *, major=False, country=None, market=None, category=None):
    """Combine filters and preserve the order in which events were registered."""
    country = country.strip().casefold() if country is not None else None
    market = market.strip().casefold() if market is not None else None
    category = category.strip().casefold() if category is not None else None
    matches = []
    for row in rows:
        row = event(row)
        if major and row.get('major') != 'yes':
            continue
        if country is not None and country not in map(str.casefold, _labels(row.get('country'))):
            continue
        if market is not None and market not in map(str.casefold, _labels(row.get('market'))):
            continue
        if category is not None and category != row['category'].casefold():
            continue
        matches.append(row)
    return matches


def event_choices(rows):
    """Return the existing country, market, and category values for selection."""
    choices = {field: {} for field in ('country', 'market', 'category')}
    for row in rows:
        row = event(row)
        for field, labels in choices.items():
            values = (row.get(field),) if field == 'category' else _labels(row.get(field))
            for value in values:
                if value:
                    labels.setdefault(value.casefold(), value)
    return {field: [labels[key] for key in sorted(labels)] for field, labels in choices.items()}


def series(text):
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff'), newline=''), strict=True)
    headers = reader.fieldnames or []
    keys = {s.strip().lower(): s for s in headers}
    value = next((keys[k] for k in ('value','price','close') if k in keys), None)
    if 'date' not in keys or not value or len(keys) != len(headers):
        raise ValueError("Expected date,value or Date,Price or Date,Close")
    result = {}
    for row in reader:
        if None in row or not row.get(keys['date']) or not row.get(value):
            raise ValueError("Invalid row %s" % reader.line_num)
        raw = row[keys['date']].strip()
        key = datetime.strptime(raw,'%m/%d/%Y').date().isoformat() if '/' in raw else day(raw)
        number = float(row[value].replace(',', ''))
        if not isfinite(number) or key in result:
            raise ValueError("Duplicate date or non-finite value: "+key)
        result[key] = number
    if not result:
        raise ValueError("No observations")
    return sorted(result.items())


class Calendar:
    """Ascending, unique observation dates. Positions refer to the input order."""
    def __init__(self, dates, *, observed_at=None):
        self.days = tuple(map(day, dates))
        if not self.days or any(a >= b for a, b in zip(self.days, self.days[1:])):
            raise ValueError("Dates must be unique and ascending")
        self.observed_at = None
        if observed_at is not None:
            times = tuple(map(_timestamp, observed_at))
            if tuple(map(day, times)) != self.days:
                raise ValueError("Supply one observation timestamp per local date")
            utc_times = tuple(t.astimezone(timezone.utc) for t in times)
            if any(a >= b for a, b in zip(utc_times, utc_times[1:])):
                raise ValueError("Observation timestamps must be ascending")
            self.observed_at = utc_times

    def locate(self, when, policy='next'):
        """Return a row index for a calendar date, or None if no date matches."""
        if policy not in ('next', 'previous', 'exact'):
            raise ValueError("Invalid policy")
        when = day(when)
        days = self.days
        if not days[0] <= when <= days[-1]:
            return None
        index = bisect_left(days, when)
        if days[index] == when or policy == 'next':
            return index
        if policy == 'previous':
            return index - 1
        return None

    def locate_after(self, when):
        """Return the index of the first observation strictly after a timestamp."""
        if self.observed_at is None:
            raise ValueError("locate_after requires observation timestamps")
        when = _timestamp(when).astimezone(timezone.utc)
        index = bisect_right(self.observed_at, when)
        return index if index < len(self.days) else None

    def window_at(self, index, before=30, after=30, *, event_date=None):
        """Build an inclusive observation window around a known row index."""
        if any(type(n) is not int or n < 0 for n in (before, after)):
            raise ValueError("Use non-negative observation counts")
        if index is None:
            return None
        days = self.days
        if type(index) is not int or not 0 <= index < len(days):
            raise ValueError("Observation index is out of range")

        anchor = days[index]
        actual_before = min(before, index)
        actual_after = min(after, len(days) - index - 1)
        lo = index - actual_before
        hi = index + actual_after + 1
        return dict(event_date=anchor if event_date is None else day(event_date),
                    anchor=anchor, start=days[lo], end=days[hi - 1],
                    left=lo, stop=hi, index=index, before=actual_before, after=actual_after,
                    clipped=(actual_before != before or actual_after != after))

    def window(self, when, before=30, after=30, policy='next'):
        """Locate a calendar date and build its observation window."""
        return self.window_at(self.locate(when, policy), before, after, event_date=when)


def mark_event(ax, window):
    """Draw on a Matplotlib date axis. The optional plotting library is caller-owned."""
    if window is None:
        raise ValueError("No matching observation")
    return ax.axvline(date.fromisoformat(window['anchor']), color='#be5427', linestyle='--')
