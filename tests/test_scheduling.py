"""Scheduling regression tests against the unmodified original schema."""
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest

from auth import AuthService, User
from scheduling import SchedulingService, interval, overlaps, parse_date, week_bounds

SCHEMA = Path(__file__).resolve().parents[1] / "schema.sql"


class SchedulingTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        self.conn.executemany("INSERT INTO users VALUES (?, ?, 'unused', ?)",
                              [(1, "Owner", "owner"), (2, "Admin", "admin"), (3, "Worker", "worker")])
        self.conn.executemany("INSERT INTO engineers (engineerName, hourlyRate) VALUES (?, 20)", [("Alex",), ("Alex",)])
        self.conn.commit()
        self.auth = AuthService(self.conn)
        self.role("owner")
        self.service = SchedulingService(self.conn, self.auth)

    def role(self, role):
        self.auth.current_user = User({"owner": 1, "admin": 2, "worker": 3}[role], role, role)

    def add(self, start="09:00", end="11:00", engineer=1, day="2026-12-09", location="Site A"):
        return self.service.add_shift(engineer, day, start, end, location)

    def available(self, start="09:00", end="11:00", day="2026-12-09"):
        return [e.engineer_id for e in self.service.available_engineers(day, start, end)]

    def test_strict_date_and_time_validation(self):
        for value in ("2026-2-09", "2026-02-30", "2025-02-29", "2026-12-09 "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_date(value)
        self.assertEqual(parse_date("2024-02-29"), date(2024, 2, 29))
        for start, end in (("9:00", "10:00"), ("09:00", "24:00"), ("09:60", "11:00"),
                           ("11:00", "09:00"), ("09:00", "09:00")):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                self.add(start, end)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM timetable").fetchone()[0], 0)

    def test_overlap_boundaries_and_containment(self):
        self.add()
        for start, end in (("08:00", "10:00"), ("10:00", "12:00"), ("09:30", "10:00"),
                           ("08:00", "12:00"), ("09:00", "11:00")):
            with self.subTest(start=start, end=end):
                self.assertEqual(self.available(start, end), [2])
                with self.assertRaises(ValueError):
                    self.add(start, end)
        self.assertEqual(self.available("07:00", "09:00"), [1, 2])
        self.assertEqual(self.available("11:00", "12:00"), [1, 2])
        self.add("07:00", "09:00")
        self.add("11:00", "12:00")
        self.assertFalse(overlaps(interval("09:00", "11:00"), interval("11:00", "12:00")))

    def test_different_engineer_and_date_can_overlap(self):
        self.add()
        self.add(engineer=2)
        self.add(day="2026-12-10")
        self.assertEqual(self.available(), [])
        self.assertEqual(self.available(day="2026-12-10"), [2])

    def test_van_availability_does_not_control_shift_availability(self):
        self.conn.execute("UPDATE engineers SET isAvailable=0 WHERE engineerID=1")
        self.conn.commit()
        self.assertEqual(self.available(), [1, 2])
        self.add()

    def test_invalid_engineers_and_location(self):
        for engineer in (999, True, 0, "1"):
            with self.assertRaises(ValueError):
                self.add(engineer=engineer)
        with self.assertRaises(ValueError):
            self.add(location="  ")
        sid = self.add(location="  Site ABC  ")
        row = self.conn.execute("SELECT shiftDate, dayOfWeek, shiftTime, location FROM timetable WHERE shiftID=?", (sid,)).fetchone()
        self.assertEqual(row, ("2026-12-09", "Wednesday", "09:00 - 11:00", "Site ABC"))

    def test_week_bounds_and_order(self):
        for day, start in (("2026-12-13", "11:00"), ("2026-12-07", "11:00"),
                           ("2026-12-07", "09:00"), ("2026-12-14", "09:00"), ("2026-12-06", "09:00")):
            self.add(start, "12:00" if start == "11:00" else "10:00", day=day)
        rows = self.service.list_week(date(2026, 12, 9))
        self.assertEqual([(s.shift_date, s.shift_time) for s in rows], [
            ("2026-12-07", "09:00 - 10:00"), ("2026-12-07", "11:00 - 12:00"), ("2026-12-13", "11:00 - 12:00")])
        self.assertEqual(week_bounds(date(2027, 1, 1)), (date(2026, 12, 28), date(2027, 1, 3)))
        self.assertEqual(self.service.list_week(date(2027, 1, 1)), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM timetable").fetchone()[0], 5)

    def test_role_permissions_and_session_recheck(self):
        self.role("admin")
        self.add()
        self.role("worker")
        self.assertEqual(len(self.service.list_week(date(2026, 12, 9))), 1)
        for action in (self.available, self.add):
            with self.assertRaises(PermissionError):
                action()
        self.role("admin")
        self.conn.execute("UPDATE users SET accessLevel='worker' WHERE userID=2")
        self.conn.commit()
        with self.assertRaises(PermissionError):
            self.add(engineer=2)
        self.auth.logout()
        with self.assertRaises(PermissionError):
            self.service.list_week(date.today())

    def test_colours_and_missing_engineer_visible(self):
        self.conn.execute("INSERT INTO engineer_colors VALUES (1, '#abc123')")
        self.conn.execute("INSERT INTO timetable (engineerID, shiftDate, shiftTime, dayOfWeek, location) VALUES (999, '2026-12-09', '12:00 - 13:00', 'Wrong', 'Demo')")
        self.conn.commit()
        self.add()
        first, second = self.service.list_week(date(2026, 12, 9))
        self.assertEqual(first.color, "#abc123")
        self.assertEqual(second.color, "#FFFFFF")
        self.assertEqual(second.day, "Wednesday")
        self.assertIn("999", second.engineer_name)

    def test_invalid_legacy_times_rejected_without_deletion(self):
        self.conn.execute("INSERT INTO timetable (engineerID, shiftDate, shiftTime, dayOfWeek, location) VALUES (1, '2026-12-09', 'bad', 'Wednesday', 'Demo')")
        self.conn.commit()
        with self.assertRaisesRegex(ValueError, "Invalid stored shift time"):
            self.available()
        with self.assertRaises(ValueError):
            self.add()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM timetable").fetchone()[0], 1)

    def test_stale_selection_rechecked_across_connections(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            first = sqlite3.connect(path)
            second = sqlite3.connect(path)
            try:
                self.conn.backup(first)
                services = []
                for connection in (first, second):
                    auth = AuthService(connection)
                    auth.current_user = User(1, "Owner", "owner")
                    services.append(SchedulingService(connection, auth))
                a, b = services
                self.assertEqual(len(a.available_engineers("2026-12-09", "09:00", "11:00")), 2)
                b.add_shift(1, "2026-12-09", "10:00", "12:00", "Site B")
                with self.assertRaises(ValueError):
                    a.add_shift(1, "2026-12-09", "09:00", "11:00", "Site A")
                self.assertEqual(first.execute("SELECT COUNT(*) FROM timetable").fetchone()[0], 1)
            finally:
                first.close()
                second.close()
