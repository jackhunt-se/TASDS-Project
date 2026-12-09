"""Engineer and vehicle operations independent of the graphical interface."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import random
import re
import sqlite3

from auth import AuthService, ROLES
from payroll import PayrollService

MANAGERS = ("owner", "admin")
MAX_INTEGER = 2**63 - 1
DEFAULT_COLOR = "#FFFFFF"


@dataclass(frozen=True)
class EngineerChoice:
    engineer_id: int
    name: str


@dataclass(frozen=True)
class Van:
    van_id: int
    plate: str
    mileage: int


@dataclass(frozen=True)
class EngineerRow:
    engineer_id: int
    name: str
    color: str
    plate: str | None
    mileage: int | None
    active_job: bool
    hourly_rate: float | None = None
    monthly_pay: Decimal | None = None


def _id(value: int) -> int:
    if type(value) is not int or not 0 < value <= MAX_INTEGER:
        raise ValueError("Select an existing record.")
    return value


def parse_mileage(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+", value.strip()):
        raise ValueError("Mileage must be a non-negative whole number.")
    try:
        result = int(value.strip())
    except ValueError:
        raise ValueError("Mileage is too large.") from None
    if result > MAX_INTEGER:
        raise ValueError("Mileage is too large.")
    return result


def parse_rate(value: str) -> float:
    try:
        rate = Decimal(value.strip())
        if not rate.is_finite() or not 0 <= rate <= Decimal("999999999999.99") or rate != rate.quantize(Decimal("0.01")):
            raise ValueError
    except (AttributeError, InvalidOperation, ValueError):
        raise ValueError("Enter a non-negative hourly rate with at most two decimal places.") from None
    return float(rate)


def normalize_plate(value: str) -> str:
    plate = " ".join(value.upper().split())
    if not re.fullmatch(r"[A-Z0-9]+(?: [A-Z0-9]+)*", plate):
        raise ValueError("Enter a number plate using letters, digits and optional spaces.")
    return plate


def _color(value: str | None) -> str:
    return value if value and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else DEFAULT_COLOR


def _new_color(used: set[str]) -> str:
    # Bright RGB channels for readability on the original dark theme.
    used = {color.lower() for color in used}
    base = 160
    count = base ** 3
    start = random.randrange(count)
    for offset in range(count):
        number = (start + offset) % count
        color = "#{:02x}{:02x}{:02x}".format(96 + number // (base * base),
                                               96 + (number // base) % base, 96 + number % base)
        if color not in used:
            return color
    raise ValueError("No unused engineer colours remain.")


class FleetService:
    def __init__(self, connection: sqlite3.Connection, auth: AuthService):
        if auth.connection is not connection:
            raise ValueError("Fleet and authentication must share a database connection.")
        self.connection = connection
        self.auth = auth

    def add_engineer(self, name: str, hourly_rate: str) -> int:
        self.auth.require_roles("owner")
        name = name.strip().title()
        if not name:
            raise ValueError("Enter the engineer's name.")
        rate = parse_rate(hourly_rate)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles("owner")
            cursor = self.connection.execute(
                "INSERT INTO engineers (engineerName, hourlyRate, monthlyPay, isAvailable) VALUES (?, ?, 0, 1)",
                (name, rate))
            engineer_id = cursor.lastrowid
            used = {row[0] for row in self.connection.execute("SELECT color FROM engineer_colors")}
            self.connection.execute("INSERT INTO engineer_colors (engineerID, color) VALUES (?, ?)",
                                    (engineer_id, _new_color(used)))
        return engineer_id

    def engineer_color(self, engineer_id: int) -> str:
        self.auth.require_roles(*ROLES)
        row = self.connection.execute("SELECT color FROM engineer_colors WHERE engineerID = ?", (_id(engineer_id),)).fetchone()
        return _color(row[0] if row else None)

    def engineer_choices(self) -> list[EngineerChoice]:
        self.auth.require_roles(*MANAGERS)
        return [EngineerChoice(*row) for row in self.connection.execute(
            "SELECT engineerID, engineerName FROM engineers ORDER BY engineerName, engineerID")]

    def list_vans(self) -> list[Van]:
        self.auth.require_roles(*ROLES)
        return [Van(*row) for row in self.connection.execute(
            "SELECT vanID, numberPlate, mileage FROM vans ORDER BY numberPlate, vanID")]

    def add_van(self, plate: str, mileage: str) -> int:
        self.auth.require_roles(*MANAGERS)
        plate = normalize_plate(plate)
        miles = parse_mileage(mileage)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*MANAGERS)
            existing = self.connection.execute("SELECT numberPlate FROM vans")
            if any("".join(row[0].upper().split()) == plate.replace(" ", "") for row in existing):
                raise ValueError("A van with that number plate already exists.")
            cursor = self.connection.execute("INSERT INTO vans (numberPlate, mileage) VALUES (?, ?)", (plate, miles))
        return cursor.lastrowid

    def update_mileage(self, van_id: int, mileage: str) -> int:
        self.auth.require_roles(*ROLES)
        van_id = _id(van_id)
        miles = parse_mileage(mileage)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*ROLES)
            row = self.connection.execute("SELECT mileage FROM vans WHERE vanID = ?", (van_id,)).fetchone()
            if row is None:
                raise ValueError("Selected van no longer exists.")
            if miles < row[0]:
                raise ValueError("Mileage cannot be decreased.")
            self.connection.execute("UPDATE vans SET mileage = ? WHERE vanID = ?", (miles, van_id))
        return miles

    def assign_van(self, van_id: int, engineer_id: int) -> None:
        """Transfer the chosen van and release any other vans of the chosen engineer."""
        self.auth.require_roles(*MANAGERS)
        van_id, engineer_id = _id(van_id), _id(engineer_id)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*MANAGERS)
            van = self.connection.execute("SELECT assignedEngineerID FROM vans WHERE vanID = ?", (van_id,)).fetchone()
            if van is None:
                raise ValueError("Selected van no longer exists.")
            if not self.connection.execute("SELECT 1 FROM engineers WHERE engineerID = ?", (engineer_id,)).fetchone():
                raise ValueError("Selected engineer no longer exists.")
            previous = van[0]
            self.connection.execute("UPDATE vans SET assignedEngineerID = NULL WHERE assignedEngineerID = ? AND vanID != ?", (engineer_id, van_id))
            self.connection.execute("UPDATE vans SET assignedEngineerID = ? WHERE vanID = ?", (engineer_id, van_id))
            for affected in {previous, engineer_id} - {None}:
                self.connection.execute("""UPDATE engineers SET isAvailable = NOT EXISTS (
                    SELECT 1 FROM vans WHERE assignedEngineerID = ?) WHERE engineerID = ?""", (affected, affected))

    def list_engineers(self, month: date | None = None) -> list[EngineerRow]:
        user = self.auth.require_roles(*MANAGERS)
        # Preserve existing job assignment semantics and monthly scheduled-pay calculation.
        # Admins never select pay columns from SQLite.
        fields = """e.engineerID, e.engineerName, c.color, v.numberPlate, v.mileage,
            EXISTS (SELECT 1 FROM jobs j WHERE j.assignedEngineerID = e.engineerID AND j.status != 'Completed')"""
        totals = {}
        if user.role == "owner":
            fields += ", e.hourlyRate"
            totals = PayrollService(self.connection, self.auth).monthly_totals(month or date.today())
        rows = self.connection.execute(f"""SELECT {fields} FROM engineers e
            LEFT JOIN engineer_colors c ON c.engineerID = e.engineerID
            LEFT JOIN vans v ON v.assignedEngineerID = e.engineerID
            ORDER BY e.engineerName, e.engineerID, v.vanID""")
        return [EngineerRow(row[0], row[1], _color(row[2]), row[3], row[4], bool(row[5]),
                            row[6] if user.role == "owner" else None,
                            totals[row[0]] if user.role == "owner" else None) for row in rows]
