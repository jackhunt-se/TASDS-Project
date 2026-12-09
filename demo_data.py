"""Create a fictional, separate demo database; never overwrite existing data."""
from datetime import date, timedelta
from getpass import getpass
from pathlib import Path

from auth import AuthService, PASSWORD_PATTERN
from database import PROJECT_ROOT, connect_database
from finance import FinanceService
from fleet import FleetService
from inventory import InventoryService, ItemKind
from jobs import JobService
from scheduling import SchedulingService, week_bounds

DEMO_PATH = PROJECT_ROOT / "TASDS_DIGITAL_SYSTEM" / "demo.db"


def create_demo(path: Path, password: str, *, today: date | None = None) -> None:
    """Seed only a new file, using the application's normal service APIs."""
    if not PASSWORD_PATTERN.fullmatch(password):
        raise ValueError("Use 8+ characters, uppercase, lowercase, a digit and one of @$!%*?&.")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation: an existing database is never opened or modified.
    with path.open("xb"):
        pass
    conn = None
    try:
        conn = connect_database(path)
        auth = AuthService(conn)
        owner = auth.register("Demo Owner", password)
        auth.logout()
        admin = auth.register("Demo Admin", password)
        auth.logout()
        auth.register("Demo Worker", password)
        auth.login(str(owner.user_id), password)
        auth.promote_worker(admin.user_id)
        fleet = FleetService(conn, auth)
        engineers = [fleet.add_engineer(name, rate) for name, rate in
                     [("Alex Demo", "18.50"), ("Morgan Demo", "21.00"), ("Taylor Demo", "17.75")]]
        for plate, mileage, engineer in zip(("DEMO 01", "DEMO 02", "DEMO 03"),
                                          ("12500", "8400", "22000"), engineers):
            fleet.assign_van(fleet.add_van(plate, mileage), engineer)
        now = today or date.today()
        monday, _ = week_bounds(now)
        schedule = SchedulingService(conn, auth)
        for i in range(5):
            for j, engineer in enumerate(engineers):
                if (i + j) % 3 != 2:
                    schedule.add_shift(engineer, (monday + timedelta(days=i)).isoformat(),
                                       "09:00", "16:30", f"Demo Site {j + 1}")
        inventory = InventoryService(conn, auth)
        for kind, name, description, quantity, price in [
            (ItemKind.MATERIAL, "Electrical cable", "Demo stock, 25 m rolls", "24", "19.95"),
            (ItemKind.MATERIAL, "Copper pipe", "Demo stock, 2 m lengths", "38", "12.50"),
            (ItemKind.MATERIAL, "Fixing screws", "Demo stock, packs", "60", "4.20"),
            (ItemKind.PART, "Isolation valve", "Demo replacement part", "15", "8.75"),
            (ItemKind.PART, "Fuse cartridge", "Demo electrical part", "32", "3.10"),
            (ItemKind.PART, "Pipe connector", "Demo plumbing part", "45", "2.40"),
        ]:
            item = inventory.add_item(kind, name, description, quantity, price)
            inventory.adjust_stock(kind, item, "Decrease", "2", now.isoformat())
        jobs = JobService(conn, auth)
        jobs.add_job(None, "Demo Customer A", engineers[0], "Not Started", "Pending", "Pending", today=now)
        jobs.add_job(None, "Demo Customer B", engineers[1], "Ongoing", "Pending", "250.00", today=now)
        job = jobs.add_job(None, "Demo Customer C", engineers[2], "Ongoing", "Pending", "120.00", today=now)
        jobs.update_status(job, "Completed", today=now)
        finance = FinanceService(conn, auth)
        finance.add_transaction("Cash In", "120.00", "Card", "DEMO-001")
        finance.add_transaction("Cash Out", "19.99", "Bank Transfer", "DEMO-002")
        auth.logout()
    except Exception:
        if conn is not None:
            conn.close()
            conn = None
        path.unlink(missing_ok=True)
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    if DEMO_PATH.exists():
        raise SystemExit("Demo database already exists. Run python main.py --demo; no data was changed.")
    password = getpass("Choose a new demo-only password (8+ characters): ")
    if password != getpass("Confirm demo password: "):
        raise SystemExit("Passwords do not match.")
    try:
        create_demo(DEMO_PATH, password)
    except (ValueError, FileExistsError) as error:
        raise SystemExit(str(error)) from error
    print("Demo ready. IDs: 1 owner, 2 admin, 3 worker. All use your demo password.")
    print("Launch with: python main.py --demo")
