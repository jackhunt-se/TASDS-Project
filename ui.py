"""Existing screens and callbacks, retained for incremental refactoring.

Feature callbacks delegate to dedicated services and views.
"""
from functools import wraps
import sqlite3
from tkinter import TclError, messagebox

import customtkinter as ctk

from auth import AuthService, ROLES
from dashboard import render_dashboard
from dashboard_stats import load_stats
from components import auth_panel, entry, button, combo, popup, FONT, MUTED
from inventory import InventoryService, ItemKind
from inventory_ui import InventoryView
from fleet import FleetService
from fleet_ui import FleetView
from scheduling import SchedulingService
from scheduling_ui import SchedulingView
from jobs import JobService
from finance import FinanceService
from business_ui import BusinessView

root: ctk.CTk
conn: sqlite3.Connection
auth: AuthService


def initialise(window: ctk.CTk, connection: sqlite3.Connection) -> None:
    """Attach the existing screens to the root window and database."""
    global root, conn, auth
    root = window
    root.minsize(800, 540)
    conn = connection
    auth = AuthService(connection)
    auth.migrate_legacy_passwords()
    root.bind("<Escape>", exit_system)
    root.bind("<F11>", toggle_fullscreen)
    root.protocol("WM_DELETE_WINDOW", exit_system)
    if not auth.has_users():
        new_user(forceOwner=True)
    else:
        login()


def exit_system(event=None):
    """Close the GUI; main.py handles closing the database connection."""
    root.destroy()


def toggle_fullscreen(event=None):
    """Toggle fullscreen (maximise on Windows when leaving fullscreen)."""
    if root.attributes("-fullscreen"):
        root.attributes("-fullscreen", False)
        try:
            root.state("zoomed")
        except TclError:
            pass
    else:
        root.attributes("-fullscreen", True)


