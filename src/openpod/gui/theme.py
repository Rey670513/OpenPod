"""Dark POD Go-inspired theme and block styling helpers for OpenPod Desktop."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from openpod.editor import Amp, Cab, IR


PALETTE = {
    "bg": "#14171c",
    "surface": "#1c2028",
    "surface_alt": "#242934",
    "card": "#202530",
    "card_selected": "#2b3344",
    "border": "#323949",
    "text": "#eef2f7",
    "text_muted": "#9aa4b8",
    "accent": "#e04f3e",
    "accent_hover": "#f06252",
    "ok": "#35c47c",
    "warn": "#f0a93a",
    "error": "#e55353",
    "led_off": "#4a5162",
}


CATEGORY_COLORS = {
    "AMP": "#e04f3e",
    "CAB": "#2cb5a0",
    "IR": "#2cb5a0",
    "DIST": "#e88b2d",
    "DYN": "#d9b93b",
    "DELAY": "#34b66a",
    "REVERB": "#e86c3a",
    "MOD": "#4891e6",
    "WAH": "#a45de5",
    "VOL": "#7c8599",
    "EQ": "#d9b93b",
    "FX LOOP": "#59b7d6",
    "LOOPER": "#8f9bb3",
    "FX": "#6e7a94",
}


def classify_block(block) -> tuple[str, str]:
    """Return (category_label, accent_hex) for a DSP block."""
    model = str(block.model or "")
    if isinstance(block, Amp) or model.startswith("HD2_Amp"):
        return "AMP", CATEGORY_COLORS["AMP"]
    if isinstance(block, IR) or model.startswith("HD2_ImpulseResponse"):
        return "IR", CATEGORY_COLORS["IR"]
    if isinstance(block, Cab) or model.startswith("HD2_Cab"):
        return "CAB", CATEGORY_COLORS["CAB"]
    if model.startswith("HD2_Dist"):
        return "DIST", CATEGORY_COLORS["DIST"]
    if "Compressor" in model or model.startswith("HD2_Gate"):
        return "DYN", CATEGORY_COLORS["DYN"]
    if "Reverb" in model:
        return "REVERB", CATEGORY_COLORS["REVERB"]
    if "Delay" in model:
        return "DELAY", CATEGORY_COLORS["DELAY"]
    if "Looper" in model:
        return "LOOPER", CATEGORY_COLORS["LOOPER"]
    if model.startswith(("HD2_Chorus", "HD2_Flanger", "HD2_Phaser", "HD2_Tremolo", "HD2_FM4", "HD2_Rotary")):
        return "MOD", CATEGORY_COLORS["MOD"]
    if model.startswith("HD2_Wah"):
        return "WAH", CATEGORY_COLORS["WAH"]
    if model.startswith("HD2_VolPan"):
        return "VOL", CATEGORY_COLORS["VOL"]
    if model.startswith("HD2_EQ"):
        return "EQ", CATEGORY_COLORS["EQ"]
    if model.startswith("HD2_FXLoop"):
        return "FX LOOP", CATEGORY_COLORS["FX LOOP"]
    return "FX", CATEGORY_COLORS["FX"]


def short_model_name(model: str | None) -> str:
    """Make a Line 6 internal model ID easier to read on compact block cards."""
    if not model:
        return "Unknown"
    cleaned = model
    for prefix in (
        "HD2_Amp",
        "HD2_Cab",
        "HD2_Dist",
        "HD2_Delay",
        "HD2_Reverb",
        "VIC_Reverb",
        "HD2_Compressor",
        "HD2_Looper",
        "HD2_Wah",
        "HD2_VolPan",
        "HD2_EQ_STATIC_",
        "HD2_EQ",
        "HD2_Chorus",
        "HD2_FXLoop",
        "HD2_ImpulseResponse",
        "HD2_",
        "VIC_",
    ):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    for suffix in ("Stereo", "Mono"):
        if cleaned.endswith(suffix) and len(cleaned) > len(suffix):
            cleaned = cleaned[: -len(suffix)]
    return cleaned or model


def apply_dark_theme(root: tk.Tk) -> ttk.Style:
    """Configure ttk widgets with the OpenPod dark studio palette."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    root.configure(bg=PALETTE["bg"])

    style.configure(".", background=PALETTE["bg"], foreground=PALETTE["text"], font=("Segoe UI", 10))
    style.configure("TFrame", background=PALETTE["bg"])
    style.configure("Surface.TFrame", background=PALETTE["surface"])
    style.configure("Card.TFrame", background=PALETTE["card"])

    style.configure("TLabel", background=PALETTE["bg"], foreground=PALETTE["text"])
    style.configure("Surface.TLabel", background=PALETTE["surface"], foreground=PALETTE["text"])
    style.configure("Muted.TLabel", background=PALETTE["surface"], foreground=PALETTE["text_muted"])
    style.configure("Heading.TLabel", background=PALETTE["surface"], foreground=PALETTE["text"], font=("Segoe UI Semibold", 11))
    style.configure("Title.TLabel", background=PALETTE["bg"], foreground=PALETTE["text"], font=("Segoe UI Bold", 13))

    style.configure(
        "TLabelframe",
        background=PALETTE["surface"],
        foreground=PALETTE["text"],
        bordercolor=PALETTE["border"],
        relief="solid",
        borderwidth=1,
    )
    style.configure(
        "TLabelframe.Label",
        background=PALETTE["surface"],
        foreground=PALETTE["text_muted"],
        font=("Segoe UI Semibold", 9),
    )

    style.configure(
        "TButton",
        background=PALETTE["surface_alt"],
        foreground=PALETTE["text"],
        bordercolor=PALETTE["border"],
        padding=(10, 5),
        relief="flat",
    )
    style.map(
        "TButton",
        background=[("active", PALETTE["card_selected"]), ("disabled", PALETTE["surface"])],
        foreground=[("disabled", PALETTE["text_muted"])],
    )

    style.configure(
        "Accent.TButton",
        background=PALETTE["accent"],
        foreground="#ffffff",
        padding=(12, 5),
        font=("Segoe UI Semibold", 10),
    )
    style.map(
        "Accent.TButton",
        background=[("active", PALETTE["accent_hover"]), ("disabled", PALETTE["surface_alt"])],
    )

    style.configure(
        "TEntry",
        fieldbackground=PALETTE["bg"],
        foreground=PALETTE["text"],
        insertcolor=PALETTE["text"],
        bordercolor=PALETTE["border"],
    )
    style.configure(
        "TSpinbox",
        fieldbackground=PALETTE["bg"],
        foreground=PALETTE["text"],
        arrowcolor=PALETTE["text"],
        bordercolor=PALETTE["border"],
    )
    style.configure(
        "TCheckbutton",
        background=PALETTE["surface"],
        foreground=PALETTE["text"],
    )
    style.map("TCheckbutton", background=[("active", PALETTE["surface"])])

    style.configure(
        "TNotebook",
        background=PALETTE["bg"],
        borderwidth=0,
        tabmargins=(2, 4, 2, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=PALETTE["surface"],
        foreground=PALETTE["text_muted"],
        padding=(14, 7),
        borderwidth=0,
        font=("Segoe UI Semibold", 10),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", PALETTE["surface_alt"]), ("active", PALETTE["card"])],
        foreground=[("selected", PALETTE["text"]), ("active", PALETTE["text"])],
    )

    style.configure(
        "Horizontal.TScale",
        background=PALETTE["surface"],
        troughcolor=PALETTE["bg"],
        bordercolor=PALETTE["border"],
        sliderthickness=14,
    )
    style.configure(
        "Horizontal.TProgressbar",
        background=PALETTE["accent"],
        troughcolor=PALETTE["bg"],
        bordercolor=PALETTE["border"],
        thickness=14,
    )

    return style
