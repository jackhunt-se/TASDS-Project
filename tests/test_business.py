"""Regression tests for customer migration, jobs and exact cash calculations."""
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest

from auth import AuthService, User
from database import connect_database, SCHEMA_PATH
from finance import FinanceService, calculate_transaction
from jobs import JobService

TODAY = date(2026, 12, 9)


class BusinessTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "test.db"
        self.conn = connect_database(self.path)
        self.addCleanup(self.conn.close)
        self.conn.executemany("INSERT INTO users VALUES (?, ?, 'unused', ?)",
                              [(1, "Owner", "owner"), (2, "Admin", "admin"), (3, "Worker", "worker")])
        self.conn.execute("INSERT INTO engineers (engineerName, hourlyRate) VALUES ('Alex', 20)")
        self.conn.commit()
        self.auth = AuthService(self.conn)
        self.role("owner")
        self.jobs = JobService(self.conn, self.auth)
        self.finance = FinanceService(self.conn, self.auth)

    def role(self, role):
        self.auth.current_user = User({"owner": 1, "admin": 2, "worker": 3}[role], role, role)

    def add(self, customer=None, name="Demo", engineer=1, status="Not Started", start="Pending", payment="Pending"):
        return self.jobs.add_job(customer, name, engineer, status, start, payment, today=TODAY)

    def test_create_customer_and_job(self):
        job = self.add(payment="12.30")
        customer = self.jobs.customer_choices()[0]
        self.assertEqual(customer[1], "Demo")
        self.assertEqual(self.conn.execute("SELECT customerID, paymentAmount FROM jobs WHERE jobID = ?", (job,)).fetchone(), (customer[0], "12.30"))
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reuse_customer_by_id_and_duplicate_names(self):
        self.add()
        first = self.jobs.customer_choices()[0][0]
        self.add(customer=first)
        self.add()  # Explicit new customer with the same name is allowed.
        self.assertEqual(len(self.jobs.customer_choices()), 2)
        ids = [r[0] for r in self.conn.execute("SELECT customerID FROM jobs ORDER BY jobID")]
        self.assertEqual(ids[:2], [first, first])
        self.assertNotEqual(ids[2], first)

    def test_invalid_job_inputs_do_not_create_customers(self):
        for kwargs in ({"name": " "}, {"engineer": 999}, {"customer": 999}, {"status": "Completed"},
                       {"start": "2026-02-30"}, {"start": "2026-12-10", "status": "Ongoing"},
                       {"payment": "NaN"}, {"payment": "-1"}, {"payment": "1.001"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.add(**kwargs)
        self.assertEqual(self.jobs.customer_choices(), [])

    def test_job_insert_rollback(self):
        self.conn.execute("CREATE TRIGGER fail_job BEFORE INSERT ON jobs BEGIN SELECT RAISE(ABORT, 'test'); END")
        with self.assertRaises(sqlite3.Error):
            self.add()
        self.assertEqual(self.jobs.customer_choices(), [])
        self.assertEqual(self.jobs.list_jobs(), [])

    def test_ongoing_job_gets_start_date(self):
        self.add(status="Ongoing")
        self.assertEqual(self.jobs.list_jobs()[0].start, TODAY.isoformat())

    def test_job_transitions_and_idempotent_completion(self):
        job = self.add()
        self.jobs.update_status(job, "Ongoing", today=TODAY)
        self.jobs.update_status(job, "Completed", today=date(2026, 12, 10))
        self.jobs.update_status(job, "Completed", today=date(2026, 12, 11))
        current = self.jobs.list_jobs()[0]
        self.assertEqual((current.start, current.end), ("2026-12-09", "2026-12-10"))
        self.jobs.update_status(job, "Ongoing", today=date(2026, 12, 12))
        self.assertIsNone(self.jobs.list_jobs()[0].end)
        self.assertEqual(self.jobs.list_jobs()[0].start, "2026-12-09")

    def test_direct_completion_sets_start_and_end(self):
        job = self.add()
        self.jobs.update_status(job, "Completed", today=TODAY)
        current = self.jobs.list_jobs()[0]
        self.assertEqual((current.start, current.end), (TODAY.isoformat(), TODAY.isoformat()))

    def test_future_start_and_invalid_status_rejected(self):
        job = self.add(start="2026-12-10")
        for identifier, status in ((job, "Completed"), (job, "Invalid"), (999, "Ongoing")):
            with self.assertRaises(ValueError):
                self.jobs.update_status(identifier, status, today=TODAY)
        self.assertEqual(self.jobs.list_jobs()[0].status, "Not Started")

    def test_worker_can_update_but_not_create_job(self):
        job = self.add()
        self.role("worker")
        with self.assertRaises(PermissionError):
            self.add()
        with self.assertRaises(PermissionError):
            self.jobs.customer_choices()
        self.jobs.update_status(job, "Ongoing", today=TODAY)
        self.assertEqual(self.jobs.list_jobs()[0].status, "Ongoing")
        self.role("admin")
        self.add()

    def test_finance_calculation_and_rounding(self):
        self.assertEqual(calculate_transaction("Cash Out", "19.99"), (1999, 400, 2399))
        self.assertEqual(calculate_transaction("Cash Out", "0.03"), (3, 1, 4))
        self.assertEqual(calculate_transaction("Cash In", "0.10"), (10, 0, 10))

    def test_finance_persists_exact_pence(self):
        log = self.finance.add_transaction("Cash Out", "19.99", "Card", "Demo")
        row = self.conn.execute("SELECT amountPence, vatPence, totalPence FROM cash_log WHERE logID = ?", (log,)).fetchone()
        self.assertEqual(row, (1999, 400, 2399))
        record = self.finance.list_transactions()[0]
        self.assertEqual((record.amount, record.vat, record.total, record.legacy), ("£19.99", "£4.00", "£23.99", False))

    def test_finance_invalid_inputs(self):
        for value in ("0", "-1", "NaN", "Infinity", "1.001", "1e3", "1000000000000", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.finance.add_transaction("Cash In", value, "Cash")
        for kind, method in (("Other", "Cash"), ("Cash In", "Other")):
            with self.assertRaises(ValueError):
                self.finance.add_transaction(kind, "10", method)
        self.assertEqual(self.finance.list_transactions(), [])

    def test_finance_owner_only(self):
        for role in ("admin", "worker"):
            self.role(role)
            with self.assertRaises(PermissionError):
                self.finance.add_transaction("Cash In", "1", "Cash")
            with self.assertRaises(PermissionError):
                self.finance.list_transactions()

    def test_foreign_keys_on_application_connection(self):
        self.assertEqual(self.conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO jobs (customerName, status, startDate, paymentAmount, customerID) VALUES ('Missing', 'Not Started', 'Pending', 'Pending', 999)")
        self.conn.rollback()


class MigrationTests(unittest.TestCase):
    def test_legacy_jobs_and_cash_survive_idempotent_upgrade(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.db"
            original = SCHEMA_PATH.read_text(encoding="utf-8").replace(
                "CREATE TABLE IF NOT EXISTS customers (\n    customerID INTEGER PRIMARY KEY AUTOINCREMENT,\n    customerName TEXT NOT NULL\n);\n\n", "").replace(
                ",\n    amountPence INTEGER,\n    vatPence INTEGER,\n    totalPence INTEGER", "")
            with sqlite3.connect(path) as old:
                old.executescript(original)
                old.execute("INSERT INTO users VALUES (1, 'Owner', 'unused', 'owner')")
                old.execute("INSERT INTO engineers (engineerName, hourlyRate) VALUES ('Alex', 20)")
                old.executemany("INSERT INTO jobs (customerName, status, startDate, paymentAmount, customerID, assignedEngineerID) VALUES (?, 'Ongoing', 'Pending', 'Pending', 1, 1)", [("Alpha",), ("Beta",), ("Alpha",)])
                old.execute("INSERT INTO cash_log (transactionDate, transactionType, amount, vatAmount, totalAmount, paymentType) VALUES ('2026-12-01', 'Cash Out', 1.234, .25, 1.484, 'Card')")
            old.close()
            snapshots = []
            for _ in range(2):
                conn = connect_database(path)
                try:
                    rows = conn.execute("SELECT j.jobID, j.customerName, c.customerName, j.customerID FROM jobs j JOIN customers c ON j.customerID=c.customerID ORDER BY j.jobID").fetchall()
                    self.assertEqual([(r[0], r[1], r[2]) for r in rows], [(1, "Alpha", "Alpha"), (2, "Beta", "Beta"), (3, "Alpha", "Alpha")])
                    self.assertEqual(rows[0][3], rows[2][3])
                    self.assertNotEqual(rows[0][3], rows[1][3])
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 2)
                    self.assertEqual(conn.execute("SELECT amount, vatAmount, totalAmount, amountPence FROM cash_log").fetchone(), (1.234, .25, 1.484, None))
                    self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
                    auth = AuthService(conn)
                    auth.current_user = User(1, "Owner", "owner")
                    self.assertTrue(FinanceService(conn, auth).list_transactions()[0].legacy)
                    snapshots.append(rows)
                finally:
                    conn.close()
            self.assertEqual(snapshots[0], snapshots[1])


if __name__ == "__main__":
    unittest.main()
