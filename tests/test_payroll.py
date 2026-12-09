"""Monthly scheduled-pay calculation and permissions tests."""
from datetime import date
from decimal import Decimal
from pathlib import Path
import sqlite3
import unittest

from auth import AuthService, User
from payroll import PayrollService, month_bounds, scheduled_pay
from fleet import FleetService


class PayrollTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript((Path(__file__).resolve().parents[1] / "schema.sql").read_text(encoding="utf-8"))
        self.conn.executemany("INSERT INTO users VALUES (?, ?, 'unused', ?)", [(1, "Owner", "owner"), (2, "Admin", "admin"), (3, "Worker", "worker")])
        self.conn.executemany("INSERT INTO engineers (engineerName, hourlyRate) VALUES (?, ?)", [("Alex", 15.25), ("Ben", 20)])
        self.conn.commit()
        self.auth = AuthService(self.conn)
        self.auth.current_user = User(1, "Owner", "owner")
        self.service = PayrollService(self.conn, self.auth)

    def shift(self, day, time="09:00 - 10:30", engineer=1):
        self.conn.execute("INSERT INTO timetable (engineerID, shiftDate, shiftTime, dayOfWeek, location) VALUES (?, ?, ?, 'Monday', 'Demo')", (engineer, day, time))
        self.conn.commit()

    def test_month_bounds_leap_year_and_year_end(self):
        self.assertEqual(month_bounds(date(2024, 2, 15)), (date(2024, 2, 1), date(2024, 2, 29)))
        self.assertEqual(month_bounds(date(2026, 12, 1)), (date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(month_bounds(date.max), (date(9999, 12, 1), date.max))

    def test_decimal_rounding_and_invalid_rates(self):
        self.assertEqual(scheduled_pay("15.25", 90), Decimal("22.88"))
        self.assertEqual(scheduled_pay("15.25", 180), Decimal("45.75"))
        for rate in ("-1", "NaN", "Infinity", "bad"):
            with self.assertRaises(ValueError):
                scheduled_pay(rate, 90)

    def test_monthly_totals_preserve_all_shifts_and_include_future(self):
        for day in ("2026-11-30", "2026-12-01", "2026-12-31", "2027-01-01"):
            self.shift(day)
        self.assertEqual(self.service.monthly_totals(date(2026, 12, 9)), {1: Decimal("45.75"), 2: Decimal("0.00")})
        self.assertEqual(self.service.monthly_totals(date(2027, 1, 1))[1], Decimal("22.88"))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM timetable").fetchone()[0], 4)
        self.assertEqual(FleetService(self.conn, self.auth).list_engineers(date(2026, 12, 9))[0].monthly_pay, Decimal("45.75"))

    def test_payroll_owner_only(self):
        for user in (User(2, "Admin", "admin"), User(3, "Worker", "worker"), None):
            self.auth.current_user = user
            with self.assertRaises(PermissionError):
                self.service.monthly_totals(date.today())

    def test_malformed_legacy_shift_and_missing_engineer(self):
        self.shift("2026-12-01", "invalid")
        with self.assertRaisesRegex(ValueError, "Invalid stored shift time"):
            self.service.monthly_totals(date(2026, 12, 1))
        self.shift("2027-01-01", engineer=999)
        with self.assertRaisesRegex(ValueError, "missing engineer"):
            self.service.monthly_totals(date(2027, 1, 1))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM timetable").fetchone()[0], 2)
