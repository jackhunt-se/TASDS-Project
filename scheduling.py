"""Same-day shift scheduling and weekly timetable queries."""
from dataclasses import dataclass
from datetime import date, timedelta
import re
import sqlite3

from auth import AuthService, ROLES

MANAGERS = ("owner", "admin")
DEFAULT_COLOR = "#FFFFFF"


@dataclass(frozen=True)
class AvailableEngineer:
    engineer_id: int
    name: str


@dataclass(frozen=True)
class Shift:
    shift_id: int
    shift_date: str
    day: str
    shift_time: str
    engineer_id: int
    engineer_name: str
    location: str
    color: str


def parse_date(value: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Enter a date in YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("Enter a valid calendar date.") from None


def time_minutes(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("Enter a valid time in HH:MM format.")
    hour, minute = map(int, value.split(":"))
    return hour * 60 + minute


def interval(start: str, end: str) -> tuple[int, int]:
    first, last = time_minutes(start), time_minutes(end)
    if first >= last:
        raise ValueError("End time must be after start time on the same day.")
    return first, last


def stored_interval(value: str) -> tuple[int, int]:
    try:
        start, end = value.split(" - ")
        return interval(start, end)
    except (ValueError, AttributeError):
        raise ValueError(f"Invalid stored shift time: {value!r}. Correct the record before continuing.") from None


def overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    """Half-open intervals: adjoining shifts are allowed."""
    return a[0] < b[1] and b[0] < a[1]


def week_bounds(day: date) -> tuple[date, date]:
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=min(6, (date.max - monday).days))


class SchedulingService:
    def __init__(self, connection: sqlite3.Connection, auth: AuthService):
        if auth.connection is not connection:
            raise ValueError("Scheduling and authentication must share a connection.")
        self.connection = connection
        self.auth = auth

    def available_engineers(self, shift_date: str, start: str, end: str) -> list[AvailableEngineer]:
        self.auth.require_roles(*MANAGERS)
        day = parse_date(shift_date).isoformat()
        requested = interval(start, end)
        busy = set()
        for engineer_id, shift_time in self.connection.execute(
                "SELECT engineerID, shiftTime FROM timetable WHERE shiftDate = ?", (day,)):
            if overlaps(requested, stored_interval(shift_time)):
                busy.add(engineer_id)
        return [AvailableEngineer(*row) for row in self.connection.execute(
            "SELECT engineerID, engineerName FROM engineers ORDER BY engineerName, engineerID") if row[0] not in busy]

    def add_shift(self, engineer_id: int, shift_date: str, start: str, end: str, location: str) -> int:
        self.auth.require_roles(*MANAGERS)
        if type(engineer_id) is not int or not 0 < engineer_id <= 2**63 - 1:
            raise ValueError("Select an existing engineer.")
        day = parse_date(shift_date)
        requested = interval(start, end)
        location = location.strip()
        if not location:
            raise ValueError("Enter a shift location.")
        with self.connection:
            # Serialize conflict check and insertion across SQLite connections.
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*MANAGERS)
            if not self.connection.execute("SELECT 1 FROM engineers WHERE engineerID = ?", (engineer_id,)).fetchone():
                raise ValueError("Selected engineer no longer exists.")
            for (shift_time,) in self.connection.execute(
                    "SELECT shiftTime FROM timetable WHERE engineerID = ? AND shiftDate = ?", (engineer_id, day.isoformat())):
                if overlaps(requested, stored_interval(shift_time)):
                    raise ValueError("This engineer already has an overlapping shift. Refresh the selection.")
            cursor = self.connection.execute("""INSERT INTO timetable
                (engineerID, shiftDate, shiftTime, dayOfWeek, location) VALUES (?, ?, ?, ?, ?)""",
                (engineer_id, day.isoformat(), f"{start} - {end}", day.strftime("%A"), location))
        return cursor.lastrowid

    def list_week(self, day: date) -> list[Shift]:
        self.auth.require_roles(*ROLES)
        first, last = week_bounds(day)
        rows = self.connection.execute("""SELECT t.shiftID, t.shiftDate, t.shiftTime,
            t.engineerID, e.engineerName, t.location, c.color
            FROM timetable t LEFT JOIN engineers e ON t.engineerID = e.engineerID
            LEFT JOIN engineer_colors c ON t.engineerID = c.engineerID
            WHERE t.shiftDate BETWEEN ? AND ? ORDER BY t.shiftDate, t.shiftTime, t.shiftID""",
            (first.isoformat(), last.isoformat()))
        return [Shift(sid, day, parse_date(day).strftime("%A"), time, eid,
                      name or f"Missing engineer (ID: {eid})", location,
                      color if color and re.fullmatch(r"#[0-9a-fA-F]{6}", color) else DEFAULT_COLOR)
                for sid, day, time, eid, name, location, color in rows]
