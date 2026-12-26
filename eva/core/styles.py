"""
Global stylesheet generation and vector navigation icons.

No external image assets are required; icons are drawn at runtime.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QCompleter

from eva.core.config import DEFAULT_SETTINGS
from eva.core.settings import SettingsManager


def make_nav_icon(kind: str, color: str = "#9aa3b2", size: int = 20) -> QIcon:
    """Draw a crisp monochrome icon for sidebar items."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor(color)
    pen = QPen(c, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = float(size)
    m = s * 0.18
    r = QRectF(m, m, s - 2 * m, s - 2 * m)
    if kind == "rx":
        p.drawRoundedRect(r.adjusted(1, 0, -1, 0), 2.5, 2.5)
        cx, cy = s * 0.5, s * 0.52
        arm = s * 0.16
        p.drawLine(QPointF(cx - arm, cy), QPointF(cx + arm, cy))
        p.drawLine(QPointF(cx, cy - arm), QPointF(cx, cy + arm))
    elif kind == "pill":
        p.setBrush(QBrush(c))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(
            QRectF(s * 0.18, s * 0.32, s * 0.64, s * 0.36), s * 0.18, s * 0.18
        )
        p.setPen(QPen(QColor(0, 0, 0, 80), 1.2))
        p.drawLine(QPointF(s * 0.5, s * 0.34), QPointF(s * 0.5, s * 0.66))
    elif kind == "heart":
        path = QPainterPath()
        path.moveTo(s * 0.5, s * 0.72)
        path.cubicTo(s * 0.12, s * 0.48, s * 0.14, s * 0.22, s * 0.5, s * 0.34)
        path.cubicTo(s * 0.86, s * 0.22, s * 0.88, s * 0.48, s * 0.5, s * 0.72)
        p.setBrush(QBrush(c))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
    elif kind == "gear":
        p.setBrush(QBrush(c))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44))
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.drawEllipse(QRectF(s * 0.38, s * 0.38, s * 0.24, s * 0.24))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setBrush(QBrush(c))
        for i in range(8):
            p.save()
            p.translate(s * 0.5, s * 0.5)
            p.rotate(i * 45)
            p.drawRoundedRect(QRectF(-s * 0.06, -s * 0.42, s * 0.12, s * 0.16), 1.5, 1.5)
            p.restore()
    else:
        p.drawEllipse(r)
    p.end()
    return QIcon(pm)


