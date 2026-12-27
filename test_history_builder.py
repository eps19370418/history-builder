import unittest
from datetime import date, datetime
from unittest.mock import Mock

from history_builder import Calendar, mark_event, read_events, series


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
