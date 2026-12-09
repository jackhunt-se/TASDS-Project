"""Reusable CustomTkinter inventory forms and tables."""
from datetime import date
import sqlite3
from tkinter import messagebox

import customtkinter as ctk

from components import FONT, SURFACE, PANEL, TEXT, button, entry, combo, popup, scroll

from inventory import InventoryService, ItemKind



class InventoryView:
    def __init__(self, root, service: InventoryService, center):
        self.root = root
        self.service = service
        self.center = center

    def _window(self, title, width, height):
        return popup(self.root, self.center, title, width, height)

    def _button(self, parent, text, command):
        return button(parent, text, command)

    def _entry(self, parent, title, initial=""):
        return entry(parent, title, initial)

    def _combo(self, parent, title, values):
        return combo(parent, title, values)

    def _save(self, window, action, message):
        try:
            result = action()
        except (ValueError, PermissionError, sqlite3.Error) as error:
            messagebox.showerror("Unable to save", str(error), parent=window)
            return
        messagebox.showinfo("Success", message(result), parent=window)
        window.destroy()

    def _load(self, action):
        try:
            return action()
        except (ValueError, PermissionError, sqlite3.Error) as error:
            messagebox.showerror("Unable to load inventory", str(error), parent=self.root)
            return None

    def add(self, kind):
        window, frame = self._window(f"Add {kind.label}", 460, 520)
        form = ctk.CTkScrollableFrame(frame, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=8)
        name = self._entry(form, f"{kind.label} name")
        description = self._entry(form, "Description (optional)")
        quantity = self._entry(form, "Quantity in stock")
        price = self._entry(form, "Unit price (£)")
        self._button(frame, f"Save {kind.label}", lambda: self._save(
            window, lambda: self.service.add_item(kind, name.get(), description.get(), quantity.get(), price.get()),
            lambda _: f"{kind.label} added successfully!"
        )).pack(pady=12)

    def adjust(self, kind):
        items = self._load(lambda: self.service.list_items(kind))
        if items is None:
            return
        if not items:
            messagebox.showinfo("Inventory", f"No {kind.label.lower()}s to update.", parent=self.root)
            return
        window, frame = self._window(f"Update {kind.label} Stock", 480, 560)
        form = ctk.CTkScrollableFrame(frame, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=8)
        # Use a label-to-ID mapping rather than parsing names or relying on uniqueness.
        choices = {f"{item.name} (ID: {item.item_id})": item for item in items}
        selected = self._combo(form, "Select item", list(choices))
        current = ctk.CTkLabel(form, text="", font=(FONT, 14))
        current.pack(pady=(0, 8))
        def show_quantity(choice):
            current.configure(text=f"Current stock: {choices[choice].quantity}")
        selected.configure(command=show_quantity)
        show_quantity(selected.get())
        direction = self._combo(form, "Change type", ["Increase", "Decrease"])
        quantity = self._entry(form, "Change amount")
        day = self._entry(form, "Change date (YYYY-MM-DD)", date.today().isoformat())
        self._button(frame, "Update Stock", lambda: self._save(
            window, lambda: self.service.adjust_stock(kind, choices[selected.get()].item_id,
                                                      direction.get(), quantity.get(), day.get()),
            lambda result: f"Stock updated. New quantity: {result}."
        )).pack(pady=12)

    def _table(self, frame, headers, rows, *, description=False, colors=None):
        table = ctk.CTkScrollableFrame(frame, fg_color="transparent")
        table.pack(fill="both", expand=True, padx=8, pady=4)
        for column, header in enumerate(headers):
            table.grid_columnconfigure(column, weight=2 if column == 1 else 1)
            ctk.CTkLabel(table, text=header, font=(FONT, 14, "bold"), fg_color=SURFACE,
                         corner_radius=5).grid(row=0, column=column, sticky="nsew", padx=2, pady=4)
        if not rows:
            ctk.CTkLabel(table, text="No records yet.", font=(FONT, 14)).grid(row=1, column=0, columnspan=len(headers), pady=20)
        for index, row in enumerate(rows, start=1):
            for column, value in enumerate(row):
                if description and column == len(headers) - 1 and value:
                    widget = self._button(table, "View", lambda text=value: messagebox.showinfo(
                        "Description", text, parent=frame.winfo_toplevel()))
                else:
                    widget = ctk.CTkLabel(table, text=str(value) if value not in (None, "") else "—",
                                          font=(FONT, 13), fg_color=PANEL, corner_radius=4,
                                          text_color=colors[index - 1] if colors else TEXT, wraplength=220)
                widget.grid(row=index, column=column, sticky="nsew", padx=2, pady=3)
        self._button(frame, "Close", frame.winfo_toplevel().destroy).pack(pady=12)

    def view(self, kind):
        items = self._load(lambda: self.service.list_items(kind))
        if items is None:
            return
        _, frame = self._window(f"{kind.label}s Stock", 960, 580)
        rows = [(item.item_id, item.name, item.quantity, f"£{item.unit_price:.2f}", item.description)
                for item in items]
        self._table(frame, ("ID", "Name", "Quantity", "Unit price", "Description"), rows, description=True)

    def changes(self):
        changes = self._load(self.service.list_changes)
        if changes is None:
            return
        _, frame = self._window("Stock Change Log", 860, 550)
        rows = [(change.log_id, change.item_type, change.name, f"{change.change:+d}", change.change_date)
                for change in changes]
        colors = ["#FF795D" if change.item_type == "Material" else "#60C4FF" for change in changes]
        self._table(frame, ("Log ID", "Item type", "Item name", "Change", "Date"), rows, colors=colors)
