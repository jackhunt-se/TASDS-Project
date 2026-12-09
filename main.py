"""Application entry point. Run this file to launch TASDS."""
import argparse

import customtkinter as ctk

from database import DATABASE_PATH, connect_database
from demo_data import DEMO_PATH
import ui


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch TASDS Digital System")
    parser.add_argument("--demo", action="store_true", help="Open the separate fictional demo database")
    args = parser.parse_args()
    if args.demo and not DEMO_PATH.is_file():
        parser.error("Create demo data first with python demo_data.py")
    connection = connect_database(DEMO_PATH if args.demo else DATABASE_PATH)
    try:
        ctk.set_appearance_mode("dark")
        root = ctk.CTk()
        root.attributes("-fullscreen", True)
        root.resizable(True, True)
        ui.initialise(root, connection)
        if args.demo:
            print("DEMO MODE: fictional data only.")
        root.mainloop()
    finally:
        connection.close()


if __name__ == "__main__":
    main()