def generate_stylesheet(settings: SettingsManager) -> str:
    theme = settings.get("theme", DEFAULT_SETTINGS["theme"])
    font = settings.get("font", DEFAULT_SETTINGS["font"])
    font_family = font.get("family", "Segoe UI")
    font_size = int(font.get("size", 13))
    bg = theme.get("bg_color", "#0b0f14")
    panel = theme.get("panel_color", "#121821")
    accent = theme.get("accent_color", "#c9a227")
    accent_hover = theme.get("accent_hover", accent)
    text = theme.get("text_color", "#f0ebe3")
    scrollbar_track = theme.get("scrollbar_track", bg)
    scrollbar_handle = theme.get("scrollbar_handle", "#2a3444")
    group_border = theme.get("group_border_color", "#1e2836")
    field_bg = theme.get("field_bg_color", bg)
    menu_hover = theme.get("menu_hover_color", "#1a2330")
    menu_text = theme.get("menu_text_color", text)
    menu_active_bg = theme.get("menu_active_bg", accent)
    menu_active_text = theme.get("menu_active_text", "#0b0f14")
    sidebar_border = theme.get("sidebar_border", group_border)
    danger = theme.get("danger_color", "#e85d5d")
    try:
        ac = QColor(accent)
        soft_sel = f"rgba({ac.red()}, {ac.green()}, {ac.blue()}, 0.16)"
    except Exception:
        soft_sel = accent

    return f"""
    * {{ outline: none; }}

    QMainWindow, QWidget#RootCanvas {{
        background-color: {bg};
    }}
    QWidget {{
        background-color: transparent;
        color: {text};
        font-family: "{font_family}", "Segoe UI", "Tahoma", "Arial", sans-serif;
        font-size: {font_size}px;
    }}
    QLabel {{
        color: {text};
        background: transparent;
    }}

    QPushButton {{
        background-color: {panel};
        color: {text};
        border: 1px solid {group_border};
        border-radius: 12px;
        padding: 10px 18px;
        font-weight: 600;
        font-size: {font_size}px;
        min-height: 20px;
    }}
    QPushButton:hover {{
        background-color: {menu_hover};
        border-color: {accent};
        color: {accent};
    }}
    QPushButton:pressed {{
        background-color: {scrollbar_track};
    }}
    QPushButton:disabled {{
        color: {menu_text};
        border-color: {group_border};
        background-color: {panel};
    }}
    QPushButton:checked, QPushButton#PrimaryButton {{
        background-color: {accent};
        color: {menu_active_text};
        border: none;
        font-weight: 700;
    }}
    QPushButton:checked:hover, QPushButton#PrimaryButton:hover {{
        background-color: {accent_hover};
        color: {menu_active_text};
    }}
    QPushButton#DangerButton {{
        background-color: {danger};
        color: #ffffff;
        border: none;
    }}
    QPushButton#DangerButton:hover {{
        background-color: {danger};
    }}
    QPushButton#NavButton {{
        background: transparent;
        color: {menu_text};
        border: none;
        border-radius: 12px;
        text-align: left;
        padding: 14px 16px;
        font-weight: 600;
        font-size: 13px;
    }}
    QPushButton#NavButton:hover {{
        background: {menu_hover};
        color: {accent};
        border: none;
    }}
    QPushButton#NavButton:checked {{
        background: {menu_active_bg};
        color: {menu_active_text};
        font-weight: 700;
        border: none;
    }}

    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {{
        background-color: {field_bg};
        border: 1px solid {group_border};
        border-radius: 11px;
        padding: 9px 13px;
        font-family: "{font_family}";
        font-size: {font_size}px;
        color: {text};
        min-height: 22px;
        selection-background-color: {accent};
        selection-color: #ffffff;
    }}
    QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
    QComboBox:focus, QDateEdit:focus {{
        border: 2px solid {accent};
        background-color: {field_bg};
    }}
    QComboBox {{
        padding-right: 30px;
    }}
    QComboBox:hover {{
        border-color: {accent};
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 28px;
        border: none;
        background: transparent;
    }}
    QComboBox QAbstractItemView, QListView, QTreeView {{
        background-color: {panel};
        border: 1px solid {group_border};
        border-radius: 12px;
        padding: 6px;
        selection-background-color: {accent};
        selection-color: #ffffff;
        color: {text};
        outline: none;
    }}
    QComboBox QAbstractItemView::item, QListView::item, QTreeView::item {{
        min-height: 30px;
        padding: 4px 10px;
        border-radius: 8px;
        color: {text};
        background-color: transparent;
    }}
    QComboBox QAbstractItemView::item:hover, QListView::item:hover, QTreeView::item:hover {{
        background: {menu_hover};
        color: {accent};
    }}
    QComboBox QAbstractItemView::item:selected, QListView::item:selected, QTreeView::item:selected {{
        background-color: {accent};
        color: #ffffff;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button,
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        width: 18px;
        border: none;
        background: transparent;
    }}

    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: {scrollbar_track};
        width: 10px;
        margin: 2px;
        border-radius: 5px;
    }}
    QScrollBar::handle:vertical {{
        background: {scrollbar_handle};
        min-height: 32px;
        border-radius: 5px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {accent}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
    QScrollBar:horizontal {{
        background: {scrollbar_track};
        height: 10px;
        margin: 2px;
        border-radius: 5px;
    }}
    QScrollBar::handle:horizontal {{
        background: {scrollbar_handle};
        min-width: 32px;
        border-radius: 5px;
    }}
    QScrollBar::handle:horizontal:hover {{ background: {accent}; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

    QTableWidget {{
        background-color: {panel};
        alternate-background-color: {bg};
        border: 1px solid {group_border};
        border-radius: 14px;
        gridline-color: {group_border};
        selection-background-color: {soft_sel};
        selection-color: {text};
        font-size: {font_size}px;
        outline: none;
    }}
    QTableWidget::item {{
        padding: 9px 11px;
        border: none;
    }}
    QHeaderView::section {{
        background-color: {bg};
        color: {menu_text};
        padding: 11px 10px;
        border: none;
        border-bottom: 2px solid {accent};
        font-weight: 700;
        font-size: 11.5px;
        letter-spacing: 0.3px;
    }}
    QTableCornerButton::section {{
        background: {bg};
        border: none;
    }}

    QTabWidget::pane {{
        border: 1px solid {group_border};
        border-radius: 14px;
        background: {panel};
        top: -1px;
        padding: 4px;
    }}
    QTabBar::tab {{
        background: {bg};
        color: {menu_text};
        padding: 11px 22px;
        margin-right: 3px;
        border-top-left-radius: 11px;
        border-top-right-radius: 11px;
        font-size: {font_size}px;
        font-weight: 600;
        min-width: 88px;
    }}
    QTabBar::tab:selected {{
        background: {panel};
        color: {accent};
        border-bottom: 2px solid {accent};
    }}
    QTabBar::tab:hover:!selected {{
        background: {menu_hover};
        color: {accent};
    }}

    QGroupBox {{
        background-color: {panel};
        border: 1px solid {group_border};
        border-radius: 16px;
        margin-top: 16px;
        padding-top: 16px;
        font-weight: 700;
        color: {text};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 10px;
        color: {accent};
        background: transparent;
    }}

    QFrame#AppHeader {{
        background: {panel};
        border: none;
        border-bottom: 1px solid {group_border};
    }}
    QFrame#Sidebar {{
        background: {panel};
        border: none;
        border-right: 1px solid {sidebar_border};
    }}
    QLabel#BrandMark {{
        background: {accent};
        color: #ffffff;
        font-size: 14px;
        font-weight: 800;
        border-radius: 10px;
    }}
    QLabel#BrandTitle {{
        font-size: 18px;
        font-weight: 800;
        color: {text};
        letter-spacing: 0.4px;
        background: transparent;
    }}
    QLabel#BrandSub {{
        font-size: 12px;
        font-weight: 600;
        color: {menu_text};
        background: transparent;
    }}
    QLabel#PageTitle {{
        font-size: 22px;
        font-weight: 700;
        color: {text};
        letter-spacing: -0.2px;
        background: transparent;
    }}
    QLabel#MutedLabel {{
        color: {menu_text};
        font-size: 12px;
        background: transparent;
    }}

    QMenu {{
        background-color: {panel};
        border: 1px solid {group_border};
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 8px 16px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background-color: {accent};
        color: #ffffff;
    }}
    QDialog {{
        background-color: {bg};
    }}
    QMessageBox {{
        background-color: {panel};
    }}
    QMessageBox QLabel {{
        color: {text};
        font-size: {font_size}px;
    }}
    QToolTip {{
        background-color: {text};
        color: {bg};
        border: none;
        padding: 8px 12px;
        border-radius: 8px;
        font-size: 12px;
    }}
    QSplitter::handle {{
        background-color: {group_border};
    }}
    QCheckBox {{
        spacing: 8px;
        color: {text};
        background: transparent;
    }}
    QCheckBox::indicator {{
        width: 18px; height: 18px;
        border: 1.5px solid {group_border};
        border-radius: 6px;
        background: {field_bg};
    }}
    QCheckBox::indicator:checked {{
        background: {accent};
        border-color: {accent};
    }}
    """


