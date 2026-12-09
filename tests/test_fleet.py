"""Fleet regression tests using the original schema and an isolated database."""
from datetime import date
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from auth import AuthService, User
from fleet import FleetService, MAX_INTEGER, DEFAULT_COLOR

SCHEMA = Path(__file__).resolve().parents[1] / "schema.sql"


class FleetTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        for i, role in enumerate(("owner", "admin", "worker"), 1):
            self.conn.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (i, role, "unused", role))
        self.conn.commit()
        self.auth = AuthService(self.conn)
        self.role("owner")
        self.fleet = FleetService(self.conn, self.auth)

    def role(self, role):
        self.auth.current_user = User({"owner": 1, "admin": 2, "worker": 3}[role], role, role)

    def engineer(self, name="Alex Smith", rate="20.50"):
        return self.fleet.add_engineer(name, rate)

    def van(self, plate="AB12 CDE", mileage="100"):
        return self.fleet.add_van(plate, mileage)

    def assignments(self):
        return dict(self.conn.execute("SELECT vanID, assignedEngineerID FROM vans"))

    def availability(self):
        return dict(self.conn.execute("SELECT engineerID, isAvailable FROM engineers"))

    def test_engineers_can_share_names_but_have_unique_ids_and_colors(self):
        with patch("fleet.random.randrange", return_value=0):
            a, b = self.engineer(), self.engineer()
        self.assertNotEqual(a, b)
        self.assertNotEqual(self.fleet.engineer_color(a), self.fleet.engineer_color(b))
        self.assertEqual(self.fleet.engineer_choices()[0].name, "Alex Smith")
        self.assertEqual(self.fleet.engineer_color(999), DEFAULT_COLOR)

    def test_invalid_engineer_inputs(self):
        for rate in ("", "-1", "NaN", "Infinity", "1.234", "1e99"):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                self.engineer(rate=rate)
        with self.assertRaises(ValueError):
            self.engineer(name="  ")
        self.assertEqual(self.fleet.engineer_choices(), [])

    def test_engineer_and_color_rollback(self):
        self.conn.execute("CREATE TRIGGER reject_color BEFORE INSERT ON engineer_colors BEGIN SELECT RAISE(ABORT, 'test'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.engineer()
        self.assertEqual(self.fleet.engineer_choices(), [])

    def test_plate_normalization_and_duplicates(self):
        van = self.van(" ab12   cde ")
        self.assertEqual(self.fleet.list_vans()[0].plate, "AB12 CDE")
        with self.assertRaises(ValueError):
            self.van("ab12cde")
        self.assertEqual(self.fleet.list_vans()[0].van_id, van)
        with self.assertRaises(ValueError):
            self.van("  ")

    def test_mileage_validation_and_limit(self):
        for value in ("-1", "1.5", "nan", "", str(MAX_INTEGER + 1), "1_000"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.van(mileage=value)
        self.van(mileage="0")
        self.assertEqual(self.fleet.list_vans()[0].mileage, 0)

    def test_worker_can_update_mileage_but_cannot_reduce_it(self):
        van = self.van()
        self.role("worker")
        self.assertEqual(self.fleet.update_mileage(van, "150"), 150)
        with self.assertRaises(ValueError):
            self.fleet.update_mileage(van, "149")
        self.assertEqual(self.fleet.list_vans()[0].mileage, 150)

    def test_update_uses_id_even_with_legacy_duplicate_plates(self):
        first = self.van()
        second = self.conn.execute("INSERT INTO vans (numberPlate, mileage) VALUES ('AB12 CDE', 200)").lastrowid
        self.conn.commit()
        self.fleet.update_mileage(second, "250")
        self.assertEqual(dict(self.conn.execute("SELECT vanID, mileage FROM vans")), {first: 100, second: 250})

    def test_assignment_transfer_releases_previous_assignments(self):
        a, b = self.engineer("Alex"), self.engineer("Ben")
        x, y = self.van(), self.van("XY34 ZZZ")
        self.role("admin")
        self.fleet.assign_van(x, a)
        self.fleet.assign_van(y, b)
        self.fleet.assign_van(x, b)
        self.assertEqual(self.assignments(), {x: b, y: None})
        self.assertEqual(self.availability(), {a: 1, b: 0})
        self.fleet.assign_van(x, b)  # idempotent
        self.assertEqual(self.assignments(), {x: b, y: None})

    def test_reassignment_preserves_availability_with_legacy_multiple_vans(self):
        a, b = self.engineer("Alex"), self.engineer("Ben")
        x, y = self.van(), self.van("XY34 ZZZ")
        self.conn.execute("UPDATE vans SET assignedEngineerID = ?", (a,))
        self.conn.commit()
        self.fleet.assign_van(x, b)
        self.assertEqual(self.assignments(), {x: b, y: a})
        self.assertEqual(self.availability(), {a: 0, b: 0})

    def test_assignment_rollback(self):
        a = self.engineer()
        x, y = self.van(), self.van("XY34 ZZZ")
        self.fleet.assign_van(x, a)
        self.conn.execute("CREATE TRIGGER reject_transfer BEFORE UPDATE ON vans WHEN NEW.assignedEngineerID IS NOT NULL BEGIN SELECT RAISE(ABORT, 'test'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.fleet.assign_van(y, a)
        self.assertEqual(self.assignments(), {x: a, y: None})
        self.assertEqual(self.availability(), {a: 0})

    def test_invalid_ids_leave_database_unchanged(self):
        a, x = self.engineer(), self.van()
        for van, engineer in ((999, a), (x, 999), (True, a)):
            with self.assertRaises(ValueError):
                self.fleet.assign_van(van, engineer)
        with self.assertRaises(ValueError):
            self.fleet.update_mileage(999, "300")
        self.assertEqual(self.assignments(), {x: None})

    def test_role_permissions(self):
        a, x = self.engineer(), self.van()
        self.role("admin")
        with self.assertRaises(PermissionError):
            self.engineer()
        self.role("worker")
        for action in (self.engineer, self.van, self.fleet.list_engineers, self.fleet.engineer_choices,
                       lambda: self.fleet.assign_van(x, a)):
            with self.assertRaises(PermissionError):
                action()
        self.assertEqual(self.fleet.engineer_color(a), self.conn.execute("SELECT color FROM engineer_colors").fetchone()[0])
        self.auth.logout()
        with self.assertRaises(PermissionError):
            self.fleet.list_vans()

    def test_pay_visibility_month_filter_and_non_destructive_read(self):
        a = self.engineer(rate="20")
        x = self.van()
        self.fleet.assign_van(x, a)
        for day in ("2026-11-10", "2026-12-01", "2026-12-20", "2027-01-01"):
            self.conn.execute("INSERT INTO timetable (engineerID, shiftDate, shiftTime, dayOfWeek, location) VALUES (?, ?, '09:00 - 10:30', 'Monday', 'Demo')", (a, day))
        self.conn.execute("INSERT INTO jobs (customerName, status, startDate, paymentAmount, customerID, assignedEngineerID) VALUES ('Demo', 'Ongoing', 'Pending', 'Pending', 1, ?)", (a,))
        self.conn.commit()
        row, = self.fleet.list_engineers(date(2026, 12, 9))
        self.assertEqual((row.hourly_rate, row.monthly_pay, row.active_job, row.plate), (20, 60, True, "AB12 CDE"))
        self.role("admin")
        # Fail if the admin query even attempts to read either pay column.
        def authorize(action, table, column, *_):
            if action == sqlite3.SQLITE_READ and table == "engineers" and column in ("hourlyRate", "monthlyPay"):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        self.conn.set_authorizer(authorize)
        row, = self.fleet.list_engineers(date(2026, 12, 9))
        self.assertIsNone(row.hourly_rate)
        self.assertIsNone(row.monthly_pay)
        self.assertTrue(row.active_job)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM timetable").fetchone()[0], 4)
