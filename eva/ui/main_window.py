"""
Main application window: header, sidebar navigation, stacked pages,
auto-backup timer.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from eva.core.settings import SettingsManager
from eva.core.styles import generate_stylesheet, make_nav_icon
from eva.core.utils import auto_backup_to, log_error
from eva.ui.disease_presets_page import DiseasePresetsPage
from eva.ui.pharmacy_page import PharmacyPage
from eva.ui.prescription_page import PrescriptionPage
from eva.ui.settings_page import SettingsPage

class MainWindow(QMainWindow):
    def __init__(self, settings: SettingsManager):
        super().__init__()
        self.settings = settings
        self.setWindowTitle("Eva – Prescription System")
        self.setMinimumSize(1200, 800)

        # The password gate runs once in main() (AppPasswordDialog) before this
        # window is constructed, so no second check belongs here.

        self.setup_ui()

        self.auto_backup_timer = QTimer(self)
        self.auto_backup_timer.timeout.connect(self.check_auto_backup)
        self.auto_backup_timer.start(60 * 1000)
        QTimer.singleShot(5000, self.check_auto_backup)
    def check_auto_backup(self):
        cfg = self.settings.get("auto_backup", {})
        if not cfg.get("enabled"):
            return
        folder = cfg.get("folder", "")
        if not folder or not os.path.isdir(folder):
            return
        interval_minutes = cfg.get("interval_minutes", 60)
        last_backup_str = cfg.get("last_backup", "")
        now = datetime.now()
        should_run = True
        if last_backup_str:
            try:
                last_backup = datetime.fromisoformat(last_backup_str)
                if now - last_backup < timedelta(minutes=interval_minutes):
                    should_run = False
            except ValueError:
                should_run = True
        if should_run:
            try:
                auto_backup_to(folder)
                cfg["last_backup"] = now.isoformat()
                self.settings.set("auto_backup", cfg)
            except Exception as e:
                log_error("auto backup failed")

    def setup_ui(self):
        central = QWidget()
        central.setObjectName("RootCanvas")
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        theme = self.settings.get("theme", {})
        accent = theme.get("accent_color", "#d4a017")
        accent_hover = theme.get("accent_hover", accent)
        contact_color = theme.get("contact_info_color", "#8b949e")
        panel = theme.get("panel_color", "#161b22")
        border = theme.get("group_border_color", "#30363d")
        text_c = theme.get("text_color", "#e6edf3")
        menu_text = theme.get("menu_text_color", "#8b949e")

        # ── Slim modern header ──────────────────────────────────
        self.header = QFrame()
        self.header.setObjectName("AppHeader")
        self.header.setFixedHeight(64)
        self.header.setStyleSheet(f"""
            QFrame#AppHeader {{
                background: {panel};
                border: none;
                border-bottom: 1px solid {border};
            }}
        """)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(20, 0, 20, 0)
        hl.setSpacing(12)

        mark = QLabel("E")
        mark.setObjectName("BrandMark")
        mark.setFixedSize(34, 34)
        mark.setAlignment(Qt.AlignCenter)
        mark.setStyleSheet(f"""
            background: {accent};
            color: #ffffff;
            font-size: 15px;
            font-weight: 800;
            border-radius: 10px;
        """)
        hl.addWidget(mark)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        brand_col.setContentsMargins(0, 0, 0, 0)
        logo = QLabel("EVA")
        logo.setObjectName("BrandTitle")
        logo.setStyleSheet(f"font-size: 18px; font-weight: 800; color: {text_c}; letter-spacing: 0.5px; background: transparent;")
        sub = QLabel("Prescription")
        sub.setObjectName("BrandSub")
        sub.setStyleSheet(f"color: {menu_text}; font-size: 12px; font-weight: 600; background: transparent;")
        brand_col.addWidget(logo)
        brand_col.addWidget(sub)
        hl.addLayout(brand_col)
        hl.addStretch()

        contact = QLabel("Reza Mahyar  ·  rezamahyar7@gmail.com")
        contact.setObjectName("MutedLabel")
        contact.setStyleSheet(f"color: {contact_color}; font-size: 12px; background: transparent;")
        hl.addWidget(contact)
        main_layout.addWidget(self.header)

        # ── Body: sidebar + pages ───────────────────────────────
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(232)
        self.sidebar.setStyleSheet(f"""
            QFrame#Sidebar {{
                background: {panel};
                border: none;
                border-right: 1px solid {theme.get('sidebar_border', border)};
            }}
        """)
        sl = QVBoxLayout(self.sidebar)
        sl.setContentsMargins(12, 18, 12, 14)
        sl.setSpacing(4)

        self.btn_group = QButtonGroup()
        self.btn_group.setExclusive(True)

        menu_items = [
            ("Prescription", "rx", 0),
            ("Pharmacy", "pill", 1),
            ("Disease Presets", "heart", 2),
            ("Settings", "gear", 3),
        ]
        menu_hover = theme.get("menu_hover_color", "#21262d")
        menu_active_bg = theme.get("menu_active_bg", accent)
        menu_active_text = theme.get("menu_active_text", "#ffffff")
        nav_style = f"""
            QPushButton#NavButton {{
                background: transparent;
                color: {menu_text};
                border: none;
                border-radius: 12px;
                text-align: left;
                padding: 12px 14px 12px 12px;
                font-weight: 600;
                font-size: 13px;
            }}
            QPushButton#NavButton:hover {{
                background: {menu_hover};
                color: {accent};
            }}
            QPushButton#NavButton:checked {{
                background: {menu_active_bg};
                color: {menu_active_text};
                font-weight: 700;
            }}
        """
        self.menu_buttons = {}
        self._menu_icon_kinds = {}
        for label, icon_kind, idx in menu_items:
            btn = QPushButton("  " + label)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setMinimumHeight(50)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(nav_style)
            btn.setIcon(make_nav_icon(icon_kind, menu_text, 20))
            btn.setIconSize(QSize(20, 20))
            btn.clicked.connect(lambda checked, i=idx: self.switch_page(i))
            self.btn_group.addButton(btn, idx)
            sl.addWidget(btn)
            self.menu_buttons[idx] = btn
            self._menu_icon_kinds[idx] = icon_kind
            if idx == 0:
                btn.setChecked(True)
                btn.setIcon(make_nav_icon(icon_kind, menu_active_text, 20))
        sl.addStretch()
        body.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.prescription_page = PrescriptionPage(self.settings)
        self.pharmacy_page = PharmacyPage(self.settings)
        self.disease_presets_page = DiseasePresetsPage(self.settings)
        self.settings_page = SettingsPage(self.settings, self)

        self.stack.addWidget(self.prescription_page)
        self.stack.addWidget(self.pharmacy_page)
        self.stack.addWidget(self.disease_presets_page)
        self.stack.addWidget(self.settings_page)
        body.addWidget(self.stack, 1)

        main_layout.addLayout(body)

    def rebuild_chrome(self):
        """Refresh header/sidebar colors after theme change without full restart."""
        theme = self.settings.get("theme", {})
        accent = theme.get("accent_color", "#d4a017")
        contact_color = theme.get("contact_info_color", "#8b949e")
        panel = theme.get("panel_color", "#161b22")
        border = theme.get("group_border_color", "#30363d")
        text_c = theme.get("text_color", "#e6edf3")
        menu_text = theme.get("menu_text_color", "#8b949e")
        menu_hover = theme.get("menu_hover_color", "#21262d")
        menu_active_bg = theme.get("menu_active_bg", accent)
        menu_active_text = theme.get("menu_active_text", "#ffffff")

        if hasattr(self, "header") and self.header:
            self.header.setStyleSheet(f"""
                QFrame#AppHeader {{
                    background: {panel};
                    border: none;
                    border-bottom: 1px solid {border};
                }}
            """)
            for child in self.header.findChildren(QLabel):
                name = child.objectName()
                if name == "BrandMark":
                    child.setStyleSheet(f"""
                        background: {accent};
                        color: #ffffff;
                        font-size: 15px;
                        font-weight: 800;
                        border-radius: 10px;
                    """)
                elif name == "BrandTitle":
                    child.setStyleSheet(f"font-size: 18px; font-weight: 800; color: {text_c}; letter-spacing: 0.5px; background: transparent;")
                elif name == "BrandSub":
                    child.setStyleSheet(f"color: {menu_text}; font-size: 12px; font-weight: 600; background: transparent;")
                elif name == "MutedLabel":
                    child.setStyleSheet(f"color: {contact_color}; font-size: 12px; background: transparent;")

        if hasattr(self, "sidebar") and self.sidebar:
            self.sidebar.setStyleSheet(f"""
                QFrame#Sidebar {{
                    background: {panel};
                    border: none;
                    border-right: 1px solid {theme.get('sidebar_border', border)};
                }}
            """)
            nav_style = f"""
                QPushButton#NavButton {{
                    background: transparent;
                    color: {menu_text};
                    border: none;
                    border-radius: 12px;
                    text-align: left;
                    padding: 13px 16px;
                    font-weight: 600;
                    font-size: 13px;
                }}
                QPushButton#NavButton:hover {{
                    background: {menu_hover};
                    color: {accent};
                }}
                QPushButton#NavButton:checked {{
                    background: {menu_active_bg};
                    color: {menu_active_text};
                    font-weight: 700;
                }}
            """
            kinds = getattr(self, "_menu_icon_kinds", {})
            for idx, btn in getattr(self, "menu_buttons", {}).items():
                btn.setStyleSheet(nav_style)
                kind = kinds.get(idx, "rx")
                col = menu_active_text if btn.isChecked() else menu_text
                btn.setIcon(make_nav_icon(kind, col, 20))

    def switch_page(self, idx):
        self.stack.setCurrentIndex(idx)
        theme = self.settings.get("theme", {})
        menu_text = theme.get("menu_text_color", "#9aa3b2")
        menu_active_text = theme.get("menu_active_text", "#ffffff")
        kinds = getattr(self, "_menu_icon_kinds", {})
        for i, btn in getattr(self, "menu_buttons", {}).items():
            kind = kinds.get(i, "rx")
            col = menu_active_text if i == idx else menu_text
            btn.setIcon(make_nav_icon(kind, col, 20))
        if idx == 0 and hasattr(self, "prescription_page"):
            self.prescription_page.refresh_diagnosis_completer()
