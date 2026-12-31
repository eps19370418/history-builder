import unittest
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from history_builder import (Calendar, event_choices, load_events, mark_event,
                             read_events, register_event, select_events, series)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.days = ["2024-08-01", "2024-08-02", "2024-08-05", "2024-08-06"]
        self.cal = Calendar(self.days)

    def test_missing_date(self):
        self.assertEqual(self.cal.window("2024-08-03")["anchor"], "2024-08-05")
        self.assertEqual(self.cal.window("2024-08-03", policy="previous")["anchor"], "2024-08-02")
        self.assertIsNone(self.cal.window("2024-08-03", policy="exact"))

    def test_outside(self):
        for policy in ("next", "previous", "exact"):
            for day in ("2024-07-31", "2024-08-07"):
                self.assertIsNone(self.cal.window(day, policy=policy))

    def test_bounds(self):
        w = self.cal.window("2024-08-03", 1, 1)
        self.assertEqual(self.days[w["left"]:w["stop"]], self.days[1:])
        self.assertFalse(w["clipped"])
        self.assertEqual(w["event_date"], "2024-08-03")
        edge = self.cal.window(self.days[0])
        self.assertTrue(edge["clipped"])
        self.assertEqual((edge["before"], edge["after"]), (0, 3))

    def test_exact(self):
        w = self.cal.window(datetime(2024, 8, 2, 14), 0, 0, "exact")
        self.assertEqual((w["left"], w["index"], w["stop"]), (1, 1, 2))

    def test_location_can_be_reused_for_different_windows(self):
        when = "2024-08-03"
        index = self.cal.locate(when)
        self.assertEqual(index, 2)
        self.assertEqual(self.cal.locate(when, "previous"), 1)
        self.assertIsNone(self.cal.window_at(self.cal.locate(when, "exact")))
        for before, after in ((0, 0), (1, 1), (5, 3)):
            with self.subTest(before=before, after=after):
                self.assertEqual(self.cal.window_at(index, before, after, event_date=when),
                                 self.cal.window(when, before, after))
        self.assertEqual(self.cal.window_at(index, 0, 0)["event_date"], self.days[index])
        with self.assertRaises(ValueError):
            self.cal.window_at(-1)

    def test_timestamp_lookup_uses_strictly_later_observations(self):
        times = [d + "T15:00:00+09:00" for d in self.days]
        cal = Calendar(self.days, observed_at=times)
        self.assertEqual(cal.locate_after("2024-08-02T05:59:59Z"), 1)
        self.assertEqual(cal.locate_after("2024-08-02T06:00:00Z"), 2)
        self.assertEqual(cal.locate_after("2024-08-04T01:00:00+00:00"), 2)
        self.assertEqual(cal.observed_at[2].isoformat(), "2024-08-05T06:00:00+00:00")
        self.assertIsNone(cal.locate_after(times[-1]))

    def test_timestamp_lookup_rejects_missing_or_misaligned_times(self):
        with self.assertRaises(ValueError):
            self.cal.locate_after("2024-08-02T06:00:00Z")
        with self.assertRaises(ValueError):
            Calendar(self.days, observed_at=["2024-08-01T15:00:00+09:00"])
        with self.assertRaises(ValueError):
            Calendar(self.days, observed_at=[d + "T15:00:00" for d in self.days])
        cal = Calendar(self.days, observed_at=[d + "T15:00:00+09:00" for d in self.days])
        with self.assertRaises(ValueError):
            cal.locate_after("2024-08-02T06:00:00")

    def test_bad_inputs(self):
        for days in ([], self.days[::-1], self.days * 2, ["2024-02-30"]):
            with self.assertRaises(ValueError):
                Calendar(days)
        for options in (dict(before=-1), dict(after=True), dict(policy="nearest")):
            with self.assertRaises(ValueError):
                self.cal.window(self.days[0], **options)

    def test_events(self):
        rows = read_events('\ufeffdate,name,note\n2024-08-03,発表,"a,b"')
        self.assertEqual(rows[0]["note"], "a,b")
        with self.assertRaises(ValueError):
            read_events("date,name\n2024-08-03,")

    def test_event_filters_combine_independent_labels(self):
        rows = read_events(
            'date,name,major,country,market,category\n'
            '2024-01-04,Regional event,yes,JP | US,,Disaster\n'
            '2024-02-01,Index rebalance,no,jp,Demo 100|Demo 50,Index rebalance\n'
            '2024-03-01,Another rebalance,,JP,Demo 50,Index rebalance\n'
            '2024-04-01,Legacy note,,,,\n'
        )
        self.assertEqual([r['name'] for r in select_events(rows, major=True, country='us')],
                         ['Regional event'])
        self.assertEqual([r['name'] for r in select_events(rows, market='demo 100',
                                                          category='index rebalance')],
                         ['Index rebalance'])
        self.assertEqual(select_events(rows, market='Demo'), [])
        self.assertEqual(select_events(rows, major=True, market='Demo 100'), [])
        self.assertEqual(event_choices(rows), {
            'country': ['JP', 'US'], 'market': ['Demo 100', 'Demo 50'],
            'category': ['Disaster', 'Index rebalance'],
        })
        self.assertNotIn('major', rows[-1])

    def test_registration_preserves_legacy_rows_and_handles_retries(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'events.csv'
            path.write_text('date,name\n2024-01-04,Legacy\n', encoding='utf-8')
            original = load_events(path)[0]
            row = dict(date='2024-02-01', name='組入銘柄の変更', country='JP',
                       market='Demo 100', major=True, category='指数銘柄入れ替え')
            self.assertTrue(register_event(path, row))
            self.assertFalse(register_event(path, row))
            rows = load_events(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0], original)
            self.assertEqual(select_events(rows, major=True)[0]['name'], row['name'])

    def test_registration_leaves_invalid_or_locked_files_intact(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'events.csv'
            original = 'date,name,major\n2024-01-04,Invalid,maybe\n'
            path.write_text(original, encoding='utf-8')
            row = dict(date='2024-02-01', name='New event')
            with self.assertRaises(ValueError):
                register_event(path, row)
            lock = path.with_name('events.csv.lock')
            self.assertFalse(lock.exists())
            lock.touch()
            with self.assertRaises(FileExistsError):
                register_event(path, row)
            self.assertEqual(path.read_text(encoding='utf-8'), original)

    def test_values(self):
        rows = series('Date,Price\n08/05/2024,"1,200"\n08/02/2024,1000')
        self.assertEqual(rows[1], ("2024-08-05", 1200))
        for body in ("2024-08-01,nan", "2024-08-01,1\n2024-08-01,2"):
            with self.assertRaises(ValueError):
                series("date,value\n" + body)

    def test_plot(self):
        ax = Mock()
        mark_event(ax, self.cal.window("2024-08-03"))
        self.assertEqual(ax.axvline.call_args.args[0], date(2024, 8, 5))
