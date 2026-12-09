"""Open and upgrade the local database without deleting historical records."""
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DATABASE_PATH = PROJECT_ROOT / "TASDS_DIGITAL_SYSTEM" / "TASDS_DIGITAL_SYSTEM.db"
SCHEMA_PATH = PROJECT_ROOT / "schema.sql"


def migrate_business_data(connection: sqlite3.Connection) -> None:
    """Repair legacy customer links and add exact-money fields, atomically."""
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in connection.execute("PRAGMA table_info(cash_log)")}
        for column in ("amountPence", "vatPence", "totalPence"):
            if column not in columns:
                connection.execute(f"ALTER TABLE cash_log ADD COLUMN {column} INTEGER")
        # Old jobs all used a hard-coded customer ID, with the name on the job.
        # Preserve every job and its original name; infer links by exact name only.
        rows = connection.execute("""
            SELECT j.jobID, j.customerName FROM jobs j
            LEFT JOIN customers c ON c.customerID = j.customerID
            WHERE c.customerID IS NULL OR c.customerName != j.customerName
            ORDER BY j.jobID
        """).fetchall()
        for job_id, name in rows:
            existing = connection.execute(
                "SELECT customerID FROM customers WHERE customerName = ? ORDER BY customerID LIMIT 1", (name,)
            ).fetchone()
            customer_id = existing[0] if existing else connection.execute(
                "INSERT INTO customers (customerName) VALUES (?)", (name,)
            ).lastrowid
            connection.execute("UPDATE jobs SET customerID = ? WHERE jobID = ?", (customer_id, job_id))
        # Legacy REAL values remain unchanged, with NULL pence columns identifying them.


def connect_database(path: Path = DATABASE_PATH) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        migrate_business_data(connection)
        connection.execute("PRAGMA foreign_keys = ON")
    except Exception:
        connection.close()
        raise
    return connection
