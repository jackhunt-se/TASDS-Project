"""CustomTkinter forms for engineer and van operations."""
import sqlite3
from tkinter import messagebox

import customtkinter as ctk

from components import FONT, SURFACE, PANEL, TEXT, button, entry, combo, popup, scroll

from fleet import FleetService



class FleetView:
    def __init__(self, root, service: FleetService, center):
        self.root = root
        self.service = service
        self.center = center

    def _window(self, title, width=470, height=430):
        return popup(self.root, self.center, title, width, height)

    def _form(self, frame):
        return scroll(frame, pady=0)

    def _button(self, parent, text, command):
        return button(parent, text, command)

    def _entry(self, parent, label):
        return entry(parent, label)

    def _combo(self, parent, label, choices):
        return combo(parent, label, choices)

    def _load(self, action):
        try:
            return action()
        except (ValueError, PermissionError, sqlite3.Error) as error:
            messagebox.showerror("Unable to load records", str(error), parent=self.root)
            return None

    def _save(self, window, action, success):
        try:
            action()
        except (ValueError, PermissionError, sqlite3.Error) as error:
            messagebox.showerror("Unable to save", str(error), parent=window)
            return
        messagebox.showinfo("Success", success, parent=window)
        window.destroy()

    def add_engineer(self):
        window, frame = self._window("Add Engineer")
        form = self._form(frame)
        name = self._entry(form, "Engineer name")
        rate = self._entry(form, "Hourly rate (£)")
        self._button(frame, "Save Engineer", lambda: self._save(window,
            lambda: self.service.add_engineer(name.get(), rate.get()), "Engineer added successfully!")).pack(pady=12)

    def add_van(self):
        window, frame = self._window("Add Van")
        form = self._form(frame)
        plate = self._entry(form, "Number plate")
        mileage = self._entry(form, "Mileage")
        self._button(frame, "Save Van", lambda: self._save(window,
            lambda: self.service.add_van(plate.get(), mileage.get()), "Van added successfully!")).pack(pady=12)

    def update_mileage(self):
        vans = self._load(self.service.list_vans)
        if vans is None:
            return
        if not vans:
            messagebox.showinfo("Vehicles", "No vans to update.", parent=self.root)
            return
        choices = {f"{van.plate} (ID: {van.van_id})": van for van in vans}
        window, frame = self._window("Update Van Mileage", height=470)
        form = self._form(frame)
        selected = self._combo(form, "Select van", choices)
        current = ctk.CTkLabel(form, text="", font=(FONT, 14))
        current.pack(pady=(0, 10))
        def show_mileage(choice):
            current.configure(text=f"Mileage at opening: {choices[choice].mileage:,}")
        selected.configure(command=show_mileage)
        show_mileage(selected.get())
        mileage = self._entry(form, "New mileage")
        self._button(frame, "Update Mileage", lambda: self._save(window,
            lambda: self.service.update_mileage(choices[selected.get()].van_id, mileage.get()),
            "Mileage updated successfully!")).pack(pady=12)

    def assign_van(self):
        engineers = self._load(self.service.engineer_choices)
        vans = self._load(self.service.list_vans)
        if engineers is None or vans is None:
            return
        if not engineers or not vans:
            messagebox.showinfo("Vehicles", "Add an engineer and a van first.", parent=self.root)
            return
        engineer_choices = {f"{e.name} (ID: {e.engineer_id})": e for e in engineers}
        van_choices = {f"{v.plate} (ID: {v.van_id})": v for v in vans}
        window, frame = self._window("Assign Van to Engineer", height=500)
        form = self._form(frame)
        engineer = self._combo(form, "Select engineer", engineer_choices)
        van = self._combo(form, "Select van", van_choices)
        ctk.CTkLabel(form, text="One van per engineer. Assigning a van releases any other van held by that engineer and replaces the selected van's previous assignment.",
                     font=(FONT, 13), wraplength=340, justify="left").pack(padx=18, pady=10)
        def save():
            if messagebox.askyesno("Confirm assignment", "Transfer this van to the selected engineer? Existing assignments may be released.", parent=window):
                self._save(window, lambda: self.service.assign_van(van_choices[van.get()].van_id,
                    engineer_choices[engineer.get()].engineer_id), "Van assigned successfully!")
        self._button(frame, "Assign Van", save).pack(pady=12)

    def view_engineers(self):
        records = self._load(self.service.list_engineers)
        if records is None:
            return
        show_pay = bool(records and records[0].hourly_rate is not None)
        window, frame = self._window("Engineers List", 1120 if show_pay else 900, 580)
        table = self._form(frame)
        headers = ["ID", "Name"] + (["Hourly rate", "Scheduled pay (month)"] if show_pay else []) + ["Van assigned", "Mileage", "Active job"]
        for col, header in enumerate(headers):
            table.grid_columnconfigure(col, weight=2 if col == 1 else 1)
            ctk.CTkLabel(table, text=header, font=(FONT, 14, "bold"), fg_color=SURFACE,
                         corner_radius=5).grid(row=0, column=col, sticky="nsew", padx=2, pady=4)
        if not records:
            ctk.CTkLabel(table, text="No engineers yet.", font=(FONT, 14)).grid(row=1, column=0, columnspan=len(headers), pady=20)
        for index, record in enumerate(records, 1):
            values = [record.engineer_id, record.name]
            if show_pay:
                values.extend((f"£{record.hourly_rate:.2f}", f"£{record.monthly_pay:.2f}"))
            values.extend((record.plate or "—", f"{record.mileage:,}" if record.mileage is not None else "—", "Yes" if record.active_job else "No"))
            for col, value in enumerate(values):
                ctk.CTkLabel(table, text=str(value), font=(FONT, 13), fg_color=PANEL, corner_radius=4,
                             text_color=record.color if col == 1 else TEXT, wraplength=180).grid(
                    row=index, column=col, sticky="nsew", padx=2, pady=3)
        self._button(frame, "Close", window.destroy).pack(pady=12)
