"""Job management and cash-log windows, with no direct SQL access."""
import sqlite3
from tkinter import messagebox

import customtkinter as ctk

from components import FONT, SURFACE, PANEL, TEXT, button, entry, combo, popup, scroll

from finance import PAYMENT_TYPES, TRANSACTION_TYPES, calculate_transaction, pounds
from jobs import STATUSES

ERRORS = (ValueError, PermissionError, sqlite3.Error)


class BusinessView:
    def __init__(self, root, jobs, finance, center):
        self.root = root
        self.jobs = jobs
        self.finance = finance
        self.center = center

    def _window(self, title, width, height):
        return popup(self.root, self.center, title, width, height)

    def _scroll(self, frame):
        return scroll(frame)

    def _button(self, parent, title, command):
        return button(parent, title, command)

    def _entry(self, parent, title, value=""):
        return entry(parent, title, value)

    def _combo(self, parent, title, values):
        return combo(parent, title, values)

    def _load(self, action, parent=None):
        try:
            return action()
        except ERRORS as error:
            messagebox.showerror("Unable to load", str(error), parent=parent or self.root)
            return None

    def _save(self, window, action, message):
        try:
            action()
        except ERRORS as error:
            messagebox.showerror("Unable to save", str(error), parent=window)
            return
        messagebox.showinfo("Success", message, parent=window)
        window.destroy()

    def _table(self, table, headers, rows, colors=None):
        for child in table.winfo_children():
            child.destroy()
        for col, title in enumerate(headers):
            table.grid_columnconfigure(col, weight=1)
            ctk.CTkLabel(table, text=title, font=(FONT, 13, "bold"), fg_color=SURFACE, corner_radius=5).grid(
                row=0, column=col, sticky="nsew", padx=2, pady=4)
        if not rows:
            ctk.CTkLabel(table, text="No records yet.", font=(FONT, 14)).grid(row=1, column=0, columnspan=len(headers), pady=20)
        for index, row in enumerate(rows, 1):
            for col, value in enumerate(row):
                color = colors[index-1] if colors and col == 2 else TEXT
                ctk.CTkLabel(table, text=str(value), font=(FONT, 13), fg_color=PANEL, corner_radius=4,
                             text_color=color, wraplength=155).grid(row=index, column=col, sticky="nsew", padx=2, pady=3)

    def add_job(self):
        customers = self._load(self.jobs.customer_choices)
        engineers = self._load(self.jobs.engineer_choices)
        if customers is None or engineers is None:
            return
        if not engineers:
            messagebox.showinfo("Jobs", "Add an engineer before creating a job.", parent=self.root)
            return
        customer_options = {"New customer": None}
        customer_options.update({f"{name} (ID: {identifier})": identifier for identifier, name in customers})
        engineer_options = {f"{name} (ID: {identifier})": identifier for identifier, name in engineers}
        window, frame = self._window("Add Job", 500, 660)
        form = self._scroll(frame)
        customer = self._combo(form, "Customer", customer_options)
        name = self._entry(form, "New customer name (if creating a customer)")
        def customer_changed(choice):
            name.configure(state="normal" if customer_options[choice] is None else "disabled")
        customer.configure(command=customer_changed)
        status = self._combo(form, "Status", STATUSES[:2])
        start = self._entry(form, "Start date (YYYY-MM-DD or Pending)", "Pending")
        payment = self._entry(form, "Payment (£ or Pending)", "Pending")
        engineer = self._combo(form, "Assigned engineer", engineer_options)
        self._button(frame, "Save Job", lambda: self._save(window, lambda: self.jobs.add_job(
            customer_options[customer.get()], name.get(), engineer_options[engineer.get()], status.get(),
            start.get(), payment.get()), "Job added successfully!")).pack(pady=12)

    def view_jobs(self):
        records = self._load(self.jobs.list_jobs)
        if records is None:
            return
        window, frame = self._window("Job Management", 1050, 620)
        table = self._scroll(frame)
        controls = ctk.CTkFrame(frame, fg_color="transparent")
        controls.pack(fill="x", padx=12)
        selected = self._combo(controls, "Select job to update", ["Select job"])
        status = self._combo(controls, "New status", STATUSES[1:])
        choices = {}
        palette = {"Not Started": "#FF6477", "Ongoing": "#F4BB48", "Completed": "#65D487"}

        def render(jobs):
            choices.clear()
            choices.update({f"#{j.job_id} — {j.customer} ({j.status})": j.job_id for j in jobs})
            selected.configure(values=list(choices) or ["No jobs"], state="readonly" if choices else "disabled")
            selected.set("Select job" if choices else "No jobs")
            self._table(table, ["ID", "Customer", "Status", "Start date", "End date", "Engineer"],
                        [(j.job_id, j.customer, j.status, j.start, j.end or "Pending", j.engineer or "Unassigned") for j in jobs],
                        [palette.get(j.status, "white") for j in jobs])

        def refresh():
            jobs = self._load(self.jobs.list_jobs, window)
            if jobs is not None:
                render(jobs)

        def update():
            identifier = choices.get(selected.get())
            if identifier is None:
                messagebox.showerror("Select a job", "Choose a job first.", parent=window)
                return
            try:
                self.jobs.update_status(identifier, status.get())
            except ERRORS as error:
                messagebox.showerror("Unable to update", str(error), parent=window)
                return
            refresh()

        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.pack(pady=10)
        for label, action in (("Update Status", update), ("Refresh", refresh), ("Close", window.destroy)):
            self._button(buttons, label, action).pack(side="left", padx=5)
        render(records)

    def add_cash_log(self):
        window, frame = self._window("Add Cash Transaction", 500, 620)
        form = self._scroll(frame)
        kind = self._combo(form, "Transaction type", TRANSACTION_TYPES)
        amount = self._entry(form, "Amount before VAT (£)")
        method = self._combo(form, "Payment method", PAYMENT_TYPES)
        reference = self._entry(form, "Reference (optional)")
        ctk.CTkLabel(form, text="Coursework VAT assumption: Cash Out 20%, Cash In 0%. Not a tax calculation tool.",
                     wraplength=350, font=(FONT, 13)).pack(padx=12, pady=8)
        preview = ctk.CTkLabel(form, text="VAT: —  |  Total: —", font=(FONT, 15, "bold"))
        preview.pack(pady=8)
        def refresh(*_):
            try:
                _, vat, total = calculate_transaction(kind.get(), amount.get())
                preview.configure(text=f"VAT: £{pounds(vat):,.2f}  |  Total: £{pounds(total):,.2f}")
            except ValueError:
                preview.configure(text="VAT: —  |  Total: —")
        kind.configure(command=refresh)
        amount.bind("<KeyRelease>", refresh)
        self._button(frame, "Save Transaction", lambda: self._save(window,
            lambda: self.finance.add_transaction(kind.get(), amount.get(), method.get(), reference.get()),
            "Transaction saved successfully!")).pack(pady=12)

    def view_cash_log(self):
        records = self._load(self.finance.list_transactions)
        if records is None:
            return
        window, frame = self._window("Cash Log", 1120, 590)
        table = self._scroll(frame)
        self._table(table, ["Date", "ID", "Type", "Amount", "VAT", "Total", "Method", "Reference", "Storage"],
                    [(r.day, r.log_id, r.kind, r.amount, r.vat, r.total, r.payment_type, r.reference or "—",
                      "Legacy" if r.legacy else "Pence") for r in records],
                    ["#65D487" if r.kind == "Cash In" else "#FF6477" for r in records])
        self._button(frame, "Close", window.destroy).pack(pady=12)
