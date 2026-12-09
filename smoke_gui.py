"""Optional local GUI smoke check. Uses a temporary DB; requires a desktop."""
from pathlib import Path
from tempfile import TemporaryDirectory

import customtkinter as ctk

from database import connect_database
import ui


def main():
    with TemporaryDirectory() as directory:
        connection = connect_database(Path(directory) / "smoke.db")
        root = None
        try:
            ctk.set_appearance_mode("dark")
            root = ctk.CTk()
            root.geometry("1000x720")
            errors = []
            root.report_callback_exception = lambda typ, value, tb: errors.append(value)
            ui.initialise(root, connection)
            root.update()
            assert "Create owner account" in root.title()
            owner = ui.auth.register("Smoke Owner", "Example123!")
            ui.login()
            root.update()
            assert "Welcome back" in root.title()
            ui.auth.login(str(owner.user_id), "Example123!")
            ui.show_dashboard()
            root.update()
            assert "Workspace" in root.title()
            ui.logout()
            root.update()
            assert "Welcome back" in root.title()
            if errors:
                raise RuntimeError("GUI callback failed") from errors[0]
            print("GUI smoke check passed: registration, login, dashboard, logout.")
        finally:
            try:
                if root is not None:
                    root.destroy()
            finally:
                connection.close()


if __name__ == "__main__":
    main()