def open_centered_window(window, default_width=500, default_height=400):
    """Centre a popup without overwriting its requested dimensions."""
    window.update_idletasks()
    width = window.winfo_width()
    height = window.winfo_height()
    if width <= 1 or height <= 1:
        width, height = default_width, default_height
    x = max(0, (root.winfo_screenwidth() - width) // 2)
    y = max(0, (root.winfo_screenheight() - height) // 2)
    window.geometry(f"{width}x{height}+{x}+{y}")


def requires_roles(*roles):
    """Display permission failures at the GUI boundary."""
    def decorate(function):
        @wraps(function)
        def guarded(*args, **kwargs):
            try:
                auth.require_roles(*roles)
            except PermissionError as error:
                messagebox.showerror("Access denied", str(error))
                return None
            return function(*args, **kwargs)
        return guarded
    return decorate


def show_dashboard():
    """Refresh the session and render one shared, role-aware dashboard."""
    try:
        user = auth.require_roles(*ROLES)
    except PermissionError:
        login()
        return

    callbacks = {
        "input_shift_ui": input_shift_ui,
        "view_timetable_ui": view_timetable_ui,
        "add_job_ui": add_job_ui,
        "view_jobs_ui": view_jobs_ui,
        "add_material_ui": add_material_ui,
        "update_materials_stock_ui": update_materials_stock_ui,
        "view_materials_stock_ui": view_materials_stock_ui,
        "add_part_ui": add_part_ui,
        "update_parts_stock_ui": update_parts_stock_ui,
        "view_parts_stock_ui": view_parts_stock_ui,
        "view_stock_change_log": view_stock_change_log,
        "view_engineers_ui": view_engineers_ui,
        "add_van_ui": add_van_ui,
        "update_van_mileage_ui": update_van_mileage_ui,
        "assign_van_to_engineer_ui": assign_van_to_engineer_ui,
        "assign_admin_privileges": assign_admin_privileges,
        "add_engineer_ui": add_engineer_ui,
        "add_cash_log": add_cash_log,
        "view_cash_log": view_cash_log,
    }
    render_dashboard(root, user, callbacks, logout, exit_system,
                     stats_loader=lambda: load_stats(conn, auth))


def login():
    auth.logout()
    if not auth.has_users():
        new_user(forceOwner=True)
        return
    panel = auth_panel(root, "Welcome back", "Sign in with your assigned user ID and password.")
    user_id = entry(panel, "User ID")
    password = entry(panel, "Password", secret=True)
    def submit(event=None):
        validate_login(user_id.get(), password.get())
    button(panel, "Sign in", submit).pack(fill="x", padx=18, pady=(4, 12))
    button(panel, "Create worker account", lambda: new_user(forceOwner=False), secondary=True).pack(
        fill="x", padx=18, pady=(0, 22))
    user_id.bind("<Return>", lambda event: password.focus_set())
    password.bind("<Return>", submit)
    user_id.focus_set()


def validate_login(user_ID, user_password):
    user = auth.login(user_ID, user_password)
    if user is None:
        messagebox.showerror("Login Failed", "Invalid user ID or password.")
        return
    messagebox.showinfo("Login Successful", f"Welcome, {user.name}!")
    show_dashboard()


def logout():
    auth.logout()
    login()


def new_user(forceOwner):
    """The service, not the form, assigns the account role."""
    auth.logout()
    forceOwner = not auth.has_users()
    panel = auth_panel(root, "Create owner account" if forceOwner else "Create worker account",
                       "Set up your first account to get started." if forceOwner else "Register a new worker account.")
    name = entry(panel, "Full name")
    password = entry(panel, "Password", secret=True)
    ctk.CTkLabel(panel, text="At least 8 characters, including uppercase, lowercase, a number and one of @$!%*?&.",
                 font=(FONT, 12), text_color=MUTED, wraplength=360, justify="left").pack(anchor="w", padx=18, pady=(0, 10))
    def submit(event=None):
        try:
            user = auth.register(name.get(), password.get())
        except (ValueError, PermissionError) as error:
            messagebox.showerror("Sign Up Failed", str(error), parent=root)
            return
        except sqlite3.Error:
            messagebox.showerror("Sign Up Failed", "Unable to save the account.", parent=root)
            return
        messagebox.showinfo("Success", f"User created successfully! Your User ID is: {user.user_id}", parent=root)
        show_dashboard()
    button(panel, "Create account", submit).pack(fill="x", padx=18, pady=(4, 12 if not forceOwner else 22))
    if not forceOwner:
        button(panel, "Back to sign in", login, secondary=True).pack(fill="x", padx=18, pady=(0, 22))
    name.bind("<Return>", lambda event: password.focus_set())
    password.bind("<Return>", submit)
    name.focus_set()


@requires_roles("owner")
def assign_admin_privileges():
    """Promote exactly one worker account, identified by its unique ID."""
    workers = auth.list_workers()
    if not workers:
        messagebox.showerror("No Workers Available", "There are no worker accounts available to promote.")
        return
    choices = {f"{worker.name} (ID: {worker.user_id})": worker.user_id for worker in workers}

    def update_admin_status():
        selected_id = choices.get(user_var.get())
        if selected_id is None:
            messagebox.showerror("Error", "Please select a worker to promote.")
            return
        try:
            auth.promote_worker(selected_id)
        except (PermissionError, ValueError) as error:
            messagebox.showerror("Error", str(error))
            return
        except sqlite3.Error:
            messagebox.showerror("Error", "Unable to update the account.")
            return
        messagebox.showinfo("Success", "User successfully promoted to admin!")
        admin_window.destroy()

    admin_window, frame = popup(root, open_centered_window, "Promote to Admin", 460, 340)
    user_var = ctk.StringVar(master=admin_window, value="Select worker")
    combo(frame, "Worker account", choices, variable=user_var, select_first=False)
    button(frame, "Promote to Admin", update_admin_status).pack(pady=12)
    button(frame, "Cancel", admin_window.destroy, secondary=True).pack(pady=(0, 12))


def fleet_view():
    return FleetView(root, FleetService(conn, auth), open_centered_window)


@requires_roles("owner")
def add_engineer_ui():
    fleet_view().add_engineer()


@requires_roles("owner", "admin")
def view_engineers_ui():
    fleet_view().view_engineers()


@requires_roles("owner", "admin")
def add_van_ui():
    fleet_view().add_van()


@requires_roles(*ROLES)
def update_van_mileage_ui():
    fleet_view().update_mileage()


@requires_roles("owner", "admin")
def assign_van_to_engineer_ui():
    fleet_view().assign_van()


@requires_roles("owner")
def view_engineers_with_vans_ui():
    fleet_view().view_engineers()


def scheduling_view():
    return SchedulingView(root, SchedulingService(conn, auth), open_centered_window)


@requires_roles("owner", "admin")
def input_shift_ui():
    scheduling_view().add_shift()


@requires_roles(*ROLES)
def view_timetable_ui():
    scheduling_view().view_week()


def business_view():
    return BusinessView(root, JobService(conn, auth), FinanceService(conn, auth), open_centered_window)


@requires_roles("owner")
def view_cash_log():
    business_view().view_cash_log()


@requires_roles("owner")
def add_cash_log():
    business_view().add_cash_log()


def inventory_view():
    return InventoryView(root, InventoryService(conn, auth), open_centered_window)


@requires_roles("owner", "admin")
def add_material_ui():
    inventory_view().add(ItemKind.MATERIAL)


@requires_roles("owner", "admin")
def update_materials_stock_ui():
    inventory_view().adjust(ItemKind.MATERIAL)


@requires_roles(*ROLES)
def view_materials_stock_ui():
    inventory_view().view(ItemKind.MATERIAL)


@requires_roles("owner", "admin")
def add_part_ui():
    inventory_view().add(ItemKind.PART)


@requires_roles("owner", "admin")
def update_parts_stock_ui():
    inventory_view().adjust(ItemKind.PART)


@requires_roles(*ROLES)
def view_parts_stock_ui():
    inventory_view().view(ItemKind.PART)


@requires_roles("owner", "admin")
def view_stock_change_log():
    inventory_view().changes()


@requires_roles("owner", "admin")
def add_job_ui():
    business_view().add_job()


@requires_roles(*ROLES)
def view_jobs_ui():
    business_view().view_jobs()
