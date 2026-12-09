"""Cash records and exact penny calculations for the demonstration system."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re
import sqlite3

from auth import AuthService

TRANSACTION_TYPES = ("Cash In", "Cash Out")
PAYMENT_TYPES = ("Cash", "Card", "Bank Transfer")
MAX_PENCE = 99_999_999_999_999


def parse_pence(value: str, *, allow_zero: bool = False) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", value.strip()):
        raise ValueError("Enter a valid amount in pounds with up to two decimal places.")
    pence = int(Decimal(value.strip()) * 100)
    if pence > MAX_PENCE or (pence == 0 and not allow_zero):
        raise ValueError("Enter an amount within the permitted range.")
    return pence


def pounds(pence: int) -> Decimal:
    return Decimal(pence).scaleb(-2)


def calculate_transaction(kind: str, amount: str) -> tuple[int, int, int]:
    """Retain the original coursework assumption: cash out 20%, cash in 0%."""
    if kind not in TRANSACTION_TYPES:
        raise ValueError("Select a transaction type.")
    net = parse_pence(amount)
    vat = int((Decimal(net) * Decimal("0.20")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if kind == "Cash Out" else 0
    return net, vat, net + vat


@dataclass(frozen=True)
class CashRecord:
    log_id: int
    day: str
    kind: str
    amount: str
    vat: str
    total: str
    payment_type: str
    reference: str
    legacy: bool


def display_amount(pence, legacy) -> str:
    if pence is not None:
        return f"£{pounds(pence):,.2f}"
    # Do not silently convert or overwrite historical REAL values.
    try:
        return f"£{Decimal(str(legacy)):,.2f}"
    except (ValueError, ArithmeticError):
        return str(legacy)


class FinanceService:
    def __init__(self, connection: sqlite3.Connection, auth: AuthService):
        if auth.connection is not connection:
            raise ValueError("Finance and authentication must share a connection.")
        self.connection = connection
        self.auth = auth

    def add_transaction(self, kind: str, amount: str, payment_type: str, reference: str = "") -> int:
        self.auth.require_roles("owner")
        net, vat, total = calculate_transaction(kind, amount)
        if payment_type not in PAYMENT_TYPES:
            raise ValueError("Select a payment method.")
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles("owner")
            cursor = self.connection.execute("""
                INSERT INTO cash_log (transactionDate, transactionType, amount, vatAmount,
                    totalAmount, paymentType, paymentReference, amountPence, vatPence, totalPence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (date.today().isoformat(), kind, float(pounds(net)), float(pounds(vat)),
                  float(pounds(total)), payment_type, reference.strip(), net, vat, total))
        return cursor.lastrowid

    def list_transactions(self) -> list[CashRecord]:
        self.auth.require_roles("owner")
        rows = self.connection.execute("""
            SELECT logID, transactionDate, transactionType, amount, vatAmount, totalAmount,
                   paymentType, paymentReference, amountPence, vatPence, totalPence
            FROM cash_log ORDER BY transactionDate DESC, logID DESC
        """)
        return [CashRecord(r[0], r[1], r[2], display_amount(r[8], r[3]),
                           display_amount(r[9], r[4]), display_amount(r[10], r[5]),
                           r[6], r[7] or "", any(v is None for v in r[8:11])) for r in rows]
