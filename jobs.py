"""Customer and job operations, independent of the desktop interface."""
from dataclasses import dataclass
from datetime import date
import sqlite3

from auth import AuthService, ROLES
from finance import parse_pence, pounds
from scheduling import parse_date

MANAGERS = ("owner", "admin")
STATUSES = ("Not Started", "Ongoing", "Completed")


@dataclass(frozen=True)
class Job:
    job_id: int
    customer: str
    status: str
    start: str
    end: str | None
    engineer: str | None


def valid_id(value):
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise ValueError("Select an existing record.")
    return value


class JobService:
    def __init__(self, connection: sqlite3.Connection, auth: AuthService):
        if auth.connection is not connection:
            raise ValueError("Jobs and authentication must share a connection.")
        self.connection = connection
        self.auth = auth

    def customer_choices(self):
        self.auth.require_roles(*MANAGERS)
        return self.connection.execute("SELECT customerID, customerName FROM customers ORDER BY customerName, customerID").fetchall()

    def engineer_choices(self):
        self.auth.require_roles(*MANAGERS)
        return self.connection.execute("SELECT engineerID, engineerName FROM engineers ORDER BY engineerName, engineerID").fetchall()

    def add_job(self, customer_id: int | None, new_customer: str, engineer_id: int, status: str,
                start: str, payment: str, *, today: date | None = None) -> int:
        self.auth.require_roles(*MANAGERS)
        engineer_id = valid_id(engineer_id)
        if status not in STATUSES[:2]:
            raise ValueError("Select Not Started or Ongoing.")
        today = today or date.today()
        start = start.strip() or "Pending"
        if start != "Pending":
            parsed = parse_date(start)
            if status == "Ongoing" and parsed > today:
                raise ValueError("An ongoing job cannot start in the future.")
        elif status == "Ongoing":
            start = today.isoformat()
        payment = payment.strip() or "Pending"
        if payment != "Pending":
            payment = format(pounds(parse_pence(payment, allow_zero=True)), ".2f")
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*MANAGERS)
            if not self.connection.execute("SELECT 1 FROM engineers WHERE engineerID = ?", (engineer_id,)).fetchone():
                raise ValueError("Selected engineer no longer exists.")
            if customer_id is None:
                name = new_customer.strip()
                if not name:
                    raise ValueError("Enter a customer name or select an existing customer.")
                customer_id = self.connection.execute("INSERT INTO customers (customerName) VALUES (?)", (name,)).lastrowid
            else:
                row = self.connection.execute("SELECT customerName FROM customers WHERE customerID = ?", (valid_id(customer_id),)).fetchone()
                if not row:
                    raise ValueError("Selected customer no longer exists.")
                name = row[0]
            cursor = self.connection.execute("""
                INSERT INTO jobs (customerName, status, startDate, paymentAmount, customerID, assignedEngineerID)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, status, start, payment, customer_id, engineer_id))
        return cursor.lastrowid

    def list_jobs(self) -> list[Job]:
        self.auth.require_roles(*ROLES)
        return [Job(*row) for row in self.connection.execute("""
            SELECT j.jobID, j.customerName, j.status, j.startDate, j.endDate, e.engineerName
            FROM jobs j LEFT JOIN engineers e ON j.assignedEngineerID = e.engineerID
            ORDER BY j.jobID DESC
        """)]

    def update_status(self, job_id: int, new_status: str, *, today: date | None = None) -> None:
        self.auth.require_roles(*ROLES)
        job_id = valid_id(job_id)
        if new_status not in STATUSES[1:]:
            raise ValueError("Select Ongoing or Completed.")
        today = today or date.today()
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*ROLES)
            row = self.connection.execute("SELECT status, startDate FROM jobs WHERE jobID = ?", (job_id,)).fetchone()
            if not row:
                raise ValueError("Selected job no longer exists.")
            old_status, start = row
            if new_status == old_status:
                return  # Repeated clicks must not rewrite completion dates.
            if start == "Pending":
                start = today.isoformat()
            elif parse_date(start) > today:
                raise ValueError("The job's start date is in the future.")
            end = today.isoformat() if new_status == "Completed" else None
            self.connection.execute("UPDATE jobs SET status = ?, startDate = ?, endDate = ? WHERE jobID = ?",
                                    (new_status, start, end, job_id))
