"""Estimated gross scheduled pay, not attendance or tax/payroll processing."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
import sqlite3

from auth import AuthService
from scheduling import stored_interval


def month_bounds(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    if first.year == 9999 and first.month == 12:
        return first, date.max
    following = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
    from datetime import timedelta
    return first, following - timedelta(days=1)


def scheduled_pay(rate: float | str, minutes: int) -> Decimal:
    try:
        amount = Decimal(str(rate))
        if not amount.is_finite() or amount < 0 or minutes < 0:
            raise ValueError
        return (amount * minutes / 60).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ValueError("Invalid hourly rate or shift duration in payroll records.") from None


class PayrollService:
    def __init__(self, connection: sqlite3.Connection, auth: AuthService):
        if auth.connection is not connection:
            raise ValueError("Payroll and authentication must share a connection.")
        self.connection = connection
        self.auth = auth

    def monthly_totals(self, month: date) -> dict[int, Decimal]:
        self.auth.require_roles("owner")
        first, last = month_bounds(month)
        rates = dict(self.connection.execute("SELECT engineerID, hourlyRate FROM engineers"))
        minutes = dict.fromkeys(rates, 0)
        for engineer_id, shift_time in self.connection.execute("""SELECT engineerID, shiftTime FROM timetable
                WHERE shiftDate BETWEEN ? AND ? ORDER BY shiftID""", (first.isoformat(), last.isoformat())):
            if engineer_id not in rates:
                raise ValueError(f"Shift refers to missing engineer ID {engineer_id}.")
            start, end = stored_interval(shift_time)
            minutes[engineer_id] += end - start
        return {eid: scheduled_pay(rate, minutes[eid]) for eid, rate in rates.items()}
