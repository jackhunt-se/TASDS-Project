from datetime import date
from pathlib import Path
import tempfile
import unittest

from auth import AuthService
from database import connect_database
from dashboard_stats import load_stats
from demo_data import create_demo


class DemoTests(unittest.TestCase):
    def test_demo_seed_and_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.db"
            today = date(2026, 12, 9)
            create_demo(path, "Example123!", today=today)
            conn = connect_database(path)
            try:
                auth = AuthService(conn)
                self.assertEqual(auth.login("1", "Example123!").role, "owner")
                stats = load_stats(conn, auth, today)
                self.assertEqual((stats.open_jobs, stats.shifts_this_week, stats.stock_items), (2, 10, 6))
                self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM cash_log").fetchone()[0], 2)
                self.assertEqual(auth.login("2", "Example123!").role, "admin")
                self.assertEqual(auth.login("3", "Example123!").role, "worker")
            finally:
                conn.close()

    def test_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.db"
            path.write_bytes(b"existing data")
            with self.assertRaises(FileExistsError):
                create_demo(path, "Example123!")
            self.assertEqual(path.read_bytes(), b"existing data")

    def test_invalid_password_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.db"
            with self.assertRaises(ValueError):
                create_demo(path, "bad")
            self.assertFalse(path.exists())
