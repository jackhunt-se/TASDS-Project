import sqlite3
import unittest
from pathlib import Path

from auth import AuthService, hash_password, verify_password

PASSWORD = "Example123!"
SCHEMA = Path(__file__).resolve().parents[1] / "schema.sql"


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA.read_text(encoding="utf-8"))
        self.auth = AuthService(self.db)

    def register(self, name):
        self.auth.logout()
        return self.auth.register(name, PASSWORD)

    def test_hashes_are_salted_and_verified(self):
        first, second = hash_password(PASSWORD), hash_password(PASSWORD)
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password(PASSWORD, first))
        self.assertFalse(verify_password("wrong", first))
        self.assertFalse(verify_password(PASSWORD, "malformed"))

    def test_first_account_owner_next_worker(self):
        owner = self.register("Owner")
        worker = self.register("Worker")
        self.assertEqual(owner.role, "owner")
        self.assertEqual(worker.role, "worker")
        self.assertEqual(self.auth.current_user, worker)
        stored = self.db.execute("SELECT userPassword FROM users WHERE userID=?", (owner.user_id,)).fetchone()[0]
        self.assertNotEqual(stored, PASSWORD)

    def test_login_and_logout(self):
        owner = self.register("Owner")
        self.assertIsNone(self.auth.login(str(owner.user_id), "bad"))
        self.assertIsNone(self.auth.current_user)
        self.assertIsNone(self.auth.login("999999999999999999999999999", PASSWORD))
        self.assertEqual(self.auth.login(str(owner.user_id), PASSWORD), owner)
        self.auth.logout()
        with self.assertRaises(PermissionError):
            self.auth.require_roles("owner")

    def test_registration_validation(self):
        with self.assertRaises(ValueError):
            self.auth.register(" ", PASSWORD)
        with self.assertRaises(ValueError):
            self.auth.register("Test", "weak")
        self.assertFalse(self.auth.has_users())

    def test_id_generation_after_deletion(self):
        self.register("Owner")
        worker = self.register("Worker")
        other = self.register("Other")
        with self.db:
            self.db.execute("DELETE FROM users WHERE userID=?", (worker.user_id,))
        new = self.register("New")
        self.assertGreater(new.user_id, other.user_id)

    def test_only_owner_can_promote_exact_worker(self):
        owner = self.register("Owner")
        worker = self.register("Same Name")
        other = self.register("Same Name")
        with self.assertRaises(PermissionError):
            self.auth.promote_worker(worker.user_id)
        with self.assertRaises(PermissionError):
            self.auth.list_workers()
        self.auth.login(str(owner.user_id), PASSWORD)
        self.assertEqual(len(self.auth.list_workers()), 2)
        self.auth.promote_worker(worker.user_id)
        self.assertEqual([u.user_id for u in self.auth.list_workers()], [other.user_id])
        with self.assertRaises(ValueError):
            self.auth.promote_worker(owner.user_id)
        promoted = self.auth.login(str(worker.user_id), PASSWORD)
        self.assertEqual(promoted.role, "admin")
        with self.assertRaises(PermissionError):
            self.auth.promote_worker(other.user_id)

    def test_migration_preserves_credentials_and_is_idempotent(self):
        with self.db:
            self.db.execute("INSERT INTO users VALUES (42, 'Legacy', ?, 'owner')", (PASSWORD,))
        self.assertEqual(self.auth.migrate_legacy_passwords(), 1)
        self.assertEqual(self.auth.migrate_legacy_passwords(), 0)
        self.assertEqual(self.auth.login("42", PASSWORD).role, "owner")
        stored = self.db.execute("SELECT userPassword FROM users WHERE userID=42").fetchone()[0]
        self.assertNotEqual(stored, PASSWORD)

    def test_permissions_recheck_database_role(self):
        owner = self.register("Owner")
        with self.db:
            self.db.execute("UPDATE users SET accessLevel='worker' WHERE userID=?", (owner.user_id,))
        with self.assertRaises(PermissionError):
            self.auth.require_roles("owner")
        self.assertEqual(self.auth.require_roles("worker").role, "worker")


if __name__ == "__main__":
    unittest.main()
