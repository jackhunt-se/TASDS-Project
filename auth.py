"""Authentication and session management, independent of the GUI."""
from dataclasses import dataclass
import hashlib
import hmac
import re
import secrets
import sqlite3

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
ROLES = ("owner", "admin", "worker")
PASSWORD_PATTERN = re.compile(r"(?=.*[A-Z])(?=.*[a-z])(?=.*\d)(?=.*[@$!%*?&])[A-Za-z\d@$!%*?&]{8,}")


@dataclass(frozen=True)
class User:
    user_id: int
    name: str
    role: str


def hash_password(password: str) -> str:
    """Store a versioned, salted password hash, never the password itself."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Recalculate the stored hash and compare in constant time."""
    try:
        algorithm, rounds, salt, digest = stored.split("$")
        count = int(rounds)
        if algorithm != ALGORITHM or not 600_000 <= count <= 2_000_000:
            return False
        salt_bytes, expected = bytes.fromhex(salt), bytes.fromhex(digest)
        if len(salt_bytes) != 16 or len(expected) != 32:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt_bytes, count)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, AttributeError):
        return False


class AuthService:
    """Own the signed-in user and enforce account-management permissions."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection
        self.current_user: User | None = None

    def migrate_legacy_passwords(self) -> int:
        """Upgrade Stage 1 plaintext values in a single transaction."""
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            rows = self.connection.execute("SELECT userID, userPassword FROM users").fetchall()
            migrated = 0
            for user_id, password in rows:
                if password.startswith(ALGORITHM + "$"):
                    continue
                self.connection.execute(
                    "UPDATE users SET userPassword = ? WHERE userID = ?",
                    (hash_password(password), user_id),
                )
                migrated += 1
        return migrated

    def has_users(self) -> bool:
        return self.connection.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None

    def register(self, name: str, password: str) -> User:
        """First account is owner; every subsequent self-signup is worker."""
        if self.current_user is not None:
            raise PermissionError("Log out before creating an account.")
        name = name.strip().title()
        if not name:
            raise ValueError("Enter your name.")
        if not PASSWORD_PATTERN.fullmatch(password):
            raise ValueError("Use at least 8 characters, with uppercase, lowercase, a number and one of @$!%*?&.")
        stored = hash_password(password)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            role = "worker" if self.has_users() else "owner"
            cursor = self.connection.execute(
                "INSERT INTO users (userName, userPassword, accessLevel) VALUES (?, ?, ?)",
                (name, stored, role),
            )
            user = User(cursor.lastrowid, name, role)
        self.current_user = user
        return user

    def login(self, user_id: str, password: str) -> User | None:
        self.logout()
        try:
            identifier = int(user_id)
            if not 0 < identifier <= 2**63 - 1:
                return None
        except (ValueError, TypeError):
            return None
        row = self.connection.execute(
            "SELECT userID, userName, userPassword, accessLevel FROM users WHERE userID = ?",
            (identifier,),
        ).fetchone()
        if row and row[3] in ROLES and verify_password(password, row[2]):
            self.current_user = User(row[0], row[1], row[3])
        return self.current_user

    def logout(self) -> None:
        self.current_user = None

    def require_roles(self, *roles: str) -> User:
        """Reject unauthenticated users and roles not permitted for an action."""
        user = self.current_user
        if user is None:
            raise PermissionError("Please log in first.")
        row = self.connection.execute(
            "SELECT userName, accessLevel FROM users WHERE userID = ?", (user.user_id,)
        ).fetchone()
        if row is None or row[1] not in ROLES:
            self.logout()
            raise PermissionError("Your account is no longer available.")
        self.current_user = User(user.user_id, row[0], row[1])
        if row[1] not in roles:
            raise PermissionError("Your account does not have permission for this action.")
        return self.current_user

    def list_workers(self) -> list[User]:
        self.require_roles("owner")
        return [User(*row) for row in self.connection.execute(
            "SELECT userID, userName, accessLevel FROM users WHERE accessLevel = 'worker' ORDER BY userName, userID"
        )]

    def promote_worker(self, user_id: int) -> None:
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            self.require_roles("owner")
            cursor = self.connection.execute(
                "UPDATE users SET accessLevel = 'admin' WHERE userID = ? AND accessLevel = 'worker'",
                (user_id,),
            )
            if cursor.rowcount != 1:
                raise ValueError("Select an existing worker account.")
