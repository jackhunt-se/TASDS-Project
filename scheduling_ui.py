"""CustomTkinter shift booking and weekly timetable windows."""
from datetime import date, timedelta
import sqlite3
from tkinter import messagebox

import customtkinter as ctk

from components import FONT, SURFACE, PANEL, TEXT, button, entry, combo, popup, scroll

from scheduling import SchedulingService, week_bounds

START_TIMES = [f"{m // 60:02}:{m % 60:02}" for m in range(7 * 60, 17 * 60 + 1, 30)]
END_TIMES = [f"{m // 60:02}:{m % 60:02}" for m in range(8 * 60, 21 * 60 + 1, 30)]


class SchedulingView:
    def __init__(self, root, service: SchedulingService, center):
        self.root = root
        self.service = service
        self.center = center

    def _window(self, title, width, height):
        return popup(self.root, self.center, title, width, height, position_now=False)

    def _button(self, parent, text, command):
        return button(parent, text, command)

    def _entry(self, parent, label, variable):
        return entry(parent, label, variable=variable)

    def _combo(self, parent, label, variable, values):
        return combo(parent, label, values, variable=variable, select_first=False)

    def add_shift(self):
        window, frame = self._window("Add Shift", 480, 650)
        form = ctk.CTkScrollableFrame(frame, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=8)
        day = ctk.StringVar(master=window, value=date.today().isoformat())
        start = ctk.StringVar(master=window, value="09:00")
        end = ctk.StringVar(master=window, value="17:00")
        selected = ctk.StringVar(master=window, value="Select engineer")
        location = ctk.StringVar(master=window)
        self._entry(form, "Shift date (YYYY-MM-DD)", day)
        self._combo(form, "Start time", start, START_TIMES)
        self._combo(form, "End time", end, END_TIMES)
        engineers = self._combo(form, "Available engineer", selected, ["Select engineer"])
        self._entry(form, "Location", location)
        feedback = ctk.CTkLabel(form, text="", font=(FONT, 13), wraplength=340)
        feedback.pack(padx=12, pady=8)
        choices = {}

        def refresh(*_):
            previous = selected.get()
            choices.clear()
            try:
                records = self.service.available_engineers(day.get(), start.get(), end.get())
                choices.update({f"{e.name} (ID: {e.engineer_id})": e.engineer_id for e in records})
                feedback.configure(text=f"{len(choices)} available engineer(s)." if choices else "No engineers available for this shift.")
            except (ValueError, PermissionError, sqlite3.Error) as error:
                feedback.configure(text=str(error))
            engineers.configure(values=list(choices) or ["No available engineers"],
                                state="readonly" if choices else "disabled")
            selected.set(previous if previous in choices else "Select engineer" if choices else "No available engineers")
            save_button.configure(state="normal" if choices else "disabled")

        def save():
            try:
                if selected.get() not in choices:
                    raise ValueError("Select an available engineer.")
                self.service.add_shift(choices[selected.get()], day.get(), start.get(), end.get(), location.get())
            except (ValueError, PermissionError, sqlite3.Error) as error:
                messagebox.showerror("Unable to save shift", str(error), parent=window)
                refresh()
                return
            messagebox.showinfo("Success", "Shift added successfully!", parent=window)
            window.destroy()

        save_button = self._button(frame, "Save Shift", save)
        save_button.pack(pady=(8, 12))
        traces = [(variable, variable.trace_add("write", refresh)) for variable in (day, start, end)]

        def cleanup(event):
            if event.widget is window:
                for variable, token in traces:
                    variable.trace_remove("write", token)

        window.bind("<Destroy>", cleanup, add="+")
        refresh()
        self.center(window, 480, 650)
        window.lift()

    def view_week(self):
        week, _ = week_bounds(date.today())
        window, frame = self._window("Weekly Timetable", 1050, 600)
        navigation = ctk.CTkFrame(frame, fg_color="transparent")
        navigation.pack(fill="x", padx=8, pady=6)
        navigation.grid_columnconfigure(1, weight=1)
        heading = ctk.CTkLabel(navigation, text="", font=(FONT, 15, "bold"))
        heading.grid(row=0, column=1, padx=8)
        table = ctk.CTkScrollableFrame(frame, fg_color="transparent")
        table.pack(fill="both", expand=True, padx=8, pady=6)
        headers = ("Date", "Day", "Shift time", "Engineer", "Location")
        for col in range(len(headers)):
            table.grid_columnconfigure(col, weight=2 if col in (3, 4) else 1)

        def populate():
            first, last = week_bounds(week)
            heading.configure(text=f"{first:%d %b %Y} – {last:%d %b %Y}")
            for widget in table.winfo_children():
                widget.destroy()
            for col, header in enumerate(headers):
                ctk.CTkLabel(table, text=header, font=(FONT, 14, "bold"), fg_color=SURFACE, corner_radius=5).grid(
                    row=0, column=col, sticky="nsew", padx=2, pady=4)
            try:
                shifts = self.service.list_week(week)
            except (ValueError, PermissionError, sqlite3.Error) as error:
                ctk.CTkLabel(table, text=str(error), wraplength=420).grid(row=1, column=0, columnspan=5, pady=20)
                return
            if not shifts:
                ctk.CTkLabel(table, text="No shifts scheduled for this week.", font=(FONT, 14)).grid(row=1, column=0, columnspan=5, pady=20)
            for row, shift in enumerate(shifts, 1):
                values = (shift.shift_date, shift.day, shift.shift_time, shift.engineer_name, shift.location)
                for col, value in enumerate(values):
                    ctk.CTkLabel(table, text=value, font=(FONT, 13), fg_color=PANEL, corner_radius=4,
                                 text_color=shift.color if col == 3 else TEXT, wraplength=180).grid(
                        row=row, column=col, sticky="nsew", padx=2, pady=3)

        def move(days):
            nonlocal week
            try:
                week += timedelta(days=days)
            except OverflowError:
                return
            populate()

        self._button(navigation, "◀ Previous Week", lambda: move(-7)).grid(row=0, column=0)
        self._button(navigation, "Next Week ▶", lambda: move(7)).grid(row=0, column=2)
        footer = ctk.CTkFrame(frame, fg_color="transparent")
        footer.pack(pady=8)
        self._button(footer, "Refresh", populate).pack(side="left", padx=5)
        self._button(footer, "Close", window.destroy).pack(side="left", padx=5)
        populate()
        self.center(window, 1050, 600)
        window.lift()
