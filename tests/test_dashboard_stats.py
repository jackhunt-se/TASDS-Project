"""Dashboard counts and access rules, tested without a graphical display."""
from datetime import date
from pathlib import Path
import tempfile
import unittest

from auth import AuthService, User
from dashboard_stats import DashboardStats, load_stats
from database import connect_database
from inventory import InventoryService, ItemKind
from jobs import JobService
from scheduling import SchedulingService

DAY = date(2026, 12, 9)


class DashboardStatsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.conn = connect_database(Path(directory.name) / 'test.db')
        self.addCleanup(self.conn.close)
        self.conn.executemany("INSERT INTO users VALUES (?, ?, 'unused', ?)",
                              [(1, 'Owner', 'owner'), (2, 'Admin', 'admin'), (3, 'Worker', 'worker')])
        self.conn.execute("INSERT INTO engineers (engineerName, hourlyRate) VALUES ('Alex', 20)")
        self.conn.commit()
        self.auth = AuthService(self.conn)
        self.auth.current_user = User(1, 'Owner', 'owner')

    def seed(self):
        jobs = JobService(self.conn, self.auth)
        jobs.add_job(None, 'Demo A', 1, 'Not Started', 'Pending', 'Pending', today=DAY)
        completed = jobs.add_job(None, 'Demo B', 1, 'Ongoing', 'Pending', 'Pending', today=DAY)
        jobs.update_status(completed, 'Completed', today=DAY)
        shifts = SchedulingService(self.conn, self.auth)
        shifts.add_shift(1, '2026-12-07', '09:00', '11:00', 'Demo')
        shifts.add_shift(1, '2026-12-14', '09:00', '11:00', 'Demo')
        inventory = InventoryService(self.conn, self.auth)
        inventory.add_item(ItemKind.MATERIAL, 'Cable', '', '25', '1.00')
        inventory.add_item(ItemKind.PART, 'Fuse', '', '50', '2.00')

    def test_empty_counts(self):
        self.assertEqual(load_stats(self.conn, self.auth, DAY), DashboardStats(0, 0, 0))

    def test_counts_open_jobs_current_week_and_records_not_units(self):
        self.seed()
        self.assertEqual(load_stats(self.conn, self.auth, DAY), DashboardStats(1, 1, 2))
        self.assertEqual(load_stats(self.conn, self.auth, date(2026, 12, 21)), DashboardStats(1, 0, 2))

    def test_counts_available_to_all_roles(self):
        self.seed()
        for user in (User(1, 'Owner', 'owner'), User(2, 'Admin', 'admin'), User(3, 'Worker', 'worker')):
            with self.subTest(role=user.role):
                self.auth.current_user = user
                self.assertEqual(load_stats(self.conn, self.auth, DAY), DashboardStats(1, 1, 2))

    def test_requires_login(self):
        self.auth.logout()
        with self.assertRaises(PermissionError):
            load_stats(self.conn, self.auth, DAY)

    def test_read_only_and_fresh_on_reload(self):
        self.seed()
        before = self.conn.total_changes
        load_stats(self.conn, self.auth, DAY)
        self.assertEqual(self.conn.total_changes, before)
        jobs = JobService(self.conn, self.auth)
        open_job = next(j for j in jobs.list_jobs() if j.status != 'Completed')
        jobs.update_status(open_job.job_id, 'Completed', today=DAY)
        self.assertEqual(load_stats(self.conn, self.auth, DAY).open_jobs, 0)
