"""Role-aware dashboard configuration and a single reusable menu renderer."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from auth import ROLES, User

ALL_ROLES = frozenset(ROLES)
MANAGERS = frozenset({"owner", "admin"})
OWNER_ONLY = frozenset({"owner"})


@dataclass(frozen=True)
class MenuAction:
    label: str
    callback: str
    roles: frozenset[str]


@dataclass(frozen=True)
class MenuSection:
    title: str
    actions: tuple[MenuAction, ...]


# Display order and visibility are defined once, rather than in three menus.
# Actual permission checks remain in the guarded callbacks in ui.py.
MENU_SECTIONS = (
    MenuSection("Shifts & Jobs", (
        MenuAction("Add Shift", "input_shift_ui", MANAGERS),
        MenuAction("View Timetable", "view_timetable_ui", ALL_ROLES),
        MenuAction("Add Job", "add_job_ui", MANAGERS),
        MenuAction("View Jobs", "view_jobs_ui", ALL_ROLES),
    )),
    MenuSection("Inventory & Materials", (
        MenuAction("Add Material", "add_material_ui", MANAGERS),
        MenuAction("Update Material Stock", "update_materials_stock_ui", MANAGERS),
        MenuAction("View Materials", "view_materials_stock_ui", ALL_ROLES),
        MenuAction("Add Part", "add_part_ui", MANAGERS),
        MenuAction("Update Part Stock", "update_parts_stock_ui", MANAGERS),
        MenuAction("View Parts", "view_parts_stock_ui", ALL_ROLES),
        MenuAction("View Stock Changes", "view_stock_change_log", MANAGERS),
    )),
    MenuSection("Engineers & Vans", (
        MenuAction("View Engineers", "view_engineers_ui", MANAGERS),
        MenuAction("Add Van", "add_van_ui", MANAGERS),
        MenuAction("Update Van Mileage", "update_van_mileage_ui", ALL_ROLES),
        MenuAction("Assign Van to Engineer", "assign_van_to_engineer_ui", MANAGERS),
    )),
    MenuSection("Owner Options", (
        MenuAction("Assign Admin", "assign_admin_privileges", OWNER_ONLY),
        MenuAction("Add Engineer", "add_engineer_ui", OWNER_ONLY),
        MenuAction("Add Cash Log", "add_cash_log", OWNER_ONLY),
        MenuAction("View Cash Logs", "view_cash_log", OWNER_ONLY),
    )),
)


def sections_for_role(role: str) -> tuple[MenuSection, ...]:
    """Return visible sections, retaining the order of the original menus."""
    if role not in ROLES:
        raise ValueError(f"Unknown account role: {role}")
    sections = []
    for section in MENU_SECTIONS:
        actions = tuple(action for action in section.actions if role in action.roles)
        if actions:
            sections.append(MenuSection(section.title, actions))
    return tuple(sections)


def column_count(width: int, sections: int) -> int:
    """Choose a column count for the available dashboard width."""
    return max(1, min(sections, 4, (width - 48) // 280))


SECTION_DESCRIPTIONS = {
    "Shifts & Jobs": "Plan work, organise shifts and track job progress.",
    "Inventory & Materials": "Manage materials, parts and stock movement.",
    "Engineers & Vans": "Manage engineer records and the vehicle fleet.",
    "Owner Options": "Account administration and financial records.",
}


def render_dashboard(
    root, user: User, callbacks: Mapping[str, Callable[[], None]],
    logout: Callable[[], None], exit_system: Callable[[], None], *, stats_loader=None,
) -> None:
    """Render the role-aware workspace with persistent section navigation."""
    import sqlite3
    import customtkinter as ctk
    from components import (FONT, ACCENT, HOVER, BACKGROUND, PANEL, SURFACE,
                            BORDER, TEXT, MUTED, button)

    sections = sections_for_role(user.role)
    for section in sections:
        for action in section.actions:
            if not callable(callbacks.get(action.callback)):
                raise ValueError(f"Missing dashboard callback: {action.callback}")
    for widget in root.winfo_children():
        widget.destroy()
    root.title("TASDS | Workspace")
    root.configure(fg_color=BACKGROUND)
    shell = ctk.CTkFrame(root, fg_color=BACKGROUND, corner_radius=0)
    shell.pack(fill="both", expand=True)
    sidebar = ctk.CTkFrame(shell, width=220, corner_radius=0, fg_color=PANEL)
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)
    ctk.CTkLabel(sidebar, text="TASDS", font=(FONT, 30, "bold"), text_color=TEXT).pack(anchor="w", padx=18, pady=(22, 0))
    ctk.CTkLabel(sidebar, text="DIGITAL SYSTEM", font=(FONT, 11, "bold"), text_color="#FF8093").pack(anchor="w", padx=18, pady=(0, 20))
    ctk.CTkLabel(sidebar, text="WORKSPACE", font=(FONT, 11, "bold"), text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 8))
    account = ctk.CTkFrame(sidebar, fg_color=SURFACE, corner_radius=10)
    account.pack(side="bottom", fill="x", padx=12, pady=12)
    ctk.CTkLabel(account, text=user.name, font=(FONT, 14, "bold"), text_color=TEXT,
                 wraplength=160).pack(anchor="w", padx=12, pady=(10, 0))
    ctk.CTkLabel(account, text=f"{user.role.title()} · ID {user.user_id}", font=(FONT, 12), text_color=MUTED).pack(anchor="w", padx=12)
    button(account, "Log out", logout, secondary=True).pack(fill="x", padx=8, pady=(10, 5))
    button(account, "Exit", exit_system, secondary=True).pack(fill="x", padx=8, pady=(0, 8))
    nav = ctk.CTkScrollableFrame(sidebar, fg_color="transparent", width=190)
    nav.pack(fill="both", expand=True, padx=4)
    main = ctk.CTkFrame(shell, fg_color="transparent")
    main.pack(side="left", fill="both", expand=True, padx=22, pady=18)
    top = ctk.CTkFrame(main, fg_color="transparent")
    top.pack(fill="x", pady=(0, 12))
    heading = ctk.CTkLabel(top, text="Overview", font=(FONT, 28, "bold"), text_color=TEXT)
    heading.pack(side="left")
    refresh = button(top, "Refresh", lambda: show_page(current_page), secondary=True, width=95)
    refresh.pack(side="right")
    content = ctk.CTkScrollableFrame(main, fg_color="transparent")
    content.pack(fill="both", expand=True)
    nav_buttons = {}
    current_page = "Overview"

    def show_page(page):
        nonlocal current_page
        current_page = page
        heading.configure(text=page)
        for title, widget in nav_buttons.items():
            widget.configure(fg_color=ACCENT if title == page else "transparent",
                             hover_color=HOVER if title == page else SURFACE)
        for child in content.winfo_children():
            child.destroy()
        if page == "Overview":
            ctk.CTkLabel(content, text=f"Welcome, {user.name}", font=(FONT, 20, "bold"),
                         text_color=TEXT, wraplength=480, justify="left").pack(anchor="w", pady=(0, 4))
            ctk.CTkLabel(content, text="Your business at a glance · select a workspace to get started.",
                         font=(FONT, 13), text_color=MUTED, wraplength=450, justify="left").pack(anchor="w", pady=(0, 14))
            stats = None
            error = False
            if stats_loader is not None:
                try:
                    stats = stats_loader()
                except (PermissionError, ValueError, sqlite3.Error):
                    error = True
            metrics = (("Open jobs", stats.open_jobs if stats else "—"),
                       ("Shifts this week", stats.shifts_this_week if stats else "—"),
                       ("Inventory records", stats.stock_items if stats else "—"))
            summary = ctk.CTkFrame(content, fg_color="transparent")
            summary.pack(fill="x", pady=(0, 12))
            for col, (label, value) in enumerate(metrics):
                summary.grid_columnconfigure(col, weight=1, uniform="metrics")
                tile = ctk.CTkFrame(summary, fg_color=PANEL, corner_radius=10, border_width=1, border_color=BORDER)
                tile.grid(row=0, column=col, padx=3, sticky="nsew")
                ctk.CTkLabel(tile, text=label, font=(FONT, 12), text_color=MUTED, wraplength=105).pack(padx=6, pady=(10, 2))
                ctk.CTkLabel(tile, text=str(value), font=(FONT, 28, "bold"), text_color=TEXT).pack(pady=(0, 10))
            if error:
                ctk.CTkLabel(content, text="Summary unavailable. Try Refresh.", text_color=MUTED).pack(anchor="w")
            for section in sections:
                card = ctk.CTkFrame(content, fg_color=PANEL, corner_radius=10, border_width=1, border_color=BORDER)
                card.pack(fill="x", pady=5)
                button(card, section.title + "  →", lambda title=section.title: show_page(title),
                       secondary=True, anchor="w").pack(fill="x", padx=10, pady=(10, 2))
                ctk.CTkLabel(card, text=SECTION_DESCRIPTIONS[section.title], text_color=MUTED,
                             font=(FONT, 12), wraplength=430, justify="left").pack(anchor="w", padx=16, pady=(2, 10))
        else:
            section = next(s for s in sections if s.title == page)
            ctk.CTkLabel(content, text=SECTION_DESCRIPTIONS[page], font=(FONT, 14), text_color=MUTED,
                         wraplength=450, justify="left").pack(anchor="w", pady=(0, 14))
            for action in section.actions:
                card = ctk.CTkFrame(content, fg_color=PANEL, corner_radius=10, border_width=1, border_color=BORDER)
                card.pack(fill="x", pady=5)
                button(card, action.label + "  →", callbacks[action.callback], secondary=True,
                       anchor="w", height=48).pack(fill="x", padx=8, pady=8)

    for title in ("Overview", *(s.title for s in sections)):
        widget = button(nav, title, lambda page=title: show_page(page), secondary=True,
                        anchor="w", font=(FONT, 13, "bold"), height=42)
        widget.pack(fill="x", padx=4, pady=3)
        nav_buttons[title] = widget
    show_page("Overview")
