"""
Settings page: template upload/editor, themes, fonts, password, print,
manual and automatic database backup, reset.
"""

from __future__ import annotations

import copy
import os
import shutil
from pathlib import Path as FsPath

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog,
    QFontComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from eva.core.config import DATA_DIR, DB_PATH, TEMPLATE_DIR, THEME_PRESETS
from eva.core.settings import SettingsManager
from eva.core.styles import generate_stylesheet
from eva.core.utils import backup_database_to, hash_password, log_error
from eva.ui.template_editor import TemplateEditor
from PySide6.QtGui import QPixmap

class SettingsPage(QWidget):
    def __init__(self, settings: SettingsManager, main_window):
        super().__init__()
        self.settings = settings
        self.main_window = main_window
        self.setup_ui()
    def eventFilter(self, obj, event):
        # Only allow wheel changes when the control has focus
        if event.type() == QEvent.Wheel:
            if obj in (self.font_combo, self.font_size_spin):
                if not obj.hasFocus():
                    return True   # ignore wheel → let the page scroll instead
        return super().eventFilter(obj, event)
    def setup_ui(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0,0,0,0)
        main_layout.addWidget(scroll)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(22)
        content_layout.setContentsMargins(28, 24, 28, 28)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        content_layout.addWidget(title)

        # ----- Template -----
        tpl_group = QGroupBox("Template Image")
        tpl_layout = QVBoxLayout()
        tpl_layout.setSpacing(12)
        upload_btn = QPushButton("📷 Upload Prescription Image")
        upload_btn.setMinimumHeight(48)
        upload_btn.clicked.connect(self.upload_template)
        edit_btn = QPushButton("✏️ Edit Template Fields")
        edit_btn.setMinimumHeight(48)
        edit_btn.clicked.connect(self.edit_template)
        tpl_layout.addWidget(upload_btn)
        tpl_layout.addWidget(edit_btn)
        tpl_group.setLayout(tpl_layout)
        content_layout.addWidget(tpl_group)

        # ----- Appearance -----
        appearance_group = QGroupBox("Appearance")
        app_layout = QFormLayout()
        app_layout.setSpacing(15)

        # Theme preset (Navy & Gold modernized + Aurora Clinical from Pharmacy)
        self.theme_combo = QComboBox()
        self.theme_combo.setMinimumHeight(42)
        self.theme_combo.addItem("Navy & Gold (Modern)", "navy_gold")
        self.theme_combo.addItem("Aurora Clinical (Pharmacy style)", "aurora")
        current_preset = self.settings.get("theme_preset", "navy_gold")
        idx = self.theme_combo.findData(current_preset)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        theme_label = QLabel("Theme Preset:")
        theme_label.setStyleSheet("font-size: 14px;")
        app_layout.addRow(theme_label, self.theme_combo)

        apply_theme_btn = QPushButton("Apply Theme Preset")
        apply_theme_btn.setObjectName("PrimaryButton")
        apply_theme_btn.setMinimumHeight(44)
        apply_theme_btn.clicked.connect(self.apply_theme_preset)
        app_layout.addRow(QLabel(""), apply_theme_btn)

        self.font_combo = QFontComboBox()
        self.font_combo.setMinimumHeight(42)
        self.font_combo.setCurrentFont(QFont(self.settings.get("font", {}).get("family", "Segoe UI")))
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(8, 24)
        self.font_size_spin.setValue(self.settings.get("font", {}).get("size", 12))
        self.font_size_spin.setMinimumHeight(42)
        self.font_combo.installEventFilter(self)
        self.font_size_spin.installEventFilter(self)
        font_label = QLabel("Font Family:")
        font_label.setStyleSheet("font-size: 14px;")
        size_label = QLabel("Font Size:")
        size_label.setStyleSheet("font-size: 14px;")

        app_layout.addRow(font_label, self.font_combo)
        app_layout.addRow(size_label, self.font_size_spin)

        color_keys = [
            ("bg_color", "Background Color"),
            ("panel_color", "Panels / Fields Color"),
            ("accent_color", "Accent (Buttons/Borders) Color"),
            ("text_color", "Text Color"),
            ("header_bg", "Header Background"),
            ("sidebar_bg", "Sidebar Background"),
            ("menu_text_color", "Menu Text Color"),
            ("menu_hover_color", "Menu Hover Color"),
            ("menu_active_bg", "Active Menu Item Background"),
            ("menu_active_text", "Active Menu Item Text"),
            ("scrollbar_track", "Scrollbar Track Color"),
            ("scrollbar_handle", "Scrollbar Handle Color"),
            ("group_border_color", "Section Border Color"),
            ("field_bg_color", "Template Field Background"),
            ("field_text_color", "Template Field Text Color"),
            ("field_border_color", "Template Field Border Color"),
            ("contact_info_color", "Header Contact Info Color"),
        ]
        for key, label_text in color_keys:
            btn = QPushButton(f"Choose {label_text}")
            btn.setMinimumHeight(42)
            btn.clicked.connect(lambda checked, k=key: self.choose_color(k))
            app_layout.addRow(QLabel(""), btn)

        apply_btn = QPushButton("Apply Appearance")
        apply_btn.setMinimumHeight(50)
        apply_btn.clicked.connect(self.apply_appearance)
        app_layout.addRow(QLabel(""), apply_btn)

        appearance_group.setLayout(app_layout)
        content_layout.addWidget(appearance_group)

        # ----- Password -----
        # ----- Backup -----
        backup_group = QGroupBox("Database Backup")
        backup_layout = QVBoxLayout()
        backup_layout.setSpacing(12)
        backup_hint = QLabel("Choose where to save a backup copy of the database (drugs, presets, prescriptions).")
        backup_hint.setWordWrap(True)
        backup_hint.setStyleSheet("font-size: 13px;")
        backup_layout.addWidget(backup_hint)
        backup_btn = QPushButton("💾 Backup Database Now...")
        backup_btn.setMinimumHeight(48)
        backup_btn.clicked.connect(self.backup_database_dialog)
        backup_layout.addWidget(backup_btn)

        import_backup_btn = QPushButton("📥 Import Backup (.db)...")
        import_backup_btn.setMinimumHeight(48)
        import_backup_btn.clicked.connect(self.import_backup_dialog)
        backup_layout.addWidget(import_backup_btn)

        backup_group.setLayout(backup_layout)
        content_layout.addWidget(backup_group)

        # ----- Automatic Backup -----
        auto_backup_group = QGroupBox("Automatic Backup")
        auto_backup_layout = QFormLayout()
        auto_backup_layout.setSpacing(15)

        auto_backup_settings = self.settings.get("auto_backup", {})
        self.auto_backup_check = QCheckBox("Enable automatic backup")
        self.auto_backup_check.setChecked(auto_backup_settings.get("enabled", False))

        self.auto_backup_folder_edit = QLineEdit(auto_backup_settings.get("folder", ""))
        self.auto_backup_folder_edit.setReadOnly(True)
        self.auto_backup_folder_edit.setMinimumHeight(42)
        choose_auto_backup_folder_btn = QPushButton("📁 Choose Folder")
        choose_auto_backup_folder_btn.setMinimumHeight(42)
        choose_auto_backup_folder_btn.clicked.connect(self.choose_auto_backup_folder)

        folder_row_widget = QWidget()
        folder_row_layout = QHBoxLayout(folder_row_widget)
        folder_row_layout.setContentsMargins(0, 0, 0, 0)
        folder_row_layout.addWidget(self.auto_backup_folder_edit, 1)
        folder_row_layout.addWidget(choose_auto_backup_folder_btn)

        self.auto_backup_interval_spin = QSpinBox()
        self.auto_backup_interval_spin.setRange(1, 10080)
        self.auto_backup_interval_spin.setValue(auto_backup_settings.get("interval_minutes", 60))
        self.auto_backup_interval_spin.setMinimumHeight(42)
        self.auto_backup_interval_spin.setSuffix(" minutes")

        auto_backup_layout.addRow(QLabel(""), self.auto_backup_check)
        auto_backup_layout.addRow(QLabel("Backup Folder:"), folder_row_widget)
        auto_backup_layout.addRow(QLabel("Backup Every:"), self.auto_backup_interval_spin)

        save_auto_backup_btn = QPushButton("Save Auto Backup Settings")
        save_auto_backup_btn.setMinimumHeight(45)
        save_auto_backup_btn.clicked.connect(self.save_auto_backup_settings)
        auto_backup_layout.addRow(QLabel(""), save_auto_backup_btn)

        auto_backup_group.setLayout(auto_backup_layout)
        content_layout.addWidget(auto_backup_group)
        # ----- Password -----
        
        pwd_group = QGroupBox("Security")
        pwd_layout = QHBoxLayout()
        pwd_layout.setSpacing(10)
        self.pwd_edit = QLineEdit()
        self.pwd_edit.setEchoMode(QLineEdit.Password)
        self.pwd_edit.setPlaceholderText("New password (leave empty to remove)")
        self.pwd_edit.setMinimumHeight(45)
        set_pwd_btn = QPushButton("Set Password")
        set_pwd_btn.setMinimumHeight(45)
        set_pwd_btn.clicked.connect(self.set_password)
        pwd_layout.addWidget(self.pwd_edit)
        pwd_layout.addWidget(set_pwd_btn)
        pwd_group.setLayout(pwd_layout)
        content_layout.addWidget(pwd_group)

        # ----- Print -----
        print_group = QGroupBox("Print Settings")
        print_layout = QFormLayout()
        print_layout.setSpacing(15)

        saved_print_settings = self.settings.get("print_settings", {})
        self.paper_combo = QComboBox()
        self.paper_combo.addItems(["A4", "A5", "Letter", "Legal"])
        self.paper_combo.setCurrentText(saved_print_settings.get("paper_size", "A4"))
        self.paper_combo.setMinimumHeight(42)
        self.orientation_combo = QComboBox()
        self.orientation_combo.addItems(["Portrait", "Landscape"])
        self.orientation_combo.setCurrentText(saved_print_settings.get("orientation", "portrait").capitalize())
        self.orientation_combo.setMinimumHeight(42)
        self.margin_spin = QSpinBox()
        self.margin_spin.setRange(0, 50)
        self.margin_spin.setValue(self.settings.get("print_settings", {}).get("margin_mm", 10))
        self.margin_spin.setMinimumHeight(42)

        paper_label = QLabel("Paper Size:")
        paper_label.setStyleSheet("font-size: 14px;")
        orient_label = QLabel("Orientation:")
        orient_label.setStyleSheet("font-size: 14px;")
        margin_label = QLabel("Margin (mm):")
        margin_label.setStyleSheet("font-size: 14px;")

        print_layout.addRow(paper_label, self.paper_combo)
        print_layout.addRow(orient_label, self.orientation_combo)
        print_layout.addRow(margin_label, self.margin_spin)

        save_print_btn = QPushButton("Save Print Settings")
        save_print_btn.setMinimumHeight(45)
        save_print_btn.clicked.connect(self.save_print_settings)
        print_layout.addRow(QLabel(""), save_print_btn)

        print_group.setLayout(print_layout)
        content_layout.addWidget(print_group)

        # ----- Reset -----
        reset_group = QGroupBox("Reset")
        reset_layout = QVBoxLayout()
        reset_hint = QLabel("Reset all appearance, print, and template settings back to default.")
        reset_hint.setWordWrap(True)
        reset_hint.setStyleSheet("font-size: 13px;")
        reset_layout.addWidget(reset_hint)
        reset_btn = QPushButton("🔄 Reset All Settings to Default")
        reset_btn.setMinimumHeight(48)
        reset_btn.setObjectName("DangerButton")
        reset_btn.clicked.connect(self.reset_settings)
        reset_layout.addWidget(reset_btn)
        reset_group.setLayout(reset_layout)
        content_layout.addWidget(reset_group)

        content_layout.addStretch()
        scroll.setWidget(content)
    # ----- slots -----
    def upload_template(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Prescription Image", "",
                                              "Images (*.png *.jpg *.jpeg)")
        if path:
            dest = TEMPLATE_DIR / os.path.basename(path)
            shutil.copy2(path, dest)
            self.settings.set("template_path", str(dest))
            if hasattr(self.main_window, 'prescription_page'):
                self.main_window.prescription_page.refresh_template()
            QMessageBox.information(self, "Template", "Template image updated.")

    def edit_template(self):
        tpl_path = self.settings.get("template_path", "")
        if not tpl_path or not os.path.exists(tpl_path):
            QMessageBox.warning(self, "Missing", "Upload a template first.")
            return
        pixmap = QPixmap(tpl_path)
        if pixmap.isNull():
            QMessageBox.warning(self, "Error", "Cannot load image.")
            return
        editor = TemplateEditor(self, pixmap, self.settings)
        editor.exec()
        if hasattr(self.main_window, 'prescription_page'):
            self.main_window.prescription_page.refresh_template()

    def choose_color(self, key):
        color = QColorDialog.getColor()
        if color.isValid():
            self.settings.settings["theme"][key] = color.name()
            self.settings.save()

    def apply_theme_preset(self):
        preset_key = self.theme_combo.currentData()
        preset = THEME_PRESETS.get(preset_key)
        if not preset:
            return
        self.settings.settings["theme_preset"] = preset_key
        self.settings.settings["theme"] = copy.deepcopy(preset)
        self.settings.save()
        QApplication.instance().setStyleSheet(generate_stylesheet(self.settings))
        # Rebuild chrome that hard-codes theme colors
        try:
            if hasattr(self.main_window, "rebuild_chrome"):
                self.main_window.rebuild_chrome()
        except Exception as e:
            log_error("rebuild_chrome after theme", e)
        QMessageBox.information(
            self, "Theme Applied",
            f"Theme «{self.theme_combo.currentText()}» applied."
        )

    def apply_appearance(self):
        family = self.font_combo.currentFont().family()
        size = self.font_size_spin.value()
        self.settings.set("font", {"family": family, "size": size})
        QApplication.instance().setStyleSheet(generate_stylesheet(self.settings))
        QMessageBox.information(self, "Applied", f"Font: {family} {size}pt applied.")

    def set_password(self):
        pwd = self.pwd_edit.text()
        if pwd:
            h = hash_password(pwd)
            self.settings.set("password_hash", h)
            QMessageBox.information(self, "Password", "Password set. Required at next launch.")
        else:
            self.settings.set("password_hash", "")
            QMessageBox.information(self, "Password", "Password removed.")
        self.pwd_edit.clear()

    def save_print_settings(self):
        self.settings.set("print_settings", {
            "paper_size": self.paper_combo.currentText(),
            "orientation": self.orientation_combo.currentText().lower(),
            "margin_mm": self.margin_spin.value()
        })
        QMessageBox.information(self, "Print", "Print settings saved.")
    def backup_database_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Backup Folder")
        if not folder:
            return
        try:
            saved_path = backup_database_to(folder)
            QMessageBox.information(self, "Backup Complete", f"Database backed up to:\n{saved_path}")
        except Exception as e:
            log_error("manual backup failed")
            QMessageBox.critical(self, "Backup Failed", str(e))

    def import_backup_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Backup Database File", "", "Database Files (*.db)")
        if not file_path:
            return
        confirm = QMessageBox.question(
            self, "Import Backup",
            "This will REPLACE all current drugs and disease presets with the selected backup file.\n"
            "A safety copy of your current database will be made first.\n"
            "Eva will close after import — please reopen it. Continue?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return
        try:
            safety_dir = DATA_DIR / "pre_import_safety"
            safety_dir.mkdir(exist_ok=True)
            backup_database_to(str(safety_dir))
            shutil.copy2(file_path, DB_PATH)
            QMessageBox.information(self, "Import Complete",
                                    "Backup imported successfully. Eva will now close.\n"
                                    "Please reopen the application.")
            QApplication.instance().quit()
        except Exception as e:
            log_error("import backup failed")
            QMessageBox.critical(self, "Import Failed", str(e))
    def choose_auto_backup_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Auto-Backup Folder")
        if folder:
            self.auto_backup_folder_edit.setText(folder)

    def save_auto_backup_settings(self):
        folder = self.auto_backup_folder_edit.text().strip()
        enabled = self.auto_backup_check.isChecked()
        if enabled and not folder:
            QMessageBox.warning(self, "Missing Folder", "Please choose a backup folder first.")
            return
        current = self.settings.get("auto_backup", {})
        current["enabled"] = enabled
        current["folder"] = folder
        current["interval_minutes"] = self.auto_backup_interval_spin.value()
        self.settings.set("auto_backup", current)
        QMessageBox.information(self, "Saved", "Automatic backup settings saved.")

    def reset_settings(self):
        confirm = QMessageBox.question(
            self, "Reset Settings",
            "This will reset all appearance, print, and template field settings to default.\n"
            "This cannot be undone. Continue?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return
        self.settings.reset_to_default()
        QApplication.instance().setStyleSheet(generate_stylesheet(self.settings))
        QMessageBox.information(self, "Reset Complete",
                                "Settings have been reset. Please restart Eva for all changes to fully apply.")
# ----------------------------------------------------------------------
# Main Window
