"""
Paths, constants, and built-in theme presets.

All application data lives under the OS-standard AppData location so the
program is portable and survives reinstalls without polluting the install
directory.
"""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import QStandardPaths

# ---------------------------------------------------------------------------
# Data locations
# ---------------------------------------------------------------------------
DATA_DIR = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "eva.db"
SETTINGS_PATH = DATA_DIR / "settings.json"
TEMPLATE_DIR = DATA_DIR / "templates"
TEMPLATE_DIR.mkdir(exist_ok=True)
DRAFT_PATH = DATA_DIR / "draft_prescription.json"
LOG_PATH = DATA_DIR / "error_log.txt"

# ---------------------------------------------------------------------------
# Domain constants
# ---------------------------------------------------------------------------
DRUG_TYPE_OPTIONS = [
    "Tab", "Cap", "Syr", "Susp", "Inj", "Amp", "Drop",
    "Oint", "Cream", "Gel", "Supp", "Spray", "Sol",
    "Patch", "Powder", "Inhaler", "Custom",
]

# ---------------------------------------------------------------------------
# Theme presets (finished products, not half-skins)
# ---------------------------------------------------------------------------
THEME_NAVY_GOLD = {
    "bg_color": "#0b0f14",
    "panel_color": "#121821",
    "accent_color": "#c9a227",
    "accent_hover": "#dbb43a",
    "text_color": "#f0ebe3",
    "header_bg": "#121821",
    "sidebar_bg": "#121821",
    "menu_text_color": "#9aa3b2",
    "menu_hover_color": "#1a2330",
    "menu_active_bg": "#c9a227",
    "menu_active_text": "#ffffff",
    "scrollbar_track": "#0b0f14",
    "scrollbar_handle": "#2a3444",
    "group_border_color": "#1e2836",
    "field_bg_color": "#0e141c",
    "field_text_color": "#f0ebe3",
    "field_border_color": "#243041",
    "contact_info_color": "#7d8796",
    "sidebar_border": "#1e2836",
    "success_color": "#3ecf8e",
    "warning_color": "#e0a82e",
    "danger_color": "#e85d5d",
}

THEME_AURORA = {
    "bg_color": "#f4f2fb",
    "panel_color": "#ffffff",
    "accent_color": "#4f46e5",
    "accent_hover": "#4338ca",
    "text_color": "#1a1633",
    "header_bg": "#ffffff",
    "sidebar_bg": "#ffffff",
    "menu_text_color": "#6b6788",
    "menu_hover_color": "#eef0ff",
    "menu_active_bg": "#4f46e5",
    "menu_active_text": "#ffffff",
    "scrollbar_track": "#ebe8f8",
    "scrollbar_handle": "#c4bfd9",
    "group_border_color": "#e4e0f2",
    "field_bg_color": "#faf9fe",
    "field_text_color": "#1a1633",
    "field_border_color": "#e4e0f2",
    "contact_info_color": "#938eb0",
    "sidebar_border": "#e4e0f2",
    "success_color": "#059669",
    "warning_color": "#d97706",
    "danger_color": "#e11d48",
}

THEME_PRESETS = {
    "navy_gold": THEME_NAVY_GOLD,
    "aurora": THEME_AURORA,
}

DEFAULT_SETTINGS = {
    "theme_preset": "navy_gold",
    "theme": copy.deepcopy(THEME_NAVY_GOLD),
    "font": {
        "family": "Segoe UI",
        "size": 13,
    },
    "template_path": "",
    "field_rects": [],
    "password_hash": "",
    "print_settings": {
        "paper_size": "A4",
        "orientation": "portrait",
        "margin_mm": 10,
    },
    "prescriptions_folder": "",
    "auto_backup": {
        "enabled": False,
        "folder": "",
        "interval_minutes": 60,
        "last_backup": "",
    },
}
