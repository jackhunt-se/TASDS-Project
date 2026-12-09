"""Shared inventory business logic for materials and parts, without GUI dependencies."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
import sqlite3

from auth import AuthService, ROLES

MANAGERS = ("owner", "admin")
MAX_INTEGER = 2**63 - 1


class ItemKind(Enum):
    MATERIAL = ("Material", "materials", "materialID", "materialName", "materialDescription", "materials_log")
    PART = ("Part", "parts", "partID", "partName", "partDescription", "parts_log")

    @property
    def label(self) -> str:
        return self.value[0]


@dataclass(frozen=True)
class StockItem:
    item_id: int
    name: str
    description: str
    quantity: int
    unit_price: float


@dataclass(frozen=True)
class StockChange:
    log_id: str
    item_type: str
    name: str
    change: int
    change_date: str


def parse_quantity(value: str, *, minimum: int = 0) -> int:
    try:
        quantity = int(value.strip())
    except (ValueError, AttributeError):
        raise ValueError("Enter a whole number for quantity.") from None
    if not minimum <= quantity <= MAX_INTEGER:
        raise ValueError(f"Quantity must be between {minimum} and {MAX_INTEGER}.")
    return quantity


def parse_price(value: str) -> float:
    try:
        price = Decimal(value.strip())
        if not price.is_finite() or price < 0 or price > Decimal("999999999999.99"):
            raise ValueError
        if price != price.quantize(Decimal("0.01")):
            raise ValueError
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Enter a non-negative unit price with at most two decimal places (maximum 999999999999.99).") from None
    return float(price)


def parse_date(value: str) -> str:
    try:
        parsed = date.fromisoformat(value.strip())
        if parsed.isoformat() != value.strip():
            raise ValueError
        return parsed.isoformat()
    except (ValueError, AttributeError):
        raise ValueError("Enter a valid date in YYYY-MM-DD format.") from None


def _columns(kind: ItemKind) -> tuple[str, ...]:
    # SQL identifiers come exclusively from a fixed enum, never from user text.
    if not isinstance(kind, ItemKind):
        raise ValueError("Unknown inventory type.")
    return kind.value[1:]


class InventoryService:
    def __init__(self, connection: sqlite3.Connection, auth: AuthService):
        if auth.connection is not connection:
            raise ValueError("Inventory and authentication must share a database connection.")
        self.connection = connection
        self.auth = auth

    def list_items(self, kind: ItemKind) -> list[StockItem]:
        self.auth.require_roles(*ROLES)
        table, id_col, name_col, desc_col, _ = _columns(kind)
        rows = self.connection.execute(
            f"SELECT {id_col}, {name_col}, COALESCE({desc_col}, ''), quantity, unitPrice "
            f"FROM {table} ORDER BY {name_col} COLLATE NOCASE, {id_col}"
        )
        return [StockItem(*row) for row in rows]

    def add_item(self, kind: ItemKind, name: str, description: str,
                 quantity: str, unit_price: str) -> int:
        self.auth.require_roles(*MANAGERS)
        table, _, name_col, desc_col, _ = _columns(kind)
        name = name.strip()
        if not name:
            raise ValueError("Enter an item name.")
        amount = parse_quantity(quantity)
        price = parse_price(unit_price)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*MANAGERS)
            cursor = self.connection.execute(
                f"INSERT INTO {table} ({name_col}, {desc_col}, quantity, unitPrice) VALUES (?, ?, ?, ?)",
                (name, description.strip(), amount, price),
            )
            return cursor.lastrowid

    def adjust_stock(self, kind: ItemKind, item_id: int, direction: str,
                     quantity: str, change_date: str) -> int:
        self.auth.require_roles(*MANAGERS)
        table, id_col, _, _, log_table = _columns(kind)
        if type(item_id) is not int or not 0 < item_id <= MAX_INTEGER:
            raise ValueError("Select an existing item.")
        if direction not in ("Increase", "Decrease"):
            raise ValueError("Select Increase or Decrease.")
        amount = parse_quantity(quantity, minimum=1)
        change = amount if direction == "Increase" else -amount
        day = parse_date(change_date)
        # The write lock covers the read, validation, adjustment and audit insert.
        # The context manager rolls back both writes if either fails.
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.auth.require_roles(*MANAGERS)
            row = self.connection.execute(
                f"SELECT quantity FROM {table} WHERE {id_col} = ?", (item_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Selected item no longer exists.")
            updated = row[0] + change
            if not 0 <= updated <= MAX_INTEGER:
                raise ValueError("Stock cannot be negative or exceed the supported quantity.")
            self.connection.execute(
                f"UPDATE {table} SET quantity = ? WHERE {id_col} = ?", (updated, item_id)
            )
            self.connection.execute(
                f"INSERT INTO {log_table} ({id_col}, change, changeDate) VALUES (?, ?, ?)",
                (item_id, change, day),
            )
        return updated

    def list_changes(self) -> list[StockChange]:
        self.auth.require_roles(*MANAGERS)
        rows = self.connection.execute("""
            SELECT 'M-' || l.logID, 'Material', m.materialName, l.change, l.changeDate
            FROM materials_log l JOIN materials m ON l.materialID = m.materialID
            UNION ALL
            SELECT 'P-' || l.logID, 'Part', p.partName, l.change, l.changeDate
            FROM parts_log l JOIN parts p ON l.partID = p.partID
            ORDER BY 5 DESC, 1 DESC
        """)
        return [StockChange(*row) for row in rows]
