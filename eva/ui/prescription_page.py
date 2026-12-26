"""
Prescription page: patient info, dynamic drug lines, live overlay render
onto the clinic's scanned prescription paper, save/print/history.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path as FsPath
from typing import List

from PySide6.QtCore import QMarginsF, QEvent, QRectF, Qt, QStringListModel, QTimer, QSize
from PySide6.QtGui import QFont, QPainter, QPixmap
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QCompleter, QDialog,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
    QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QToolButton,
    QVBoxLayout, QWidget,
)
from PySide6.QtGui import QPageSize, QPageLayout

from eva.core.config import DRAFT_PATH, DRUG_TYPE_OPTIONS
from eva.core.database import DiseasePreset, Drug, PrescriptionRecord, SessionLocal
from eva.core.settings import SettingsManager
from eva.core.styles import style_completer_popup
from eva.core.utils import (
    generate_prescription_filename,
    get_prescriptions_folder,
    log_error,
    sync_history_index_from_folder,
)
from eva.ui.widgets import enable_custom_drug_type

class PrescriptionPage(QWidget):
    def __init__(self, settings: SettingsManager):
        super().__init__()
        self.settings = settings
        # Every DB access in this class opens and closes its own short-lived
        # SessionLocal() where needed (see auto_fill_drug, on_diagnosis_changed,
        # save_prescription, show_history) — no session is held open for the
        # lifetime of the page, so there's nothing to leak or go stale.
        self.template_pixmap = None
        self.drug_rows = []
        self.load_template()
        self.setup_ui()
        QApplication.instance().installEventFilter(self)

    def load_template(self):
        tpl_path = self.settings.get("template_path", "")
        if tpl_path and os.path.exists(tpl_path):
            self.template_pixmap = QPixmap(tpl_path)
            if self.template_pixmap.isNull():
                self.template_pixmap = None
        else:
            self.template_pixmap = None

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(12)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        title_label = QLabel("Prescription")
        title_label.setObjectName("PageTitle")
        title_label.setStyleSheet("font-size: 20px; font-weight: 700;")
        top_bar.addWidget(title_label)
        top_bar.addStretch()

        preview_btn = QPushButton("Preview")
        preview_btn.setMinimumHeight(38)
        preview_btn.clicked.connect(self.show_preview)

        history_btn = QPushButton("History")
        history_btn.setMinimumHeight(38)
        history_btn.clicked.connect(self.show_history)

        save_btn = QPushButton("Save")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setMinimumHeight(38)
        save_btn.clicked.connect(self.save_prescription)

        print_btn = QPushButton("Print")
        print_btn.setMinimumHeight(38)
        print_btn.clicked.connect(self.print_prescription)
        clear_btn = QPushButton("Clear")
        clear_btn.setMinimumHeight(38)
        clear_btn.clicked.connect(self.clear_all_fields)

        top_bar.addWidget(preview_btn)
        top_bar.addWidget(history_btn)
        top_bar.addWidget(save_btn)
        top_bar.addWidget(print_btn)
        top_bar.addWidget(clear_btn)
        main_layout.addLayout(top_bar)

        # Patient Info + Medications side by side (template image removed from page)
        right_splitter = QSplitter(Qt.Horizontal)

        # ----- Patient info column -----
        info_scroll = QScrollArea()
        info_scroll.setWidgetResizable(True)
        info_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        info_content = QWidget()
        info_outer = QVBoxLayout(info_content)
        info_outer.setContentsMargins(6, 6, 6, 6)
        info_outer.setSpacing(4)

        info_group = QGroupBox("Patient Information")
        info_form = QFormLayout()
        info_form.setContentsMargins(16, 18, 16, 16)
        info_form.setSpacing(10)
        info_form.setVerticalSpacing(12)
        info_form.setHorizontalSpacing(14)
        info_form.setRowWrapPolicy(QFormLayout.DontWrapRows)
        info_form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        info_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        field_h = 42

        def _wide(w):
            w.setMinimumHeight(field_h)
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.patient_name_edit = QLineEdit()
        self.patient_name_edit.setPlaceholderText("Type patient name...")
        _wide(self.patient_name_edit)
        

        self.age_spin = QSpinBox()
        self.age_spin.setRange(0, 150)
        self.age_spin.setSpecialValueText(" ")
        self.age_spin.setValue(0)
        _wide(self.age_spin)

        self.gender_combo = QComboBox()
        self.gender_combo.addItems(["Male", "Female", "Other"])
        _wide(self.gender_combo)

        self.date_edit = QLineEdit()
        self.date_edit.setText(datetime.now().strftime("%Y-%m-%d"))
        _wide(self.date_edit)

        self.diagnosis_edit = QComboBox()
        self.diagnosis_edit.setEditable(True)
        self.diagnosis_edit.setInsertPolicy(QComboBox.NoInsert)
        self.diagnosis_edit.setMinimumHeight(field_h)
        # Force a readable width inside the form (ComboBox often shrinks otherwise)
        self.diagnosis_edit.setMinimumContentsLength(28)
        self.diagnosis_edit.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.diagnosis_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if self.diagnosis_edit.lineEdit():
            self.diagnosis_edit.lineEdit().setPlaceholderText("Type diagnosis to auto-load preset...")
        self._diag_signals_wired = False
        self._setup_diagnosis_completer()

        self.bp_edit = QLineEdit()
        _wide(self.bp_edit)
        self.hr_edit = QLineEdit()
        _wide(self.hr_edit)
        self.temp_edit = QLineEdit()
        _wide(self.temp_edit)
        self.spo2_edit = QLineEdit()
        _wide(self.spo2_edit)

        info_form.addRow("Patient Name:", self.patient_name_edit)
        info_form.addRow("Age:", self.age_spin)
        info_form.addRow("Gender:", self.gender_combo)
        info_form.addRow("Date:", self.date_edit)
        info_form.addRow("Diagnosis:", self.diagnosis_edit)
        info_form.addRow("BP:", self.bp_edit)
        info_form.addRow("HR:", self.hr_edit)
        info_form.addRow("Temp:", self.temp_edit)
        info_form.addRow("SpO2:", self.spo2_edit)
        info_group.setLayout(info_form)
        info_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        info_outer.addWidget(info_group, 1)
        info_scroll.setWidget(info_content)
        info_scroll.setMinimumWidth(420)
        right_splitter.addWidget(info_scroll)

        # ----- Medications column -----
        drug_scroll_outer = QScrollArea()
        drug_scroll_outer.setWidgetResizable(True)
        drug_outer_content = QWidget()
        drug_outer_layout = QVBoxLayout(drug_outer_content)
        drug_outer_layout.setSpacing(15)

        drug_group = QGroupBox("Medications")
        drug_inner = QVBoxLayout()
        self.drug_scroll = QScrollArea()
        self.drug_scroll.setWidgetResizable(True)
        self.drugs_widget = QWidget()
        self.drugs_layout = QVBoxLayout(self.drugs_widget)
        self.drugs_layout.setSpacing(4)
        self.drug_scroll.setWidget(self.drugs_widget)
        drug_inner.addWidget(self.drug_scroll)

        add_drug_btn = QPushButton("➕ Add Drug Line")
        add_drug_btn.setMinimumHeight(32)
        add_drug_btn.clicked.connect(lambda: self.add_drug_row())
        drug_inner.addWidget(add_drug_btn)
        drug_group.setLayout(drug_inner)
        drug_outer_layout.addWidget(drug_group, 1)

        drug_scroll_outer.setWidget(drug_outer_content)
        right_splitter.addWidget(drug_scroll_outer)

        right_splitter.setStretchFactor(0, 3)  # Patient Information — wider
        right_splitter.setStretchFactor(1, 2)  # Medications
        right_splitter.setSizes([520, 480])
        main_layout.addWidget(right_splitter, 1)

    def _setup_patient_name_completer(self):
        """Suggestion list for patient names from previously saved prescriptions."""
        names = set()
        try:
            folder = get_prescriptions_folder(self.settings)
            for fp in folder.glob("*.png"):
                stem = fp.stem
                if "-" in stem:
                    name_part = stem.split("-", 1)[0]
                else:
                    name_part = stem
                name_part = name_part.replace("_", " ").strip()
                if name_part and name_part.lower() != "unknown":
                    names.add(name_part)
        except Exception:
            pass
        model = QStringListModel(sorted(names, key=str.lower))
        completer = QCompleter()
        completer.setModel(model)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        self.patient_name_edit.setCompleter(completer)
        style_completer_popup(completer, self.settings)
        self._patient_name_model = model

    def refresh_patient_name_completer(self):
        if not hasattr(self, "_patient_name_model"):
            return
        names = set()
        try:
            folder = get_prescriptions_folder(self.settings)
            for fp in folder.glob("*.png"):
                stem = fp.stem
                if "-" in stem:
                    name_part = stem.split("-", 1)[0]
                else:
                    name_part = stem
                name_part = name_part.replace("_", " ").strip()
                if name_part and name_part.lower() != "unknown":
                    names.add(name_part)
        except Exception:
            pass
        self._patient_name_model.setStringList(sorted(names, key=str.lower))

    def _get_disease_names(self) -> List[str]:
        session = SessionLocal()
        try:
            names = [d[0] for d in session.query(DiseasePreset.disease_name).distinct().all() if d[0]]
            return sorted(names, key=str.lower)
        except Exception:
            return []
        finally:
            session.close()

    def _setup_diagnosis_completer(self):
        """Refresh disease list in diagnosis combo; wire signals only once."""
        names = self._get_disease_names()
        current = self.diagnosis_edit.currentText()
        self.diagnosis_edit.blockSignals(True)
        le = self.diagnosis_edit.lineEdit()
        if le:
            le.blockSignals(True)
        self.diagnosis_edit.clear()
        self.diagnosis_edit.addItems(names)
        self.diagnosis_edit.setCurrentText(current)
        if le:
            le.blockSignals(False)
        self.diagnosis_edit.blockSignals(False)

        completer = self.diagnosis_edit.completer()
        if completer:
            completer.setCompletionMode(QCompleter.PopupCompletion)
            completer.setFilterMode(Qt.MatchContains)
            completer.setCaseSensitivity(Qt.CaseInsensitive)
            completer.setMaxVisibleItems(12)
            style_completer_popup(completer, self.settings)

        # Connect once — avoids RuntimeWarning: Failed to disconnect
        if not getattr(self, "_diag_signals_wired", False):
            if completer:
                completer.activated.connect(self._diagnosis_picked)
            if le:
                le.returnPressed.connect(self._diagnosis_enter_pressed)
            # Fallback if user picks from drop-down list (not only completer popup)
            self.diagnosis_edit.activated.connect(
                lambda _=None: self.on_diagnosis_changed(self.diagnosis_edit.currentText())
            )
            self._diag_signals_wired = True

    def _hide_diagnosis_popup(self):
        try:
            self.diagnosis_edit.hidePopup()
        except Exception:
            pass
        c = self.diagnosis_edit.completer()
        if c and c.popup() is not None:
            c.popup().hide()

    def _diagnosis_picked(self, text: str):
        """User chose a completion — set text, load preset, close popup, leave field cleanly."""
        self._hide_diagnosis_popup()
        self.diagnosis_edit.blockSignals(True)
        self.diagnosis_edit.setCurrentText(str(text))
        self.diagnosis_edit.blockSignals(False)
        self.on_diagnosis_changed(str(text))
        # Move focus to next field so typing does not stay on diagnosis
        QTimer.singleShot(0, lambda: self.bp_edit.setFocus())

    def _diagnosis_enter_pressed(self):
        """Enter in diagnosis: accept visible completion if any, then advance focus."""
        c = self.diagnosis_edit.completer()
        if c and c.popup() is not None and c.popup().isVisible():
            idx = c.popup().currentIndex()
            if idx.isValid():
                text = c.completionModel().data(idx)
                if text:
                    self._diagnosis_picked(str(text))
                    return
            # No highlighted row — use current line text
            self._hide_diagnosis_popup()
            self.on_diagnosis_changed(self.diagnosis_edit.currentText())
            self.bp_edit.setFocus()
            return
        self._hide_diagnosis_popup()
        self.on_diagnosis_changed(self.diagnosis_edit.currentText())
        self.bp_edit.setFocus()

    def refresh_diagnosis_completer(self):
        """Refresh disease list after presets change."""
        self._setup_diagnosis_completer()

    def refresh_template(self):
        self.load_template()

    # ----- Drug rows -----
    def get_drug_names(self) -> List[str]:
        session = SessionLocal()
        try:
            return [d.name for d in session.query(Drug).all()]
        finally:
            session.close()

    def get_drug_types(self) -> List[str]:
        session = SessionLocal()
        try:
            return [t[0] for t in session.query(Drug.drug_type).distinct().all() if t[0]]
        finally:
            session.close()

    def add_drug_row(self, drug_dict=None):
        row = QWidget()
        outer = QVBoxLayout(row)
        outer.setContentsMargins(4, 3, 4, 3)
        outer.setSpacing(2)
        row.setStyleSheet("border: 1px solid rgba(128,128,128,0.25); border-radius: 10px;")

        # ----- Line 1: Type + Drug Name + Dosage -----
        line1 = QHBoxLayout()

        type_combo = QComboBox()
        type_combo.addItems(DRUG_TYPE_OPTIONS)
        enable_custom_drug_type(type_combo)

        name_combo = QComboBox()
        name_combo.setEditable(True)
        name_combo.addItems(self.get_drug_names())
        name_combo.setCurrentText("")
        name_combo.setInsertPolicy(QComboBox.NoInsert)
        completer = name_combo.completer()
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setMaxVisibleItems(12)
        style_completer_popup(completer, self.settings)

        def _hide_drug_popup(combo=name_combo, comp=completer):
            try:
                combo.hidePopup()
            except Exception:
                pass
            try:
                if comp is not None and comp.popup() is not None:
                    comp.popup().hide()
            except Exception:
                pass

        def do_autofill(_=None, r=row):
            self.auto_fill_drug(r, r.name_combo.currentText())

        def on_drug_picked(text, r=row, combo=name_combo):
            """Same behavior as diagnosis completer: accept, autofill, close popup."""
            _hide_drug_popup()
            combo.blockSignals(True)
            combo.setCurrentText(str(text))
            combo.blockSignals(False)
            self.auto_fill_drug(r, str(text))
            # Advance focus like diagnosis field (next widget = dosage)
            QTimer.singleShot(0, lambda: r.dosage_edit.setFocus())

        def on_drug_enter_pressed(r=row, combo=name_combo, comp=completer):
            """Enter on drug name: accept highlighted completion if any, close list, autofill."""
            if comp and comp.popup() is not None and comp.popup().isVisible():
                idx = comp.popup().currentIndex()
                if idx.isValid():
                    text = comp.completionModel().data(idx)
                    if text:
                        on_drug_picked(str(text), r, combo)
                        return
            _hide_drug_popup()
            do_autofill()
            QTimer.singleShot(0, lambda: r.dosage_edit.setFocus())

        name_combo.activated.connect(do_autofill)
        name_combo.lineEdit().editingFinished.connect(do_autofill)
        completer.activated.connect(on_drug_picked)
        name_combo.lineEdit().returnPressed.connect(on_drug_enter_pressed)

        dosage_edit = QLineEdit()
        dosage_edit.setPlaceholderText("Dosage")

        line1.addWidget(QLabel("Type:"))
        line1.addWidget(type_combo, 1)
        line1.addWidget(QLabel("Drug Name:"))
        line1.addWidget(name_combo, 2)
        line1.addWidget(QLabel("Dose:"))
        line1.addWidget(dosage_edit, 1)
        outer.addLayout(line1)

        # ----- Line 2: 1×3 (default) + Time + Meal + N -----
        line2 = QHBoxLayout()

        times_left = QSpinBox()
        times_left.setRange(1, 20)
        times_left.setValue(1)
        times_left.setFixedWidth(70)
        times_left.setMinimumHeight(32)

        times_right = QSpinBox()
        times_right.setRange(1, 20)
        times_right.setValue(3)   # default 1×3
        times_right.setFixedWidth(70)
        times_right.setMinimumHeight(32)

        time_combo = QComboBox()
        time_combo.addItems(["Morning", "Afternoon", "Evening", "As needed", "."])

        meal_combo = QComboBox()
        meal_combo.addItems(["before meal", "after meal", "with meal", "either"])

        N_spin = QSpinBox()
        N_spin.setRange(1, 1000)
        N_spin.setValue(1)
        N_spin.setFixedWidth(60)

        remove_btn = QToolButton()
        remove_btn.setText("🗑")
        remove_btn.clicked.connect(lambda: self.remove_drug_row(row))

        line2.addWidget(times_left)
        line2.addWidget(QLabel("×"))
        line2.addWidget(times_right)
        line2.addWidget(time_combo)
        line2.addWidget(meal_combo)
        line2.addWidget(QLabel("N:"))
        line2.addWidget(N_spin)
        line2.addStretch()
        line2.addWidget(remove_btn)
        outer.addLayout(line2)

        row.type_combo = type_combo
        row.name_combo = name_combo
        row.dosage_edit = dosage_edit
        row.times_left = times_left
        row.times_right = times_right
        row.time_combo = time_combo
        row.meal_combo = meal_combo
        row.N_spin = N_spin

        if drug_dict:
            t_idx = type_combo.findText(drug_dict.get("type", ""))
            if t_idx >= 0:
                type_combo.setCurrentIndex(t_idx)
            elif drug_dict.get("type"):
                type_combo.setCurrentText(drug_dict.get("type"))
            else:
                type_combo.setCurrentIndex(0)
            name_combo.setCurrentText(drug_dict.get("name", ""))
            dosage_edit.setText(drug_dict.get("dosage", ""))

            times_val = drug_dict.get("times", "1x3")
            if isinstance(times_val, str) and ("x" in str(times_val).lower() or "×" in str(times_val)):
                parts = str(times_val).replace("×", "x").split("x")
                times_left.setValue(int(parts[0].strip()) if parts[0].strip().isdigit() else 1)
                times_right.setValue(int(parts[1].strip()) if len(parts) > 1 and parts[1].strip().isdigit() else 3)
            else:
                times_left.setValue(int(times_val) if times_val else 1)
                times_right.setValue(3)

            time_idx = time_combo.findText(drug_dict.get("time", "Morning"))
            if time_idx >= 0:
                time_combo.setCurrentIndex(time_idx)

            meal_combo.setCurrentText(drug_dict.get("meal", "either"))
            N_spin.setValue(drug_dict.get("N", 1))

        self.drugs_layout.addWidget(row)
        self.drug_rows.append(row)

    def remove_drug_row(self, row_widget):
        self.drugs_layout.removeWidget(row_widget)
        row_widget.deleteLater()
        if row_widget in self.drug_rows:
            self.drug_rows.remove(row_widget)

    def auto_fill_drug(self, row, drug_name):
        if not drug_name:
            return
        session = SessionLocal()
        try:
            drug = session.query(Drug).filter(Drug.name.ilike(drug_name.strip())).first()
        finally:
            session.close()
        if not drug:
            return
        t_idx = row.type_combo.findText(drug.drug_type or "")
        if t_idx >= 0:
            row.type_combo.setCurrentIndex(t_idx)
        elif drug.drug_type:
            row.type_combo.setCurrentText(drug.drug_type)
        else:
            row.type_combo.setCurrentIndex(0)
        row.dosage_edit.setText(drug.dosage or "")
        tl = getattr(drug, "times_left", None) or drug.times_per_day or 1
        tr = getattr(drug, "times_right", None) or 3
        row.times_left.setValue(tl)
        row.times_right.setValue(tr)
        tod = getattr(drug, "time_of_day", None) or "Morning"
        t_idx = row.time_combo.findText(tod)
        if t_idx >= 0:
            row.time_combo.setCurrentIndex(t_idx)
        idx = row.meal_combo.findText(drug.before_after_meal or "either")
        if idx >= 0:
            row.meal_combo.setCurrentIndex(idx)
        row.N_spin.setValue(getattr(drug, "N", 1) or 1)
    def on_diagnosis_changed(self, text):
        text = text.strip()
        if len(text) < 2:
            return
        session = SessionLocal()
        try:
            preset = session.query(DiseasePreset).filter(
                DiseasePreset.disease_name.ilike(text)
            ).first()
        finally:
            session.close()
        if not preset:
            return
        try:
            drugs = json.loads(preset.drugs_json)
        except (json.JSONDecodeError, TypeError):
            return
        for row in self.drug_rows[:]:
            self.remove_drug_row(row)
        for d in drugs:
            self.add_drug_row(d)
    # ----- Crash-recovery draft -----
    def _gather_draft_state(self):
        return {
            "patient_name": self.patient_name_edit.text(),
            "age": self.age_spin.value(),
            "gender": self.gender_combo.currentText(),
            "date": self.date_edit.text(),
            "diagnosis": self.diagnosis_edit.currentText(),
            "bp": self.bp_edit.text(),
            "hr": self.hr_edit.text(),
            "temp": self.temp_edit.text(),
            "spo2": self.spo2_edit.text(),
            "drugs": [
                {
                    "type": row.type_combo.currentText(),
                    "name": row.name_combo.currentText(),
                    "dosage": row.dosage_edit.text(),
                    "times": f"{row.times_left.value()}x{row.times_right.value()}",
                    "time": row.time_combo.currentText(),
                    "meal": row.meal_combo.currentText(),
                    "N": row.N_spin.value(),
                }
                for row in self.drug_rows
            ]
        }
    def save_draft(self):
        try:
            state = self._gather_draft_state()
            has_data = state["patient_name"].strip() or state["diagnosis"].strip() or state["drugs"]
            if has_data:
                with open(DRAFT_PATH, 'w') as f:
                    json.dump(state, f)
        except Exception:
            pass

    def clear_draft(self):
        try:
            if DRAFT_PATH.exists():
                DRAFT_PATH.unlink()
        except Exception:
            pass

    def load_draft_if_exists(self):
        if not DRAFT_PATH.exists():
            return
        try:
            with open(DRAFT_PATH) as f:
                state = json.load(f)
        except Exception:
            return
        answer = QMessageBox.question(
            self, "Recover Unsaved Prescription",
            "Eva found an unsaved prescription from your last session\n"
            "(likely from an unexpected shutdown). Do you want to recover it?",
            QMessageBox.Yes | QMessageBox.No
        )
        if answer != QMessageBox.Yes:
            self.clear_draft()
            return
        self.patient_name_edit.setText(state.get("patient_name", ""))
        self.age_spin.setValue(state.get("age", 0))
        idx = self.gender_combo.findText(state.get("gender", ""))
        if idx >= 0:
            self.gender_combo.setCurrentIndex(idx)
        self.date_edit.setText(state.get("date", ""))
        # Block signals while restoring the diagnosis text: otherwise the
        # textChanged handler (on_diagnosis_changed) auto-loads that disease's
        # preset drugs and they get added on top of the draft's own saved
        # drug rows below, causing drugs to appear that the user never wrote.
        self.diagnosis_edit.blockSignals(True)
        self.diagnosis_edit.setCurrentText(state.get("diagnosis", ""))
        self.diagnosis_edit.blockSignals(False)
        self.bp_edit.setText(state.get("bp", ""))
        self.hr_edit.setText(state.get("hr", ""))
        self.temp_edit.setText(state.get("temp", ""))
        self.spo2_edit.setText(state.get("spo2", ""))
        for d in state.get("drugs", []):
            self.add_drug_row(d)
    # ----- Focus navigation with Enter (app-wide filter) -----
    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            # Let diagnosis line-edit handle Enter (closes completer + advances)
            le = self.diagnosis_edit.lineEdit() if hasattr(self, "diagnosis_edit") else None
            if le is not None and (obj is le or obj is self.diagnosis_edit):
                return False
            c = self.diagnosis_edit.completer() if hasattr(self, "diagnosis_edit") else None
            if c and c.popup() is not None and c.popup().isVisible():
                return False

            # Let drug-name line-edit handle Enter the same way (close popup + autofill)
            for row in getattr(self, "drug_rows", []):
                nc = getattr(row, "name_combo", None)
                if nc is None:
                    continue
                nle = nc.lineEdit()
                if obj is nle or obj is nc:
                    return False
                nc_comp = nc.completer()
                if nc_comp and nc_comp.popup() is not None and nc_comp.popup().isVisible():
                    # Still focused somewhere related — allow drug Enter handler
                    if obj is nle or obj is nc or (nc_comp.popup() is not None and obj is nc_comp.popup()):
                        return False

            current = self._resolve_focus_target(QApplication.focusWidget())
            for row in getattr(self, "drug_rows", []):
                if current is getattr(row, "name_combo", None):
                    # Close drug suggestion list (same as diagnosis completer)
                    try:
                        row.name_combo.hidePopup()
                    except Exception:
                        pass
                    c = row.name_combo.completer()
                    if c and c.popup() is not None:
                        try:
                            c.popup().hide()
                        except Exception:
                            pass
                    self.auto_fill_drug(row, row.name_combo.currentText())
                    break
                # If focus is on the line-edit inside name_combo
                le = getattr(row, "name_combo", None)
                if le is not None and le.lineEdit() is not None and obj is le.lineEdit():
                    try:
                        le.hidePopup()
                    except Exception:
                        pass
                    c = le.completer()
                    if c and c.popup() is not None:
                        try:
                            c.popup().hide()
                        except Exception:
                            pass
                    self.auto_fill_drug(row, le.currentText())
                    break
            ordered = self._ordered_widgets()
            if current in ordered:
                idx = ordered.index(current)
                if idx + 1 < len(ordered):
                    nxt = ordered[idx + 1]
                    nxt.setFocus()
                    if isinstance(nxt, QComboBox) and nxt.isEditable() and nxt.lineEdit():
                        nxt.lineEdit().selectAll()
                    return True
        return super().eventFilter(obj, event)

    def _resolve_focus_target(self, widget):
        if widget is None:
            return None
        parent = widget.parentWidget()
        if isinstance(widget, QLineEdit) and isinstance(parent, QComboBox):
            return parent
        return widget

    def _ordered_widgets(self):
        widgets = [self.patient_name_edit, self.age_spin, self.gender_combo,
                   self.date_edit, self.diagnosis_edit, self.bp_edit,
                   self.hr_edit, self.temp_edit, self.spo2_edit]
        for row in self.drug_rows:
            widgets.extend([
                row.type_combo,
                row.name_combo,
                row.dosage_edit,
                row.times_left,
                row.times_right,
                row.time_combo,
                row.meal_combo,
                row.N_spin
            ])
        return widgets
    def _collect_drug_strings(self):
        res = []
        for row in self.drug_rows:
            name = row.name_combo.currentText().strip()
            if not name:
                continue
            dtype = row.type_combo.currentText().strip()
            label = f"{dtype}_{name}" if dtype else name
            dosage = row.dosage_edit.text().strip()
            times_str = f"{row.times_left.value()}×{row.times_right.value()}"
            time_of_day = row.time_combo.currentText()
            meal = row.meal_combo.currentText()
            N = row.N_spin.value()
            res.append(f"{label} {dosage} - {times_str} - {time_of_day} - {meal} - N: {N}".strip())
        return res
    def _field_text_map(self):
        return {
            "patient_name": self.patient_name_edit.text(),
            "age": "" if self.age_spin.value() == 0 else str(self.age_spin.value()),
            "gender": self.gender_combo.currentText(),
            "date": self.date_edit.text(),
            "diagnosis": self.diagnosis_edit.currentText(),
            "bp": self.bp_edit.text(),
            "heart_rate": self.hr_edit.text(),
            "temperature": self.temp_edit.text(),
            "spo2": self.spo2_edit.text(),
        }

    def _render_final_pixmap(self):
        if not self.template_pixmap:
            return None
        final = self.template_pixmap.copy()
        painter = QPainter(final)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setPen(Qt.black)

        texts = self._field_text_map()
        drug_strings = self._collect_drug_strings()

        field_rects = self.settings.get("field_rects", [])
        for item in field_rects:
            field = item["field"]
            x, y, w, h = item["rect"]
            font_mode = item.get("font_mode", "auto")
            if font_mode == "auto":
                computed_size = max(6, int(h * 0.5))
                painter.setFont(QFont("Arial", computed_size))
            else:
                painter.setFont(QFont("Arial", item.get("font_size", 12)))
            if field.startswith("drug_"):
                idx = int(field.split("_")[1]) - 1
                if idx < len(drug_strings):
                    row = self.drug_rows[idx] if idx < len(self.drug_rows) else None
                    if row:
                        dtype = row.type_combo.currentText().strip()
                        dname = row.name_combo.currentText().strip()
                        label = f"{dtype}_{dname}" if dtype else dname
                        line1 = " ".join(p for p in [label, row.dosage_edit.text()] if p)
                        times_str = f"{row.times_left.value()}×{row.times_right.value()}"
                        line2 = f"{times_str} - {row.time_combo.currentText()} - {row.meal_combo.currentText()} - N: {row.N_spin.value()}"
                        txt = f"{line1}\n{line2}"
                    else:
                        txt = ""
                else:
                    txt = ""
            else:
                txt = texts.get(field, "")
            painter.drawText(QRectF(x, y, w, h), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, txt)
        painter.end()
        return final

    def show_preview(self):
        """Reliable full-size preview (scroll + zoom)."""
        final_pix = self._render_final_pixmap()
        if not final_pix or final_pix.isNull():
            QMessageBox.warning(self, "No Template", "Upload a template image first.")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Preview")
        screen = QApplication.primaryScreen().availableGeometry()
        dialog.resize(int(screen.width() * 0.78), int(screen.height() * 0.88))

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        toolbar = QHBoxLayout()
        info = QLabel(f"{final_pix.width()} × {final_pix.height()} px")
        info.setObjectName("MutedLabel")
        toolbar.addWidget(info)
        toolbar.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setAlignment(Qt.AlignCenter)
        scroll.setStyleSheet("QScrollArea { background: #111; border: 1px solid #333; border-radius: 12px; }")

        img_label = QLabel()
        img_label.setAlignment(Qt.AlignCenter)
        img_label.setStyleSheet("background: #111;")
        # Keep an original for rescaling
        dialog._preview_pix = final_pix
        dialog._preview_scale = 1.0

        def apply_scale():
            pix = dialog._preview_pix
            sc = dialog._preview_scale
            w = max(50, int(pix.width() * sc))
            h = max(50, int(pix.height() * sc))
            scaled = pix.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            img_label.setPixmap(scaled)
            img_label.adjustSize()

        def fit_to_window():
            vw = max(100, scroll.viewport().width() - 24)
            vh = max(100, scroll.viewport().height() - 24)
            pix = dialog._preview_pix
            if pix.width() <= 0 or pix.height() <= 0:
                return
            dialog._preview_scale = min(vw / pix.width(), vh / pix.height())
            apply_scale()

        def zoom_in():
            dialog._preview_scale = min(4.0, dialog._preview_scale * 1.2)
            apply_scale()

        def zoom_out():
            dialog._preview_scale = max(0.15, dialog._preview_scale / 1.2)
            apply_scale()

        zoom_out_btn = QPushButton("Zoom −")
        zoom_out_btn.setMinimumHeight(36)
        zoom_out_btn.clicked.connect(zoom_out)
        zoom_in_btn = QPushButton("Zoom +")
        zoom_in_btn.setMinimumHeight(36)
        zoom_in_btn.clicked.connect(zoom_in)
        fit_btn = QPushButton("Fit to Window")
        fit_btn.setMinimumHeight(36)
        fit_btn.clicked.connect(fit_to_window)
        toolbar.addWidget(zoom_out_btn)
        toolbar.addWidget(zoom_in_btn)
        toolbar.addWidget(fit_btn)
        layout.addLayout(toolbar)

        scroll.setWidget(img_label)
        layout.addWidget(scroll, 1)

        btn_row = QHBoxLayout()
        close_btn = QPushButton("Close")
        close_btn.setMinimumHeight(42)
        close_btn.clicked.connect(dialog.accept)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        # First paint at full-ish size, then fit once the viewport has a real size
        dialog._preview_scale = 1.0
        apply_scale()
        QTimer.singleShot(80, fit_to_window)
        dialog.exec()
    def clear_all_fields(self):
        reply = QMessageBox.question(
            self, "Clear Prescription",
            "Clear all patient details and medications?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        self.patient_name_edit.clear()
        self.age_spin.setValue(0)
        self.gender_combo.setCurrentIndex(0)
        self.date_edit.setText(datetime.now().strftime("%Y-%m-%d"))
        self.diagnosis_edit.setCurrentText("")
        self.bp_edit.clear()
        self.hr_edit.clear()
        self.temp_edit.clear()
        self.spo2_edit.clear()

        for row in self.drug_rows[:]:
            self.remove_drug_row(row)

        self.clear_draft()
        self.patient_name_edit.setFocus()



    def save_prescription(self):
        drug_strs = self._collect_drug_strings()
        available_slots = sum(1 for item in self.settings.get("field_rects", [])
                              if item["field"].startswith("drug_"))
        if available_slots and len(drug_strs) > available_slots:
            proceed = QMessageBox.question(
                self, "More Drugs Than Template Slots",
                f"You entered {len(drug_strs)} drugs, but the template only has "
                f"{available_slots} drug slot(s) defined.\n"
                "Extra drugs will not appear on the printed image. Continue anyway?",
                QMessageBox.Yes | QMessageBox.No
            )
            if proceed != QMessageBox.Yes:
                return

        final_pix = self._render_final_pixmap()
        if not final_pix:
            QMessageBox.warning(self, "No Template", "Upload a template image first — nothing was saved.")
            return

        texts = self._field_text_map()
        folder = get_prescriptions_folder(self.settings)
        file_path = generate_prescription_filename(folder, texts["patient_name"], texts["diagnosis"])
        final_pix.save(str(file_path))

        # Structured record — this is what makes History a real search feature
        # instead of guessing patient/diagnosis back out of a filename.
        drugs_struct = [
            {
                "type": row.type_combo.currentText(),
                "name": row.name_combo.currentText(),
                "dosage": row.dosage_edit.text(),
                "times": f"{row.times_left.value()}x{row.times_right.value()}",
                "time": row.time_combo.currentText(),
                "meal": row.meal_combo.currentText(),
                "N": row.N_spin.value(),
            }
            for row in self.drug_rows
        ]
        session = SessionLocal()
        try:
            record = PrescriptionRecord(
                patient_name=texts["patient_name"],
                age=self.age_spin.value() or None,
                gender=texts["gender"],
                date=texts["date"],
                diagnosis=texts["diagnosis"],
                vital_bp=texts["bp"],
                vital_hr=texts["heart_rate"],
                vital_temp=texts["temperature"],
                vital_spo2=texts["spo2"],
                drugs_json=json.dumps(drugs_struct, ensure_ascii=False),
                created_at=datetime.now().isoformat(),
                file_path=str(file_path),
            )
            session.add(record)
            session.commit()
        except Exception as e:
            session.rollback()
            log_error("save_prescription: PrescriptionRecord insert failed", e)
            # The image is already saved to disk — don't block the user on a
            # DB hiccup, but let them know history search won't find this one.
            QMessageBox.warning(
                self, "Saved (history record failed)",
                f"The image was saved as:\n{file_path.name}\n\n"
                "But it could not be indexed for search-by-history. "
                "It will still show up if you rebuild the history index from "
                "the prescriptions folder in the History window."
            )
        finally:
            session.close()

        self.clear_draft()
        self.refresh_patient_name_completer()
        QMessageBox.information(self, "Saved", f"Prescription saved as:\n{file_path.name}")

    def print_prescription(self):
        try:
            drug_strs = self._collect_drug_strings()
            available_slots = sum(
                1 for item in self.settings.get("field_rects", [])
                if str(item.get("field", "")).startswith("drug_")
            )
            if available_slots and len(drug_strs) > available_slots:
                proceed = QMessageBox.question(
                    self, "More Drugs Than Template Slots",
                    f"You entered {len(drug_strs)} drugs, but the template only has "
                    f"{available_slots} drug slot(s).\n"
                    "Extra drugs will not appear. Continue?",
                    QMessageBox.Yes | QMessageBox.No,
                )
                if proceed != QMessageBox.Yes:
                    return
            final_pix = self._render_final_pixmap()
            if not final_pix:
                QMessageBox.warning(self, "No Template", "Upload a template image first.")
                return

            print_settings = self.settings.get("print_settings", {})
            paper_map = {
                "A4": QPageSize.A4, "A5": QPageSize.A5,
                "Letter": QPageSize.Letter, "Legal": QPageSize.Legal
            }
            page_size_id = paper_map.get(print_settings.get("paper_size", "A4"), QPageSize.A4)

            printer = QPrinter(QPrinter.HighResolution)
            printer.setPageSize(QPageSize(page_size_id))
            printer.setFullPage(False)

            orientation = (QPageLayout.Landscape
                          if print_settings.get("orientation") == "landscape"
                          else QPageLayout.Portrait)
            printer.setPageOrientation(orientation)

            margin_mm = print_settings.get("margin_mm", 10)
            printer.setPageMargins(
                QMarginsF(margin_mm, margin_mm, margin_mm, margin_mm),
                QPageLayout.Millimeter,
            )

            dialog = QPrintDialog(printer, self)
            if dialog.exec() != QDialog.Accepted:
                return  # user closed / canceled — not an error

            painter = QPainter()
            if not painter.begin(printer):
                QMessageBox.warning(
                    self, "Print",
                    "Could not start printing.\n\n"
                    "• If OneNote was selected: open OneNote once, or choose "
                    "«Microsoft Print to PDF» / a real printer.\n"
                    "• If you canceled the Windows dialog, just try again."
                )
                return
            try:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                page_rect = printer.pageRect(QPrinter.DevicePixel)
                scaled = final_pix.scaled(
                    int(page_rect.width()),
                    int(page_rect.height()),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                x = (page_rect.width() - scaled.width()) / 2
                y = (page_rect.height() - scaled.height()) / 2
                painter.drawPixmap(int(x), int(y), scaled)
            finally:
                painter.end()
            QMessageBox.information(self, "Printed", "Prescription sent to printer.")
        except Exception as e:
            log_error("print_prescription failed", e)
            QMessageBox.critical(self, "Print Error", f"Printing failed:\n{e}")
    def show_history(self):
        # Reconcile any PNGs on disk that predate the PrescriptionRecord table
        # (or were dropped in manually / synced from another machine) so History
        # always reflects what's actually in the folder, not just what the DB
        # happened to see get created.
        try:
            imported = sync_history_index_from_folder(self.settings)
        except Exception as e:
            imported = 0
            log_error("sync_history_index_from_folder failed", e)

        dialog = QDialog(self)
        dialog.setWindowTitle("Prescription History")
        screen = QApplication.primaryScreen().availableGeometry()
        dialog.resize(int(screen.width()*0.75), int(screen.height()*0.85))

        outer_layout = QVBoxLayout(dialog)

        folder_row = QHBoxLayout()
        folder_label = QLabel(f"Folder: {get_prescriptions_folder(self.settings)}")
        folder_label.setStyleSheet("color: #888; font-size: 12px;")
        if imported:
            folder_label.setText(folder_label.text() + f"   (indexed {imported} older file(s))")
        change_folder_btn = QPushButton("📁 Choose Folder")
        change_folder_btn.setMinimumHeight(36)
        folder_row.addWidget(folder_label, 1)
        folder_row.addWidget(change_folder_btn)
        outer_layout.addLayout(folder_row)

        stack = QStackedWidget()
        outer_layout.addWidget(stack)

        # ---------- Page 0: Search / list ----------
        list_page = QWidget()
        list_layout = QVBoxLayout(list_page)

        search = QLineEdit()
        search.setPlaceholderText("Search by patient name, diagnosis, or date...")
        search.setMinimumHeight(40)
        list_layout.addWidget(search)

        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["Patient", "Diagnosis", "Date", "File"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        list_layout.addWidget(table, 1)

        hint = QLabel("Double-click a row to view the prescription image.")
        hint.setStyleSheet("color: #888; font-size: 12px;")
        list_layout.addWidget(hint)

        stack.addWidget(list_page)

        # ---------- Page 1: Full image viewer ----------
        view_page = QWidget()
        view_layout = QVBoxLayout(view_page)

        back_btn = QPushButton("⬅ Back to Search")
        back_btn.setMinimumHeight(40)
        back_btn.clicked.connect(lambda: stack.setCurrentIndex(0))
        view_layout.addWidget(back_btn)

        image_scroll = QScrollArea()
        image_scroll.setWidgetResizable(True)
        image_label = QLabel()
        image_label.setAlignment(Qt.AlignCenter)
        image_scroll.setWidget(image_label)
        view_layout.addWidget(image_scroll, 1)

        stack.addWidget(view_page)

        # ---------- Data loading from the DB (source of truth) ----------
        def load_records(query_text: str = ""):
            session = SessionLocal()
            try:
                q = session.query(PrescriptionRecord)
                t = (query_text or "").strip()
                if t:
                    like = f"%{t}%"
                    q = q.filter(
                        (PrescriptionRecord.patient_name.ilike(like)) |
                        (PrescriptionRecord.diagnosis.ilike(like)) |
                        (PrescriptionRecord.date.ilike(like))
                    )
                rows = q.order_by(PrescriptionRecord.id.desc()).limit(500).all()
                # Detach plain data so we can use it after the session closes
                return [
                    {
                        "patient_name": r.patient_name or "",
                        "diagnosis": r.diagnosis or "",
                        "date": r.date or "",
                        "file_path": r.file_path or "",
                    }
                    for r in rows
                ]
            finally:
                session.close()

        def populate(rows):
            table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                name_item = QTableWidgetItem(r["patient_name"])
                name_item.setData(Qt.UserRole, r["file_path"])
                table.setItem(i, 0, name_item)
                table.setItem(i, 1, QTableWidgetItem(r["diagnosis"]))
                table.setItem(i, 2, QTableWidgetItem(r["date"]))
                table.setItem(i, 3, QTableWidgetItem(FsPath(r["file_path"]).name if r["file_path"] else ""))

        populate(load_records())

        def open_image_for_row(row):
            if row < 0 or row >= table.rowCount():
                return
            path_str = table.item(row, 0).data(Qt.UserRole)
            if not path_str or not os.path.exists(path_str):
                QMessageBox.warning(dialog, "Missing File", "The prescription image could not be found.")
                return
            pix = QPixmap(path_str)
            if pix.isNull():
                QMessageBox.warning(dialog, "Error", "Could not load the image.")
                return
            image_label.setPixmap(pix.scaled(
                dialog.width() - 60, dialog.height() - 140,
                Qt.KeepAspectRatio, Qt.SmoothTransformation))
            stack.setCurrentIndex(1)

        table.doubleClicked.connect(lambda idx: open_image_for_row(idx.row()))

        def filter_records(text):
            populate(load_records(text))

        search.textChanged.connect(filter_records)

        def change_folder():
            chosen = QFileDialog.getExistingDirectory(dialog, "Select Prescriptions Folder")
            if chosen:
                self.settings.set("prescriptions_folder", chosen)
                folder_label.setText(f"Folder: {chosen}")
                try:
                    n = sync_history_index_from_folder(self.settings)
                    if n:
                        folder_label.setText(folder_label.text() + f"   (indexed {n} older file(s))")
                except Exception as e:
                    log_error("sync_history_index_from_folder failed (change_folder)", e)
                populate(load_records(search.text()))

        change_folder_btn.clicked.connect(change_folder)

        stack.setCurrentIndex(0)
        dialog.exec()