def style_completer_popup(completer: QCompleter, settings: SettingsManager = None) -> None:
    """Force readable colors on QCompleter popup."""
    if completer is None:
        return
    theme = {}
    try:
        if settings is not None:
            theme = settings.get("theme", {}) or {}
    except Exception:
        theme = {}
    panel = theme.get("panel_color", "#121821")
    text_c = theme.get("text_color", "#f0ebe3")
    accent = theme.get("accent_color", "#c9a227")
    border = theme.get("group_border_color", "#1e2836")
    menu_hover = theme.get("menu_hover_color", "#1a2330")
    try:
        pc = QColor(panel)
        lum = (0.299 * pc.red() + 0.587 * pc.green() + 0.114 * pc.blue()) / 255.0
        if lum < 0.45:
            text_c = "#ffffff"
    except Exception:
        text_c = "#ffffff"
    css = (
        f"QListView {{"
        f" background-color: {panel};"
        f" color: {text_c};"
        f" border: 1px solid {border};"
        f" border-radius: 10px;"
        f" padding: 4px;"
        f" outline: none;"
        f"}}"
        f"QListView::item {{"
        f" color: {text_c};"
        f" min-height: 28px;"
        f" padding: 4px 10px;"
        f" border-radius: 6px;"
        f"}}"
        f"QListView::item:hover {{"
        f" background-color: {menu_hover};"
        f" color: {accent};"
        f"}}"
        f"QListView::item:selected {{"
        f" background-color: {accent};"
        f" color: #ffffff;"
        f"}}"
    )
    try:
        popup = completer.popup()
        if popup is not None:
            popup.setStyleSheet(css)
    except Exception:
        pass
