"""
Optional app-lock password dialog shown at startup when a password is set
in Settings → Security.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from eva.core.settings import SettingsManager
from eva.core.utils import hash_password, log_error, verify_password

class AppPasswordDialog(QDialog):
    def __init__(self, expected_hash: str, settings: "SettingsManager" = None, parent=None):
        super().__init__(parent)
        self.expected_hash = expected_hash
        self.settings = settings
        self.setWindowTitle("Eva — Locked")
        self.setModal(True)
        self.setMinimumWidth(360)
        self._attempts = 0
        self._unlocked = False

        layout = QVBoxLayout(self)
        title = QLabel("Enter password to open Eva")
        title.setStyleSheet("font-weight: 700; font-size: 15px;")
        layout.addWidget(title)

        self.pwd_edit = QLineEdit()
        self.pwd_edit.setEchoMode(QLineEdit.Password)
        self.pwd_edit.setMinimumHeight(38)
        self.pwd_edit.returnPressed.connect(self.try_unlock)
        layout.addWidget(self.pwd_edit)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #e11d48; font-size: 12px;")
        layout.addWidget(self.error_label)

        btn_row = QHBoxLayout()
        quit_btn = QPushButton("Quit")
        quit_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Unlock")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self.try_unlock)
        btn_row.addWidget(quit_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

    def try_unlock(self):
        pwd = self.pwd_edit.text()
        if verify_password(pwd, self.expected_hash):
            self._unlocked = True
            # Transparently upgrade a legacy unsalted-sha256 hash to the
            # salted PBKDF2 format now that we know the password is correct.
            if self.settings is not None and not self.expected_hash.startswith("pbkdf2$"):
                try:
                    self.settings.set("password_hash", hash_password(pwd))
                except Exception as e:
                    log_error("AppPasswordDialog: legacy hash upgrade failed", e)
            self.accept()
            return
        self._attempts += 1
        self.pwd_edit.clear()
        self.error_label.setText("Incorrect password.")
        if self._attempts >= 5:
            QMessageBox.critical(self, "Locked", "Too many incorrect attempts. Eva will now close.")
            self.reject()


def run_app_password_gate(settings: "SettingsManager") -> bool:
    """Returns True if allowed to proceed (no password set, or correct password entered)."""
    pwd_hash = settings.get("password_hash", "")
    if not pwd_hash:
        return True
    dlg = AppPasswordDialog(pwd_hash, settings=settings)
    return dlg.exec() == QDialog.Accepted and dlg._unlocked

