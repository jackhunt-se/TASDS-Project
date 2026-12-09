"""Inventory tests against the unchanged project schema, never a real database."""
import sqlite3
from pathlib import Path
import unittest

from auth import AuthService, User
from inventory import InventoryService, ItemKind, MAX_INTEGER

SCHEMA = Path(__file__).resolve().parents[1] / "schema.sql"
MATERIAL = ItemKind.MATERIAL
PART = ItemKind.PART


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        self.auth = AuthService(self.conn)
        # Auth itself is covered by test_auth. Seed users to isolate inventory tests.
        for user_id, role in enumerate(("owner", "admin", "worker"), 1):
            self.conn.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (user_id, role, "unused", role))
        self.conn.commit()
        self.auth.current_user = User(1, "owner", "owner")
        self.inventory = InventoryService(self.conn, self.auth)

    def add(self, kind=MATERIAL, name="Cable", quantity="10", price="1.25"):
        return self.inventory.add_item(kind, name, "Example description", quantity, price)

    def adjust(self, kind, item_id, direction="Decrease", quantity="2", day="2026-12-09"):
        return self.inventory.adjust_stock(kind, item_id, direction, quantity, day)

    def test_add_both_item_types(self):
        for kind in (MATERIAL, PART):
            item_id = self.add(kind)
            item, = self.inventory.list_items(kind)
            self.assertEqual((item.item_id, item.name, item.quantity, item.unit_price, item.description),
                             (item_id, "Cable", 10, 1.25, "Example description"))
        self.assertEqual(self.inventory.list_changes(), [])

    def test_increase_decrease_and_audit(self):
        for kind in (MATERIAL, PART):
            item_id = self.add(kind)
            self.assertEqual(self.adjust(kind, item_id, "Increase", "5"), 15)
            self.assertEqual(self.adjust(kind, item_id), 13)
            self.assertEqual(self.inventory.list_items(kind)[0].quantity, 13)
        changes = self.inventory.list_changes()
        self.assertEqual(len(changes), 4)
        self.assertEqual({(c.item_type, c.change) for c in changes},
                         {("Material", 5), ("Material", -2), ("Part", 5), ("Part", -2)})

    def test_negative_stock_rejected_but_zero_allowed(self):
        for kind in (MATERIAL, PART):
            item_id = self.add(kind)
            with self.assertRaises(ValueError):
                self.adjust(kind, item_id, quantity="11")
            self.assertEqual(self.inventory.list_items(kind)[0].quantity, 10)
            self.assertEqual(self.adjust(kind, item_id, quantity="10"), 0)
        self.assertEqual(len(self.inventory.list_changes()), 2)

    def test_invalid_add_inputs(self):
        for kwargs in ({"name":"  "}, {"quantity":"-1"}, {"quantity":"1.5"}, {"quantity":"bad"},
                       {"price":"-1"}, {"price":"NaN"}, {"price":"Infinity"}, {"price":"1.001"},
                       {"price":"1e999"}, {"quantity":str(MAX_INTEGER+1)}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.add(**kwargs)
        self.assertEqual(self.inventory.list_items(MATERIAL), [])

    def test_invalid_adjustments(self):
        item_id = self.add()
        for kwargs in ({"direction":"invalid"}, {"quantity":"0"}, {"quantity":"-2"},
                       {"quantity":"1.2"}, {"day":"2026-02-30"}, {"day":"20261209"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.adjust(MATERIAL, item_id, **kwargs)
        self.assertEqual(self.inventory.list_items(MATERIAL)[0].quantity, 10)
        self.assertEqual(self.inventory.list_changes(), [])

    def test_missing_and_invalid_ids(self):
        for item_id in (0, -1, 999, "1", MAX_INTEGER+1):
            with self.subTest(item_id=item_id), self.assertRaises(ValueError):
                self.adjust(MATERIAL, item_id)
        self.assertEqual(self.inventory.list_changes(), [])

    def test_rollback_if_log_insert_fails(self):
        for kind, table in ((MATERIAL, "materials_log"), (PART, "parts_log")):
            item_id = self.add(kind)
            self.conn.execute(f"CREATE TRIGGER reject_{table} BEFORE INSERT ON {table} "
                              "BEGIN SELECT RAISE(ABORT, 'simulated log failure'); END;")
            with self.assertRaises(sqlite3.IntegrityError):
                self.adjust(kind, item_id)
            self.assertEqual(self.inventory.list_items(kind)[0].quantity, 10)
        self.assertEqual(self.inventory.list_changes(), [])

    def test_permissions_worker_read_only(self):
        item_id = self.add()
        self.auth.current_user = User(3, "worker", "worker")
        self.assertEqual(len(self.inventory.list_items(MATERIAL)), 1)
        for action in (lambda: self.add(PART), lambda: self.adjust(MATERIAL, item_id), self.inventory.list_changes):
            with self.assertRaises(PermissionError):
                action()

    def test_admin_can_manage(self):
        self.auth.current_user = User(2, "admin", "admin")
        item_id = self.add(PART)
        self.assertEqual(self.adjust(PART, item_id), 8)
        self.assertEqual(len(self.inventory.list_changes()), 1)

    def test_logout_and_role_changes_enforced(self):
        item_id = self.add()
        self.conn.execute("UPDATE users SET accessLevel='worker' WHERE userID=1")
        self.conn.commit()
        with self.assertRaises(PermissionError):
            self.adjust(MATERIAL, item_id)
        self.auth.logout()
        with self.assertRaises(PermissionError):
            self.inventory.list_items(MATERIAL)

    def test_duplicate_names_use_ids_and_parameters(self):
        first = self.add(name="Cable's (ID: 99)")
        second = self.add(name="Cable's (ID: 99)")
        self.adjust(MATERIAL, second)
        quantities = {i.item_id:i.quantity for i in self.inventory.list_items(MATERIAL)}
        self.assertEqual(quantities, {first:10, second:8})
        with self.assertRaises(ValueError):
            self.inventory.list_items("materials; DROP TABLE users")

    def test_existing_data_and_logs_are_preserved(self):
        self.conn.execute("INSERT INTO materials VALUES (42, 'Legacy', NULL, 7, 2.5)")
        self.conn.execute("INSERT INTO materials_log VALUES (20, 42, -1, '2025-01-01')")
        self.conn.commit()
        self.assertEqual(self.inventory.list_items(MATERIAL)[0].description, "")
        self.assertEqual(self.adjust(MATERIAL, 42), 5)
        self.assertEqual([c.log_id for c in self.inventory.list_changes()], ["M-21", "M-20"])

    def test_quantity_overflow_prevented(self):
        item_id = self.add(quantity=str(MAX_INTEGER))
        with self.assertRaises(ValueError):
            self.adjust(MATERIAL, item_id, "Increase", "1")
        self.assertEqual(self.inventory.list_items(MATERIAL)[0].quantity, MAX_INTEGER)
        self.assertEqual(self.inventory.list_changes(), [])


if __name__ == "__main__":
    unittest.main()
