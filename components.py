"""Shared visual language for the TASDS desktop application."""
import customtkinter as ctk

FONT = "Lexend"
ACCENT = "#D21F3C"
HOVER = "#AA1731"
BACKGROUND = "#15171B"
PANEL = "#202329"
SURFACE = "#292D35"
BORDER = "#393E48"
TEXT = "#F4F5F7"
MUTED = "#B5BBC6"


def button(parent, text, command, *, secondary=False, **kwargs):
    options = dict(height=40, corner_radius=8, font=(FONT, 14, "bold"),
                   fg_color=SURFACE if secondary else ACCENT,
                   hover_color=BORDER if secondary else HOVER, text_color=TEXT)
    options.update(kwargs)
    return ctk.CTkButton(parent, text=text, command=command, **options)


def field_label(parent, text):
    ctk.CTkLabel(parent, text=text, font=(FONT, 13), text_color=MUTED).pack(anchor="w", padx=18)


def entry(parent, title, initial="", *, variable=None, secret=False):
    field_label(parent, title)
    widget = ctk.CTkEntry(parent, height=40, font=(FONT, 14), corner_radius=8,
                          fg_color=BACKGROUND, border_color=BORDER, text_color=TEXT,
                          textvariable=variable, show="*" if secret else "")
    widget.pack(fill="x", padx=18, pady=(3, 12))
    if initial:
        widget.insert(0, initial)
    return widget


def combo(parent, title, values, *, variable=None, select_first=True):
    field_label(parent, title)
    options = list(values)
    widget = ctk.CTkComboBox(parent, values=options, state="readonly", height=40,
                            font=(FONT, 14), corner_radius=8, fg_color=BACKGROUND,
                            border_color=BORDER, button_color=SURFACE,
                            button_hover_color=BORDER, text_color=TEXT, variable=variable)
    if select_first and options:
        widget.set(options[0])
    widget.pack(fill="x", padx=18, pady=(3, 12))
    return widget


def scroll(parent, *, pady=4):
    frame = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=8, pady=pady)
    return frame


def popup(root, center, title, width, height, *, position_now=True):
    window = ctk.CTkToplevel(root, fg_color=BACKGROUND)
    window.title(f"TASDS | {title}")
    width = min(width, max(380, root.winfo_screenwidth() - 60))
    height = min(height, max(320, root.winfo_screenheight() - 100))
    window.geometry(f"{width}x{height}")
    window.transient(root)
    window.minsize(min(width, 380), min(height, 320))
    frame = ctk.CTkFrame(window, corner_radius=12, fg_color=PANEL,
                         border_color=BORDER, border_width=1)
    frame.pack(fill="both", expand=True, padx=16, pady=16)
    ctk.CTkLabel(frame, text="TASDS  /  WORKSPACE", font=(FONT, 11, "bold"),
                 text_color=MUTED).pack(anchor="w", padx=20, pady=(16, 0))
    ctk.CTkLabel(frame, text=title, font=(FONT, 24, "bold"), text_color=TEXT).pack(
        anchor="w", padx=20, pady=(4, 14))
    if position_now:
        center(window, width, height)
        window.lift()
    return window, frame


def auth_panel(root, title, subtitle):
    for widget in root.winfo_children():
        widget.destroy()
    root.configure(fg_color=BACKGROUND)
    root.title(f"TASDS | {title}")
    panel = ctk.CTkFrame(root, fg_color=PANEL, corner_radius=16, border_width=1, border_color=BORDER)
    panel.place(relx=.5, rely=.5, anchor="center")
    # Constrain the actual form, without forcing a fixed-height layout.
    panel.configure(width=440)
    ctk.CTkLabel(panel, text="TASDS  /  DIGITAL SYSTEM", font=(FONT, 13, "bold"),
                 text_color="#FF8093").pack(anchor="w", padx=28, pady=(28, 8))
    ctk.CTkLabel(panel, text=title, font=(FONT, 30, "bold"), text_color=TEXT).pack(anchor="w", padx=28)
    ctk.CTkLabel(panel, text=subtitle, text_color=MUTED, font=(FONT, 13),
                 wraplength=370, justify="left").pack(anchor="w", padx=28, pady=(5, 20))
    return panel
