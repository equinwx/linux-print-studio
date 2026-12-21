#!/usr/bin/env python3
# ==============================================================================
# TABLE OF CONTENTS - linux-print-studio-v4.12.py
# ==============================================================================
# SECTION 1: IMPORTS & ENVIRONMENT
# SECTION 2: SETTINGS & CONSTANTS
# SECTION 3: DOCUMENT HELPERS & VECTOR ICONS
# SECTION 4: IMAGE PROCESSING PIPELINE
# SECTION 5: ASYNC BACKGROUND WORKERS
# SECTION 6: INTERACTIVE CANVAS VIEW
# SECTION 7: IN-WINDOW PRINT PREVIEW & SETTINGS PAGES
# SECTION 8: MAIN APPLICATION & UI LAYOUT
# SECTION 9: FILE BROWSER & THUMBNAILS
# SECTION 10: GRID, MARGINS & ITEM CONTROLS
# SECTION 11: PRINTER, CUPS, ICC & THEME STYLING
# SECTION 12: HISTORY, CLIPBOARD & SELECTION
# SECTION 13: CANVAS SCENE RENDERING
# SECTION 14: PRINT SPOOLER & EXPORT (PDF / ODT)
# SECTION 15: APPLICATION ENTRY POINT
# ==============================================================================

# ================= SECTION 1: IMPORTS & ENVIRONMENT =================
import sys
import os
import math
import re

# Suppress harmless internal C++ Qt libpng CRC and ICC profile sanity warnings
os.environ["QT_LOGGING_RULES"] = "qt.gui.imageio.warning=false;qt.gui.icc.warning=false;qt.gui.icc.debug=false"

import shutil
import zipfile
import copy
import datetime
import io
import time
import subprocess
import threading
import tempfile
import atexit
import glob
import hashlib
import getpass
from collections import OrderedDict
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QFileDialog, QListWidget, 
                             QLabel, QSpinBox, QGraphicsView, QGraphicsScene, 
                             QListWidgetItem, QGraphicsRectItem, QComboBox, QCheckBox,
                             QTabWidget, QFormLayout, QListView, QMessageBox, 
                             QMenu, QGraphicsPixmapItem, QInputDialog, QTreeView,
                             QScrollArea, QGridLayout, QDialog, QSplitter,
                             QSizePolicy, QFrame, QStackedWidget, QAbstractSpinBox,
                             QLineEdit, QSlider, QFileIconProvider, QAbstractItemView,
                             QRubberBand, QSpacerItem, QStyle, QStyleOptionSlider)
from PyQt6.QtGui import (QPixmap, QPainter, QColor, QIcon, QKeySequence, 
                         QShortcut, QPageSize, QPageLayout, QFont, QImage, QPen, QBrush,
                         QFileSystemModel, QImageReader, QFontMetrics,
                         QPolygonF, QActionGroup, QAction, QTransform)
from PyQt6.QtCore import (Qt, QRect, QRectF, QSize, QSettings, QSizeF, QPoint, 
                         QDir, QTimer, QRunnable, QThreadPool, pyqtSignal, QObject,
                         QMarginsF, QEvent, QPointF, QItemSelectionModel)
from PyQt6.QtPrintSupport import (QPrinter, QPrinterInfo, QPrintDialog, 
                                  QAbstractPrintDialog)
try:
    from PyQt6.QtOpenGLWidgets import QOpenGLWidget
    from PyQt6.QtGui import QOpenGLContext, QOffscreenSurface, QSurfaceFormat
    HAS_OPENGL_WIDGET = True
except ImportError:
    QOpenGLWidget = None
    QOpenGLContext = None
    QOffscreenSurface = None
    QSurfaceFormat = None
    HAS_OPENGL_WIDGET = False

from PIL import Image, ImageEnhance, ImageOps, ImageFilter, ImageDraw, ImageFont
try:
    from PIL import ImageCms
    HAS_CMS = True
except ImportError: HAS_CMS = False
try:
    import fitz
    HAS_FITZ = True
except ImportError: HAS_FITZ = False
try:
    import pypdfium2
    HAS_PYPDFIUM = True
except ImportError: HAS_PYPDFIUM = False


# ================= SECTION 2: SETTINGS & CONSTANTS =================
FONT_WEIGHT_PROFILES = OrderedDict([
    ("regular",  {"label": "Regular (Clean)",            "body": 400, "control": 500, "heading": 600, "qt_body": QFont.Weight.Normal,   "qt_ctrl": QFont.Weight.Medium,   "qt_head": QFont.Weight.DemiBold}),
    ("medium",   {"label": "Medium (Balanced — Default)","body": 500, "control": 600, "heading": 700, "qt_body": QFont.Weight.Medium,   "qt_ctrl": QFont.Weight.DemiBold, "qt_head": QFont.Weight.Bold}),
    ("semibold", {"label": "Semi-Bold",                  "body": 600, "control": 600, "heading": 700, "qt_body": QFont.Weight.DemiBold, "qt_ctrl": QFont.Weight.DemiBold, "qt_head": QFont.Weight.Bold}),
    ("bold",     {"label": "Bold (High Emphasis)",       "body": 700, "control": 700, "heading": 800, "qt_body": QFont.Weight.Bold,     "qt_ctrl": QFont.Weight.Bold,     "qt_head": QFont.Weight.ExtraBold}),
])

def get_font_weight_profile():
    key = str(CONFIG.get("UI_FONT_WEIGHT", "medium")).lower()
    return FONT_WEIGHT_PROFILES.get(key, FONT_WEIGHT_PROFILES["medium"])

DISPLAY_SCALE_PRESETS = OrderedDict([
    ("auto",   {"label": "Auto — Match Display Resolution", "pct": None}),
    ("480p",   {"label": "480p — SD Compact (70%)",         "pct": 70}),
    ("720p",   {"label": "720p — HD (85%)",                 "pct": 85}),
    ("768p",   {"label": "768p — HD Ready (95%)",           "pct": 95}),
    ("900p",   {"label": "900p — HD+ (105%)",               "pct": 105}),
    ("1080p",  {"label": "1080p — Full HD (115%)",          "pct": 115}),
    ("1440p",  {"label": "1440p — 2K QHD (145%)",           "pct": 145}),
    ("2160p",  {"label": "2160p — 4K UHD (185%)",           "pct": 185}),
    ("custom", {"label": "Custom — Manual Slider",          "pct": None}),
])

CONFIG = {
    "DEFAULT_THEME": "dark",
    "DEFAULT_ACCENT": "blue",
    "UI_FONT_SIZE": 14,
    "UI_FONT_WEIGHT": "medium",
    "UI_SCALE": 1.0,
    "UI_SCALE_MODE": "auto",
    "UI_SCALE_PERCENT": 100,
    "FONT_SIZE_OFFSET": 0,
    "PREVIEW_CARD_BASE": 76,
    "PREVIEW_STRIP_DEFAULT_ROWS": 1,
    "SHOW_CANVAS_RULERS": True,
    "CONFIRM_ON_EXIT": True,
    "LEFT_PANEL_WIDTH": 272,
    "LEFT_PANEL_MIN": 180,
    "LEFT_PANEL_MAX": 520,
    "RIGHT_PANEL_WIDTH": 355,
    "RIGHT_PANEL_MIN": 240,
    "RIGHT_PANEL_MAX": 560,
    "ENABLE_TERMINAL_LOGS": ("--debug" in sys.argv),
    "CANVAS_PADDING": 140,
    "ZOOM_STEP": 1.08,
    "IN_CELL_ZOOM_SENSITIVITY": 0.0014,
    "DARK_PAPER_TINT": "#CBD5E1",
    "LIGHT_PAPER_TINT": "#FFFFFF",
    "MAX_LIVE_DPI": 300,
    "PREVIEW_SHEET_DPI": 180,
    "PREVIEW_CACHE_LIMIT": 10,
    "LIVE_PREVIEW_INTERVAL_MS": 25,
    "PIXMAP_CACHE_LIMIT": 64,
    "PIXMAP_CACHE_MAX_MB": 128,
    "THUMBNAIL_CACHE_LIMIT": 256,
    "PROXY_CACHE_LIMIT": 12,
    "MAX_UNDO_HISTORY": 50,
    "DEBOUNCE_INTERVAL_MS": 40,
    "DEFAULT_PAPER_SIZE": 0,
    "DEFAULT_PHOTO_SIZE": 1,
    "DEFAULT_TILE_PRESET": 0,
    "DEFAULT_MARGIN_MM": 10,
    "DEFAULT_SPACING_MM": 5,
    "DEFAULT_BORDERLESS": False,
    "DEFAULT_FIT_MODE": 0,
    "DEFAULT_SHARPENING": 0,
    "DEFAULT_DOC_DPI": 600,
    "DEFAULT_DOC_SPACING_MM": 4,
    "DEFAULT_TXT_FONT": "Monospace",
    "DEFAULT_TXT_FONT_SIZE": 10,
    "THUMBNAIL_TARGET_PX": 64,
    "THUMBNAIL_SIZE": 64,
    "CROP_NUDGE_STEP": 0.03,
    "CROP_NUDGE_MICRO_STEP": 0.008,
}
DEFAULT_CONFIG = copy.deepcopy(CONFIG)

def _init_private_cache_dir():
    uid = os.getuid() if hasattr(os, 'getuid') else 0
    tmp_root = tempfile.gettempdir()
    now = time.time()
    for stale in glob.glob(os.path.join(tmp_root, f"lps_{uid}_*")):
        try:
            if os.path.isdir(stale) and (now - os.path.getmtime(stale)) > 86400:
                shutil.rmtree(stale, ignore_errors=True)
        except Exception:
            pass
    cache_dir = tempfile.mkdtemp(prefix=f"lps_{uid}_")
    try:
        os.chmod(cache_dir, 0o700)
    except OSError:
        pass
    atexit.register(lambda d=cache_dir: shutil.rmtree(d, ignore_errors=True))
    return cache_dir

DOC_CACHE_DIR = _init_private_cache_dir()

# Curated multi-depth accent palettes engineered for BOTH Dark Mode and Shaded Light Mode
# (Pure #FFFFFF is strictly reserved for the light-mode Canvas Paper Sheet, never UI chrome.)
ACCENT_PALETTES = OrderedDict([
    ("blue", {
        "name": "Ocean Blue", "swatch": "#2563EB",
        "dark": {
            "shell": "#0B1120", "panel": "#111827", "tree_bg": "#0E1524", "list_bg": "#111827",
            "input_bg": "#1E293B", "input_hover": "#273549", "input_border": "#3E4F68",
            "btn_top": "#233045", "btn_bot": "#1A2537", "btn_hover_top": "#2B3B54", "btn_hover_bot": "#212F45",
            "btn_pressed": "#0F172A", "btn_border": "#394860", "soft_border": "#2A384F",
            "splitter_border": "#2A364B", "chk_border": "#4B5B73", "sep": "#334155",
            "spin_hover": "#2D3F59", "tab_bg": "#162032", "tab_hover": "#1E293B", "tab_hover_border": "#475569",
            "workspace_bg": "#172133", "desk": "#1B2436", "ruler_bg": "#162032",
            "menu_bg": "#182336", "tip_bg": "#1E293B", "banner_bg": "rgba(15, 23, 42, 235)",
            "text": "#F8FAFC", "muted_text": "#CBD5E1", "sub_text": "#94A3B8",
            "disabled_bg": "#131B2B", "disabled_fg": "#64748B", "disabled_border": "#222D40",
            "scroll_handle": "#475569", "scroll_hover": "#64748B",
            "primary": "#2563EB", "primary_top": "#3B82F6", "primary_hover": "#1D4ED8", "primary_pressed": "#1E40AF",
            "bright": "#38BDF8", "soft_bg": "#162238", "accent_btn_top": "#1E3A5F", "accent_btn_bot": "#172D4B",
            "accent_btn_hover_top": "#254B7A", "accent_btn_hover_bot": "#1D3B61", "accent_fg": "#F0F9FF",
            "border": "#60A5FA", "highlight": "#38BDF8",
        },
        "light": {
            "shell": "#C9D7E8", "panel": "#EDF3FA", "list_bg": "#F7FAFE", "gallery_bg": "#D7E3F1", "input_bg": "#F8FBFF",
            "input_hover": "#EEF4FC", "input_focus": "#E5EFFB", "input_border": "#8BA4C2", "bar_top": "#DDE8F5", "bar_bot": "#CEE0F2",
            "btn_top": "#E5EFFA", "btn_bot": "#CEE0F4", "btn_hover_top": "#D5E6F8", "btn_hover_bot": "#BCD5F1",
            "btn_pressed": "#A6C6EC", "btn_border": "#819FC2", "soft_border": "#9BB3CE",
            "accent_btn_top": "#CFE1F7", "accent_btn_bot": "#B4D0F1", "accent_btn_hover_top": "#BDD7F5", "accent_btn_hover_bot": "#9DC2ED",
            "accent_border": "#4F7DBE", "primary": "#1D4ED8", "primary_top": "#2563EB", "primary_hover": "#1E40AF", "primary_pressed": "#1E3A8A",
            "tab_bg": "#D2E0F0", "tab_hover": "#C1D4EB", "sec_bg": "#D7E6F7", "sec_fg": "#122F63",
            "desk": "#8BA2BD", "ruler_bg": "#A5BAD2", "menu_bg": "#F2F7FC", "tip_bg": "#E9F1FA",
            "text": "#0B172A", "sub_text": "#314B70", "disabled_bg": "#DAE4F0", "disabled_fg": "#627894",
            "highlight": "#2563EB",
        },
    }),
    ("teal", {
        "name": "Emerald Teal", "swatch": "#0D9488",
        "dark": {
            "shell": "#071415", "panel": "#0C1D1E", "tree_bg": "#091819", "list_bg": "#0C1D1E",
            "input_bg": "#142D2E", "input_hover": "#1C3B3D", "input_border": "#2B5658",
            "btn_top": "#183436", "btn_bot": "#122829", "btn_hover_top": "#204447", "btn_hover_bot": "#183537",
            "btn_pressed": "#0A1B1C", "btn_border": "#2A5052", "soft_border": "#1F3F41",
            "splitter_border": "#1E3B3D", "chk_border": "#38686B", "sep": "#244749",
            "spin_hover": "#224648", "tab_bg": "#102426", "tab_hover": "#163032", "tab_hover_border": "#366568",
            "workspace_bg": "#112628", "desk": "#132627", "ruler_bg": "#102426",
            "menu_bg": "#11282A", "tip_bg": "#142D2E", "banner_bg": "rgba(10, 28, 30, 238)",
            "text": "#F2FCFB", "muted_text": "#C5E5E3", "sub_text": "#85B5B2",
            "disabled_bg": "#0D1E1F", "disabled_fg": "#57807D", "disabled_border": "#1A3335",
            "scroll_handle": "#336063", "scroll_hover": "#467D80",
            "primary": "#0F766E", "primary_top": "#0D9488", "primary_hover": "#115E59", "primary_pressed": "#134E4A",
            "bright": "#2DD4BF", "soft_bg": "#112E30", "accent_btn_top": "#164042", "accent_btn_bot": "#103133",
            "accent_btn_hover_top": "#1E5255", "accent_btn_hover_bot": "#164144", "accent_fg": "#ECFEFF",
            "border": "#2DD4BF", "highlight": "#2DD4BF",
        },
        "light": {
            "shell": "#C4DBD8", "panel": "#EBF5F4", "list_bg": "#F6FBFA", "gallery_bg": "#D4E6E3", "input_bg": "#F7FCFB",
            "input_hover": "#ECF6F5", "input_focus": "#E2F1EF", "input_border": "#7FA8A3", "bar_top": "#D9ECEA", "bar_bot": "#C9E2DF",
            "btn_top": "#E2F2F0", "btn_bot": "#C9E4E0", "btn_hover_top": "#D1EAE7", "btn_hover_bot": "#B6DAD5",
            "btn_pressed": "#9FCCC6", "btn_border": "#76A39D", "soft_border": "#92B7B2",
            "accent_btn_top": "#C8E5E1", "accent_btn_bot": "#ADD6D0", "accent_btn_hover_top": "#B6DCD7", "accent_btn_hover_bot": "#96C9C2",
            "accent_border": "#388279", "primary": "#0F766E", "primary_top": "#0D9488", "primary_hover": "#115E59", "primary_pressed": "#134E4A",
            "tab_bg": "#CDE3E0", "tab_hover": "#BAD7D3", "sec_bg": "#D3E9E6", "sec_fg": "#0B3A37",
            "desk": "#88A8A4", "ruler_bg": "#A1BEB9", "menu_bg": "#F0F8F7", "tip_bg": "#E6F3F1",
            "text": "#081D1B", "sub_text": "#254E4A", "disabled_bg": "#D6E5E3", "disabled_fg": "#5B7875",
            "highlight": "#0D9488",
        },
    }),
    ("violet", {
        "name": "Royal Violet", "swatch": "#7C3AED",
        "dark": {
            "shell": "#100B1C", "panel": "#171126", "tree_bg": "#130D21", "list_bg": "#171126",
            "input_bg": "#241B3B", "input_hover": "#2F234C", "input_border": "#4C3A75",
            "btn_top": "#2B2046", "btn_bot": "#201736", "btn_hover_top": "#362857", "btn_hover_bot": "#2A1F45",
            "btn_pressed": "#150F24", "btn_border": "#48376E", "soft_border": "#372A54",
            "splitter_border": "#33274E", "chk_border": "#5D488C", "sep": "#3E2F5E",
            "spin_hover": "#3A2B5E", "tab_bg": "#1D1531", "tab_hover": "#271D40", "tab_hover_border": "#5A4687",
            "workspace_bg": "#1E1633", "desk": "#1F1833", "ruler_bg": "#1C1430",
            "menu_bg": "#1F1736", "tip_bg": "#241B3B", "banner_bg": "rgba(23, 16, 42, 238)",
            "text": "#FAF8FF", "muted_text": "#DDD4F4", "sub_text": "#A696CC",
            "disabled_bg": "#181229", "disabled_fg": "#726494", "disabled_border": "#2C2245",
            "scroll_handle": "#52407A", "scroll_hover": "#6A549C",
            "primary": "#7C3AED", "primary_top": "#8B5CF6", "primary_hover": "#6D28D9", "primary_pressed": "#5B21B6",
            "bright": "#C084FC", "soft_bg": "#251A42", "accent_btn_top": "#372661", "accent_btn_bot": "#2A1C4C",
            "accent_btn_hover_top": "#47317A", "accent_btn_hover_bot": "#362560", "accent_fg": "#F5F3FF",
            "border": "#A78BFA", "highlight": "#C084FC",
        },
        "light": {
            "shell": "#D2CDE5", "panel": "#F2EFFA", "list_bg": "#F9F7FD", "gallery_bg": "#DFDAF0", "input_bg": "#FAF8FE",
            "input_hover": "#F1EDF9", "input_focus": "#E8E2F6", "input_border": "#998EC0", "bar_top": "#E5DFF4", "bar_bot": "#D8D0EC",
            "btn_top": "#ECE8F7", "btn_bot": "#DAD2EE", "btn_hover_top": "#DFD7F3", "btn_hover_bot": "#C9BDE8",
            "btn_pressed": "#B7A7DF", "btn_border": "#9286BA", "soft_border": "#ABA1CC",
            "accent_btn_top": "#DDD4F3", "accent_btn_bot": "#C6B8E9", "accent_btn_hover_top": "#CFC3EE", "accent_btn_hover_bot": "#B4A2E2",
            "accent_border": "#6E52B3", "primary": "#6D28D9", "primary_top": "#7C3AED", "primary_hover": "#5B21B6", "primary_pressed": "#4C1D95",
            "tab_bg": "#DCD5EE", "tab_hover": "#CCC3E6", "sec_bg": "#E1DAF4", "sec_fg": "#2F1761",
            "desk": "#9C93B8", "ruler_bg": "#B2AACB", "menu_bg": "#F5F2FB", "tip_bg": "#EEE9F8",
            "text": "#160E2B", "sub_text": "#3F2F66", "disabled_bg": "#E1DDEC", "disabled_fg": "#696182",
            "highlight": "#7C3AED",
        },
    }),
    ("indigo", {
        "name": "Deep Indigo", "swatch": "#4F46E5",
        "dark": {
            "shell": "#0B0E21", "panel": "#11152E", "tree_bg": "#0E1126", "list_bg": "#11152E",
            "input_bg": "#1C2246", "input_hover": "#252D59", "input_border": "#3E4A85",
            "btn_top": "#232A54", "btn_bot": "#191F42", "btn_hover_top": "#2C3569", "btn_hover_bot": "#212852",
            "btn_pressed": "#0F132B", "btn_border": "#3A457A", "soft_border": "#2B3461",
            "splitter_border": "#283059", "chk_border": "#4D5B9E", "sep": "#323C6E",
            "spin_hover": "#2F3970", "tab_bg": "#161B3A", "tab_hover": "#1F264F", "tab_hover_border": "#4A5899",
            "workspace_bg": "#171C3C", "desk": "#191F3D", "ruler_bg": "#151A38",
            "menu_bg": "#181E3E", "tip_bg": "#1C2246", "banner_bg": "rgba(16, 21, 48, 238)",
            "text": "#F5F7FF", "muted_text": "#D0D7F5", "sub_text": "#95A1D1",
            "disabled_bg": "#131730", "disabled_fg": "#6570A1", "disabled_border": "#242B52",
            "scroll_handle": "#44508A", "scroll_hover": "#5A68AD",
            "primary": "#4F46E5", "primary_top": "#6366F1", "primary_hover": "#4338CA", "primary_pressed": "#3730A3",
            "bright": "#818CF8", "soft_bg": "#1B2045", "accent_btn_top": "#283066", "accent_btn_bot": "#1E2552",
            "accent_btn_hover_top": "#343E80", "accent_btn_hover_bot": "#283066", "accent_fg": "#EEF2FF",
            "border": "#818CF8", "highlight": "#818CF8",
        },
        "light": {
            "shell": "#CCD2E8", "panel": "#EFF1FA", "list_bg": "#F7F8FD", "gallery_bg": "#DBDFF2", "input_bg": "#F8F9FE",
            "input_hover": "#EEF0FA", "input_focus": "#E5E8F7", "input_border": "#8F99C4", "bar_top": "#E0E4F5", "bar_bot": "#D2D7EE",
            "btn_top": "#E8EBF8", "btn_bot": "#D4DAF0", "btn_hover_top": "#D9DFF5", "btn_hover_bot": "#C1CAEC",
            "btn_pressed": "#ADB9E5", "btn_border": "#8792BF", "soft_border": "#A2ABD0",
            "accent_btn_top": "#D4DBF5", "accent_btn_bot": "#BCC6EC", "accent_btn_hover_top": "#C4CDF1", "accent_btn_hover_bot": "#A8B5E6",
            "accent_border": "#525BB8", "primary": "#4338CA", "primary_top": "#4F46E5", "primary_hover": "#3730A3", "primary_pressed": "#312E81",
            "tab_bg": "#D6DCF0", "tab_hover": "#C5CEE9", "sec_bg": "#DCE1F6", "sec_fg": "#1E1C61",
            "desk": "#939ABE", "ruler_bg": "#ACB3D1", "menu_bg": "#F3F4FC", "tip_bg": "#EBEEFA",
            "text": "#0F122E", "sub_text": "#333A6E", "disabled_bg": "#DDE0EE", "disabled_fg": "#646B8A",
            "highlight": "#4F46E5",
        },
    }),
    ("amber", {
        "name": "Warm Amber", "swatch": "#D97706",
        "dark": {
            "shell": "#171109", "panel": "#20180E", "tree_bg": "#1B140B", "list_bg": "#20180E",
            "input_bg": "#312416", "input_hover": "#3F2F1D", "input_border": "#664D31",
            "btn_top": "#3B2C1B", "btn_bot": "#2D2114", "btn_hover_top": "#4A3722", "btn_hover_bot": "#3B2C1B",
            "btn_pressed": "#1C150C", "btn_border": "#5E472D", "soft_border": "#473521",
            "splitter_border": "#42321F", "chk_border": "#7A5D3B", "sep": "#4F3C26",
            "spin_hover": "#4D3923", "tab_bg": "#271D12", "tab_hover": "#342718", "tab_hover_border": "#755939",
            "workspace_bg": "#281E12", "desk": "#291F14", "ruler_bg": "#251C11",
            "menu_bg": "#2A2014", "tip_bg": "#312416", "banner_bg": "rgba(34, 24, 12, 238)",
            "text": "#FFFBF5", "muted_text": "#EBDEC9", "sub_text": "#C4AE8F",
            "disabled_bg": "#21190F", "disabled_fg": "#8A775E", "disabled_border": "#3B2D1C",
            "scroll_handle": "#6B5235", "scroll_hover": "#876844",
            "primary": "#B45309", "primary_top": "#D97706", "primary_hover": "#92400E", "primary_pressed": "#78350F",
            "bright": "#FBBF24", "soft_bg": "#332412", "accent_btn_top": "#4F3819", "accent_btn_bot": "#3D2B12",
            "accent_btn_hover_top": "#664820", "accent_btn_hover_bot": "#4F3819", "accent_fg": "#FFFBEB",
            "border": "#FBBF24", "highlight": "#FBBF24",
        },
        "light": {
            "shell": "#E0D6C5", "panel": "#F7F3EA", "list_bg": "#FCF9F4", "gallery_bg": "#E9E0CF", "input_bg": "#FDFAF5",
            "input_hover": "#F5EFE4", "input_focus": "#EFE6D7", "input_border": "#B8A586", "bar_top": "#EDE4D3", "bar_bot": "#E3D6BF",
            "btn_top": "#F2EAD9", "btn_bot": "#E3D5BC", "btn_hover_top": "#E9DEC7", "btn_hover_bot": "#D7C4A3",
            "btn_pressed": "#C9B38D", "btn_border": "#AE9A79", "soft_border": "#C5B498",
            "accent_btn_top": "#EAD8B7", "accent_btn_bot": "#DBC193", "accent_btn_hover_top": "#E1CB9F", "accent_btn_hover_bot": "#CFB07A",
            "accent_border": "#A26D24", "primary": "#B45309", "primary_top": "#C25E0A", "primary_hover": "#92400E", "primary_pressed": "#78350F",
            "tab_bg": "#E5DBC8", "tab_hover": "#D9CCB3", "sec_bg": "#EDE2CD", "sec_fg": "#4E2907",
            "desk": "#ABA08C", "ruler_bg": "#C2B59E", "menu_bg": "#F9F5EE", "tip_bg": "#F3ECE0",
            "text": "#241608", "sub_text": "#593F1E", "disabled_bg": "#E6DFD2", "disabled_fg": "#7A6D59",
            "highlight": "#B45309",
        },
    }),
    ("rose", {
        "name": "Crimson Rose", "swatch": "#E11D48",
        "dark": {
            "shell": "#180B11", "panel": "#221018", "tree_bg": "#1C0D14", "list_bg": "#221018",
            "input_bg": "#341925", "input_hover": "#422130", "input_border": "#6B384E",
            "btn_top": "#3E1E2C", "btn_bot": "#301622", "btn_hover_top": "#4F2638", "btn_hover_bot": "#3D1D2B",
            "btn_pressed": "#1E0D15", "btn_border": "#633348", "soft_border": "#4A2535",
            "splitter_border": "#452231", "chk_border": "#80435D", "sep": "#542A3C",
            "spin_hover": "#52283B", "tab_bg": "#29141D", "tab_hover": "#361B27", "tab_hover_border": "#7A3F59",
            "workspace_bg": "#2B141E", "desk": "#2B1620", "ruler_bg": "#27121C",
            "menu_bg": "#2D1520", "tip_bg": "#341925", "banner_bg": "rgba(38, 16, 26, 238)",
            "text": "#FFF7FA", "muted_text": "#F0D5E0", "sub_text": "#C99BB0",
            "disabled_bg": "#231119", "disabled_fg": "#8C6476", "disabled_border": "#3D1E2C",
            "scroll_handle": "#703A52", "scroll_hover": "#8C4A67",
            "primary": "#BE123C", "primary_top": "#E11D48", "primary_hover": "#9F1239", "primary_pressed": "#881337",
            "bright": "#FB7185", "soft_bg": "#361624", "accent_btn_top": "#542036", "accent_btn_bot": "#401728",
            "accent_btn_hover_top": "#6B2945", "accent_btn_hover_bot": "#521F35", "accent_fg": "#FFF1F2",
            "border": "#FB7185", "highlight": "#FB7185",
        },
        "light": {
            "shell": "#E1CFD6", "panel": "#F8F0F3", "list_bg": "#FDF8FA", "gallery_bg": "#EADAE0", "input_bg": "#FEF9FB",
            "input_hover": "#F6EBF0", "input_focus": "#EFE0E6", "input_border": "#B895A3", "bar_top": "#EEDFE5", "bar_bot": "#E4CFD8",
            "btn_top": "#F3E6EB", "btn_bot": "#E4CFD8", "btn_hover_top": "#EAD8E0", "btn_hover_bot": "#D8BCC8",
            "btn_pressed": "#CAA7B6", "btn_border": "#AE8A99", "soft_border": "#C5A6B3",
            "accent_btn_top": "#EBCED9", "accent_btn_bot": "#DCB4C4", "accent_btn_hover_top": "#E2BECD", "accent_btn_hover_bot": "#D1A1B4",
            "accent_border": "#A53F5E", "primary": "#BE123C", "primary_top": "#D41A45", "primary_hover": "#9F1239", "primary_pressed": "#881337",
            "tab_bg": "#E7D6DD", "tab_hover": "#DAC3CD", "sec_bg": "#EEDCE3", "sec_fg": "#570D26",
            "desk": "#AC959E", "ruler_bg": "#C1AAB3", "menu_bg": "#FAF3F6", "tip_bg": "#F4E9EE",
            "text": "#260A14", "sub_text": "#59283A", "disabled_bg": "#E7DCE0", "disabled_fg": "#7C636D",
            "highlight": "#BE123C",
        },
    }),
])
_LO_LOCK = threading.Lock()
_PDF_RENDER_LOCK = threading.Lock()
_TXT_CONV_LOCK = threading.Lock()
_GPU_INFO = None
IMG_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.bmp', '.webp')
TEXT_EXTENSIONS = ('.txt', '.text', '.log', '.md')
OFFICE_EXTENSIONS = ('.pdf', '.docx', '.doc', '.odt', '.rtf')
DOC_EXTENSIONS = OFFICE_EXTENSIONS + TEXT_EXTENSIONS
ALL_VALID_EXTENSIONS = IMG_EXTENSIONS + DOC_EXTENSIONS

def _c_locale_env():
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    return env

def _isolated_lo_env(lo_profile):
    env = _c_locale_env()
    env["HOME"] = lo_profile
    env["XDG_CONFIG_HOME"] = lo_profile
    env["XDG_CACHE_HOME"] = lo_profile
    for pk in ("http_proxy", "https_proxy", "ftp_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "ALL_PROXY"):
        env.pop(pk, None)
    return env

def _get_current_username_safe():
    try:
        u = getpass.getuser()
        if u and len(u) >= 2:
            return u
    except Exception:
        pass
    for k in ("USER", "LOGNAME"):
        u = os.environ.get(k, "")
        if u and len(u) >= 2:
            return u
    return ""

def sanitize_text(message):
    """Scrub local usernames, home directories, and temp cache paths from logs and warning dialogs."""
    s = str(message or "")
    if DOC_CACHE_DIR and DOC_CACHE_DIR in s:
        s = s.replace(DOC_CACHE_DIR, "<cache>")
    home_dir = os.path.expanduser("~")
    if home_dir and home_dir != "~" and home_dir in s:
        s = s.replace(home_dir, "<home>")
    s = re.sub(r'/home/[^/\s\'\"]+', '<home>', s)
    s = re.sub(r'/(?:run/)?media/[^/\s\'\"]+', '<media>', s)
    uname = _get_current_username_safe()
    if uname:
        s = re.sub(r'\b' + re.escape(uname) + r'\b', '<user>', s)
    return s

def format_safe_display_path(path):
    """Format a local path for UI tooltips without exposing raw /home/<username>."""
    p = str(path or "")
    home_dir = os.path.expanduser("~")
    if home_dir and home_dir != "~":
        if p == home_dir:
            return "~"
        if p.startswith(home_dir + os.sep):
            return "~" + p[len(home_dir):]
    return sanitize_text(p)

def _fsync_file_safe(path):
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass

def detect_gpu_acceleration():
    """Auto-detect Intel iGPU/Arc, AMD APU/Radeon, or NVIDIA GPU with hardware MSAA; fall back to crisp raster if MSAA is unavailable."""
    global _GPU_INFO
    if _GPU_INFO is not None:
        return _GPU_INFO

    info = {"available": False, "vendor": "Software Raster", "backend": "raster", "samples": 0}
    if "--no-gpu" in sys.argv or os.environ.get("LIBGL_ALWAYS_SOFTWARE") == "1":
        _GPU_INFO = info
        return info
    if os.environ.get("GALLIUM_DRIVER", "").lower() in ("llvmpipe", "softpipe", "swr"):
        _GPU_INFO = info
        return info
    if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "vnc"):
        _GPU_INFO = info
        return info
    if not HAS_OPENGL_WIDGET:
        _GPU_INFO = info
        return info

    vendor_map = {
        "0x8086": "Intel GPU",
        "0x1002": "AMD APU / Radeon GPU",
        "0x10de": "NVIDIA GPU",
    }
    detected_vendor = ""
    for vpath in sorted(glob.glob("/sys/class/drm/card*/device/vendor")):
        try:
            with open(vpath, "r", encoding="ascii", errors="ignore") as vf:
                vid = vf.read().strip().lower()
            if vid in vendor_map:
                detected_vendor = vendor_map[vid]
                break
        except OSError:
            pass
    has_render_node = bool(glob.glob("/dev/dri/renderD*")) or bool(detected_vendor)
    if not has_render_node:
        _GPU_INFO = info
        return info

    # Probe offscreen OpenGL context with hardware MSAA (4x -> 2x) so 2D canvas lines/dashes stay crisp.
    # Drivers without hardware MSAA automatically stay on Qt's crisp anti-aliased raster engine.
    for req_samples in (4, 2):
        ctx = None
        surf = None
        try:
            fmt = QSurfaceFormat()
            fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
            fmt.setDepthBufferSize(0)
            fmt.setStencilBufferSize(0)
            fmt.setSamples(req_samples)
            fmt.setSwapInterval(1)
            surf = QOffscreenSurface()
            surf.setFormat(fmt)
            surf.create()
            ctx = QOpenGLContext()
            ctx.setFormat(fmt)
            if surf.isValid() and ctx.create() and ctx.makeCurrent(surf):
                actual_samples = int(ctx.format().samples() or 0)
                ctx.doneCurrent()
                if actual_samples >= 2:
                    info = {
                        "available": True,
                        "vendor": f"{detected_vendor or 'DRM Hardware GPU'} ({actual_samples}x MSAA)",
                        "backend": "opengl",
                        "samples": actual_samples,
                    }
                    break
        except Exception:
            pass
        finally:
            try:
                if ctx is not None: ctx.doneCurrent()
            except Exception:
                pass
            try:
                if surf is not None: surf.destroy()
            except Exception:
                pass

    _GPU_INFO = info
    return info

def configure_gpu_viewport(graphics_view):
    """Attach a vsync-capped MSAA hardware OpenGL viewport when supported; otherwise use Qt's crisp raster viewport."""
    gpu = detect_gpu_acceleration()
    samples = int(gpu.get("samples", 0) or 0)
    if gpu.get("available") and samples >= 2 and HAS_OPENGL_WIDGET and QOpenGLWidget is not None:
        try:
            gl_vp = QOpenGLWidget()
            fmt = QSurfaceFormat()
            fmt.setDepthBufferSize(0)
            fmt.setStencilBufferSize(0)
            fmt.setSamples(samples)
            fmt.setSwapInterval(1)
            gl_vp.setFormat(fmt)
            graphics_view.setViewport(gl_vp)
            graphics_view.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
            graphics_view.setCacheMode(QGraphicsView.CacheModeFlag.CacheNone)
            return True
        except Exception:
            pass
    graphics_view.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
    graphics_view.setCacheMode(QGraphicsView.CacheModeFlag.CacheBackground)
    return False


# ================= SECTION 3: DOCUMENT HELPERS & VECTOR ICONS =================
def log_event(message):
    if CONFIG["ENABLE_TERMINAL_LOGS"]:
        print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {sanitize_text(message)}")

def _draw_vector_pixmap(kind, color_hex="#F8FAFC", size=18):
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    col = QColor(color_hex)
    stroke = max(1.4, size * 0.105)
    pen = QPen(col, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    m = max(2.0, size * 0.14)
    w = size - 2 * m
    c = size / 2.0
    if kind == "sun":
        r = size * 0.21
        p.setBrush(col)
        p.drawEllipse(QPointF(c, c), r, r)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for angle_deg in range(0, 360, 45):
            rad = math.radians(angle_deg)
            p.drawLine(
                QPointF(c + math.cos(rad) * (r + 2.2), c + math.sin(rad) * (r + 2.2)),
                QPointF(c + math.cos(rad) * (size * 0.43), c + math.sin(rad) * (size * 0.43))
            )
    elif kind == "moon":
        p.setBrush(col)
        p.drawEllipse(QRectF(m + 1, m + 1, w - 2, w - 2))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.drawEllipse(QRectF(m + w * 0.36, m - 1, w - 2, w - 2))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    elif kind == "up":
        p.drawLine(QPointF(c, m + 1.5), QPointF(c, size - m - 1.5))
        p.drawPolyline(QPolygonF([QPointF(m + 2.5, c - 1), QPointF(c, m + 1.5), QPointF(size - m - 2.5, c - 1)]))
    elif kind == "back":
        p.drawLine(QPointF(m + 1.5, c), QPointF(size - m - 1.5, c))
        p.drawPolyline(QPolygonF([QPointF(c - 1, m + 2.5), QPointF(m + 1.5, c), QPointF(c - 1, size - m - 2.5)]))
    elif kind == "chevron_left":
        p.drawPolyline(QPolygonF([QPointF(c + w * 0.18, m + w * 0.12), QPointF(c - w * 0.18, c), QPointF(c + w * 0.18, size - m - w * 0.12)]))
    elif kind == "chevron_right":
        p.drawPolyline(QPolygonF([QPointF(c - w * 0.18, m + w * 0.12), QPointF(c + w * 0.18, c), QPointF(c - w * 0.18, size - m - w * 0.12)]))
    elif kind == "chevron_up":
        p.drawPolyline(QPolygonF([QPointF(m + w * 0.12, c + w * 0.18), QPointF(c, c - w * 0.18), QPointF(size - m - w * 0.12, c + w * 0.18)]))
    elif kind == "chevron_down":
        p.drawPolyline(QPolygonF([QPointF(m + w * 0.12, c - w * 0.18), QPointF(c, c + w * 0.18), QPointF(size - m - w * 0.12, c - w * 0.18)]))
    elif kind == "move_left":
        p.drawLine(QPointF(m + 1.5, c), QPointF(size - m - 1.0, c))
        p.drawPolyline(QPolygonF([QPointF(m + w * 0.36, m + w * 0.22), QPointF(m + 1.5, c), QPointF(m + w * 0.36, size - m - w * 0.22)]))
    elif kind == "move_right":
        p.drawLine(QPointF(m + 1.0, c), QPointF(size - m - 1.5, c))
        p.drawPolyline(QPolygonF([QPointF(size - m - w * 0.36, m + w * 0.22), QPointF(size - m - 1.5, c), QPointF(size - m - w * 0.36, size - m - w * 0.22)]))
    elif kind == "undo":
        arc_rect = QRectF(m + w * 0.16, m + w * 0.28, w * 0.72, w * 0.62)
        p.drawArc(arc_rect, -35 * 16, 175 * 16)
        tip = QPointF(m + w * 0.14, m + w * 0.44)
        p.drawPolyline(QPolygonF([QPointF(tip.x() + w * 0.22, tip.y() - w * 0.22), tip, QPointF(tip.x() + w * 0.26, tip.y() + w * 0.12)]))
    elif kind == "redo":
        arc_rect = QRectF(m + w * 0.12, m + w * 0.28, w * 0.72, w * 0.62)
        p.drawArc(arc_rect, 40 * 16, 175 * 16)
        tip = QPointF(size - m - w * 0.14, m + w * 0.44)
        p.drawPolyline(QPolygonF([QPointF(tip.x() - w * 0.22, tip.y() - w * 0.22), tip, QPointF(tip.x() - w * 0.26, tip.y() + w * 0.12)]))
    elif kind == "close":
        d = w * 0.26
        p.drawLine(QPointF(c - d, c - d), QPointF(c + d, c + d))
        p.drawLine(QPointF(c + d, c - d), QPointF(c - d, c + d))
    elif kind == "copy":
        p.drawRoundedRect(QRectF(m + w * 0.30, m + w * 0.24, w * 0.62, w * 0.70), 1.6, 1.6)
        p.drawPolyline(QPolygonF([
            QPointF(m + w * 0.26, m + w * 0.76),
            QPointF(m + w * 0.10, m + w * 0.76),
            QPointF(m + w * 0.10, m + w * 0.08),
            QPointF(m + w * 0.68, m + w * 0.08),
            QPointF(m + w * 0.68, m + w * 0.20),
        ]))
    elif kind == "duplicate":
        p.drawRoundedRect(QRectF(m + w * 0.28, m + w * 0.26, w * 0.64, w * 0.66), 1.6, 1.6)
        p.drawPolyline(QPolygonF([
            QPointF(m + w * 0.24, m + w * 0.72),
            QPointF(m + w * 0.08, m + w * 0.72),
            QPointF(m + w * 0.08, m + w * 0.08),
            QPointF(m + w * 0.66, m + w * 0.08),
            QPointF(m + w * 0.66, m + w * 0.20),
        ]))
        cx, cy = m + w * 0.60, m + w * 0.59
        r = w * 0.15
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
    elif kind == "trash":
        p.drawLine(QPointF(m + w * 0.12, m + w * 0.22), QPointF(size - m - w * 0.12, m + w * 0.22))
        p.drawLine(QPointF(m + w * 0.34, m + w * 0.10), QPointF(size - m - w * 0.34, m + w * 0.10))
        p.drawRoundedRect(QRectF(m + w * 0.22, m + w * 0.24, w * 0.56, w * 0.68), 1.4, 1.4)
        p.drawLine(QPointF(m + w * 0.42, m + w * 0.40), QPointF(m + w * 0.42, m + w * 0.76))
        p.drawLine(QPointF(m + w * 0.58, m + w * 0.40), QPointF(m + w * 0.58, m + w * 0.76))
    elif kind == "rotate":
        rect = QRectF(m + 1.2, m + 1.2, w - 2.4, w - 2.4)
        p.drawArc(rect, 30 * 16, 285 * 16)
        p.drawPolyline(QPolygonF([QPointF(size - m - 3.6, m + 1.4), QPointF(size - m - 0.6, m + 4.4), QPointF(size - m - 4.4, m + 5.0)]))
    elif kind == "pan":
        p.drawLine(QPointF(c, m + 1.0), QPointF(c, size - m - 1.0))
        p.drawLine(QPointF(m + 1.0, c), QPointF(size - m - 1.0, c))
        a = w * 0.16
        p.drawPolyline(QPolygonF([QPointF(c - a, m + 1.0 + a), QPointF(c, m + 1.0), QPointF(c + a, m + 1.0 + a)]))
        p.drawPolyline(QPolygonF([QPointF(c - a, size - m - 1.0 - a), QPointF(c, size - m - 1.0), QPointF(c + a, size - m - 1.0 - a)]))
        p.drawPolyline(QPolygonF([QPointF(m + 1.0 + a, c - a), QPointF(m + 1.0, c), QPointF(m + 1.0 + a, c + a)]))
        p.drawPolyline(QPolygonF([QPointF(size - m - 1.0 - a, c - a), QPointF(size - m - 1.0, c), QPointF(size - m - 1.0 - a, c + a)]))
    elif kind == "folder":
        p.drawRoundedRect(QRectF(m, m + 2.5, w, w - 3.5), 2, 2)
        p.drawPolyline(QPolygonF([QPointF(m, m + 4), QPointF(m + 2, m + 0.5), QPointF(m + w * 0.45, m + 0.5), QPointF(m + w * 0.58, m + 2.5)]))
    elif kind == "printer":
        p.drawRect(QRectF(m + 2.5, m, w - 5, 4))
        p.drawRoundedRect(QRectF(m, m + 4, w, w - 8), 2, 2)
        p.setBrush(col)
        p.drawRect(QRectF(m + 3, size - m - 4.5, w - 6, 4.5))
    elif kind == "refresh":
        rect = QRectF(m + 1, m + 1, w - 2, w - 2)
        p.drawArc(rect, 35 * 16, 290 * 16)
        p.drawPolyline(QPolygonF([QPointF(size - m - 3.5, m + 1.5), QPointF(size - m - 0.5, m + 4.5), QPointF(size - m - 4.5, m + 5.0)]))
    elif kind == "rows_1":
        p.drawRoundedRect(QRectF(m, c - w * 0.22, w, w * 0.44), 1.6, 1.6)
    elif kind == "rows_2":
        rh = w * 0.36
        p.drawRoundedRect(QRectF(m, m + w * 0.06, w, rh), 1.4, 1.4)
        p.drawRoundedRect(QRectF(m, size - m - rh - w * 0.06, w, rh), 1.4, 1.4)
    elif kind == "edit_menu":
        for dy in (-0.28, 0.0, 0.28):
            y = c + w * dy
            p.drawLine(QPointF(m + w * 0.08, y), QPointF(size - m - w * 0.08, y))
    elif kind == "settings":
        # Crisp 8-tooth vector gear icon (zero font/tofu dependency)
        outer_r = w * 0.48
        inner_r = w * 0.34
        hole_r = w * 0.16
        pts = []
        teeth = 8
        for i in range(teeth * 4):
            ang = (2.0 * math.pi * i) / (teeth * 4) - (math.pi / 2.0)
            rad = outer_r if (i % 4) in (0, 1) else inner_r
            pts.append(QPointF(c + math.cos(ang) * rad, c + math.sin(ang) * rad))
        p.setPen(QPen(col, max(1.25, size * 0.085), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolygon(QPolygonF(pts))
        p.drawEllipse(QPointF(c, c), hole_r, hole_r)
    elif kind == "palette":
        p.drawEllipse(QRectF(m + 0.5, m + 0.5, w - 1.0, w - 1.0))
        p.setBrush(col)
        for dx, dy in ((-0.20, -0.14), (0.04, -0.22), (0.22, -0.06), (-0.12, 0.16)):
            p.drawEllipse(QPointF(c + w * dx, c + w * dy), max(1.1, size * 0.065), max(1.1, size * 0.065))
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif kind == "display":
        p.drawRoundedRect(QRectF(m, m + w * 0.06, w, w * 0.64), 1.8, 1.8)
        p.drawLine(QPointF(c, m + w * 0.70), QPointF(c, size - m - w * 0.08))
        p.drawLine(QPointF(c - w * 0.26, size - m - w * 0.08), QPointF(c + w * 0.26, size - m - w * 0.08))
    elif kind == "sliders":
        for dy, kx in ((-0.28, 0.34), (0.0, 0.68), (0.28, 0.42)):
            y = c + w * dy
            p.drawLine(QPointF(m, y), QPointF(size - m, y))
            p.setBrush(col)
            p.drawEllipse(QPointF(m + w * kx, y), max(1.5, size * 0.095), max(1.5, size * 0.095))
            p.setBrush(Qt.BrushStyle.NoBrush)
    elif kind == "document":
        p.drawRoundedRect(QRectF(m + w * 0.14, m, w * 0.72, w), 1.6, 1.6)
        for dy in (-0.18, 0.04, 0.26):
            y = c + w * dy
            p.drawLine(QPointF(m + w * 0.28, y), QPointF(size - m - w * 0.28, y))
    elif kind == "speed":
        p.drawArc(QRectF(m, m + w * 0.10, w, w * 0.90), 0 * 16, 180 * 16)
        p.drawLine(QPointF(c, c + w * 0.16), QPointF(c + w * 0.28, c - w * 0.18))
        p.setBrush(col)
        p.drawEllipse(QPointF(c, c + w * 0.16), max(1.4, size * 0.08), max(1.4, size * 0.08))
        p.setBrush(Qt.BrushStyle.NoBrush)
    p.end()
    return pix

def make_vector_icon(kind, color_hex="#F8FAFC", size=18, disabled_color_hex=None, selected_color_hex=None):
    """Draw crisp anti-aliased icons via QPainter with explicit disabled & selected tinting (zero system icon theme bleed)."""
    icon = QIcon()
    icon.addPixmap(_draw_vector_pixmap(kind, color_hex, size), QIcon.Mode.Normal, QIcon.State.Off)
    if disabled_color_hex:
        icon.addPixmap(_draw_vector_pixmap(kind, disabled_color_hex, size), QIcon.Mode.Disabled, QIcon.State.Off)
    if selected_color_hex:
        sel_pix = _draw_vector_pixmap(kind, selected_color_hex, size)
        icon.addPixmap(sel_pix, QIcon.Mode.Selected, QIcon.State.Off)
        icon.addPixmap(sel_pix, QIcon.Mode.Selected, QIcon.State.On)
    return icon

def make_swatch_dot_icon(color_hex, size=12, ring_hex=None):
    """Draw a crisp circular accent swatch dot icon for palette selector buttons."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(color_hex))
    if ring_hex:
        p.setPen(QPen(QColor(ring_hex), 1.2))
    else:
        p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QRectF(1.2, 1.2, size - 2.4, size - 2.4))
    p.end()
    return QIcon(pix)

class ThemedFileIconProvider(QFileIconProvider):
    """Provides crisp, theme-matched folder icons for QFileSystemModel so dark desktop icon packs never render white folders in Light Mode."""
    def __init__(self, color_hex="#091426", size=16):
        super().__init__()
        self._icon = make_vector_icon("folder", color_hex, size)
    def set_theme_color(self, color_hex, size=16):
        self._icon = make_vector_icon("folder", color_hex, size)
    def icon(self, arg):
        return self._icon

def attach_themed_clear_action(line_edit, color_hex="#091426", size=14):
    """Replace Qt's system-themed clear icon (which turns white under dark OS icon packs) with a crisp themed trailing clear action."""
    act = QAction(make_vector_icon("close", color_hex, size), "Clear", line_edit)
    act.setVisible(bool(line_edit.text()))
    act.triggered.connect(line_edit.clear)
    line_edit.addAction(act, QLineEdit.ActionPosition.TrailingPosition)
    line_edit.textChanged.connect(lambda txt, a=act: a.setVisible(bool(txt)))
    return act

def ensure_checkmark_icon_path(color_hex="#FFFFFF", size=16):
    """Generate a crisp anti-aliased checkmark PNG inside the private cache dir for Qt QSS indicators."""
    safe_col = color_hex.lstrip("#")
    out_path = os.path.join(DOC_CACHE_DIR, f"chk_{safe_col}_{size}.png")
    if os.path.isfile(out_path):
        return out_path.replace("\\", "/")
    try:
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color_hex), max(2.0, size * 0.16), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline(QPolygonF([
            QPointF(size * 0.20, size * 0.54),
            QPointF(size * 0.42, size * 0.76),
            QPointF(size * 0.82, size * 0.26),
        ]))
        p.end()
        img.save(out_path, "PNG")
        return out_path.replace("\\", "/")
    except Exception:
        return ""

def ensure_chevron_icon_path(direction="down", color_hex="#F8FAFC", size=12):
    """Generate crisp anti-aliased chevron PNGs in the private cache dir for QComboBox/QSpinBox/QTreeView indicators."""
    safe_col = color_hex.lstrip("#")
    out_path = os.path.join(DOC_CACHE_DIR, f"chev_{direction}_{safe_col}_{size}.png")
    if os.path.isfile(out_path):
        return out_path.replace("\\", "/")
    try:
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color_hex), max(1.6, size * 0.16), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        if direction == "down":
            pts = [QPointF(size * 0.22, size * 0.34), QPointF(size * 0.50, size * 0.68), QPointF(size * 0.78, size * 0.34)]
        elif direction == "up":
            pts = [QPointF(size * 0.22, size * 0.66), QPointF(size * 0.50, size * 0.32), QPointF(size * 0.78, size * 0.66)]
        else:
            pts = [QPointF(size * 0.34, size * 0.22), QPointF(size * 0.68, size * 0.50), QPointF(size * 0.34, size * 0.78)]
        p.drawPolyline(QPolygonF(pts))
        p.end()
        img.save(out_path, "PNG")
        return out_path.replace("\\", "/")
    except Exception:
        return "" 

def is_doc_file(filepath):
    return filepath.lower().endswith(DOC_EXTENSIONS)

def _find_system_ttf(font_family):
    fl = font_family.lower()
    if "mono" in fl:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
            "/usr/share/fonts/dejavu-sans-mono-fonts/DejaVuSansMono.ttf",
            "/usr/share/fonts/liberation-mono/LiberationMono-Regular.ttf",
        ]
    elif "serif" in fl and "sans" not in fl:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/dejavu-serif-fonts/DejaVuSerif.ttf",
            "/usr/share/fonts/liberation-serif/LiberationSerif-Regular.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
            "/usr/share/fonts/liberation-sans/LiberationSans-Regular.ttf",
        ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None

def convert_txt_to_pdf_fast(txt_path, target_pdf, font_family="Monospace", font_size=10):
    """Thread-safe pure-Pillow multi-page A4 PDF renderer for plain text files (zero Qt GUI calls)."""
    try:
        with open(txt_path, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read().replace('\t', '    ')
    except Exception as e:
        content = f"Error reading text file: {sanitize_text(e)}"

    dpi = 150
    page_w, page_h = int(210 * dpi / 25.4), int(297 * dpi / 25.4)
    margin = int(12 * dpi / 25.4)
    usable_w = page_w - 2 * margin
    px_font_size = max(10, int(round(font_size * dpi / 72.0)))

    ttf_path = _find_system_ttf(font_family)
    try:
        pil_font = ImageFont.truetype(ttf_path, px_font_size) if ttf_path else ImageFont.load_default()
    except Exception:
        pil_font = ImageFont.load_default()

    measure_img = Image.new("RGB", (10, 10), "white")
    mdraw = ImageDraw.Draw(measure_img)
    line_h = max(int(px_font_size * 1.38), 14)

    wrapped_lines = []
    for raw_line in content.splitlines() or [""]:
        if not raw_line:
            wrapped_lines.append("")
            continue
        cur = ""
        for ch in raw_line:
            test = cur + ch
            if mdraw.textlength(test, font=pil_font) > usable_w and cur:
                wrapped_lines.append(cur)
                cur = ch
            else:
                cur = test
        wrapped_lines.append(cur)
    measure_img.close()

    max_lines_per_page = max(1, (page_h - 2 * margin) // line_h)
    pages = []
    tmp_pdf = f"{target_pdf}.{threading.get_ident()}.tmp"
    try:
        for start in range(0, max(1, len(wrapped_lines)), max_lines_per_page):
            chunk = wrapped_lines[start:start + max_lines_per_page]
            # 8-bit grayscale ("L") cuts RAM by 3x vs RGB while keeping crisp text
            pg = Image.new("L", (page_w, page_h), 255)
            draw = ImageDraw.Draw(pg)
            y = margin
            for ln in chunk:
                if ln:
                    draw.text((margin, y), ln, fill=18, font=pil_font)
                y += line_h
            pages.append(pg)

        pages[0].save(tmp_pdf, "PDF", resolution=float(dpi), save_all=True, append_images=pages[1:])
        os.replace(tmp_pdf, target_pdf)
    finally:
        for pg in pages:
            try: pg.close()
            except Exception: pass
        if os.path.exists(tmp_pdf):
            try: os.remove(tmp_pdf)
            except OSError: pass

def ensure_pdf_converted(doc_path, txt_font="Monospace", txt_size=10):
    lower = doc_path.lower()
    if lower.endswith('.pdf'): return doc_path
    try: mtime = os.path.getmtime(doc_path)
    except OSError: mtime = 0
    doc_sig = hashlib.sha1(doc_path.encode('utf-8', 'ignore')).hexdigest()[:12]
    safe_font = re.sub(r'[^a-zA-Z0-9_-]', '', txt_font)
    target_pdf = os.path.join(DOC_CACHE_DIR, f"conv_{doc_sig}_{int(mtime)}_{safe_font}_{txt_size}.pdf")
    if os.path.exists(target_pdf): return target_pdf
    if lower.endswith(TEXT_EXTENSIONS):
        with _TXT_CONV_LOCK:
            if os.path.exists(target_pdf): return target_pdf
            try:
                convert_txt_to_pdf_fast(doc_path, target_pdf, txt_font, txt_size)
                if os.path.exists(target_pdf):
                    # Prune older cached font/size PDFs for this same text document to prevent temp-dir bloat
                    for stale in glob.glob(os.path.join(DOC_CACHE_DIR, f"conv_{doc_sig}_*.pdf")):
                        if stale != target_pdf:
                            try: os.remove(stale)
                            except OSError: pass
                    return target_pdf
            except Exception as e: log_event(f"Text conversion failed: {e}")
            return None
    with _LO_LOCK:
        if os.path.exists(target_pdf): return target_pdf
        job_dir = tempfile.mkdtemp(dir=DOC_CACHE_DIR, prefix="lo_")
        lo_profile = os.path.join(DOC_CACHE_DIR, "lo_profile")
        os.makedirs(lo_profile, exist_ok=True)
        try:
            subprocess.run(
                [
                    'libreoffice', '--headless', '--norestore', '--nofirststartwizard', '--nologo', '--nodefault',
                    f'-env:UserInstallation=file://{lo_profile}', '--convert-to', 'pdf', '--outdir', job_dir, doc_path
                ],
                capture_output=True, text=True, timeout=25, env=_isolated_lo_env(lo_profile)
            )
            stem_name = os.path.splitext(os.path.basename(doc_path))[0] + ".pdf"
            generated_pdf = os.path.join(job_dir, stem_name)
            if os.path.exists(generated_pdf):
                os.replace(generated_pdf, target_pdf)
                return target_pdf
        except Exception as e:
            log_event(f"LibreOffice conversion failed: {e}")
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)
    return None

def get_document_page_count(filepath, txt_font="Monospace", txt_size=10):
    pdf_path = ensure_pdf_converted(filepath, txt_font, txt_size)
    if not pdf_path or not os.path.exists(pdf_path): return 1
    if HAS_FITZ:
        with _PDF_RENDER_LOCK:
            doc = None
            try:
                doc = fitz.open(pdf_path); return len(doc)
            except Exception: pass
            finally:
                if doc is not None:
                    try: doc.close()
                    except Exception: pass
    if HAS_PYPDFIUM:
        with _PDF_RENDER_LOCK:
            doc = None
            try:
                doc = pypdfium2.PdfDocument(pdf_path); return len(doc)
            except Exception: pass
            finally:
                if doc is not None:
                    try: doc.close()
                    except Exception: pass
    try:
        res = subprocess.run(['pdfinfo', pdf_path], capture_output=True, text=True, timeout=5, env=_c_locale_env())
        for line in res.stdout.splitlines():
            if line.startswith('Pages:'): return int(line.split(':')[1].strip())
    except Exception: pass
    return 1

def render_document_page(filepath, page_num=0, dpi=300, txt_font="Monospace", txt_size=10):
    pdf_path = ensure_pdf_converted(filepath, txt_font, txt_size)
    if not pdf_path or not os.path.exists(pdf_path): return Image.new("RGBA", (800, 1100), (255, 255, 255, 255))
    if HAS_FITZ:
        with _PDF_RENDER_LOCK:
            doc = None
            try:
                doc = fitz.open(pdf_path)
                if 0 <= page_num < len(doc):
                    pix = doc.load_page(page_num).get_pixmap(dpi=dpi)
                    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples).convert("RGBA")
            except Exception as e: log_event(f"PyMuPDF render error: {e}")
            finally:
                if doc is not None:
                    try: doc.close()
                    except Exception: pass
    if HAS_PYPDFIUM:
        with _PDF_RENDER_LOCK:
            pdf = None
            page = None
            try:
                pdf = pypdfium2.PdfDocument(pdf_path)
                if 0 <= page_num < len(pdf):
                    page = pdf.get_page(page_num)
                    bitmap = page.render(scale=dpi / 72.0)
                    return bitmap.to_pil().convert("RGBA")
            except Exception as e: log_event(f"PyPdfium render error: {e}")
            finally:
                if page is not None:
                    try: page.close()
                    except Exception: pass
                if pdf is not None:
                    try: pdf.close()
                    except Exception: pass
    doc_sig = hashlib.sha1(filepath.encode('utf-8', 'ignore')).hexdigest()[:10]
    prefix = os.path.join(DOC_CACHE_DIR, f"page_{os.getpid()}_{threading.get_ident()}_{doc_sig}_{page_num}")
    created_files = []
    try:
        subprocess.run(['pdftoppm', '-png', '-r', str(dpi), '-f', str(page_num + 1), '-l', str(page_num + 1), pdf_path, prefix], capture_output=True, check=True, timeout=15, env=_c_locale_env())
        created_files = [os.path.join(DOC_CACHE_DIR, f) for f in sorted(os.listdir(DOC_CACHE_DIR)) if f.startswith(os.path.basename(prefix)) and f.endswith('.png')]
        if created_files:
            with Image.open(created_files[0]) as im:
                return im.convert("RGBA")
    except Exception as e:
        log_event(f"pdftoppm render error: {e}")
    finally:
        for pth in created_files:
            try: os.remove(pth)
            except OSError: pass
    return Image.new("RGBA", (int(210 * dpi / 25.4), int(297 * dpi / 25.4)), (255, 255, 255, 255))


# ================= SECTION 4: IMAGE PROCESSING PIPELINE =================
def _swap_pil(old_img, new_img):
    if old_img is not None and old_img is not new_img:
        try: old_img.close()
        except Exception: pass
    return new_img

def _apply_icc_profile_safe(pil_rgba, icc_bytes, icc_path, intent_code, is_proof=False):
    """Apply RGB or CMYK ICC profile transform cleanly on RGB channels while preserving RGBA alpha."""
    in_profile = ImageCms.getOpenProfile(io.BytesIO(icc_bytes)) if icc_bytes else ImageCms.createProfile("sRGB")
    target_profile = ImageCms.getOpenProfile(icc_path)
    out_space = (getattr(target_profile, 'xcolor_space', '') or '').strip().upper()
    alpha = pil_rgba.split()[3]
    rgb = pil_rgba.convert("RGB")
    try:
        if is_proof:
            proof_tf = ImageCms.buildProofTransform(
                in_profile, ImageCms.createProfile("sRGB"), target_profile,
                "RGB", "RGB", intent=intent_code, proofIntent=intent_code
            )
            transformed_rgb = ImageCms.applyTransform(rgb, proof_tf)
        elif out_space == "CMYK":
            cmyk_tf = ImageCms.buildTransform(in_profile, target_profile, "RGB", "CMYK", renderingIntent=intent_code)
            cmyk_img = ImageCms.applyTransform(rgb, cmyk_tf)
            try:
                back_tf = ImageCms.buildTransform(target_profile, ImageCms.createProfile("sRGB"), "CMYK", "RGB", renderingIntent=intent_code)
                transformed_rgb = ImageCms.applyTransform(cmyk_img, back_tf)
            finally:
                cmyk_img.close()
        else:
            out_tf = ImageCms.buildTransform(in_profile, target_profile, "RGB", "RGB", renderingIntent=intent_code)
            transformed_rgb = ImageCms.applyTransform(rgb, out_tf)
        out_rgba = transformed_rgb.convert("RGBA")
        transformed_rgb.close()
        out_rgba.putalpha(alpha)
        return out_rgba
    finally:
        rgb.close()
        alpha.close()

def process_image_pipeline(img_data, img_w_px, img_h_px, fit_mode, sharp_mode, soft_proof_active, icc_path, render_intent_text, color_mode="rgb", is_matte_simulation=False, render_dpi=300, doc_color_mode="Normal (Original)", txt_font="Monospace", txt_size=10, for_output=False):
    path = img_data['path']; page_num = img_data.get('page', 0); is_doc = is_doc_file(path)
    is_monochrome = (color_mode == "mono"); is_cmyk = (color_mode == "cmyk")
    
    if is_doc:
        pil_source = render_document_page(path, page_num=page_num, dpi=render_dpi, txt_font=txt_font, txt_size=txt_size)
        icc_bytes = None
    else:
        pil_source = Image.open(path)
        icc_bytes = getattr(pil_source, 'info', {}).get('icc_profile')

    pil_img = None
    try:
        crop_x, crop_y, zoom_scale = img_data.get('crop_x', 0.5), img_data.get('crop_y', 0.5), img_data.get('zoom', 1.0)
        if not is_doc:
            # For large JPEGs at ~1x zoom, libjpeg DCT draft scaling avoids allocating full 24MP buffers for small slots
            if (not for_output) and getattr(pil_source, 'format', '') == 'JPEG' and zoom_scale <= 1.05:
                target_max = max(img_w_px, img_h_px) * 2
                if max(pil_source.size) > target_max * 2:
                    try:
                        pil_source.draft("RGB", (target_max, target_max))
                    except Exception:
                        pass
            transposed = ImageOps.exif_transpose(pil_source)
            pil_source = _swap_pil(pil_source, transposed)

        if is_doc and img_data.get('landscape', False):
            pil_source = _swap_pil(pil_source, pil_source.transpose(Image.Transpose.ROTATE_270))
        
        # Documents & plain-text files strictly use aspect-preserved Fit so Photo Fit/Stretch/Crop never distorts text
        if is_doc:
            is_fill = False
            is_stretch = False
            crop_x, crop_y, zoom_scale = 0.5, 0.5, 1.0
        else:
            is_fill = fit_mode.startswith("Fill")
            is_stretch = fit_mode.startswith("Stretch")
        
        # Crop & resize BEFORE converting full-res source to RGBA to cut peak RAM
        sw, sh = max(1, pil_source.width), max(1, pil_source.height)
        if is_stretch:
            pil_img = pil_source.resize((img_w_px, img_h_px), Image.Resampling.LANCZOS)
        else:
            b_fit = min(img_w_px / sw, img_h_px / sh)
            b_fill = max(img_w_px / sw, img_h_px / sh)
            S = (b_fill * zoom_scale) if is_fill else (b_fit * zoom_scale)
            
            crop_w, crop_h = max(1.0, img_w_px / S), max(1.0, img_h_px / S)
            if crop_w <= sw:
                left = max(0.0, min(sw - crop_w, (sw - crop_w) * crop_x))
                right = min(float(sw), left + crop_w)
            else:
                left, right = 0.0, float(sw)
            if crop_h <= sh:
                top = max(0.0, min(sh - crop_h, (sh - crop_h) * crop_y))
                bottom = min(float(sh), top + crop_h)
            else:
                top, bottom = 0.0, float(sh)
            ix1, iy1 = int(left), int(top)
            ix2, iy2 = max(ix1 + 1, int(round(right))), max(iy1 + 1, int(round(bottom)))
            cropped = pil_source.crop((ix1, iy1, min(sw, ix2), min(sh, iy2)))
            if is_fill:
                pil_img = cropped.resize((img_w_px, img_h_px), Image.Resampling.LANCZOS)
                cropped.close()
            else:
                if cropped.mode != 'RGBA':
                    c_rgba = cropped.convert('RGBA'); cropped.close(); cropped = c_rgba
                pil_img = ImageOps.pad(cropped, (img_w_px, img_h_px), method=Image.Resampling.LANCZOS, color=(255, 255, 255, 0))
                cropped.close()

        if pil_img.mode != 'RGBA':
            pil_img = _swap_pil(pil_img, pil_img.convert('RGBA'))
        alpha = pil_img.split()[3]
        try:
            if is_doc:
                if "High Contrast" in doc_color_mode or img_data.get('high_contrast', False):
                    gs = ImageOps.grayscale(pil_img)
                    bw = gs.point(lambda p: 255 if p > 185 else 0)
                    gs.close()
                    pil_img = _swap_pil(pil_img, bw.convert("RGBA"))
                    bw.close()
                    pil_img.putalpha(alpha)
                elif "Invert" in doc_color_mode:
                    rgb = pil_img.convert("RGB")
                    inv = ImageOps.invert(rgb); rgb.close()
                    pil_img = _swap_pil(pil_img, inv.convert("RGBA")); inv.close()
                    pil_img.putalpha(alpha)
                elif "Grayscale" in doc_color_mode or is_monochrome:
                    gs = ImageOps.grayscale(pil_img)
                    pil_img = _swap_pil(pil_img, gs.convert("RGBA")); gs.close()
                    pil_img.putalpha(alpha)
                    
                if is_cmyk:
                    rgb = pil_img.convert('RGB')
                    cmyk = rgb.convert('CMYK'); rgb.close()
                    rgb2 = cmyk.convert('RGB'); cmyk.close()
                    pil_img = _swap_pil(pil_img, rgb2.convert('RGBA')); rgb2.close()
                    pil_img.putalpha(alpha)
            else:
                pil_rgb = pil_img.convert('RGB')
                try:
                    if is_monochrome or img_data.get('gray', False):
                        gs = ImageOps.grayscale(pil_rgb)
                        pil_rgb = _swap_pil(pil_rgb, gs.convert("RGB")); gs.close()
                    elif img_data.get('sepia', False):
                        gs = ImageOps.grayscale(pil_rgb)
                        col = ImageOps.colorize(gs, black="#251304", white="#F3E8D0"); gs.close()
                        pil_rgb = _swap_pil(pil_rgb, col.convert("RGB")); col.close()
                    
                    b, c, s = img_data.get('b', 1.0), img_data.get('c', 1.0), img_data.get('s', 1.0)
                    if b != 1.0: pil_rgb = _swap_pil(pil_rgb, ImageEnhance.Brightness(pil_rgb).enhance(b))
                    if c != 1.0: pil_rgb = _swap_pil(pil_rgb, ImageEnhance.Contrast(pil_rgb).enhance(c))
                    if s != 1.0 and not (is_monochrome or img_data.get('gray', False)):
                        pil_rgb = _swap_pil(pil_rgb, ImageEnhance.Color(pil_rgb).enhance(s))
                    
                    if is_cmyk:
                        cmyk = pil_rgb.convert('CMYK')
                        pil_rgb = _swap_pil(pil_rgb, cmyk.convert('RGB')); cmyk.close()
                        
                    pil_img = _swap_pil(pil_img, pil_rgb.convert("RGBA"))
                    pil_img.putalpha(alpha)
                finally:
                    pil_rgb.close()
        finally:
            alpha.close()

        if not is_doc:
            if "Low" in sharp_mode: pil_img = _swap_pil(pil_img, pil_img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=50, threshold=3)))
            elif "Standard" in sharp_mode: pil_img = _swap_pil(pil_img, pil_img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=85, threshold=3)))
            elif "High" in sharp_mode: pil_img = _swap_pil(pil_img, pil_img.filter(ImageFilter.UnsharpMask(radius=2.0, percent=125, threshold=2)))

        if not is_doc and not is_monochrome and not is_cmyk:
            intent_code = None
            if HAS_CMS:
                intent_code = (
                    ImageCms.Intent.RELATIVE_COLORIMETRIC if "Relative" in render_intent_text
                    else (ImageCms.Intent.SATURATION if "Saturation" in render_intent_text
                    else (ImageCms.Intent.ABSOLUTE_COLORIMETRIC if "Absolute" in render_intent_text
                    else ImageCms.Intent.PERCEPTUAL))
                )
            if for_output:
                if HAS_CMS and icc_path and os.path.isfile(icc_path):
                    try:
                        pil_img = _swap_pil(pil_img, _apply_icc_profile_safe(pil_img, icc_bytes, icc_path, intent_code, is_proof=False))
                    except Exception as cms_err:
                        log_event(f"Output ICC Transform skipped: {cms_err}")
            elif soft_proof_active:
                transformed = False
                if HAS_CMS and icc_path and os.path.isfile(icc_path):
                    try:
                        pil_img = _swap_pil(pil_img, _apply_icc_profile_safe(pil_img, icc_bytes, icc_path, intent_code, is_proof=True))
                        transformed = True
                    except Exception as cms_err:
                        log_event(f"CMS Fallback: {cms_err}")
                if not transformed and is_matte_simulation:
                    c_img = ImageEnhance.Contrast(pil_img).enhance(0.92)
                    b_img = ImageEnhance.Brightness(c_img).enhance(1.03)
                    c_img.close()
                    pil_img = _swap_pil(pil_img, b_img)

        raw_rgba = pil_img.tobytes("raw", "RGBA")
        return QImage(raw_rgba, pil_img.width, pil_img.height, pil_img.width * 4, QImage.Format.Format_RGBA8888).copy()
    finally:
        if pil_img is not None:
            try: pil_img.close()
            except Exception: pass
        try: pil_source.close()
        except Exception: pass


# ================= SECTION 5: ASYNC BACKGROUND WORKERS =================
class WorkerSignals(QObject):
    finished = pyqtSignal(int, int, tuple, QImage); failed = pyqtSignal(int, int, str)

class ImageRenderWorker(QRunnable):
    def __init__(self, generation, idx, img_data, img_w_px, img_h_px, fit_mode, sharp_mode, soft_proof_active, icc_path, render_intent_text, color_mode, is_matte_simulation, render_dpi, doc_color_mode, txt_font, txt_size, cache_key):
        super().__init__()
        self.signals = WorkerSignals(); self.generation = generation; self.idx = idx; self.img_data = img_data
        self.img_w_px = img_w_px; self.img_h_px = img_h_px; self.fit_mode = fit_mode; self.sharp_mode = sharp_mode
        self.soft_proof_active = soft_proof_active; self.icc_path = icc_path; self.render_intent_text = render_intent_text
        self.color_mode = color_mode; self.is_matte_simulation = is_matte_simulation; self.render_dpi = render_dpi
        self.doc_color_mode = doc_color_mode; self.txt_font = txt_font; self.txt_size = txt_size; self.cache_key = cache_key
    def run(self):
        try: self.signals.finished.emit(self.generation, self.idx, self.cache_key, process_image_pipeline(self.img_data, self.img_w_px, self.img_h_px, self.fit_mode, self.sharp_mode, self.soft_proof_active, self.icc_path, self.render_intent_text, self.color_mode, self.is_matte_simulation, self.render_dpi, self.doc_color_mode, self.txt_font, self.txt_size))
        except Exception as e: self.signals.failed.emit(self.generation, self.idx, str(e))

class ThumbnailSignals(QObject):
    ready = pyqtSignal(int, str, float, QImage)

class ThumbnailWorker(QRunnable):
    """Thread-safe thumbnail generator: renders strictly to QImage off-thread; GUI thread converts to QPixmap."""
    def __init__(self, generation, filepath, mtime, size, main_window):
        super().__init__()
        self.signals = ThumbnailSignals(); self.generation = generation; self.filepath = filepath
        self.mtime = mtime; self.size = size; self.main_window = main_window
    def run(self):
        if self.generation != self.main_window.folder_generation or getattr(self.main_window, '_is_closing', False): return
        try:
            if self.filepath.lower().endswith(IMG_EXTENSIONS):
                reader = QImageReader(self.filepath); reader.setAutoTransform(True); s = reader.size()
                if s.isValid():
                    s.scale(QSize(self.size, self.size), Qt.AspectRatioMode.KeepAspectRatio); reader.setScaledSize(s)
                    img = reader.read()
                    if not img.isNull() and self.generation == self.main_window.folder_generation:
                        canvas = QImage(self.size, self.size, QImage.Format.Format_ARGB32_Premultiplied)
                        canvas.fill(Qt.GlobalColor.transparent)
                        painter = QPainter(canvas); painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                        painter.drawImage((self.size - img.width()) // 2, (self.size - img.height()) // 2, img)
                        painter.end()
                        self.signals.ready.emit(self.generation, self.filepath, self.mtime, canvas)
            elif self.filepath.lower().endswith('.pdf') or self.filepath.lower().endswith(TEXT_EXTENSIONS):
                pil_thumb = render_document_page(self.filepath, page_num=0, dpi=72)
                pil_thumb.thumbnail((self.size, self.size), Image.Resampling.LANCZOS)
                square_thumb = Image.new("RGBA", (self.size, self.size), (255, 255, 255, 0))
                square_thumb.paste(pil_thumb, ((self.size - pil_thumb.width) // 2, (self.size - pil_thumb.height) // 2))
                raw_rgba = square_thumb.tobytes("raw", "RGBA")
                qim = QImage(raw_rgba, square_thumb.width, square_thumb.height, square_thumb.width * 4, QImage.Format.Format_RGBA8888).copy()
                pil_thumb.close(); square_thumb.close()
                if self.generation == self.main_window.folder_generation:
                    self.signals.ready.emit(self.generation, self.filepath, self.mtime, qim)
        except Exception: pass


class PrinterDiscoverySignals(QObject):
    printers_ready = pyqtSignal(int, list, str, dict)
    ppd_ready = pyqtSignal(int, str, str, str, str)

class PrinterListWorker(QRunnable):
    """Non-blocking CUPS printer enumeration & status query so startup never stalls."""
    def __init__(self, generation):
        super().__init__()
        self.signals = PrinterDiscoverySignals(); self.generation = generation
    def run(self):
        names = []
        statuses = {}
        default_name = ""
        try:
            res_d = subprocess.run(['lpstat', '-d'], capture_output=True, text=True, timeout=2, env=_c_locale_env())
            for line in res_d.stdout.splitlines():
                if ':' in line:
                    default_name = line.split(':', 1)[1].strip()
                    break
        except Exception:
            pass
        try:
            res_p = subprocess.run(['lpstat', '-p'], capture_output=True, text=True, timeout=2, env=_c_locale_env())
            for line in res_p.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[0].lower() == 'printer':
                    pname = parts[1].strip()
                    if pname not in names:
                        names.append(pname)
                    low = line.lower()
                    if 'disabled' in low or 'paused' in low:
                        statuses[pname] = "Paused / Disabled"
                    elif 'printing' in low or 'now printing' in low:
                        statuses[pname] = "Printing"
                    elif 'idle' in low:
                        statuses[pname] = "Idle (Ready)"
                    else:
                        statuses[pname] = "Available"
        except Exception:
            pass
        if not names:
            try:
                res_a = subprocess.run(['lpstat', '-a'], capture_output=True, text=True, timeout=2, env=_c_locale_env())
                for line in res_a.stdout.splitlines():
                    pname = line.split()[0].strip() if line.strip() else ""
                    if pname and pname not in names:
                        names.append(pname)
                        statuses[pname] = "Available"
            except Exception:
                pass
        self.signals.printers_ready.emit(self.generation, names, default_name, statuses)

def query_cups_printer_raw(printer_name):
    """Query CUPS lpoptions -l, lpoptions -p, and readable /etc/cups/ppd/<printer>.ppd for 100% driver fidelity."""
    ppd_out, opts_out, ppd_file_text = "", "", ""
    if not printer_name or printer_name == "No Printers Found":
        return ppd_out, opts_out, ppd_file_text
    try:
        res = subprocess.run(['lpoptions', '-p', printer_name, '-l'], capture_output=True, text=True, timeout=3, env=_c_locale_env())
        ppd_out = res.stdout or ""
    except Exception:
        ppd_out = ""
    try:
        res2 = subprocess.run(['lpoptions', '-p', printer_name], capture_output=True, text=True, timeout=2, env=_c_locale_env())
        opts_out = res2.stdout or ""
    except Exception:
        opts_out = ""
    ppd_path = os.path.join("/etc/cups/ppd", f"{printer_name}.ppd")
    if os.path.isfile(ppd_path):
        try:
            with open(ppd_path, 'r', encoding='utf-8', errors='replace') as pf:
                ppd_file_text = pf.read(512 * 1024)
        except OSError:
            ppd_file_text = ""
    return ppd_out, opts_out, ppd_file_text

class PrinterPpdWorker(QRunnable):
    """Non-blocking CUPS PPD & options query for all open-source & proprietary printer drivers."""
    def __init__(self, generation, printer_name):
        super().__init__()
        self.signals = PrinterDiscoverySignals(); self.generation = generation; self.printer_name = printer_name
    def run(self):
        ppd_out, opts_out, ppd_file_text = query_cups_printer_raw(self.printer_name)
        self.signals.ppd_ready.emit(self.generation, self.printer_name, ppd_out, opts_out, ppd_file_text)


# ================= SECTION 6: INTERACTIVE CANVAS VIEW =================
class SmoothSlider(QSlider):
    """Slider that jumps directly to the clicked track position without Qt pageStep double-jump and supports seamless dragging."""
    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dragging_track = False

    def _value_from_pos(self, pos):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        sr = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderHandle, self)
        gr = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderGroove, self)
        if self.orientation() == Qt.Orientation.Horizontal:
            handle_w = max(1, sr.width())
            s_min = gr.x()
            s_max = max(s_min + 1, gr.right() - handle_w + 1)
            rel = max(0, min(s_max - s_min, pos.x() - s_min - handle_w // 2))
            return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), rel, max(1, s_max - s_min))
        handle_h = max(1, sr.height())
        s_min = gr.y()
        s_max = max(s_min + 1, gr.bottom() - handle_h + 1)
        rel = max(0, min(s_max - s_min, pos.y() - s_min - handle_h // 2))
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), rel, max(1, s_max - s_min), upsideDown=True)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            try:
                pos = event.position().toPoint()
                opt = QStyleOptionSlider()
                self.initStyleOption(opt)
                sr = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderHandle, self)
                if not sr.contains(pos):
                    self._dragging_track = True
                    self.setSliderDown(True)
                    val = self._value_from_pos(pos)
                    self.setSliderPosition(val)
                    self.setValue(val)
                    event.accept()
                    return
            except Exception:
                self._dragging_track = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging_track:
            if not (event.buttons() & Qt.MouseButton.LeftButton):
                self._dragging_track = False
                self.setSliderDown(False)
                return
            try:
                val = self._value_from_pos(event.position().toPoint())
                self.setSliderPosition(val)
                self.setValue(val)
                event.accept()
                return
            except Exception:
                pass
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging_track and event.button() == Qt.MouseButton.LeftButton:
            self._dragging_track = False
            self.setSliderDown(False)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class CanvasView(QGraphicsView):
    zoomChanged = pyqtSignal(int, bool)

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window; self.setAcceptDrops(True)
        configure_gpu_viewport(self)
        self.setRenderHint(QPainter.RenderHint.Antialiasing); self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor); self.setResizeAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setMouseTracking(True)
        
        self.user_zoomed = False; self._fit_scale = 1.0; self.drag_start_idx = None; self._is_panning_canvas = False
        self._is_dragging_swap = False; self._swap_src_idx = None; self._swap_src_item = None
        self._swap_ghost_item = None; self._swap_ghost_border = None; self._swap_orig_size = (0, 0)
        self._swap_target_item = None; self._swap_target_idx = None
        self._swap_ghost_scale = 0.86
        self._interact_timer = QTimer(self); self._interact_timer.setSingleShot(True); self._interact_timer.setInterval(260)
        self._interact_timer.timeout.connect(self._commit_interaction)
        self._preview_throttle_timer = QTimer(self); self._preview_throttle_timer.setSingleShot(True)
        self._preview_throttle_timer.setInterval(CONFIG.get("LIVE_PREVIEW_INTERVAL_MS", 25))
        self._preview_throttle_timer.timeout.connect(self._update_live_preview_now)
        self._last_preview_ts = 0.0
        self._interact_idx = None; self._interact_item = None; self._interact_pil = None
        self._drag_start_pos = None; self._is_crop_nudging = False; self._is_dragging_crop = False
        self._pending_crop_drag = False; self._pending_crop_idx = None; self._pending_crop_origin = None
        
        self._proxy_cache = OrderedDict()
        self._menu_pan_zoom_idx = None
        
        self._mode_banner = QLabel(self.viewport())
        self._mode_banner.setVisible(False)
        self._mode_banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._mode_banner.setStyleSheet(
            "background-color: rgba(15, 23, 42, 235); color: #38BDF8; "
            "border: 1.5px solid #38BDF8; border-radius: 6px; padding: 7px 14px; font-weight: bold;"
        )

    def cancel_interaction(self):
        self._interact_timer.stop()
        if hasattr(self, '_preview_throttle_timer'):
            self._preview_throttle_timer.stop()
        if getattr(self, '_is_dragging_swap', False) or getattr(self, '_swap_ghost_item', None) is not None:
            self._cancel_swap_drag()
        self.drag_start_idx = None
        self._is_crop_nudging = False
        self._is_dragging_crop = False
        self._pending_crop_drag = False
        self._pending_crop_idx = None
        self._interact_item = None
        self._interact_idx = None
        if self._menu_pan_zoom_idx is not None:
            self._menu_pan_zoom_idx = None
            self._mode_banner.setVisible(False)
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def _clear_swap_target_highlight(self):
        hl = getattr(self, '_swap_target_item', None)
        if hl is not None:
            try:
                sc = hl.scene()
                if sc is not None:
                    sc.removeItem(hl)
            except RuntimeError:
                pass
        self._swap_target_item = None
        self._swap_target_idx = None

    @staticmethod
    def _build_light_ghost_pixmap(pix):
        orig_w, orig_h = max(1, pix.width()), max(1, pix.height())
        if max(orig_w, orig_h) > 512:
            g_pix = pix.scaled(512, 512, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            if g_pix is not None and not g_pix.isNull() and g_pix.width() > 0:
                return g_pix, orig_w, orig_h
        return pix, orig_w, orig_h

    def refresh_swap_ghost_pixmap(self, pix):
        if not getattr(self, '_is_dragging_swap', False) or self._swap_ghost_item is None or pix is None or pix.isNull():
            return
        try:
            g_pix, orig_w, orig_h = self._build_light_ghost_pixmap(pix)
            self._swap_orig_size = (orig_w, orig_h)
            eff_scale = self._swap_ghost_scale * (float(orig_w) / float(max(1, g_pix.width())))
            self._swap_ghost_item.setPixmap(g_pix)
            self._swap_ghost_item.setScale(eff_scale)
            if self._swap_ghost_border is not None:
                self._swap_ghost_border.setRect(0, 0, g_pix.width(), g_pix.height())
        except RuntimeError:
            pass

    def _start_swap_drag(self, src_idx, curr_pos):
        sc = self.scene()
        if len(self.main_window.canvas_pixmap_items) < 2:
            return False
        src_item = self.main_window.canvas_pixmap_items.get(src_idx)
        if sc is None or src_item is None or not hasattr(src_item, 'pixmap'):
            return False
        try:
            pix = src_item.pixmap()
            if pix is None or pix.isNull():
                return False
            src_item.setOpacity(0.35)
        except RuntimeError:
            return False

        g_pix, orig_w, orig_h = self._build_light_ghost_pixmap(pix)
        eff_scale = self._swap_ghost_scale * (float(orig_w) / float(max(1, g_pix.width())))
        ghost = QGraphicsPixmapItem(g_pix)
        ghost.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        ghost.setScale(eff_scale)
        ghost.setOpacity(0.84)
        ghost.setZValue(1500)
        ghost.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        ghost.setData(0, None)

        pal = self.main_window._get_active_palette()
        accent_col = QColor(pal['dark']['highlight'] if self.main_window.is_dark_mode else pal['light']['highlight'])
        border = QGraphicsRectItem(0, 0, g_pix.width(), g_pix.height(), ghost)
        b_pen = QPen(accent_col, 1.8)
        b_pen.setCosmetic(True)
        b_pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        border.setPen(b_pen)
        border.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        border.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

        sc.addItem(ghost)
        self._is_dragging_swap = True
        self._swap_src_idx = src_idx
        self._swap_src_item = src_item
        self._swap_ghost_item = ghost
        self._swap_ghost_border = border
        self._swap_orig_size = (orig_w, orig_h)
        self._swap_target_idx = None
        self.drag_start_idx = None
        self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        self._update_swap_drag(curr_pos)
        return True

    def _update_swap_drag(self, curr_pos):
        if not getattr(self, '_is_dragging_swap', False) or self._swap_ghost_item is None:
            return
        try:
            scene_pt = self.mapToScene(curr_pos)
            br = self._swap_ghost_item.boundingRect()
            g_scale = self._swap_ghost_item.scale()
            gw = br.width() * g_scale
            gh = br.height() * g_scale
            self._swap_ghost_item.setPos(scene_pt.x() - gw * 0.5, scene_pt.y() - gh * 0.5)
        except RuntimeError:
            self._cancel_swap_drag()
            return

        dst_item = self._pixmap_item_at(curr_pos)
        dst_idx = dst_item.data(0) if dst_item is not None else None
        arr_len = len(self.main_window.selected_images_for_print)
        valid_dst = (dst_idx is not None and dst_idx != self._swap_src_idx and 0 <= dst_idx < arr_len)
        new_target = dst_idx if valid_dst else None

        if new_target != self._swap_target_idx:
            self._clear_swap_target_highlight()
            if valid_dst and dst_item is not None and self.scene() is not None:
                try:
                    rect = dst_item.boundingRect()
                    pos = dst_item.pos()
                    pal = self.main_window._get_active_palette()
                    accent_col = QColor(pal['dark']['highlight'] if self.main_window.is_dark_mode else pal['light']['highlight'])
                    fill_col = QColor(accent_col)
                    fill_col.setAlpha(38)
                    hl = QGraphicsRectItem(pos.x(), pos.y(), rect.width(), rect.height())
                    pen = QPen(accent_col, 2.6)
                    pen.setCosmetic(True)
                    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
                    hl.setPen(pen)
                    hl.setBrush(QBrush(fill_col))
                    hl.setZValue(1200)
                    hl.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                    hl.setData(0, None)
                    self.scene().addItem(hl)
                    self._swap_target_item = hl
                    self._swap_target_idx = dst_idx
                except RuntimeError:
                    self._clear_swap_target_highlight()

    def _cancel_swap_drag(self):
        ghost = getattr(self, '_swap_ghost_item', None)
        if ghost is not None:
            try:
                sc = ghost.scene()
                if sc is not None:
                    sc.removeItem(ghost)
            except RuntimeError:
                pass
        self._swap_ghost_item = None
        self._swap_ghost_border = None
        self._swap_orig_size = (0, 0)
        self._clear_swap_target_highlight()
        src_item = getattr(self, '_swap_src_item', None)
        if src_item is not None:
            try:
                src_item.setOpacity(1.0)
            except RuntimeError:
                pass
        self._swap_src_item = None
        self._swap_src_idx = None
        self._is_dragging_swap = False
        self.drag_start_idx = None
        self.viewport().setCursor(
            Qt.CursorShape.OpenHandCursor if self._menu_pan_zoom_idx is not None else Qt.CursorShape.ArrowCursor
        )

    def _finish_swap_drag(self, curr_pos):
        if not getattr(self, '_is_dragging_swap', False):
            return
        self._update_swap_drag(curr_pos)
        src_idx = self._swap_src_idx
        dst_idx = self._swap_target_idx
        self._cancel_swap_drag()
        arr = self.main_window.selected_images_for_print
        if src_idx is not None and dst_idx is not None and dst_idx != src_idx and 0 <= src_idx < len(arr) and 0 <= dst_idx < len(arr):
            arr[src_idx], arr[dst_idx] = arr[dst_idx], arr[src_idx]
            self.main_window._rendered_preview_pixmaps.pop(src_idx, None)
            self.main_window._rendered_preview_pixmaps.pop(dst_idx, None)
            self.main_window.selected_canvas_indices = [dst_idx]
            self.main_window.active_canvas_index = dst_idx
            self.main_window.save_history_state()
            self.main_window.update_canvas(reset_zoom=False)
            self.main_window.update_selected_label(sync_strip=False)

    def clear_proxy_cache(self):
        self.cancel_interaction()
        while self._proxy_cache:
            _, im = self._proxy_cache.popitem(last=False)
            try: im.close()
            except Exception: pass
        self._interact_pil = None

    def _reposition_banner(self):
        if self._mode_banner.isVisible():
            self._mode_banner.adjustSize()
            x = max(12, (self.viewport().width() - self._mode_banner.width()) // 2)
            self._mode_banner.move(x, 12)

    def activate_menu_pan_zoom(self, idx, initial_zoom_step=1.0):
        if idx is None or idx < 0 or idx >= len(self.main_window.selected_images_for_print): return
        self.main_window.set_canvas_selection([idx], primary=idx, jump_to_sheet=True)
        self._menu_pan_zoom_idx = idx
        
        img_data = self.main_window.selected_images_for_print[idx]
        if not is_doc_file(img_data['path']):
            if self._ensure_fast_preview_loaded(idx):
                if initial_zoom_step != 1.0:
                    if not img_data.get('fit_mode', self.main_window.combo_fit_mode.currentText()).startswith("Fill"):
                        img_data['fit_mode'] = "Fill Slot (Crop Edges)"
                    img_data['zoom'] = round(max(1.0, min(10.0, img_data.get('zoom', 1.0) * initial_zoom_step)), 4)
                    self._is_crop_nudging = True
                    self._update_live_preview()
                    self._interact_timer.start(260)
        
        self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        self._mode_banner.setText("Pan & Zoom Active  |  Drag to Pan  |  Scroll to Zoom  |  Click Outside or Press Esc to Finish")
        self._mode_banner.setVisible(True)
        self._reposition_banner()

    def _deactivate_menu_pan_zoom(self):
        if self._menu_pan_zoom_idx is not None:
            self._menu_pan_zoom_idx = None
            self._is_dragging_crop = False
            self._mode_banner.setVisible(False)
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            self._commit_interaction()

    def get_zoom_percent(self):
        fit_s = max(0.01, float(getattr(self, '_fit_scale', 1.0)))
        curr = max(0.01, float(self.transform().m11()))
        return max(25, min(400, int(round((curr / fit_s) * 100.0))))

    def fit_canvas(self):
        if not self.scene() or self.scene().sceneRect().width() <= 0:
            return
        self.user_zoomed = False
        self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._fit_scale = max(0.01, float(self.transform().m11()))
        self.zoomChanged.emit(100, False)

    def set_zoom_percent(self, pct):
        if not self.scene() or self.scene().sceneRect().width() <= 0:
            return
        pct = max(25, min(400, int(round(pct))))
        if pct == 100 and not self.user_zoomed:
            self.fit_canvas()
            return
        fit_s = max(0.01, float(getattr(self, '_fit_scale', 0.0)))
        if fit_s <= 0.01:
            self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self._fit_scale = max(0.01, float(self.transform().m11()))
            fit_s = self._fit_scale
        target_scale = max(0.08, min(8.0, fit_s * (pct / 100.0)))
        curr = max(0.01, float(self.transform().m11()))
        factor = target_scale / curr
        if abs(factor - 1.0) > 1e-4:
            center_pt = self.viewport().rect().center()
            old_pos = self.mapToScene(center_pt)
            self.scale(factor, factor)
            new_pos = self.mapToScene(center_pt)
            self.translate((new_pos - old_pos).x(), (new_pos - old_pos).y())
        self.user_zoomed = (pct != 100)
        self.zoomChanged.emit(self.get_zoom_percent(), self.user_zoomed)

    def zoom_by(self, factor, anchor_pos=None):
        fit_s = max(0.01, float(getattr(self, '_fit_scale', 1.0)))
        curr_scale = max(0.01, float(self.transform().m11()))
        target_scale = curr_scale * factor
        min_s = max(0.06, fit_s * 0.25)
        max_s = min(8.0, max(fit_s * 4.0, 2.0))
        if target_scale < min_s or target_scale > max_s:
            return
        self.user_zoomed = True
        if anchor_pos is not None:
            old_pos = self.mapToScene(anchor_pos)
            self.scale(factor, factor)
            new_pos = self.mapToScene(anchor_pos)
            self.translate((new_pos - old_pos).x(), (new_pos - old_pos).y())
        else:
            center_pt = self.viewport().rect().center()
            old_pos = self.mapToScene(center_pt)
            self.scale(factor, factor)
            new_pos = self.mapToScene(center_pt)
            self.translate((new_pos - old_pos).x(), (new_pos - old_pos).y())
        self.zoomChanged.emit(self.get_zoom_percent(), True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_banner()
        if not self.user_zoomed and self.scene() and self.scene().sceneRect().width() > 0:
            self.fit_canvas()

    def leaveEvent(self, event):
        self._pending_crop_drag = False
        self._pending_crop_idx = None
        held = QApplication.mouseButtons()
        if getattr(self, '_is_dragging_swap', False) and not (held & Qt.MouseButton.LeftButton):
            self._cancel_swap_drag()
        if not (held & Qt.MouseButton.LeftButton):
            self.drag_start_idx = None
        if getattr(self, '_is_panning_canvas', False) and not (held & (Qt.MouseButton.LeftButton | Qt.MouseButton.MiddleButton)):
            self._is_panning_canvas = False
            self.viewport().setCursor(
                Qt.CursorShape.OpenHandCursor if self._menu_pan_zoom_idx is not None else Qt.CursorShape.ArrowCursor
            )
        if getattr(self, '_is_dragging_crop', False):
            self._is_dragging_crop = False
            self.viewport().setCursor(
                Qt.CursorShape.OpenHandCursor if self._menu_pan_zoom_idx is not None else Qt.CursorShape.ArrowCursor
            )
            self._commit_interaction()
        super().leaveEvent(event)

    def _ensure_fast_preview_loaded(self, idx, search_pos=None):
        pixmap_item = self.main_window.canvas_pixmap_items.get(idx)
        if not pixmap_item or not hasattr(pixmap_item, 'setPixmap'):
            if search_pos:
                for it in self.items(search_pos):
                    if hasattr(it, 'setPixmap') and it.data(0) is not None:
                        pixmap_item = it; idx = it.data(0); break
        if not pixmap_item: return False
            
        self._interact_idx = idx; self._interact_item = pixmap_item
        if self.main_window.active_canvas_index != idx:
            self.main_window.set_canvas_selection([idx], primary=idx, jump_to_sheet=False)

        try:
            img_data = self.main_window.selected_images_for_print[idx]
            path = img_data['path']
            if is_doc_file(path): return False
            try: mtime = os.path.getmtime(path)
            except OSError: mtime = 0
            pkey = (path, mtime)
            if pkey in self._proxy_cache:
                self._proxy_cache.move_to_end(pkey)
                self._interact_pil = self._proxy_cache[pkey]
                return True

            with Image.open(path) as raw_src:
                ex = ImageOps.exif_transpose(raw_src)
                src_pil = ex.convert("RGBA")
                if ex is not raw_src:
                    ex.close()
            max_dim = max(src_pil.width, src_pil.height)
            if max_dim > 1400:
                scale = 1400.0 / max_dim
                resized = src_pil.resize((max(10, int(src_pil.width * scale)), max(10, int(src_pil.height * scale))), Image.Resampling.BILINEAR)
                src_pil.close()
                src_pil = resized
            if len(self._proxy_cache) >= CONFIG.get("PROXY_CACHE_LIMIT", 12):
                _, old_im = self._proxy_cache.popitem(last=False)
                try: old_im.close()
                except Exception: pass
            self._proxy_cache[pkey] = src_pil
            self._interact_pil = src_pil
            return True
        except Exception:
            self._interact_pil = None; self._interact_item = None; self._interact_idx = None; return False

    def _update_live_preview(self):
        interval_sec = CONFIG.get("LIVE_PREVIEW_INTERVAL_MS", 25) / 1000.0
        now = time.monotonic()
        if (now - getattr(self, '_last_preview_ts', 0.0)) < interval_sec:
            if hasattr(self, '_preview_throttle_timer') and not self._preview_throttle_timer.isActive():
                self._preview_throttle_timer.start()
            return
        self._update_live_preview_now()

    def _update_live_preview_now(self):
        self._last_preview_ts = time.monotonic()
        if not (getattr(self, '_is_crop_nudging', False) and self._interact_item): return
        if self._interact_idx is None or self._interact_idx < 0 or self._interact_idx >= len(self.main_window.selected_images_for_print): return
        
        self.main_window._render_generation += 1
        
        img_data = self.main_window.selected_images_for_print[self._interact_idx]
        cx, cy, zoom_scale = img_data.get('crop_x', 0.5), img_data.get('crop_y', 0.5), img_data.get('zoom', 1.0)
        
        try: tw, th = max(10, int(self._interact_item.boundingRect().width())), max(10, int(self._interact_item.boundingRect().height()))
        except RuntimeError:
            self.cancel_interaction()
            return

        color_mode_str = self.main_window.combo_color.currentData()
        is_monochrome = (color_mode_str == "mono"); is_cmyk = (color_mode_str == "cmyk")

        if getattr(self, '_interact_pil', None) is not None:
            try:
                pw, ph, scale_up = tw, th, 1.0
                if max(pw, ph) > 760:
                    scale_up = 760.0 / max(pw, ph); pw = max(10, int(pw * scale_up)); ph = max(10, int(ph * scale_up))
                sw, sh = self._interact_pil.width, self._interact_pil.height
                
                global_fit = self.main_window.combo_fit_mode.currentText()
                item_fit_mode = img_data.get('fit_mode', global_fit)
                fit_mode = "Fit" if (is_doc_file(img_data['path']) and item_fit_mode.startswith("Fill") and not img_data.get('custom_fit_mode', False) and cx == 0.5 and cy == 0.5 and zoom_scale == 1.0) else item_fit_mode
                is_fill = fit_mode.startswith("Fill")

                b_fit = min(pw / sw, ph / sh); b_fill = max(pw / sw, ph / sh)
                S = (b_fill * zoom_scale) if is_fill else (b_fit * zoom_scale)
                
                cw, ch = max(1.0, pw / S), max(1.0, ph / S)
                if cw <= sw:
                    l = max(0.0, min(sw - cw, (sw - cw) * cx))
                    r = min(float(sw), l + cw)
                else:
                    l, r = 0.0, float(sw)
                if ch <= sh:
                    t = max(0.0, min(sh - ch, (sh - ch) * cy))
                    b = min(float(sh), t + ch)
                else:
                    t, b = 0.0, float(sh)
                ix1, iy1 = int(l), int(t)
                ix2, iy2 = max(ix1 + 1, int(round(r))), max(iy1 + 1, int(round(b)))
                crp = self._interact_pil.crop((ix1, iy1, min(sw, ix2), min(sh, iy2)))
                try:
                    if is_fill or fit_mode.startswith("Stretch"): crp = _swap_pil(crp, crp.resize((pw, ph), Image.Resampling.BILINEAR))
                    else: crp = _swap_pil(crp, ImageOps.pad(crp, (pw, ph), method=Image.Resampling.BILINEAR, color=(255, 255, 255, 0)))
                    
                    if crp.mode != 'RGBA': crp = _swap_pil(crp, crp.convert('RGBA'))
                    alpha = crp.split()[3]
                    crp_rgb = crp.convert('RGB')
                    try:
                        if img_data.get('gray', False) or is_monochrome:
                            gs = ImageOps.grayscale(crp_rgb); crp_rgb = _swap_pil(crp_rgb, gs.convert("RGB")); gs.close()
                        elif img_data.get('sepia', False):
                            gs = ImageOps.grayscale(crp_rgb); col = ImageOps.colorize(gs, black="#251304", white="#F3E8D0"); gs.close()
                            crp_rgb = _swap_pil(crp_rgb, col.convert("RGB")); col.close()
                        
                        br, ct, sa = img_data.get('b', 1.0), img_data.get('c', 1.0), img_data.get('s', 1.0)
                        if br != 1.0: crp_rgb = _swap_pil(crp_rgb, ImageEnhance.Brightness(crp_rgb).enhance(br))
                        if ct != 1.0: crp_rgb = _swap_pil(crp_rgb, ImageEnhance.Contrast(crp_rgb).enhance(ct))
                        if sa != 1.0 and not (is_monochrome or img_data.get('gray', False)):
                            crp_rgb = _swap_pil(crp_rgb, ImageEnhance.Color(crp_rgb).enhance(sa))
                        
                        if is_cmyk:
                            cmyk = crp_rgb.convert('CMYK'); crp_rgb = _swap_pil(crp_rgb, cmyk.convert('RGB')); cmyk.close()
                        crp = _swap_pil(crp, crp_rgb.convert("RGBA")); crp.putalpha(alpha)
                    finally:
                        crp_rgb.close(); alpha.close()
                    
                    raw_rgba = crp.tobytes("raw", "RGBA")
                    pix = QPixmap.fromImage(QImage(raw_rgba, crp.width, crp.height, crp.width * 4, QImage.Format.Format_RGBA8888).copy())
                finally:
                    crp.close()
                if scale_up != 1.0: pix = pix.scaled(tw, th, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if hasattr(self._interact_item, 'setPixmap'): self._interact_item.setPixmap(pix)
                self.main_window._store_preview_thumb_pixmap(self._interact_idx, pix)
                self.main_window.refresh_placed_preview_item(self._interact_idx)
                self.main_window.update_selected_label()
            except Exception as e: log_event(f"Live preview error: {e}")

    def _commit_interaction(self):
        if getattr(self, '_is_dragging_crop', False): return
        idx = self._interact_idx
        self._is_crop_nudging = False
        self._interact_item = None
        self._interact_idx = None
        if idx is not None and idx < len(self.main_window.selected_images_for_print):
            self.main_window.save_history_state()
            self.main_window.update_single_canvas_item(idx)

    def _apply_in_cell_zoom(self, idx, angle_delta_y, view_pos=None):
        """Smooth, monotonic zoom-to-cursor inside the selected cell without flashing."""
        if idx is None or idx >= len(self.main_window.selected_images_for_print): return False
        if not self._ensure_fast_preview_loaded(idx): return False
        img_data = self.main_window.selected_images_for_print[idx]
        if is_doc_file(img_data['path']): return True
        
        try:
            pixmap_item = self.main_window.canvas_pixmap_items.get(idx)
            if not pixmap_item: return True
            tw, th = max(10.0, pixmap_item.boundingRect().width()), max(10.0, pixmap_item.boundingRect().height())
        except RuntimeError: return True
            
        sw, sh = float(self._interact_pil.width), float(self._interact_pil.height)
        b_fit = min(tw / sw, th / sh); b_fill = max(tw / sw, th / sh)
        t_zoom = b_fill / b_fit if b_fit > 0 else 1.0
        
        old_zoom = img_data.get('zoom', 1.0)
        fit_mode = img_data.get('fit_mode', self.main_window.combo_fit_mode.currentText())
        
        if fit_mode.startswith("Stretch"):
            if angle_delta_y > 0:
                img_data['fit_mode'] = "Fill Slot (Crop Edges)"
                fit_mode = "Fill Slot (Crop Edges)"
                old_zoom = 1.0
            else:
                return True
        
        sens = CONFIG.get("IN_CELL_ZOOM_SENSITIVITY", 0.0014)
        factor = (1.0 + sens * 120.0) ** (float(angle_delta_y) / 120.0)
        new_zoom = old_zoom * factor
        
        if fit_mode.startswith("Fit"):
            new_zoom = max(1.0, new_zoom)
            if new_zoom >= t_zoom:
                img_data['fit_mode'] = "Fill Slot (Crop Edges)"
                new_zoom = max(1.0, new_zoom / t_zoom)
        elif fit_mode.startswith("Fill"):
            if new_zoom < 1.0:
                img_data['fit_mode'] = "Fit Entire Image"
                new_zoom = max(1.0, new_zoom * t_zoom)
            else:
                new_zoom = min(10.0, new_zoom)

        new_zoom = round(new_zoom, 4)
        if new_zoom != old_zoom:
            if view_pos is not None:
                try:
                    scene_pt = self.mapToScene(view_pos)
                    rect = pixmap_item.sceneBoundingRect()
                    if rect.contains(scene_pt) and rect.width() > 0 and rect.height() > 0:
                        rel_x = (scene_pt.x() - rect.left()) / rect.width()
                        rel_y = (scene_pt.y() - rect.top()) / rect.height()
                        cx = img_data.get('crop_x', 0.5)
                        cy = img_data.get('crop_y', 0.5)
                        ratio = 1.0 - (old_zoom / new_zoom) if new_zoom > 0 else 0.0
                        img_data['crop_x'] = round(max(0.0, min(1.0, cx + (rel_x - 0.5) * ratio * 0.6)), 4)
                        img_data['crop_y'] = round(max(0.0, min(1.0, cy + (rel_y - 0.5) * ratio * 0.6)), 4)
                except Exception:
                    pass

            img_data['zoom'] = new_zoom
            self._is_crop_nudging = True
            self._update_live_preview()
            self._interact_timer.start(260)
        return True

    def _pixmap_item_at(self, pos):
        """Return topmost placed media QGraphicsPixmapItem at viewport pos, ignoring borders, crop marks & highlight overlays."""
        for it in self.items(pos):
            if isinstance(it, QGraphicsPixmapItem) and it.data(0) is not None:
                return it
        return None

    def wheelEvent(self, event):
        mods = event.modifiers()
        pos = event.position().toPoint()
        dy = event.angleDelta().y()
        
        if (mods & Qt.KeyboardModifier.ControlModifier) and not (mods & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier)):
            if dy == 0: return event.accept()
            zoom_factor = CONFIG["ZOOM_STEP"] ** (float(dy) / 120.0)
            self.zoom_by(zoom_factor, pos)
            if getattr(self, '_is_dragging_swap', False):
                self._update_swap_drag(pos)
            return event.accept()

        if getattr(self, '_is_dragging_swap', False):
            return event.accept()

        if self._menu_pan_zoom_idx is not None:
            if self.viewport().rect().contains(pos) and dy != 0:
                self._apply_in_cell_zoom(self._menu_pan_zoom_idx, dy, pos)
            return event.accept()
            
        if (mods & Qt.KeyboardModifier.ShiftModifier) or (mods & Qt.KeyboardModifier.AltModifier):
            if not self.viewport().rect().contains(pos) or dy == 0:
                return event.accept()
            selected_idx = self.main_window.active_canvas_index
            if selected_idx is not None:
                self._apply_in_cell_zoom(selected_idx, dy, pos)
                return event.accept()
            else:
                item = self._pixmap_item_at(pos)
                idx = item.data(0) if item is not None else None
                if idx is not None:
                    self._apply_in_cell_zoom(idx, dy, pos)
                return event.accept()

        super().wheelEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and getattr(self, '_is_dragging_swap', False):
            self._cancel_swap_drag()
            return event.accept()
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._menu_pan_zoom_idx is not None:
            self._deactivate_menu_pan_zoom()
            return event.accept()
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if getattr(self, '_is_dragging_swap', False):
            self._cancel_swap_drag()
            return event.accept()
        pos = event.position().toPoint(); item = self._pixmap_item_at(pos)
        items_list = self.main_window.selected_images_for_print
        clicked_idx = item.data(0) if item is not None else None
        clicking_photo = (clicked_idx is not None and 0 <= clicked_idx < len(items_list))
        if not clicking_photo:
            clicked_idx = None
        else:
            self.setFocus()

        if self._menu_pan_zoom_idx is not None:
            idx = self._menu_pan_zoom_idx
            if event.button() == Qt.MouseButton.LeftButton and clicked_idx == idx and 0 <= idx < len(items_list):
                img_data = items_list[idx]
                if is_doc_file(img_data['path']):
                    self._deactivate_menu_pan_zoom()
                    return event.accept()
                self._pending_crop_drag = True
                self._pending_crop_idx = idx
                self._pending_crop_origin = pos
                self._drag_start_pos = pos
                self.drag_start_idx = None
                return event.accept()
            else:
                self._deactivate_menu_pan_zoom()

        if clicking_photo and hasattr(self.main_window, 'gallery'):
            self.main_window.gallery.blockSignals(True)
            self.main_window.gallery.clearSelection()
            self.main_window.gallery.blockSignals(False)

        if event.button() == Qt.MouseButton.LeftButton and clicking_photo:
            mods = event.modifiers()
            if (mods & Qt.KeyboardModifier.ControlModifier) and not (mods & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier)):
                cur = set(self.main_window.get_effective_selected_indices())
                if clicked_idx in cur:
                    cur.remove(clicked_idx)
                    new_primary = max(cur) if cur else None
                else:
                    cur.add(clicked_idx)
                    new_primary = clicked_idx
                self.drag_start_idx = None
                self.main_window.set_canvas_selection(sorted(cur), primary=new_primary, jump_to_sheet=False)
                return event.accept()
            if (mods & Qt.KeyboardModifier.ShiftModifier) or (mods & Qt.KeyboardModifier.AltModifier):
                selected_idx = self.main_window.active_canvas_index
                if selected_idx is not None and clicked_idx != selected_idx:
                    self.main_window.set_canvas_selection([clicked_idx], primary=clicked_idx, jump_to_sheet=False)
                    return event.accept()
                target_idx = selected_idx if (selected_idx is not None and 0 <= selected_idx < len(items_list)) else clicked_idx
                if target_idx is None or not (0 <= target_idx < len(items_list)):
                    return event.accept()
                    
                img_data = items_list[target_idx]
                if is_doc_file(img_data['path']):
                    self.main_window.set_canvas_selection([target_idx], primary=target_idx, jump_to_sheet=False)
                    return event.accept()
                self._pending_crop_drag = True
                self._pending_crop_idx = target_idx
                self._pending_crop_origin = pos
                self._drag_start_pos = pos
                self.drag_start_idx = None
                return event.accept()

            self.drag_start_pos = pos; self.drag_start_idx = clicked_idx
            self.main_window.set_canvas_selection([clicked_idx], primary=clicked_idx, jump_to_sheet=False)
        elif event.button() == Qt.MouseButton.MiddleButton or (event.button() == Qt.MouseButton.LeftButton and not clicking_photo):
            self._is_panning_canvas = True; self._pan_start_pos = event.pos(); self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag_start_idx = None; self.main_window.set_canvas_selection([], primary=None, jump_to_sheet=False)
            return event.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        curr_pos = event.position().toPoint()

        if getattr(self, '_pending_crop_drag', False) and (event.buttons() & Qt.MouseButton.LeftButton):
            if (curr_pos - self._pending_crop_origin).manhattanLength() >= 3:
                p_idx = self._pending_crop_idx
                self._pending_crop_drag = False
                self._pending_crop_idx = None
                if p_idx is not None and 0 <= p_idx < len(self.main_window.selected_images_for_print):
                    img_data = self.main_window.selected_images_for_print[p_idx]
                    if not img_data.get('fit_mode', self.main_window.combo_fit_mode.currentText()).startswith("Fill"):
                        img_data['fit_mode'] = "Fill Slot (Crop Edges)"
                    if self._ensure_fast_preview_loaded(p_idx, self._pending_crop_origin):
                        self._is_crop_nudging = True; self._is_dragging_crop = True
                        self._drag_start_pos = self._pending_crop_origin
                        self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                        self._interact_timer.stop()

        if getattr(self, '_is_dragging_crop', False) and self._interact_item:
            if not self.viewport().rect().contains(curr_pos):
                self._is_dragging_crop = False
                self.viewport().setCursor(
                    Qt.CursorShape.OpenHandCursor if self._menu_pan_zoom_idx is not None else Qt.CursorShape.ArrowCursor
                )
                self._commit_interaction()
                return event.accept()

            delta = curr_pos - self._drag_start_pos; self._drag_start_pos = curr_pos
            if self._interact_idx is not None and self._interact_idx < len(self.main_window.selected_images_for_print) and self._interact_pil is not None:
                img_data = self.main_window.selected_images_for_print[self._interact_idx]
                curr_cx, curr_cy, zoom_scale = img_data.get('crop_x', 0.5), img_data.get('crop_y', 0.5), img_data.get('zoom', 1.0)
                
                sw, sh = float(self._interact_pil.width), float(self._interact_pil.height)
                try: tw, th = max(10.0, self._interact_item.boundingRect().width()), max(10.0, self._interact_item.boundingRect().height())
                except RuntimeError:
                    self.cancel_interaction()
                    return event.accept()
                
                fit_mode = img_data.get('fit_mode', self.main_window.combo_fit_mode.currentText())
                S = (max(tw / sw, th / sh) if fit_mode.startswith("Fill") else min(tw / sw, th / sh)) * zoom_scale
                
                view_scale = max(0.05, self.transform().m11())
                cw, ch = tw / S, th / S
                slack_x = max(1.0, sw - cw)
                slack_y = max(1.0, sh - ch)
                
                sensitivity_x = min(0.025, 1.0 / (view_scale * S * slack_x))
                sensitivity_y = min(0.025, 1.0 / (view_scale * S * slack_y))
                
                img_data['crop_x'] = max(0.0, min(1.0, curr_cx - delta.x() * sensitivity_x))
                img_data['crop_y'] = max(0.0, min(1.0, curr_cy - delta.y() * sensitivity_y))
                self._update_live_preview()
            return event.accept()

        if self._menu_pan_zoom_idx is not None:
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)

        if getattr(self, '_is_panning_canvas', False):
            delta = event.pos() - self._pan_start_pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self._pan_start_pos = event.pos()
            return event.accept()
            
        if getattr(self, '_is_dragging_swap', False):
            if not (event.buttons() & Qt.MouseButton.LeftButton):
                self._cancel_swap_drag()
            else:
                self._update_swap_drag(curr_pos)
            return event.accept()

        if event.buttons() & Qt.MouseButton.LeftButton and not getattr(self, '_is_dragging_crop', False):
            if hasattr(self, 'drag_start_pos') and getattr(self, 'drag_start_idx', None) is not None:
                if (curr_pos - self.drag_start_pos).manhattanLength() > QApplication.startDragDistance():
                    if self._start_swap_drag(self.drag_start_idx, curr_pos):
                        return event.accept()
                    self.drag_start_idx = None
        super().mouseMoveEvent(event)
        
    def mouseReleaseEvent(self, event):
        if getattr(self, '_is_dragging_swap', False) and event.button() == Qt.MouseButton.LeftButton:
            self._finish_swap_drag(event.position().toPoint())
            return event.accept()
        if getattr(self, '_pending_crop_drag', False):
            self._pending_crop_drag = False
            self._pending_crop_idx = None
            return event.accept()
        if getattr(self, '_is_dragging_crop', False):
            self._is_dragging_crop = False
            if self._menu_pan_zoom_idx is not None:
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            self._commit_interaction(); return event.accept()
        if getattr(self, '_is_panning_canvas', False):
            self._is_panning_canvas = False; self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return event.accept()
        self.drag_start_idx = None; super().mouseReleaseEvent(event)

    def _has_supported_drop_urls(self, mime):
        if not mime.hasUrls():
            return False
        for u in mime.urls():
            lp = u.toLocalFile()
            if lp and os.path.isfile(lp) and lp.lower().endswith(ALL_VALID_EXTENSIONS):
                return True
        return False

    def dragEnterEvent(self, event):
        if event.source() == self.main_window.gallery or self._has_supported_drop_urls(event.mimeData()):
            event.acceptProposedAction()
        else: super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.source() == self.main_window.gallery or self._has_supported_drop_urls(event.mimeData()):
            event.acceptProposedAction()
        else: super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.source() == self.main_window.gallery:
            sel = self.main_window.gallery.selectedItems()
            item = sel[0] if sel else self.main_window.gallery.currentItem()
            if item: self.main_window.import_file_to_canvas(item.data(Qt.ItemDataRole.UserRole)); event.acceptProposedAction()
        elif event.mimeData().hasUrls():
            imported = False
            for u in event.mimeData().urls():
                lp = u.toLocalFile()
                if lp and os.path.isfile(lp) and lp.lower().endswith(ALL_VALID_EXTENSIONS):
                    self.main_window.import_file_to_canvas(lp)
                    imported = True
            if imported:
                event.acceptProposedAction()

    def contextMenuEvent(self, event):
        if getattr(self, '_is_dragging_swap', False):
            self._cancel_swap_drag()
            return
        item = self._pixmap_item_at(event.pos())
        if item is None:
            return
        idx = item.data(0)
        if idx is None or not (0 <= idx < len(self.main_window.selected_images_for_print)):
            return
        self.setFocus()
        cur_sel = self.main_window.get_effective_selected_indices()
        if idx in cur_sel and len(cur_sel) > 1:
            target_indices = cur_sel
            self.main_window.set_canvas_selection(cur_sel, primary=idx, jump_to_sheet=False)
        else:
            target_indices = [idx]
            self.main_window.set_canvas_selection([idx], primary=idx, jump_to_sheet=False)
        self.main_window.open_items_context_menu(target_indices, event.globalPos())


class PlacedPreviewListWidget(QListWidget):
    """Visual 1-to-2 row placed-items preview tray: drag thumbnails to reorder, blank-drag or Shift+Drag to multi-select, right-click to edit."""
    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.setObjectName("PlacedPreviewList")
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(False)
        self.setSpacing(4)
        self.setContentsMargins(0, 0, 0, 0)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._rubber_band = None
        self._drop_indicator = None
        self._press_pos = None
        self._press_hit_idx = None
        self._interaction_mode = None  # "reorder" | "marquee" | "ctrl_toggle" | None
        self._marquee_active = False
        self._marquee_ctrl = False
        self._marquee_shift = False
        self._marquee_base = set()
        self._reorder_active = False
        self._reorder_drag_indices = []
        self._reorder_target_pos = None
        self._apply_row_mode(1)

    def _apply_row_mode(self, rows, card_size=76):
        rows = 2 if int(rows) >= 2 else 1
        self._rows = rows
        self._card_size = max(50, min(176, int(card_size)))
        icon_dim = max(44, self._card_size - 4)
        sb_extra = max(14, int(round(18 * CONFIG.get("UI_SCALE", 1.0))))
        self.setGridSize(QSize(self._card_size + 4, self._card_size + 4))
        self.setIconSize(QSize(icon_dim, icon_dim))
        if rows == 1:
            self.setWrapping(False)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFixedHeight(self._card_size + sb_extra + 4)
        else:
            self.setWrapping(True)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.setFixedHeight((self._card_size + 6) * 2 + 10)

    def selectAll(self):
        self.main_window.select_all_canvas_items()

    def _indices_in_rect(self, rect):
        hits = set()
        for row in range(self.count()):
            it = self.item(row)
            if it is None or it.isHidden():
                continue
            item_rect = self.visualItemRect(it)
            if item_rect.isValid() and rect.intersects(item_rect):
                idx = it.data(Qt.ItemDataRole.UserRole)
                if idx is not None:
                    hits.add(int(idx))
        return hits

    def _apply_marquee_selection(self, sel_set, primary=None):
        ordered = sorted(sel_set)
        self.main_window.set_canvas_selection(ordered, primary=primary, jump_to_sheet=False)

    def _hide_drop_indicator(self):
        if self._drop_indicator is not None:
            self._drop_indicator.hide()

    def _show_drop_indicator(self, x, y, h):
        if self._drop_indicator is None:
            self._drop_indicator = QFrame(self.viewport())
            self._drop_indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        pal = self.main_window._get_active_palette()
        col = pal["dark"]["highlight"] if self.main_window.is_dark_mode else pal["light"]["highlight"]
        self._drop_indicator.setStyleSheet(f"background-color: {col}; border-radius: 2px;")
        bar_w = max(3, int(round(3.5 * CONFIG.get("UI_SCALE", 1.0))))
        self._drop_indicator.setGeometry(QRect(max(0, int(x) - bar_w // 2), max(2, int(y)), bar_w, max(16, int(h))))
        self._drop_indicator.show()
        self._drop_indicator.raise_()

    def _compute_drop_target(self, pos, drag_indices):
        """Return (insert_pos, indicator_x, indicator_y, indicator_h) for dragging thumbnails to a new slot."""
        cnt = self.count()
        if cnt <= 0 or not drag_indices:
            return None, None, None, None
        drag_set = set(drag_indices)
        min_d, max_d = min(drag_set), max(drag_set)
        hit = self.itemAt(pos)
        if hit is not None:
            dst_idx = hit.data(Qt.ItemDataRole.UserRole)
            if dst_idx is None:
                return None, None, None, None
            dst_idx = int(dst_idx)
            if dst_idx in drag_set:
                return None, None, None, None
            r = self.visualItemRect(hit)
            if max_d < dst_idx:
                return dst_idx + 1, r.right() + 1, r.top() + 2, r.height() - 4
            if min_d > dst_idx:
                return dst_idx, r.left() - 1, r.top() + 2, r.height() - 4
            mid_x = (r.left() + r.right()) // 2
            if pos.x() <= mid_x:
                return dst_idx, r.left() - 1, r.top() + 2, r.height() - 4
            return dst_idx + 1, r.right() + 1, r.top() + 2, r.height() - 4

        # Cursor is in blank gap or past first/last card: snap to nearest slot edge
        best_idx = None
        best_dist = 10**9
        best_rect = None
        for row in range(cnt):
            it = self.item(row)
            if it is None or it.isHidden():
                continue
            r = self.visualItemRect(it)
            if not r.isValid():
                continue
            cx = (r.left() + r.right()) // 2
            cy = (r.top() + r.bottom()) // 2
            dist = abs(pos.x() - cx) + abs(pos.y() - cy) * 2
            if dist < best_dist:
                best_dist = dist
                best_idx = int(it.data(Qt.ItemDataRole.UserRole))
                best_rect = r
        if best_idx is None or best_rect is None:
            return None, None, None, None
        mid_x = (best_rect.left() + best_rect.right()) // 2
        if pos.x() < mid_x:
            return best_idx, best_rect.left() - 1, best_rect.top() + 2, best_rect.height() - 4
        return best_idx + 1, best_rect.right() + 1, best_rect.top() + 2, best_rect.height() - 4

    def wheelEvent(self, event):
        # Never invoke canvas Pan/Zoom on the top preview tray; keep wheel purely for scrolling the strip.
        dy = event.angleDelta().y()
        dx = event.angleDelta().x()
        if self._rows == 1:
            sb = self.horizontalScrollBar()
            step = dy if dy != 0 else dx
            if sb is not None and step != 0:
                sb.setValue(sb.value() - int(round(step * 0.6)))
            return event.accept()
        super().wheelEvent(event)

    def mousePressEvent(self, event):
        if hasattr(self.main_window, 'view'):
            self.main_window.view.cancel_interaction()
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            mods = event.modifiers()
            is_ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
            is_shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
            hit_item = self.itemAt(pos)
            hit_idx = int(hit_item.data(Qt.ItemDataRole.UserRole)) if (hit_item is not None and hit_item.data(Qt.ItemDataRole.UserRole) is not None) else None

            self._press_pos = pos
            self._press_hit_idx = hit_idx
            self._marquee_active = False
            self._reorder_active = False
            self._reorder_target_pos = None
            self._marquee_ctrl = is_ctrl
            self._marquee_shift = is_shift
            self._marquee_base = set(self.main_window.get_effective_selected_indices())
            self._hide_drop_indicator()
            self.setFocus()

            if hit_idx is None:
                # Dragging from blank space inside top panel -> marquee multi-select
                self._interaction_mode = "marquee"
                if not is_ctrl and not is_shift:
                    self.main_window.set_canvas_selection([], primary=None, jump_to_sheet=False)
                return event.accept()

            if is_shift:
                # Shift + Drag on thumbnails -> marquee multi-select; Shift + Click -> contiguous range select
                self._interaction_mode = "marquee"
                return event.accept()

            if is_ctrl:
                # Ctrl + Click toggles this item in/out of multi-selection
                self._interaction_mode = "ctrl_toggle"
                cur = set(self._marquee_base)
                if hit_idx in cur:
                    cur.remove(hit_idx)
                    prim = max(cur) if cur else None
                else:
                    cur.add(hit_idx)
                    prim = hit_idx
                self.main_window.set_canvas_selection(sorted(cur), primary=prim, jump_to_sheet=False)
                return event.accept()

            # Plain left-press on a thumbnail -> click selects, drag reorders!
            self._interaction_mode = "reorder"
            if hit_idx in self._marquee_base and len(self._marquee_base) > 1:
                self._reorder_drag_indices = sorted(self._marquee_base)
            else:
                self._reorder_drag_indices = [hit_idx]
            return event.accept()
        super().mousePressEvent(event)

    def _cancel_strip_interaction(self):
        self._interaction_mode = None
        self._press_pos = None
        self._press_hit_idx = None
        self._reorder_active = False
        self._marquee_active = False
        self._reorder_drag_indices = []
        self._reorder_target_pos = None
        self._hide_drop_indicator()
        if self._rubber_band is not None:
            self._rubber_band.hide()
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def leaveEvent(self, event):
        if self._interaction_mode is not None and not (QApplication.mouseButtons() & Qt.MouseButton.LeftButton):
            self._cancel_strip_interaction()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        if self._interaction_mode is not None and not (event.buttons() & Qt.MouseButton.LeftButton):
            self._cancel_strip_interaction()
            return
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._press_pos is not None:
            curr = event.position().toPoint()
            if self._interaction_mode == "reorder" and self._reorder_drag_indices:
                if not self._reorder_active and (curr - self._press_pos).manhattanLength() >= 6:
                    self._reorder_active = True
                    self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                if self._reorder_active:
                    t_pos, ix, iy, ih = self._compute_drop_target(curr, self._reorder_drag_indices)
                    self._reorder_target_pos = t_pos
                    if t_pos is not None and ix is not None:
                        self._show_drop_indicator(ix, iy, ih)
                    else:
                        self._hide_drop_indicator()
                return event.accept()

            if self._interaction_mode == "marquee":
                if not self._marquee_active and (curr - self._press_pos).manhattanLength() >= 5:
                    self._marquee_active = True
                    if self._rubber_band is None:
                        self._rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, self.viewport())
                    self._rubber_band.setGeometry(QRect(self._press_pos, QSize()))
                    self._rubber_band.show()
                if self._marquee_active and self._rubber_band is not None:
                    vp_rect = self.viewport().rect()
                    clamped = QPoint(
                        max(vp_rect.left(), min(vp_rect.right(), curr.x())),
                        max(vp_rect.top(), min(vp_rect.bottom(), curr.y())),
                    )
                    sel_rect = QRect(self._press_pos, clamped).normalized()
                    self._rubber_band.setGeometry(sel_rect)
                    hits = self._indices_in_rect(sel_rect)
                    if self._marquee_shift and self._press_hit_idx is not None:
                        hits.add(self._press_hit_idx)
                    if self._marquee_ctrl:
                        new_sel = (self._marquee_base | hits)
                    else:
                        new_sel = hits
                    prim = max(hits) if hits else (max(new_sel) if new_sel else None)
                    self._apply_marquee_selection(new_sel, primary=prim)
                return event.accept()

            if self._interaction_mode == "ctrl_toggle":
                return event.accept()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._interaction_mode is not None:
            mode = self._interaction_mode
            hit_idx = self._press_hit_idx
            was_reorder = self._reorder_active
            was_marquee = self._marquee_active
            drag_indices = list(self._reorder_drag_indices)
            target_pos = self._reorder_target_pos
            was_shift = self._marquee_shift
            base_sel = set(self._marquee_base)

            self._interaction_mode = None
            self._press_pos = None
            self._press_hit_idx = None
            self._reorder_active = False
            self._marquee_active = False
            self._reorder_drag_indices = []
            self._reorder_target_pos = None
            self._hide_drop_indicator()
            if self._rubber_band is not None:
                self._rubber_band.hide()
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

            if mode == "reorder":
                if was_reorder and target_pos is not None and drag_indices:
                    self.main_window.reorder_canvas_items(drag_indices, target_pos)
                elif not was_reorder and hit_idx is not None:
                    self.main_window.set_canvas_selection([hit_idx], primary=hit_idx, jump_to_sheet=True)
                return event.accept()

            if mode == "marquee":
                if not was_marquee and was_shift and hit_idx is not None:
                    anchor = self.main_window.active_canvas_index
                    if anchor is None:
                        anchor = min(base_sel) if base_sel else hit_idx
                    lo, hi = min(anchor, hit_idx), max(anchor, hit_idx)
                    rng = list(range(lo, hi + 1))
                    self.main_window.set_canvas_selection(rng, primary=hit_idx, jump_to_sheet=False)
                return event.accept()

            return event.accept()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self._interaction_mode is not None or self._reorder_active or self._marquee_active:
                self._cancel_strip_interaction()
                return event.accept()
            self.main_window.set_canvas_selection([], primary=None, jump_to_sheet=False)
            return event.accept()
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.main_window.remove_selected_canvas_image(from_button=True)
            return event.accept()
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        if hasattr(self.main_window, 'view'):
            self.main_window.view.cancel_interaction()
        hit_item = self.itemAt(event.pos())
        if hit_item is not None:
            idx = hit_item.data(Qt.ItemDataRole.UserRole)
            if idx is None:
                return
            idx = int(idx)
            cur_sel = self.main_window.get_effective_selected_indices()
            if idx in cur_sel and len(cur_sel) > 1:
                target_indices = cur_sel
                self.main_window.set_canvas_selection(cur_sel, primary=idx, jump_to_sheet=False)
            else:
                target_indices = [idx]
                self.main_window.set_canvas_selection([idx], primary=idx, jump_to_sheet=True)
            self.main_window.open_items_context_menu(target_indices, event.globalPos(), from_preview_strip=True)
            return

        cur_sel = self.main_window.get_effective_selected_indices()
        if cur_sel:
            self.main_window.open_items_context_menu(cur_sel, event.globalPos(), from_preview_strip=True)
        else:
            menu = QMenu(self)
            menu_font = QFont(self.main_window.font())
            menu_font.setPixelSize(CONFIG["UI_FONT_SIZE"])
            menu_font.setWeight(get_font_weight_profile()["qt_body"])
            menu.setFont(menu_font)
            menu.setStyleSheet(self.main_window.styleSheet())
            act_all = menu.addAction("Select All Items (Ctrl+A)") if self.main_window.selected_images_for_print else None
            act_paste = menu.addAction("Paste Copied Items (Ctrl+V)") if getattr(self.main_window, 'clipboard_items', None) else None
            if act_all or act_paste:
                menu.addSeparator()
            act_rows = menu.addAction("2-Row Preview Strip")
            act_rows.setCheckable(True)
            act_rows.setChecked(getattr(self.main_window, 'preview_strip_rows', 1) == 2)
            act_collapse_top = menu.addAction("Collapse Top Preview Tray (Ctrl+T)")
            chosen = menu.exec(event.globalPos())
            if act_all and chosen == act_all:
                self.main_window.select_all_canvas_items()
            elif act_paste and chosen == act_paste:
                self.main_window.paste_canvas_image(from_button=True)
            elif chosen == act_rows:
                self.main_window.toggle_preview_strip_rows()
            elif chosen == act_collapse_top:
                self.main_window.toggle_top_preview_panel(collapsed=True)

# ================= SECTION 7: IN-WINDOW PRINT PREVIEW & SETTINGS PAGES =================
class PreviewSheetView(QGraphicsView):
    """Smooth, self-contained sheet preview viewport with Ctrl+Wheel zoom and drag-to-pan."""
    zoomChanged = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        configure_gpu_viewport(self)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.user_zoomed = False
        self._is_panning = False
        self._pan_start = QPoint()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.user_zoomed and self.scene() and self.scene().sceneRect().width() > 0:
            self.fit_sheet()

    def fit_sheet(self):
        if not self.scene() or self.scene().sceneRect().width() <= 0:
            return
        self.user_zoomed = False
        self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._fit_scale = max(0.01, self.transform().m11())
        self.zoomChanged.emit(self.transform().m11())

    def zoom_by(self, factor, anchor_pos=None):
        curr = self.transform().m11()
        target = curr * factor
        if target < 0.10 or target > 8.0:
            return
        self.user_zoomed = True
        if anchor_pos is not None:
            old_scene = self.mapToScene(anchor_pos)
            self.scale(factor, factor)
            new_scene = self.mapToScene(anchor_pos)
            self.translate((new_scene - old_scene).x(), (new_scene - old_scene).y())
        else:
            self.scale(factor, factor)
        self.zoomChanged.emit(self.transform().m11())

    def wheelEvent(self, event):
        mods = event.modifiers()
        if (mods & Qt.KeyboardModifier.ControlModifier) and not (mods & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier)):
            dy = event.angleDelta().y()
            if dy != 0:
                factor = CONFIG["ZOOM_STEP"] ** (float(dy) / 120.0)
                self.zoom_by(factor, event.position().toPoint())
            return event.accept()
        super().wheelEvent(event)

    def mousePressEvent(self, event):
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._is_panning = True
            self._pan_start = event.pos()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            return event.accept()
        super().mousePressEvent(event)

    def leaveEvent(self, event):
        if self._is_panning and not (QApplication.mouseButtons() & (Qt.MouseButton.LeftButton | Qt.MouseButton.MiddleButton)):
            self._is_panning = False
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_panning:
            if not (event.buttons() & (Qt.MouseButton.LeftButton | Qt.MouseButton.MiddleButton)):
                self._is_panning = False
                self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                return
            delta = event.pos() - self._pan_start
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self._pan_start = event.pos()
            return event.accept()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._is_panning:
            self._is_panning = False
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return event.accept()
        super().mouseReleaseEvent(event)


class DriverOptionsDialog(QDialog):
    """Dynamic CUPS Driver Options dialog exposing 100% of any open-source or proprietary PPD's features."""
    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self.main_window = main_window
        printer_name = main_window.get_selected_printer_name()
        clean_model = main_window._clean_printer_model_name(getattr(main_window, '_printer_model_info', ''))
        title_suffix = f" — {printer_name}" if printer_name else ""
        self.setWindowTitle(f"Printer Driver Options{title_suffix}")
        self.setModal(True)
        sc = CONFIG.get("UI_SCALE", 1.0)
        dw = max(380, min(int(main_window.width() * 0.72), int(round(540 * sc))))
        dh = max(340, min(int(main_window.height() * 0.80), int(round(560 * sc))))
        self.resize(dw, dh)
        self.setStyleSheet(main_window.styleSheet())

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        hdr_txt = f"{printer_name}" + (f"  ({clean_model})" if clean_model and clean_model.lower() != printer_name.lower() else "")
        lbl_hdr = QLabel(hdr_txt or "Selected Printer Driver")
        lbl_hdr.setWordWrap(True)
        root.addWidget(lbl_hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body_w = QWidget()
        body_w.setObjectName("scrollBg")
        body_layout = QVBoxLayout(body_w)
        body_layout.setContentsMargins(4, 4, 8, 4)
        body_layout.setSpacing(10)

        self.option_combos = {}
        self.option_defaults = {}
        all_opts = [o for o in getattr(main_window, 'cups_all_options', []) if o.get("mapped_cat") != "pagesize"]
        current_vals = main_window.get_all_active_cups_options()

        if not all_opts:
            empty_lbl = QLabel("No CUPS driver options were reported for this printer.")
            empty_lbl.setWordWrap(True)
            body_layout.addWidget(empty_lbl)
        else:
            groups = OrderedDict()
            for opt in all_opts:
                g = opt.get("group") or "General"
                groups.setdefault(g, []).append(opt)

            for gname, gopts in groups.items():
                g_lbl = QLabel(gname)
                pal = main_window._get_active_palette()
                if main_window.is_dark_mode:
                    d = pal["dark"]
                    w_head = get_font_weight_profile()["heading"]
                    g_lbl.setStyleSheet(f"color: {d['bright']}; font-weight: {w_head}; background-color: {d['soft_bg']}; border-left: 3px solid {d['bright']}; border-radius: 4px; padding: 3px 8px;")
                else:
                    l = pal["light"]
                    w_head = get_font_weight_profile()["heading"]
                    g_lbl.setStyleSheet(f"color: {l['sec_fg']}; font-weight: {w_head}; background-color: {l['sec_bg']}; border-left: 3px solid {l['primary']}; border-radius: 4px; padding: 3px 8px;")
                body_layout.addWidget(g_lbl)

                form = QFormLayout()
                form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                form.setContentsMargins(6, 2, 4, 6)
                form.setSpacing(8)

                for opt in gopts:
                    key = opt["key"]
                    cb = QComboBox()
                    cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                    cb.setMinimumContentsLength(10)
                    choices = opt["choices"]
                    clabels = opt.get("choice_labels", {})
                    active_val = current_vals.get(key, opt.get("default"))
                    sel_idx = 0
                    for idx, raw_c in enumerate(choices):
                        disp = clabels.get(raw_c) or main_window._format_choice_label(raw_c, key)
                        cb.addItem(disp, raw_c)
                        if raw_c == active_val:
                            sel_idx = idx
                    cb.setCurrentIndex(sel_idx)
                    cb.setToolTip(f"CUPS Option: {key}")
                    form.addRow(f"{opt['label']}:", cb)
                    self.option_combos[key] = (cb, opt)
                    self.option_defaults[key] = opt.get("default")
                body_layout.addLayout(form)

        body_layout.addStretch(1)
        scroll.setWidget(body_w)
        root.addWidget(scroll, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_reset = QPushButton("Reset Defaults")
        btn_reset.clicked.connect(self._reset_defaults)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_apply = QPushButton("Apply Settings")
        btn_apply.setObjectName("ActionBtn")
        btn_apply.clicked.connect(self._apply_and_accept)
        btn_row.addWidget(btn_reset)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_apply)
        root.addLayout(btn_row)

    def _reset_defaults(self):
        for key, (cb, opt) in self.option_combos.items():
            dval = self.option_defaults.get(key)
            for i in range(cb.count()):
                if cb.itemData(i) == dval:
                    cb.setCurrentIndex(i)
                    break

    def _apply_and_accept(self):
        selected = {}
        for key, (cb, opt) in self.option_combos.items():
            raw_val = cb.currentData()
            if raw_val is not None:
                selected[key] = str(raw_val)
        self.main_window.apply_driver_options_from_dialog(selected)
        self.accept()


class StudioPrintPreviewPage(QWidget):
    """Embedded Print Preview page inside the main window; renders each sheet directly to a high-contrast graphics scene."""
    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self.sheet_cache = OrderedDict()
        self.total_preview_sheets = 0
        self.current_sheet_idx = 0
        self._custom_range_has_error = False
        
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        
        # 1. Clean Responsive Top Bar (scales seamlessly from 480p to 4K)
        self.top_bar = QFrame()
        self.top_bar.setObjectName("PreviewTopBar")
        self.tb_layout = QHBoxLayout(self.top_bar)
        self.tb_layout.setContentsMargins(10, 6, 10, 6)
        self.tb_layout.setSpacing(8)
        
        self.btn_back = QPushButton("Back")
        self.btn_back.setObjectName("AccentBtn")
        self.btn_back.setToolTip("Return to workspace editor (Esc)")
        self.btn_back.clicked.connect(self.main_window.close_print_preview)
        self.tb_layout.addWidget(self.btn_back)
        
        self.tb_layout.addStretch(1)
        
        self.btn_prev = QPushButton("Prev")
        self.lbl_page_status = QLabel("Sheet 1 of 1")
        self.lbl_page_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_next = QPushButton("Next")
        
        self.tb_layout.addWidget(self.btn_prev)
        self.tb_layout.addWidget(self.lbl_page_status)
        self.tb_layout.addWidget(self.btn_next)
        
        self.tb_layout.addStretch(1)
        
        self.btn_zoom_out = QPushButton("-")
        self.btn_zoom_out.setToolTip("Zoom Out (Ctrl + Wheel Down)")
        self.btn_fit_p = QPushButton("Fit")
        self.btn_fit_p.setToolTip("Fit entire sheet in window (Ctrl + 0)")
        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setToolTip("Zoom In (Ctrl + Wheel Up)")
        self.lbl_zoom_pct = QLabel("Fit")
        self.lbl_zoom_pct.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.tb_layout.addWidget(self.btn_zoom_out)
        self.tb_layout.addWidget(self.btn_fit_p)
        self.tb_layout.addWidget(self.btn_zoom_in)
        self.tb_layout.addWidget(self.lbl_zoom_pct)
        
        root.addWidget(self.top_bar)
        
        # 2. Main Body: Full-Height Preview Sheet on Left + Responsive Print Options Sidebar on Right
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        
        self.preview_scene = QGraphicsScene(self)
        self.preview_view = PreviewSheetView(self)
        self.preview_view.setScene(self.preview_scene)
        self.preview_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        body.addWidget(self.preview_view, stretch=1)
        
        self.right_sidebar = QFrame()
        self.right_sidebar.setObjectName("PreviewRightSidebar")
        self.cp_layout = QVBoxLayout(self.right_sidebar)
        self.cp_layout.setContentsMargins(12, 12, 12, 12)
        self.cp_layout.setSpacing(10)
        cp = self.cp_layout
        
        self.lbl_hdr = QLabel("Print Options")
        cp.addWidget(self.lbl_hdr)
        
        form_widget = QWidget(); form_widget.setObjectName("scrollBg")
        self.options_form = QFormLayout(form_widget)
        self.options_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.options_form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.options_form.setContentsMargins(0, 4, 0, 4)
        self.options_form.setSpacing(12)
        
        self.combo_printer = QComboBox()
        self.combo_printer.currentIndexChanged.connect(self._on_printer_changed)
        self.options_form.addRow("Printer:", self.combo_printer)
        
        self.spin_copies = QSpinBox()
        self.spin_copies.setRange(1, 99)
        self.spin_copies.setValue(1)
        self.options_form.addRow("Copies:", self.spin_copies)
        
        self.combo_range = QComboBox()
        self.combo_range.addItems(["All Sheets", "Current Sheet Only", "Custom Pages..."])
        self.combo_range.currentIndexChanged.connect(self._on_range_changed)
        self.options_form.addRow("Pages:", self.combo_range)

        self.lbl_custom_pages = QLabel("Range:")
        self.edit_custom_pages = QLineEdit()
        self.edit_custom_pages.setPlaceholderText("e.g. 1-5, 8, 10 to 12")
        self._act_clear_custom_pages = attach_themed_clear_action(self.edit_custom_pages)
        self.edit_custom_pages.setToolTip("Enter sheet numbers or ranges separated by commas (e.g. 1-7, 1 to 7, or 1, 3, 9)")
        self.edit_custom_pages.textChanged.connect(self._on_custom_pages_changed)
        self.options_form.addRow(self.lbl_custom_pages, self.edit_custom_pages)

        self.lbl_custom_pages_hint = QLabel("")
        self.lbl_custom_pages_hint.setWordWrap(True)
        self.options_form.addRow("", self.lbl_custom_pages_hint)
        self._sync_custom_range_visibility()

        self.combo_preview_dpi = QComboBox()
        self.combo_preview_dpi.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_preview_dpi.setMinimumContentsLength(8)
        self.combo_preview_dpi.currentIndexChanged.connect(self._on_preview_dpi_changed)
        self.options_form.addRow("Print DPI:", self.combo_preview_dpi)
        
        cp.addWidget(form_widget)
        
        self.lbl_job_summary = QLabel("")
        self.lbl_job_summary.setWordWrap(True)
        cp.addWidget(self.lbl_job_summary)

        self.btn_driver_opts = QPushButton("All Driver Options...")
        self.btn_driver_opts.setObjectName("AccentBtn")
        self.btn_driver_opts.setToolTip("Configure all options supported by the selected printer driver")
        self.btn_driver_opts.clicked.connect(self._open_driver_options)
        cp.addWidget(self.btn_driver_opts)
        
        self.btn_native_dlg = QPushButton("System Print Dialog...")
        self.btn_native_dlg.setToolTip("Open full system print dialog")
        self.btn_native_dlg.clicked.connect(self._open_native_print_dialog)
        cp.addWidget(self.btn_native_dlg)
        
        cp.addStretch(1)
        
        self.btn_start_print = QPushButton("Start Printing")
        self.btn_start_print.setObjectName("StartPrintBtn")
        self.btn_start_print.setMinimumHeight(56)
        self.btn_start_print.setIconSize(QSize(20, 20))
        self.btn_start_print.setToolTip("Send document directly to printer")
        cp.addWidget(self.btn_start_print)
        
        body.addWidget(self.right_sidebar)
        root.addLayout(body, stretch=1)
        
        self.btn_prev.clicked.connect(lambda: self._step_page(-1))
        self.btn_next.clicked.connect(lambda: self._step_page(1))
        self.btn_fit_p.clicked.connect(self._fit_page)
        self.btn_zoom_out.clicked.connect(self._zoom_out)
        self.btn_zoom_in.clicked.connect(self._zoom_in)
        self.btn_start_print.clicked.connect(self._execute_direct_print)
        self.preview_view.zoomChanged.connect(self._on_view_zoom_changed)
        for _pb in (
            self.btn_back, self.btn_prev, self.btn_next, self.btn_zoom_out,
            self.btn_fit_p, self.btn_zoom_in, self.btn_driver_opts,
            self.btn_native_dlg, self.btn_start_print
        ):
            _pb.setCursor(Qt.CursorShape.PointingHandCursor)

    def apply_responsive_metrics(self, f_size, scale, win_w):
        compact = (win_w < 960)
        self.btn_back.setText("Back" if compact else "Back to Editor")
        self.btn_prev.setText("Prev" if compact else "Prev Sheet")
        self.btn_next.setText("Next" if compact else "Next Sheet")
        self.btn_fit_p.setText("Fit" if compact else "Fit Sheet")
        bar_h = max(42, int(round(f_size * 3.5)))
        self.top_bar.setFixedHeight(bar_h)
        pad_h = 6 if compact else 14
        self.tb_layout.setContentsMargins(pad_h, 4, pad_h, 4)
        self.tb_layout.setSpacing(5 if compact else 10)
        btn_sq = max(30, int(round(f_size * 2.5)))
        self.btn_zoom_out.setMinimumWidth(btn_sq)
        self.btn_zoom_in.setMinimumWidth(btn_sq)
        self.lbl_zoom_pct.setMinimumWidth(max(44, int(round(f_size * 3.8))))
        sb_w = max(195, min(int(win_w * 0.34), int(round(340 * scale))))
        self.right_sidebar.setFixedWidth(sb_w)
        sb_pad = 8 if compact else 16
        self.cp_layout.setContentsMargins(sb_pad, sb_pad, sb_pad, sb_pad)
        self.cp_layout.setSpacing(8 if compact else 12)
        self.btn_start_print.setMinimumHeight(max(38, int(round(f_size * 3.6))))
        ico_sz = max(14, int(round(f_size * 1.35)))
        self.btn_start_print.setIconSize(QSize(ico_sz, ico_sz))
        for b in (self.btn_back, self.btn_prev, self.btn_next, self.btn_fit_p, self.btn_driver_opts, self.btn_native_dlg, self.btn_start_print):
            self.main_window._ensure_button_text_fits(b)
        self._refresh_custom_hint_style(is_error=getattr(self, '_custom_range_has_error', False))

    def update_theme_icons(self, is_dark):
        f_size = CONFIG["UI_FONT_SIZE"]
        fw = get_font_weight_profile()
        w_body, w_head = fw["body"], fw["heading"]
        pal = self.main_window._get_active_palette()
        if is_dark:
            d = pal["dark"]
            fg = d["accent_fg"]
            self.lbl_hdr.setStyleSheet(f"font-size: {f_size + 1}px; font-weight: {w_head}; color: {d['bright']}; background-color: {d['soft_bg']}; border-left: 3px solid {d['bright']}; border-radius: 4px; padding: 4px 8px;")
            self.lbl_job_summary.setStyleSheet(f"font-size: {max(11, f_size - 1)}px; font-weight: {w_body}; color: {d['muted_text']}; background-color: {d['tab_bg']}; border: 1px solid {d['soft_border']}; border-radius: 6px; padding: 8px;")
            self.preview_scene.setBackgroundBrush(QColor(d["desk"]))
        else:
            l = pal["light"]
            fg = l["text"]
            self.lbl_hdr.setStyleSheet(f"font-size: {f_size + 1}px; font-weight: {w_head}; color: {l['sec_fg']}; background-color: {l['sec_bg']}; border-left: 3px solid {l['primary']}; border-radius: 4px; padding: 4px 8px;")
            self.lbl_job_summary.setStyleSheet(f"font-size: {max(11, f_size - 1)}px; font-weight: {w_body}; color: {l['sub_text']}; background-color: {l['list_bg']}; border: 1px solid {l['soft_border']}; border-radius: 6px; padding: 8px;")
            self.preview_scene.setBackgroundBrush(QColor(l["desk"]))
        ico_back = max(13, int(round(f_size * 1.1)))
        ico_prn = max(15, int(round(f_size * 1.35)))
        dis_fg = pal["dark"]["disabled_fg"] if is_dark else pal["light"]["disabled_fg"]
        self.btn_back.setIcon(make_vector_icon("back", fg, ico_back, dis_fg))
        self.btn_back.setIconSize(QSize(ico_back, ico_back))
        self.btn_start_print.setIcon(make_vector_icon("printer", "#FFFFFF", ico_prn, "#CBD5E1"))
        self.btn_start_print.setIconSize(QSize(ico_prn, ico_prn))
        if hasattr(self, '_act_clear_custom_pages'):
            clr_col = pal["dark"]["muted_text"] if is_dark else pal["light"]["text"]
            self._act_clear_custom_pages.setIcon(make_vector_icon("close", clr_col, max(12, f_size)))
        self._refresh_custom_hint_style()

    @staticmethod
    def parse_page_range_spec(spec_text, total_pages):
        """Parse custom page ranges like '1-7', '1 to 7', '1, 3, 9', or '1-3, 5, 8 to 10' into sorted 0-indexed sheet numbers."""
        total_pages = max(1, int(total_pages))
        raw = (spec_text or "").strip()
        if not raw:
            return [], f"Enter sheets from 1 to {total_pages} (e.g. 1-{min(total_pages, 5)} or 1, 3)"
        norm = re.sub(r'[–—]', '-', raw)
        tokens = [t.strip() for t in re.split(r'[,;]+', norm) if t.strip()]
        if not tokens:
            return [], f"Enter sheets from 1 to {total_pages}"

        selected = set()
        for tok in tokens:
            m_single = re.match(r'^(\d+)$', tok)
            if m_single:
                num = int(m_single.group(1))
                if num < 1 or num > total_pages:
                    return [], f"Sheet {num} is out of range (1–{total_pages})"
                selected.add(num - 1)
                continue
            m_range = re.match(r'^(\d+)\s*(?:-|to)\s*(\d+)$', tok, re.IGNORECASE)
            if m_range:
                a, b = int(m_range.group(1)), int(m_range.group(2))
                if a < 1 or b < 1 or a > total_pages or b > total_pages:
                    return [], f"Range '{tok}' is out of range (1–{total_pages})"
                if a > b:
                    return [], f"Invalid range '{tok}' (start must be ≤ end)"
                for n in range(a, b + 1):
                    selected.add(n - 1)
                continue
            return [], f"Invalid entry '{tok}' (use e.g. 1-7 or 1, 3, 9)"
        return sorted(selected), ""

    def _sync_custom_range_visibility(self):
        is_custom = (self.combo_range.currentIndex() == 2)
        for w in (self.lbl_custom_pages, self.edit_custom_pages, self.lbl_custom_pages_hint):
            w.setVisible(is_custom)
        try:
            self.options_form.setRowVisible(self.edit_custom_pages, is_custom)
            self.options_form.setRowVisible(self.lbl_custom_pages_hint, is_custom)
        except Exception:
            pass

    def _refresh_custom_hint_style(self, is_error=False):
        self._custom_range_has_error = bool(is_error)
        if not hasattr(self, 'lbl_custom_pages_hint'):
            return
        sub_fs = max(10, CONFIG["UI_FONT_SIZE"] - 2)
        if is_error:
            col = "#F87171" if self.main_window.is_dark_mode else "#B91C1C"
        else:
            col = "#34D399" if self.main_window.is_dark_mode else "#047857"
        w_body = get_font_weight_profile()["body"]
        self.lbl_custom_pages_hint.setStyleSheet(f"font-size: {sub_fs}px; font-weight: {w_body}; color: {col}; background: transparent;")

    def clear_preview_cache(self):
        self.sheet_cache.clear()
        self.preview_scene.clear()

    def _get_effective_selected_sheets(self):
        total = max(0, int(self.total_preview_sheets))
        if total <= 0:
            return [], ""
        mode = self.combo_range.currentIndex()
        if mode == 1:
            curr = min(max(0, self.current_sheet_idx), total - 1)
            return [curr], ""
        if mode == 2:
            return self.parse_page_range_spec(self.edit_custom_pages.text(), total)
        return list(range(total)), ""

    def _get_sheet_pixmap(self, sheet_idx):
        """Lazily render a single preview sheet on demand via direct painter and cache up to PREVIEW_CACHE_LIMIT sheets."""
        if sheet_idx in self.sheet_cache:
            self.sheet_cache.move_to_end(sheet_idx)
            return self.sheet_cache[sheet_idx]
        preview_dpi = CONFIG.get("PREVIEW_SHEET_DPI", 180)
        plan = self.main_window.build_sheet_plan()
        p_idx = max(0, min(len(plan) - 1, sheet_idx))
        grid = self.main_window.compute_sheet_grid(dpi=preview_dpi, sheet_kind=plan[p_idx]["kind"])
        w = max(10, grid["px_width"])
        h = max(10, grid["px_height"])
        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.white)
        painter = QPainter(img)
        try:
            self.main_window.render_sheet_direct_to_painter(
                painter, QRectF(0, 0, w, h), p_idx, preview_dpi, for_output=False
            )
        finally:
            painter.end()
        pix = QPixmap.fromImage(img)
        max_keep = max(3, int(CONFIG.get("PREVIEW_CACHE_LIMIT", 10)))
        while len(self.sheet_cache) >= max_keep:
            self.sheet_cache.popitem(last=False)
        self.sheet_cache[sheet_idx] = pix
        return pix

    def build_preview(self):
        """Initialize Print Preview instantly using lazy on-demand sheet rendering with zero main-canvas mutation."""
        self.combo_printer.blockSignals(True)
        self.combo_printer.clear()
        for i in range(self.main_window.combo_target_printer.count()):
            self.combo_printer.addItem(
                self.main_window.combo_target_printer.itemText(i),
                self.main_window.combo_target_printer.itemData(i)
            )
        self.combo_printer.setCurrentIndex(self.main_window.combo_target_printer.currentIndex())
        self.combo_printer.blockSignals(False)
        
        self.spin_copies.setValue(1)
        self.combo_range.blockSignals(True)
        self.combo_range.setCurrentIndex(0)
        self.combo_range.blockSignals(False)
        self.edit_custom_pages.blockSignals(True)
        self.edit_custom_pages.clear()
        self.edit_custom_pages.blockSignals(False)
        self._sync_custom_range_visibility()
        
        self.sync_from_main_window()
        self._invalidate_preview_sheets()
        self.current_sheet_idx = min(max(0, self.main_window.current_page), max(0, self.total_preview_sheets - 1))
        self._display_current_sheet(reset_zoom=True)
        QTimer.singleShot(25, self._fit_page)

    def _invalidate_preview_sheets(self):
        self.sheet_cache.clear()
        self.total_preview_sheets = self.main_window.get_total_pages()
        self._update_job_summary()

    def sync_from_main_window(self):
        """Keep Print Preview DPI dropdown and summary 100% synced with the active printer driver."""
        if not hasattr(self, 'combo_preview_dpi'):
            return
        self.combo_preview_dpi.blockSignals(True)
        self.combo_preview_dpi.clear()
        src_cb = self.main_window.combo_dpi
        for i in range(src_cb.count()):
            self.combo_preview_dpi.addItem(src_cb.itemText(i), src_cb.itemData(i))
        if src_cb.currentIndex() >= 0:
            self.combo_preview_dpi.setCurrentIndex(src_cb.currentIndex())
        self.combo_preview_dpi.blockSignals(False)
        self.combo_preview_dpi.setToolTip(self.combo_preview_dpi.currentText())
        if hasattr(self, 'btn_driver_opts'):
            self.btn_driver_opts.setEnabled(bool(getattr(self.main_window, 'cups_all_options', [])))
        self._update_job_summary()

    def _on_preview_dpi_changed(self):
        idx = self.combo_preview_dpi.currentIndex()
        if idx >= 0 and idx < self.main_window.combo_dpi.count():
            self.main_window.combo_dpi.setCurrentIndex(idx)
        self.combo_preview_dpi.setToolTip(self.combo_preview_dpi.currentText())
        self._update_job_summary()

    def _open_driver_options(self):
        self.main_window.ensure_ppd_loaded_sync()
        prev_color = self.main_window.combo_color.currentData()
        prev_bl = self.main_window.check_borderless.isChecked()
        self.main_window.open_driver_options_dialog(parent=self)
        self.sync_from_main_window()
        if (self.main_window.combo_color.currentData() != prev_color) or (self.main_window.check_borderless.isChecked() != prev_bl):
            self._invalidate_preview_sheets()
            self._display_current_sheet(reset_zoom=False)

    def _update_job_summary(self):
        paper_txt = self.main_window.combo_paper.currentText()
        dpi_label = self.main_window.get_selected_dpi_summary()
        color_txt = self.main_window.combo_color.currentText()
        items_cnt = len(self.main_window.selected_images_for_print)
        total = max(1, int(self.total_preview_sheets))
        mode = self.combo_range.currentIndex() if hasattr(self, 'combo_range') else 0
        if mode == 1:
            sheets_line = f"Sheets to Print: Sheet {self.current_sheet_idx + 1} (1 of {total})"
        elif mode == 2:
            pages, err = self._get_effective_selected_sheets()
            sheets_line = f"Sheets to Print: {len(pages)} of {total}" if not err else "Sheets to Print: Invalid range"
        else:
            sheets_line = f"Sheets to Print: All ({total})"
        drv_parts = []
        if self.main_window.cups_supported.get("media"):
            drv_parts.append(self.main_window.combo_media.currentText())
        if self.main_window.cups_supported.get("quality"):
            drv_parts.append(self.main_window.combo_quality.currentText())
        drv_line = f"\nDriver: {' • '.join(drv_parts)}" if drv_parts else ""
        self.lbl_job_summary.setText(f"Layout: {paper_txt}\nResolution: {dpi_label}  |  {color_txt}{drv_line}\n{sheets_line}  |  Items: {items_cnt}")

    def _display_current_sheet(self, reset_zoom=False):
        self.preview_scene.clear()
        if self.total_preview_sheets <= 0:
            return
        total = int(self.total_preview_sheets)
        self.current_sheet_idx = min(max(0, self.current_sheet_idx), total - 1)
        mode = self.combo_range.currentIndex()

        if mode == 2:
            pages, err = self._get_effective_selected_sheets()
            if err:
                self.lbl_custom_pages_hint.setText(err)
                self._refresh_custom_hint_style(is_error=True)
                self.btn_start_print.setEnabled(False)
                status_txt = f"Sheet {self.current_sheet_idx + 1} of {total} (Invalid range)"
                can_prev = False
                can_next = False
            else:
                if self.current_sheet_idx not in pages:
                    self.current_sheet_idx = pages[0]
                pos = pages.index(self.current_sheet_idx)
                self.lbl_custom_pages_hint.setText(f"Selected {len(pages)} of {total} sheet(s)")
                self._refresh_custom_hint_style(is_error=False)
                self.btn_start_print.setEnabled(True)
                status_txt = f"Selected {pos + 1} of {len(pages)} (Sheet {self.current_sheet_idx + 1})"
                can_prev = (pos > 0)
                can_next = (pos < len(pages) - 1)
        elif mode == 1:
            self.btn_start_print.setEnabled(True)
            status_txt = f"Sheet {self.current_sheet_idx + 1} (Only 1 selected)"
            can_prev = False
            can_next = False
        else:
            self.btn_start_print.setEnabled(True)
            status_txt = f"Sheet {self.current_sheet_idx + 1} of {total}"
            can_prev = (self.current_sheet_idx > 0)
            can_next = (self.current_sheet_idx < total - 1)
            
        pix = self._get_sheet_pixmap(self.current_sheet_idx)
        w, h = pix.width(), pix.height()
        
        shadow = QGraphicsRectItem(8, 10, w, h)
        shadow.setBrush(QColor(15, 23, 42, 55))
        shadow.setPen(QPen(Qt.PenStyle.NoPen))
        self.preview_scene.addItem(shadow)
        
        sheet_bg = QGraphicsRectItem(0, 0, w, h)
        sheet_bg.setBrush(QColor("white"))
        sheet_pen = QPen(QColor("#94A3B8"), 1.25)
        sheet_pen.setCosmetic(True)
        sheet_bg.setPen(sheet_pen)
        self.preview_scene.addItem(sheet_bg)
        
        pix_item = self.preview_scene.addPixmap(pix)
        pix_item.setPos(0, 0)
        
        pad = 60
        self.preview_scene.setSceneRect(-pad, -pad, w + pad * 2, h + pad * 2)
        
        self.lbl_page_status.setText(status_txt)
        self.btn_prev.setEnabled(can_prev)
        self.btn_next.setEnabled(can_next)
        self._update_job_summary()
        
        if reset_zoom:
            self.preview_view.fit_sheet()

    def _step_page(self, delta):
        if self.total_preview_sheets <= 0:
            return
        mode = self.combo_range.currentIndex()
        if mode == 1:
            return
        if mode == 2:
            pages, err = self._get_effective_selected_sheets()
            if err or not pages:
                return
            pos = pages.index(self.current_sheet_idx) if self.current_sheet_idx in pages else 0
            new_pos = max(0, min(len(pages) - 1, pos + delta))
            self.current_sheet_idx = pages[new_pos]
        else:
            self.current_sheet_idx = max(0, min(self.total_preview_sheets - 1, self.current_sheet_idx + delta))
        self._display_current_sheet(reset_zoom=False)

    def _on_range_changed(self):
        self._sync_custom_range_visibility()
        if self.combo_range.currentIndex() == 2 and not self.edit_custom_pages.text().strip():
            total = max(1, int(self.total_preview_sheets))
            self.edit_custom_pages.setText(f"1-{total}" if total > 1 else "1")
            self.edit_custom_pages.selectAll()
            self.edit_custom_pages.setFocus()
        self._display_current_sheet(reset_zoom=False)

    def _on_custom_pages_changed(self):
        if self.combo_range.currentIndex() == 2:
            self._display_current_sheet(reset_zoom=False)

    def _fit_page(self):
        self.preview_view.fit_sheet()

    def _zoom_in(self):
        self.preview_view.zoom_by(1.15)

    def _zoom_out(self):
        self.preview_view.zoom_by(1.0 / 1.15)

    def _on_view_zoom_changed(self, scale_val):
        fit_s = getattr(self.preview_view, '_fit_scale', 0.0)
        if not self.preview_view.user_zoomed:
            self.lbl_zoom_pct.setText("Fit")
        elif fit_s > 0:
            self.lbl_zoom_pct.setText(f"{int(round((scale_val / fit_s) * 100))}%")
        else:
            self.lbl_zoom_pct.setText(f"{int(round(scale_val * 100))}%")

    def _on_printer_changed(self):
        prev_color = self.main_window.combo_color.currentData()
        idx = self.combo_printer.currentIndex()
        self.main_window.combo_target_printer.setCurrentIndex(idx)
        self.main_window.ensure_ppd_loaded_sync()
        p_name = self.combo_printer.currentText()
        self.main_window.setWindowTitle(f"Linux Print Studio — Print Preview ({p_name})")
        self.sync_from_main_window()
        if self.main_window.combo_color.currentData() != prev_color:
            self._invalidate_preview_sheets()
            self._display_current_sheet(reset_zoom=False)

    def _build_configured_printer(self):
        self.main_window.ensure_ppd_loaded_sync()
        printer_info = self.main_window.combo_target_printer.currentData()
        printer_name = printer_info.printerName() if printer_info else self.main_window.combo_target_printer.currentText()
        if printer_info:
            printer = QPrinter(printer_info, QPrinter.PrinterMode.HighResolution)
        elif printer_name and printer_name != "No Printers Found":
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setPrinterName(printer_name)
        else:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        self.main_window.configure_printer_settings(printer)
        printer.setCopyCount(self.spin_copies.value())
        mode = self.combo_range.currentIndex()
        if mode == 1:
            printer.setPrintRange(QPrinter.PrintRange.CurrentPage)
        elif mode == 2:
            pages, err = self._get_effective_selected_sheets()
            if not err and pages and pages == list(range(pages[0], pages[-1] + 1)):
                printer.setPrintRange(QPrinter.PrintRange.PageRange)
                printer.setFromTo(pages[0] + 1, pages[-1] + 1)
            else:
                printer.setPrintRange(QPrinter.PrintRange.AllPages)
        else:
            printer.setPrintRange(QPrinter.PrintRange.AllPages)
        return printer

    def _open_native_print_dialog(self):
        if not self.main_window.selected_images_for_print:
            QMessageBox.information(self, "Empty Sheet", "Add at least one photo or document to the sheet before printing.")
            return
        if not self.main_window._validate_placed_files():
            return
        non_contig_custom = None
        if self.combo_range.currentIndex() == 2:
            pages, err = self._get_effective_selected_sheets()
            if err or not pages:
                QMessageBox.warning(self, "Invalid Page Range", err or "Please enter at least one valid sheet number.")
                return
            if pages != list(range(pages[0], pages[-1] + 1)):
                non_contig_custom = pages
        printer = self._build_configured_printer()
        print_dlg = QPrintDialog(printer, self)
        print_dlg.setMinMax(1, max(1, int(self.total_preview_sheets)))
        print_dlg.setStyleSheet(self.main_window.styleSheet())
        print_dlg.setOptions(
            QAbstractPrintDialog.PrintDialogOption.PrintToFile |
            QAbstractPrintDialog.PrintDialogOption.PrintPageRange |
            QAbstractPrintDialog.PrintDialogOption.PrintCollateCopies |
            QAbstractPrintDialog.PrintDialogOption.PrintCurrentPage
        )
        if print_dlg.exec() == QDialog.DialogCode.Accepted:
            is_pdf_file = (printer.outputFormat() == QPrinter.OutputFormat.PdfFormat)
            chosen_name = printer.printerName()
            if not is_pdf_file and chosen_name:
                p_idx = self.main_window.combo_target_printer.findText(chosen_name)
                if p_idx >= 0 and p_idx != self.main_window.combo_target_printer.currentIndex():
                    self.main_window.combo_target_printer.setCurrentIndex(p_idx)
                    self.main_window.ensure_ppd_loaded_sync()
            use_lp = (not is_pdf_file) and bool(chosen_name and chosen_name != "No Printers Found" and shutil.which('lp'))
            eff_custom = non_contig_custom if (non_contig_custom and printer.printRange() == QPrinter.PrintRange.AllPages) else None
            if self.main_window.handle_print(printer, use_lp_direct=use_lp, current_sheet_override=self.current_sheet_idx, respect_dialog_dpi=True, from_native_dialog=True, custom_pages=eff_custom):
                self.main_window.close_print_preview()

    def _execute_direct_print(self):
        if not self.main_window.selected_images_for_print:
            QMessageBox.information(self, "Empty Sheet", "Add at least one photo or document to the sheet before printing.")
            return
        if not self.main_window._validate_placed_files():
            return
        custom_pages = None
        if self.combo_range.currentIndex() == 2:
            pages, err = self._get_effective_selected_sheets()
            if err or not pages:
                QMessageBox.warning(self, "Invalid Page Range", err or "Please enter at least one valid sheet number.")
                return
            custom_pages = pages
        printer = self._build_configured_printer()
        if self.main_window.handle_print(printer, use_lp_direct=True, current_sheet_override=self.current_sheet_idx, custom_pages=custom_pages):
            self.main_window.close_print_preview()


class StudioSettingsPage(QWidget):
    """Modern in-window Settings page with properly categorized left tabs and spacious right-hand option cards, respecting active Dark/Light & accent themes."""
    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self._loading = False
        self._page_titles = []
        self._card_titles = []
        self._hint_labels = []
        self._card_frames = []
        self._accent_buttons = {}

        self._scale_debounce_timer = QTimer(self)
        self._scale_debounce_timer.setSingleShot(True)
        self._scale_debounce_timer.setInterval(95)
        self._scale_debounce_timer.timeout.connect(self._on_scaling_changed)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Top Bar (matches StudioPrintPreviewPage style)
        self.top_bar = QFrame()
        self.top_bar.setObjectName("PreviewTopBar")
        self.tb_layout = QHBoxLayout(self.top_bar)
        self.tb_layout.setContentsMargins(12, 6, 12, 6)
        self.tb_layout.setSpacing(10)

        self.btn_back = QPushButton("Back to Editor")
        self.btn_back.setObjectName("AccentBtn")
        self.btn_back.setToolTip("Return to workspace editor (Esc)")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self.main_window.close_settings_page)

        self.lbl_page_title = QLabel("Studio Settings")
        self.lbl_page_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_reset_all = QPushButton("Reset All Defaults")
        self.btn_reset_all.setObjectName("DangerBtn")
        self.btn_reset_all.setToolTip("Restore all UI scaling, appearance, typography, canvas, and performance settings to defaults")
        self.btn_reset_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_all.clicked.connect(self._reset_all_defaults)

        self.tb_layout.addWidget(self.btn_back)
        self.tb_layout.addStretch(1)
        self.tb_layout.addWidget(self.lbl_page_title)
        self.tb_layout.addStretch(1)
        self.tb_layout.addWidget(self.btn_reset_all)
        root.addWidget(self.top_bar)

        # 2. Main Split Body: Left Category Tabs + Spacious Right Options Area
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.nav_sidebar = QFrame()
        self.nav_sidebar.setObjectName("SettingsNavSidebar")
        nav_lay = QVBoxLayout(self.nav_sidebar)
        nav_lay.setContentsMargins(10, 14, 10, 14)
        nav_lay.setSpacing(8)

        self.lbl_nav_caption = QLabel("SETTINGS")
        nav_lay.addWidget(self.lbl_nav_caption)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("SettingsNavList")
        self.nav_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_list.setSpacing(4)
        self._nav_specs = [
            ("Appearance", "palette"),
            ("Display & Layout", "display"),
            ("Canvas & Editing", "sliders"),
            ("Print & Sheet Defaults", "document"),
            ("Performance & System", "speed"),
        ]
        for label, _ in self._nav_specs:
            it = QListWidgetItem(label)
            self.nav_list.addItem(it)
        self.nav_list.setCurrentRow(0)
        self.nav_list.currentRowChanged.connect(self._on_nav_changed)
        nav_lay.addWidget(self.nav_list, stretch=1)

        self.lbl_privacy_badge = QLabel("Linux Print Studio\n100% Offline • Zero Telemetry")
        self.lbl_privacy_badge.setWordWrap(True)
        nav_lay.addWidget(self.lbl_privacy_badge)
        body.addWidget(self.nav_sidebar)

        self.pages_stack = QStackedWidget()
        self.pages_stack.setObjectName("SettingsContentArea")
        self._build_appearance_page()
        self._build_display_layout_page()
        self._build_canvas_editing_page()
        self._build_defaults_page()
        self._build_performance_system_page()
        body.addWidget(self.pages_stack, stretch=1)

        root.addLayout(body, stretch=1)

    def _make_scroll_page(self, title, subtitle):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        inner = QWidget()
        inner.setObjectName("scrollBg")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 18, 24, 24)
        lay.setSpacing(14)

        lbl_t = QLabel(title)
        self._page_titles.append(lbl_t)
        lay.addWidget(lbl_t)
        lbl_s = QLabel(subtitle)
        lbl_s.setWordWrap(True)
        self._hint_labels.append(lbl_s)
        lay.addWidget(lbl_s)

        scroll.setWidget(inner)
        return scroll, lay

    def _make_card(self, parent_lay, card_title=None):
        card = QFrame()
        card.setObjectName("SettingsCard")
        self._card_frames.append(card)
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(16, 14, 16, 14)
        card_lay.setSpacing(10)
        if card_title:
            lbl = QLabel(card_title)
            self._card_titles.append(lbl)
            card_lay.addWidget(lbl)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setContentsMargins(2, 4, 2, 2)
        form.setSpacing(12)
        card_lay.addLayout(form)
        parent_lay.addWidget(card)
        return card_lay, form

    def _build_appearance_page(self):
        scroll, lay = self._make_scroll_page(
            "Appearance",
            "Personalize Dark or Light mode, accent palette, and interface font weight and size."
        )
        _, form_theme = self._make_card(lay, "Theme & Accent Palette")
        self.combo_theme_mode = QComboBox()
        self.combo_theme_mode.addItem("Dark Mode (Low-Glare Studio)", "dark")
        self.combo_theme_mode.addItem("Light Mode (Shaded Palette)", "light")
        self.combo_theme_mode.currentIndexChanged.connect(self._on_theme_mode_changed)
        form_theme.addRow("Theme Polarity:", self.combo_theme_mode)

        acc_row_w = QWidget(); acc_row_w.setObjectName("scrollBg")
        acc_grid = QGridLayout(acc_row_w); acc_grid.setContentsMargins(0, 2, 0, 2); acc_grid.setSpacing(8)
        for idx, (key, pal) in enumerate(ACCENT_PALETTES.items()):
            b = QPushButton(pal["name"])
            b.setCheckable(True)
            b.setObjectName("ToolBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked=False, k=key: self._on_accent_clicked(k))
            self._accent_buttons[key] = b
            acc_grid.addWidget(b, idx // 3, idx % 3)
        form_theme.addRow("Accent Palette:", acc_row_w)

        _, form_typo = self._make_card(lay, "Typography")
        self.combo_font_weight = QComboBox()
        for wkey, wprof in FONT_WEIGHT_PROFILES.items():
            self.combo_font_weight.addItem(wprof["label"], wkey)
        self.combo_font_weight.currentIndexChanged.connect(self._on_font_weight_changed)
        form_typo.addRow("Font Boldness:", self.combo_font_weight)

        self.spin_font_offset = QSpinBox()
        self.spin_font_offset.setRange(-2, 6)
        self.spin_font_offset.setSuffix(" px")
        self.spin_font_offset.valueChanged.connect(self._on_scaling_changed)
        form_typo.addRow("Font Size Adjustment:", self.spin_font_offset)

        lay.addStretch(1)
        self.pages_stack.addWidget(scroll)

    def _build_display_layout_page(self):
        scroll, lay = self._make_scroll_page(
            "Display & Layout",
            "Scale panels, icons, and thumbnails proportionally across compact, standard, and high-DPI displays."
        )
        _, form_sc = self._make_card(lay, "Interface Scaling")
        self.combo_scale_mode = QComboBox()
        for skey, sinfo in DISPLAY_SCALE_PRESETS.items():
            self.combo_scale_mode.addItem(sinfo["label"], skey)
        self.combo_scale_mode.currentIndexChanged.connect(self._on_scale_mode_changed)
        form_sc.addRow("Display Scale Preset:", self.combo_scale_mode)

        sc_row_w = QWidget(); sc_row_w.setObjectName("scrollBg")
        sc_row = QHBoxLayout(sc_row_w); sc_row.setContentsMargins(0, 0, 0, 0); sc_row.setSpacing(10)
        self.slider_ui_scale = SmoothSlider(Qt.Orientation.Horizontal)
        self.slider_ui_scale.setRange(65, 220)
        self.slider_ui_scale.setSingleStep(5)
        self.slider_ui_scale.setPageStep(10)
        self.slider_ui_scale.setToolTip("Click or drag anywhere to set Custom UI Scale immediately")
        self.slider_ui_scale.valueChanged.connect(self._on_scale_slider_changed)
        self.slider_ui_scale.sliderReleased.connect(self._on_scale_slider_released)
        self.lbl_ui_scale_val = QLabel("100%")
        self.lbl_ui_scale_val.setMinimumWidth(52)
        sc_row.addWidget(self.slider_ui_scale, stretch=1)
        sc_row.addWidget(self.lbl_ui_scale_val)
        form_sc.addRow("Custom Scale:", sc_row_w)

        self.lbl_active_scale_readout = QLabel("")
        self._hint_labels.append(self.lbl_active_scale_readout)
        form_sc.addRow("Active Metrics:", self.lbl_active_scale_readout)

        _, form_panels = self._make_card(lay, "Panels & Thumbnails")
        self.combo_preview_card_size = QComboBox()
        self.combo_preview_card_size.addItem("Compact", 64)
        self.combo_preview_card_size.addItem("Standard (Recommended)", 76)
        self.combo_preview_card_size.addItem("Large", 92)
        self.combo_preview_card_size.currentIndexChanged.connect(self._on_preview_card_size_changed)
        form_panels.addRow("Top Preview Thumbnail Size:", self.combo_preview_card_size)

        self.combo_preview_rows = QComboBox()
        self.combo_preview_rows.addItem("1 Row (Compact Horizontal Strip)", 1)
        self.combo_preview_rows.addItem("2 Rows (Expanded Multi-Row Grid)", 2)
        self.combo_preview_rows.currentIndexChanged.connect(self._on_preview_rows_changed)
        form_panels.addRow("Top Preview Tray Rows:", self.combo_preview_rows)

        self.spin_gallery_thumb_px = QSpinBox()
        self.spin_gallery_thumb_px.setRange(44, 150)
        self.spin_gallery_thumb_px.setSingleStep(4)
        self.spin_gallery_thumb_px.setSuffix(" px")
        self.spin_gallery_thumb_px.setToolTip("Target thumbnail size; grid columns automatically increase (2 → 3 → 4 → 5+) as you widen the left panel")
        self.spin_gallery_thumb_px.valueChanged.connect(self._on_gallery_thumb_size_changed)
        form_panels.addRow("Gallery Thumbnail Size:", self.spin_gallery_thumb_px)

        self.check_collapse_gallery = QCheckBox("Collapse Left Folder & Gallery Panel")
        self.check_collapse_gallery.stateChanged.connect(self._on_collapse_gallery_changed)
        form_panels.addRow("Gallery Panel:", self.check_collapse_gallery)

        self.check_collapse_top_tray = QCheckBox("Collapse Top Placed Items Preview Tray")
        self.check_collapse_top_tray.stateChanged.connect(self._on_collapse_top_tray_changed)
        form_panels.addRow("Top Preview Tray:", self.check_collapse_top_tray)

        lay.addStretch(1)
        self.pages_stack.addWidget(scroll)

    def _build_canvas_editing_page(self):
        scroll, lay = self._make_scroll_page(
            "Canvas & Editing",
            "Configure sheet paper tint, rulers, desk padding, zoom wheel speed, and keyboard crop nudging."
        )
        _, form_vis = self._make_card(lay, "Canvas Visuals")
        self.combo_dark_paper_tint = QComboBox()
        self.combo_dark_paper_tint.addItem("Soft Slate (#CBD5E1 — Default)", "#CBD5E1")
        self.combo_dark_paper_tint.addItem("Bright Paper (#E2E8F0)", "#E2E8F0")
        self.combo_dark_paper_tint.addItem("Muted Cool Grey (#94A3B8)", "#94A3B8")
        self.combo_dark_paper_tint.addItem("Pure White (#FFFFFF)", "#FFFFFF")
        self.combo_dark_paper_tint.currentIndexChanged.connect(self._on_dark_paper_tint_changed)
        form_vis.addRow("Dark Mode Paper Tint:", self.combo_dark_paper_tint)

        self.check_show_rulers = QCheckBox("Show Centimetre Rulers Around Sheet Canvas")
        self.check_show_rulers.stateChanged.connect(self._on_show_rulers_changed)
        form_vis.addRow("Canvas Rulers:", self.check_show_rulers)

        self.spin_canvas_pad = QSpinBox()
        self.spin_canvas_pad.setRange(60, 260)
        self.spin_canvas_pad.setSingleStep(10)
        self.spin_canvas_pad.setSuffix(" px")
        self.spin_canvas_pad.valueChanged.connect(self._on_canvas_settings_changed)
        form_vis.addRow("Canvas Desk Padding:", self.spin_canvas_pad)

        _, form_ctrl = self._make_card(lay, "Navigation & Crop Controls")
        self.spin_zoom_step_pct = QSpinBox()
        self.spin_zoom_step_pct.setRange(3, 25)
        self.spin_zoom_step_pct.setSuffix("% per wheel notch")
        self.spin_zoom_step_pct.valueChanged.connect(self._on_canvas_settings_changed)
        form_ctrl.addRow("Canvas Zoom Step:", self.spin_zoom_step_pct)

        self.spin_crop_step_pct = QSpinBox()
        self.spin_crop_step_pct.setRange(1, 10)
        self.spin_crop_step_pct.setSuffix("% per Shift+Arrow")
        self.spin_crop_step_pct.valueChanged.connect(self._on_canvas_settings_changed)
        form_ctrl.addRow("Crop Nudge Step:", self.spin_crop_step_pct)

        self.spin_live_preview_ms = QSpinBox()
        self.spin_live_preview_ms.setRange(16, 60)
        self.spin_live_preview_ms.setSuffix(" ms")
        self.spin_live_preview_ms.valueChanged.connect(self._on_canvas_settings_changed)
        form_ctrl.addRow("Live Pan/Zoom Interval:", self.spin_live_preview_ms)

        lay.addStretch(1)
        self.pages_stack.addWidget(scroll)

    def _build_defaults_page(self):
        scroll, lay = self._make_scroll_page(
            "Print & Sheet Defaults",
            "Choose your preferred startup paper size, photo preset, margins, gaps, and image fit mode."
        )
        _, form_d = self._make_card(lay, "Startup Sheet & Photo Defaults")
        self.combo_def_paper = QComboBox()
        for idx, name in enumerate(self.main_window.paper_sizes.keys()):
            self.combo_def_paper.addItem(name, idx)
        self.combo_def_paper.currentIndexChanged.connect(self._on_defaults_changed)
        form_d.addRow("Default Paper Size:", self.combo_def_paper)

        self.combo_def_photo = QComboBox()
        for idx, (name, _, _) in enumerate(self.main_window.photo_presets):
            self.combo_def_photo.addItem(name, idx)
        self.combo_def_photo.currentIndexChanged.connect(self._on_defaults_changed)
        form_d.addRow("Default Photo Size:", self.combo_def_photo)

        self.spin_def_margin = QSpinBox()
        self.spin_def_margin.setRange(0, 50); self.spin_def_margin.setSuffix(" mm")
        self.spin_def_margin.valueChanged.connect(self._on_defaults_changed)
        form_d.addRow("Default Page Margin:", self.spin_def_margin)

        self.spin_def_spacing = QSpinBox()
        self.spin_def_spacing.setRange(0, 50); self.spin_def_spacing.setSuffix(" mm")
        self.spin_def_spacing.valueChanged.connect(self._on_defaults_changed)
        form_d.addRow("Default Photo Gap:", self.spin_def_spacing)

        self.spin_def_doc_spacing = QSpinBox()
        self.spin_def_doc_spacing.setRange(0, 50); self.spin_def_doc_spacing.setSuffix(" mm")
        self.spin_def_doc_spacing.valueChanged.connect(self._on_defaults_changed)
        form_d.addRow("Default Document Gap:", self.spin_def_doc_spacing)

        self.combo_def_fit = QComboBox()
        self.combo_def_fit.addItems(["Fill Slot (Crop Edges)", "Fit Entire Image", "Stretch to Fill"])
        self.combo_def_fit.currentIndexChanged.connect(self._on_defaults_changed)
        form_d.addRow("Default Image Fit:", self.combo_def_fit)

        self.btn_apply_defaults_now = QPushButton("Apply These Defaults to Current Sheet")
        self.btn_apply_defaults_now.setObjectName("AccentBtn")
        self.btn_apply_defaults_now.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply_defaults_now.clicked.connect(self._apply_defaults_to_active_workspace)
        form_d.addRow("", self.btn_apply_defaults_now)

        lay.addStretch(1)
        self.pages_stack.addWidget(scroll)

    def _build_performance_system_page(self):
        scroll, lay = self._make_scroll_page(
            "Performance & System",
            "Tune preview DPI, memory caches, undo depth, exit safety, and runtime diagnostics."
        )
        _, form_p = self._make_card(lay, "Render Quality & Memory Limits")
        self.combo_max_live_dpi = QComboBox()
        for d_val, lbl in ((150, "150 DPI (Fastest / Low RAM)"), (200, "200 DPI (Balanced)"), (300, "300 DPI (Sharp — Default)")):
            self.combo_max_live_dpi.addItem(lbl, d_val)
        self.combo_max_live_dpi.currentIndexChanged.connect(self._on_perf_changed)
        form_p.addRow("Live Canvas Max DPI:", self.combo_max_live_dpi)

        self.combo_preview_sheet_dpi = QComboBox()
        for d_val, lbl in ((120, "120 DPI (Fast)"), (150, "150 DPI (Balanced)"), (180, "180 DPI (Crisp — Default)"), (240, "240 DPI (High Detail)")):
            self.combo_preview_sheet_dpi.addItem(lbl, d_val)
        self.combo_preview_sheet_dpi.currentIndexChanged.connect(self._on_perf_changed)
        form_p.addRow("Print Preview DPI:", self.combo_preview_sheet_dpi)

        self.spin_cache_mb = QSpinBox()
        self.spin_cache_mb.setRange(48, 512); self.spin_cache_mb.setSingleStep(16); self.spin_cache_mb.setSuffix(" MB")
        self.spin_cache_mb.valueChanged.connect(self._on_perf_changed)
        form_p.addRow("Canvas Pixmap Cache:", self.spin_cache_mb)

        self.spin_thumb_cache = QSpinBox()
        self.spin_thumb_cache.setRange(64, 1024); self.spin_thumb_cache.setSingleStep(32); self.spin_thumb_cache.setSuffix(" items")
        self.spin_thumb_cache.valueChanged.connect(self._on_perf_changed)
        form_p.addRow("Thumbnail Cache Limit:", self.spin_thumb_cache)

        self.spin_undo_limit = QSpinBox()
        self.spin_undo_limit.setRange(15, 100); self.spin_undo_limit.setSingleStep(5); self.spin_undo_limit.setSuffix(" steps")
        self.spin_undo_limit.valueChanged.connect(self._on_perf_changed)
        form_p.addRow("Undo History Depth:", self.spin_undo_limit)

        _, form_sys = self._make_card(lay, "System, Safety & Maintenance")
        self.check_confirm_exit = QCheckBox("Warn before closing when placed items or edits exist on the sheet")
        self.check_confirm_exit.stateChanged.connect(self._on_safety_changed)
        form_sys.addRow("Exit Guard:", self.check_confirm_exit)

        gpu = detect_gpu_acceleration()
        self.lbl_gpu_status = QLabel(f"{gpu.get('backend', 'raster').upper()} — {gpu.get('vendor', 'Software Raster')}")
        form_sys.addRow("Graphics Backend:", self.lbl_gpu_status)

        self.check_debug_logs = QCheckBox("Enable sanitized terminal diagnostic logs (zero personal paths)")
        self.check_debug_logs.stateChanged.connect(self._on_perf_changed)
        form_sys.addRow("Diagnostic Logs:", self.check_debug_logs)

        self.btn_clear_caches = QPushButton("Clear Render & Thumbnail Caches")
        self.btn_clear_caches.setObjectName("AccentBtn")
        self.btn_clear_caches.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_caches.clicked.connect(self._clear_runtime_caches)
        form_sys.addRow("Memory Maintenance:", self.btn_clear_caches)

        lay.addStretch(1)
        self.pages_stack.addWidget(scroll)

    def _on_nav_changed(self, row):
        if 0 <= row < self.pages_stack.count():
            self.pages_stack.setCurrentIndex(row)

    def sync_from_config(self):
        """Populate every Settings widget from current CONFIG / MainWindow state without firing redundant writes."""
        self._loading = True
        try:
            mw = self.main_window
            t_idx = self.combo_theme_mode.findData("dark" if mw.is_dark_mode else "light")
            if t_idx >= 0: self.combo_theme_mode.setCurrentIndex(t_idx)
            for k, btn in self._accent_buttons.items():
                btn.setChecked(k == mw.accent_key)
            fw_idx = self.combo_font_weight.findData(str(CONFIG.get("UI_FONT_WEIGHT", "medium")).lower())
            self.combo_font_weight.setCurrentIndex(fw_idx if fw_idx >= 0 else 1)
            self.spin_font_offset.setValue(int(CONFIG.get("FONT_SIZE_OFFSET", 0)))

            mode_key = str(CONFIG.get("UI_SCALE_MODE", "auto")).lower()
            sm_idx = self.combo_scale_mode.findData(mode_key)
            self.combo_scale_mode.setCurrentIndex(sm_idx if sm_idx >= 0 else 0)
            preset_info = DISPLAY_SCALE_PRESETS.get(mode_key, {})
            if preset_info.get("pct") is not None:
                pct = int(preset_info["pct"])
            elif mode_key == "auto":
                pct = max(65, min(220, int(round(float(CONFIG.get("UI_SCALE", 1.0)) * 100.0))))
            else:
                pct = int(CONFIG.get("UI_SCALE_PERCENT", 100))
            self.slider_ui_scale.setEnabled(True)
            self.slider_ui_scale.setValue(max(65, min(220, pct)))
            self.lbl_ui_scale_val.setText(f"{self.slider_ui_scale.value()}%")
            self._update_scale_readout()

            pc_idx = self.combo_preview_card_size.findData(int(CONFIG.get("PREVIEW_CARD_BASE", 76)))
            self.combo_preview_card_size.setCurrentIndex(pc_idx if pc_idx >= 0 else 1)
            pr_idx = self.combo_preview_rows.findData(int(getattr(mw, 'preview_strip_rows', 1)))
            self.combo_preview_rows.setCurrentIndex(pr_idx if pr_idx >= 0 else 0)
            self.spin_gallery_thumb_px.setValue(int(CONFIG.get("THUMBNAIL_TARGET_PX", 64)))
            self.check_collapse_gallery.setChecked(bool(getattr(mw, 'is_gallery_collapsed', False)))
            self.check_collapse_top_tray.setChecked(bool(getattr(mw, 'is_top_preview_collapsed', False)))

            pt_idx = self.combo_dark_paper_tint.findData(CONFIG.get("DARK_PAPER_TINT", "#CBD5E1"))
            self.combo_dark_paper_tint.setCurrentIndex(pt_idx if pt_idx >= 0 else 0)
            self.check_show_rulers.setChecked(bool(CONFIG.get("SHOW_CANVAS_RULERS", True)))
            self.spin_canvas_pad.setValue(int(CONFIG.get("CANVAS_PADDING", 140)))
            self.spin_zoom_step_pct.setValue(max(3, min(25, int(round((float(CONFIG.get("ZOOM_STEP", 1.08)) - 1.0) * 100.0)))))
            self.spin_crop_step_pct.setValue(max(1, min(10, int(round(float(CONFIG.get("CROP_NUDGE_STEP", 0.03)) * 100.0)))))
            self.spin_live_preview_ms.setValue(int(CONFIG.get("LIVE_PREVIEW_INTERVAL_MS", 25)))

            self.combo_def_paper.setCurrentIndex(min(self.combo_def_paper.count() - 1, max(0, int(CONFIG.get("DEFAULT_PAPER_SIZE", 0)))))
            self.combo_def_photo.setCurrentIndex(min(self.combo_def_photo.count() - 1, max(0, int(CONFIG.get("DEFAULT_PHOTO_SIZE", 1)))))
            self.spin_def_margin.setValue(int(CONFIG.get("DEFAULT_MARGIN_MM", 10)))
            self.spin_def_spacing.setValue(int(CONFIG.get("DEFAULT_SPACING_MM", 5)))
            self.spin_def_doc_spacing.setValue(int(CONFIG.get("DEFAULT_DOC_SPACING_MM", 4)))
            self.combo_def_fit.setCurrentIndex(min(2, max(0, int(CONFIG.get("DEFAULT_FIT_MODE", 0)))))

            ld_idx = self.combo_max_live_dpi.findData(int(CONFIG.get("MAX_LIVE_DPI", 300)))
            self.combo_max_live_dpi.setCurrentIndex(ld_idx if ld_idx >= 0 else 2)
            pd_idx = self.combo_preview_sheet_dpi.findData(int(CONFIG.get("PREVIEW_SHEET_DPI", 180)))
            self.combo_preview_sheet_dpi.setCurrentIndex(pd_idx if pd_idx >= 0 else 2)
            self.spin_cache_mb.setValue(int(CONFIG.get("PIXMAP_CACHE_MAX_MB", 128)))
            self.spin_thumb_cache.setValue(int(CONFIG.get("THUMBNAIL_CACHE_LIMIT", 256)))
            self.spin_undo_limit.setValue(int(CONFIG.get("MAX_UNDO_HISTORY", 50)))
            self.check_confirm_exit.setChecked(bool(CONFIG.get("CONFIRM_ON_EXIT", True)))
            self.check_debug_logs.setChecked(bool(CONFIG.get("ENABLE_TERMINAL_LOGS", False)))
        finally:
            self._loading = False

    def _update_scale_readout(self):
        mode = str(CONFIG.get("UI_SCALE_MODE", "auto")).lower()
        pinfo = DISPLAY_SCALE_PRESETS.get(mode)
        if mode == "custom":
            mode_txt = f"Custom ({int(CONFIG.get('UI_SCALE_PERCENT', 100))}%)"
        elif pinfo and pinfo.get("pct") is not None:
            mode_txt = f"{mode.upper()} ({pinfo['pct']}%)"
        else:
            mode_txt = f"Auto ({int(round(float(CONFIG.get('UI_SCALE', 1.0)) * 100))}%)"
        w_key = str(CONFIG.get("UI_FONT_WEIGHT", "medium")).lower()
        w_lbl = FONT_WEIGHT_PROFILES.get(w_key, FONT_WEIGHT_PROFILES["medium"])["label"].split(" (")[0]
        g_cols = self.main_window.estimate_gallery_columns()
        self.lbl_active_scale_readout.setText(
            f"Scale: {mode_txt}  •  Font: {CONFIG['UI_FONT_SIZE']} px ({w_lbl})  •  Gallery: {g_cols} cols"
        )

    def _on_theme_mode_changed(self):
        if self._loading: return
        want_dark = (self.combo_theme_mode.currentData() == "dark")
        if want_dark != self.main_window.is_dark_mode:
            self.main_window.toggle_theme()

    def _on_accent_clicked(self, key):
        if self._loading: return
        self.main_window.set_accent_palette(key)
        for k, b in self._accent_buttons.items():
            b.setChecked(k == key)

    def _on_font_weight_changed(self):
        if self._loading: return
        wkey = str(self.combo_font_weight.currentData() or "medium").lower()
        if wkey not in FONT_WEIGHT_PROFILES:
            wkey = "medium"
        CONFIG["UI_FONT_WEIGHT"] = wkey
        self.main_window.settings.setValue("ui_font_weight", wkey)
        self.main_window.apply_theme()
        self._update_scale_readout()

    def _on_dark_paper_tint_changed(self):
        if self._loading: return
        tint = self.combo_dark_paper_tint.currentData()
        if tint:
            CONFIG["DARK_PAPER_TINT"] = tint
            self.main_window.settings.setValue("dark_paper_tint", tint)
            self.main_window._mark_canvas_dirty_or_update(reset_zoom=False)

    def _on_show_rulers_changed(self):
        if self._loading: return
        CONFIG["SHOW_CANVAS_RULERS"] = self.check_show_rulers.isChecked()
        self.main_window.settings.setValue("show_canvas_rulers", CONFIG["SHOW_CANVAS_RULERS"])
        self.main_window._mark_canvas_dirty_or_update(reset_zoom=False)

    def _on_scale_mode_changed(self):
        if self._loading: return
        mode = str(self.combo_scale_mode.currentData() or "auto").lower()
        pinfo = DISPLAY_SCALE_PRESETS.get(mode, {})
        if pinfo.get("pct") is not None:
            pct = int(pinfo["pct"])
            self.slider_ui_scale.blockSignals(True)
            self.slider_ui_scale.setValue(pct)
            self.slider_ui_scale.blockSignals(False)
            self.lbl_ui_scale_val.setText(f"{pct}%")
        self._on_scaling_changed()

    def _on_scale_slider_changed(self, val):
        self.lbl_ui_scale_val.setText(f"{val}%")
        if self._loading: return
        # Automatically switch dropdown to Custom the instant the user clicks or drags the slider
        if self.combo_scale_mode.currentData() != "custom":
            c_idx = self.combo_scale_mode.findData("custom")
            if c_idx >= 0:
                self.combo_scale_mode.blockSignals(True)
                self.combo_scale_mode.setCurrentIndex(c_idx)
                self.combo_scale_mode.blockSignals(False)
        self._scale_debounce_timer.start()

    def _on_scale_slider_released(self):
        if self._loading: return
        if self._scale_debounce_timer.isActive():
            self._on_scaling_changed()

    def _on_scaling_changed(self):
        if self._loading: return
        self._scale_debounce_timer.stop()
        mode = str(self.combo_scale_mode.currentData() or "auto").lower()
        if mode not in DISPLAY_SCALE_PRESETS:
            mode = "auto"
        pinfo = DISPLAY_SCALE_PRESETS[mode]
        pct = int(pinfo["pct"]) if pinfo.get("pct") is not None else int(self.slider_ui_scale.value())
        foff = int(self.spin_font_offset.value())
        CONFIG["UI_SCALE_MODE"] = mode
        CONFIG["UI_SCALE_PERCENT"] = pct
        CONFIG["FONT_SIZE_OFFSET"] = foff
        s = self.main_window.settings
        s.setValue("ui_scale_mode", mode)
        s.setValue("ui_scale_percent", pct)
        s.setValue("font_size_offset", foff)
        self.main_window.refresh_full_ui_scale()
        if mode == "auto" and not self.slider_ui_scale.isSliderDown():
            auto_pct = max(65, min(220, int(round(float(CONFIG.get("UI_SCALE", 1.0)) * 100.0))))
            self.slider_ui_scale.blockSignals(True)
            self.slider_ui_scale.setValue(auto_pct)
            self.slider_ui_scale.blockSignals(False)
            self.lbl_ui_scale_val.setText(f"{auto_pct}%")
        self._update_scale_readout()

    def _on_preview_card_size_changed(self):
        if self._loading: return
        base = int(self.combo_preview_card_size.currentData() or 76)
        CONFIG["PREVIEW_CARD_BASE"] = base
        self.main_window.settings.setValue("preview_card_base", base)
        self.main_window._preview_base_thumb_cache.clear()
        self.main_window._apply_responsive_widget_sizes()
        self.main_window.sync_placed_preview_strip(rebuild_icons=True)

    def _on_preview_rows_changed(self):
        if self._loading: return
        rows = int(self.combo_preview_rows.currentData() or 1)
        CONFIG["PREVIEW_STRIP_DEFAULT_ROWS"] = rows
        self.main_window.settings.setValue("preview_strip_rows", rows)
        if self.main_window.preview_strip_rows != rows:
            self.main_window.toggle_preview_strip_rows()

    def _on_gallery_thumb_size_changed(self):
        if self._loading: return
        self.main_window.set_thumbnail_target_size(self.spin_gallery_thumb_px.value())
        self._update_scale_readout()

    def _on_collapse_gallery_changed(self):
        if self._loading: return
        self.main_window.toggle_gallery_panel(collapsed=self.check_collapse_gallery.isChecked())

    def _on_collapse_top_tray_changed(self):
        if self._loading: return
        self.main_window.toggle_top_preview_panel(collapsed=self.check_collapse_top_tray.isChecked())

    def _on_canvas_settings_changed(self):
        if self._loading: return
        CONFIG["CANVAS_PADDING"] = int(self.spin_canvas_pad.value())
        CONFIG["ZOOM_STEP"] = round(1.0 + (self.spin_zoom_step_pct.value() / 100.0), 4)
        CONFIG["CROP_NUDGE_STEP"] = round(self.spin_crop_step_pct.value() / 100.0, 4)
        CONFIG["LIVE_PREVIEW_INTERVAL_MS"] = int(self.spin_live_preview_ms.value())
        s = self.main_window.settings
        s.setValue("canvas_padding", CONFIG["CANVAS_PADDING"])
        s.setValue("zoom_step", CONFIG["ZOOM_STEP"])
        s.setValue("crop_nudge_step", CONFIG["CROP_NUDGE_STEP"])
        s.setValue("live_preview_interval_ms", CONFIG["LIVE_PREVIEW_INTERVAL_MS"])
        if hasattr(self.main_window, 'view') and hasattr(self.main_window.view, '_preview_throttle_timer'):
            self.main_window.view._preview_throttle_timer.setInterval(CONFIG["LIVE_PREVIEW_INTERVAL_MS"])
        self.main_window._mark_canvas_dirty_or_update(reset_zoom=False)

    def _on_safety_changed(self):
        if self._loading: return
        CONFIG["CONFIRM_ON_EXIT"] = self.check_confirm_exit.isChecked()
        self.main_window.settings.setValue("confirm_on_exit", CONFIG["CONFIRM_ON_EXIT"])

    def _on_defaults_changed(self):
        if self._loading: return
        CONFIG["DEFAULT_PAPER_SIZE"] = int(self.combo_def_paper.currentIndex())
        CONFIG["DEFAULT_PHOTO_SIZE"] = int(self.combo_def_photo.currentIndex())
        CONFIG["DEFAULT_MARGIN_MM"] = int(self.spin_def_margin.value())
        CONFIG["DEFAULT_SPACING_MM"] = int(self.spin_def_spacing.value())
        CONFIG["DEFAULT_DOC_SPACING_MM"] = int(self.spin_def_doc_spacing.value())
        CONFIG["DEFAULT_FIT_MODE"] = int(self.combo_def_fit.currentIndex())
        s = self.main_window.settings
        s.setValue("default_paper_size", CONFIG["DEFAULT_PAPER_SIZE"])
        s.setValue("default_photo_size", CONFIG["DEFAULT_PHOTO_SIZE"])
        s.setValue("default_margin_mm", CONFIG["DEFAULT_MARGIN_MM"])
        s.setValue("default_spacing_mm", CONFIG["DEFAULT_SPACING_MM"])
        s.setValue("default_doc_spacing_mm", CONFIG["DEFAULT_DOC_SPACING_MM"])
        s.setValue("default_fit_mode", CONFIG["DEFAULT_FIT_MODE"])

    def _apply_defaults_to_active_workspace(self):
        mw = self.main_window
        for w, setter, val in (
            (mw.combo_paper, "setCurrentIndex", CONFIG["DEFAULT_PAPER_SIZE"]),
            (mw.combo_photo, "setCurrentIndex", CONFIG["DEFAULT_PHOTO_SIZE"]),
            (mw.spin_margin, "setValue", CONFIG["DEFAULT_MARGIN_MM"]),
            (mw.spin_spacing, "setValue", CONFIG["DEFAULT_SPACING_MM"]),
            (mw.spin_doc_spacing, "setValue", CONFIG["DEFAULT_DOC_SPACING_MM"]),
            (mw.combo_fit_mode, "setCurrentIndex", CONFIG["DEFAULT_FIT_MODE"]),
        ):
            w.blockSignals(True)
            getattr(w, setter)(val)
            w.blockSignals(False)
        fit_txt = mw.combo_fit_mode.currentText()
        for img in mw.selected_images_for_print:
            if not is_doc_file(img['path']) and not img.get('custom_fit_mode', False):
                img['fit_mode'] = fit_txt
        mw._sync_photo_tile_visibility()
        mw.save_history_state()
        mw._mark_canvas_dirty_or_update(reset_zoom=True)
        QMessageBox.information(self, "Defaults Applied", "Updated the active sheet to match your saved defaults.")

    def _on_perf_changed(self):
        if self._loading: return
        CONFIG["MAX_LIVE_DPI"] = int(self.combo_max_live_dpi.currentData() or 300)
        CONFIG["PREVIEW_SHEET_DPI"] = int(self.combo_preview_sheet_dpi.currentData() or 180)
        CONFIG["PIXMAP_CACHE_MAX_MB"] = int(self.spin_cache_mb.value())
        CONFIG["THUMBNAIL_CACHE_LIMIT"] = int(self.spin_thumb_cache.value())
        CONFIG["MAX_UNDO_HISTORY"] = int(self.spin_undo_limit.value())
        CONFIG["ENABLE_TERMINAL_LOGS"] = self.check_debug_logs.isChecked()
        mw = self.main_window
        mw.MAX_CACHE_BYTES = CONFIG["PIXMAP_CACHE_MAX_MB"] * 1024 * 1024
        mw.MAX_THUMB_CACHE = CONFIG["THUMBNAIL_CACHE_LIMIT"]
        mw.MAX_HISTORY = CONFIG["MAX_UNDO_HISTORY"]
        while mw.pixmap_cache and mw._pixmap_cache_bytes > mw.MAX_CACHE_BYTES:
            _, evicted = mw.pixmap_cache.popitem(last=False)
            mw._pixmap_cache_bytes = max(0, mw._pixmap_cache_bytes - (evicted.width() * evicted.height() * 4))
        while len(mw.thumbnail_cache) > mw.MAX_THUMB_CACHE:
            mw.thumbnail_cache.popitem(last=False)
        if len(mw.history) > mw.MAX_HISTORY:
            trim = len(mw.history) - mw.MAX_HISTORY
            mw.history = mw.history[trim:]
            mw.history_index = max(0, min(len(mw.history) - 1, mw.history_index - trim))
            mw._update_history_buttons()
        s = mw.settings
        s.setValue("max_live_dpi", CONFIG["MAX_LIVE_DPI"])
        s.setValue("preview_sheet_dpi", CONFIG["PREVIEW_SHEET_DPI"])
        s.setValue("pixmap_cache_max_mb", CONFIG["PIXMAP_CACHE_MAX_MB"])
        s.setValue("thumbnail_cache_limit", CONFIG["THUMBNAIL_CACHE_LIMIT"])
        s.setValue("max_undo_history", CONFIG["MAX_UNDO_HISTORY"])
        s.setValue("enable_terminal_logs", CONFIG["ENABLE_TERMINAL_LOGS"])
        mw._mark_canvas_dirty_or_update(reset_zoom=False)

    def _clear_runtime_caches(self):
        mw = self.main_window
        mw.pixmap_cache.clear(); mw._pixmap_cache_bytes = 0
        mw.thumbnail_cache.clear(); mw._rendered_preview_pixmaps.clear()
        mw._preview_base_thumb_cache.clear()
        if hasattr(mw, 'preview_page'):
            mw.preview_page.clear_preview_cache()
        if hasattr(mw, 'view'):
            mw.view.clear_proxy_cache()
        mw._mark_canvas_dirty_or_update(reset_zoom=False)
        QMessageBox.information(self, "Caches Cleared", "Cleared in-memory render and thumbnail caches.")

    def _reset_all_defaults(self):
        ans = QMessageBox.question(
            self, "Reset All Settings",
            "Reset all UI scaling, appearance, typography, canvas, and performance settings to their defaults?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.main_window.reset_ui_preferences_to_defaults()
        self.sync_from_config()

    def apply_responsive_metrics(self, f_size, scale, win_w):
        compact = (win_w < 900)
        self.btn_back.setText("Back" if compact else "Back to Editor")
        self.btn_reset_all.setText("Reset" if compact else "Reset All Defaults")
        bar_h = max(40, int(round(f_size * 3.4)))
        self.top_bar.setFixedHeight(bar_h)
        nav_w = max(170, min(int(win_w * 0.30), int(round(240 * scale))))
        self.nav_sidebar.setFixedWidth(nav_w)
        ico_nav = max(14, int(round(f_size * 1.15)))
        self.nav_list.setIconSize(QSize(ico_nav, ico_nav))
        for b in (self.btn_back, self.btn_reset_all, self.btn_apply_defaults_now, self.btn_clear_caches):
            self.main_window._ensure_button_text_fits(b)
        for ab in self._accent_buttons.values():
            self.main_window._ensure_button_text_fits(ab)
        self._update_scale_readout()

    def update_theme_icons(self, is_dark):
        f_size = CONFIG["UI_FONT_SIZE"]
        sub_fs = max(10, f_size - 1)
        fw = get_font_weight_profile()
        w_body, w_head = fw["body"], fw["heading"]
        pal = self.main_window._get_active_palette()
        ico_back = max(13, int(round(f_size * 1.1)))
        ico_nav = max(14, int(round(f_size * 1.15)))
        dot_sz = max(11, int(round(f_size * 0.90)))
        if is_dark:
            d = pal["dark"]
            fg = d["accent_fg"]; nav_fg = d["bright"]; dis_fg = d["disabled_fg"]; ring_hex = "#E2E8F0"
            page_hdr_style = f"font-size: {f_size + 4}px; font-weight: {w_head}; color: {d['text']}; background: transparent;"
            card_hdr_style = f"font-size: {f_size + 1}px; font-weight: {w_head}; color: {d['bright']}; background: transparent;"
            hint_style = f"font-size: {sub_fs}px; font-weight: {w_body}; color: {d['sub_text']}; background: transparent;"
            cap_style = f"font-size: {max(10, f_size - 2)}px; font-weight: {w_head}; color: {d['sub_text']}; letter-spacing: 1px; padding-left: 6px; background: transparent;"
            title_style = f"font-size: {f_size + 2}px; font-weight: {w_head}; color: {d['text']}; background: transparent;"
        else:
            l = pal["light"]
            fg = l["text"]; nav_fg = l["sec_fg"]; dis_fg = l["disabled_fg"]; ring_hex = "#091426"
            page_hdr_style = f"font-size: {f_size + 4}px; font-weight: {w_head}; color: {l['sec_fg']}; background: transparent;"
            card_hdr_style = f"font-size: {f_size + 1}px; font-weight: {w_head}; color: {l['sec_fg']}; background: transparent;"
            hint_style = f"font-size: {sub_fs}px; font-weight: {w_body}; color: {l['sub_text']}; background: transparent;"
            cap_style = f"font-size: {max(10, f_size - 2)}px; font-weight: {w_head}; color: {l['sub_text']}; letter-spacing: 1px; padding-left: 6px; background: transparent;"
            title_style = f"font-size: {f_size + 2}px; font-weight: {w_head}; color: {l['sec_fg']}; background: transparent;"

        self.btn_back.setIcon(make_vector_icon("back", fg, ico_back, dis_fg))
        self.btn_back.setIconSize(QSize(ico_back, ico_back))
        self.lbl_page_title.setStyleSheet(title_style)
        self.lbl_nav_caption.setStyleSheet(cap_style)
        self.lbl_privacy_badge.setStyleSheet(hint_style)
        for lbl in self._page_titles:
            lbl.setStyleSheet(page_hdr_style)
        for lbl in self._card_titles:
            lbl.setStyleSheet(card_hdr_style)
        for lbl in self._hint_labels:
            lbl.setStyleSheet(hint_style)
        for k, b in self._accent_buttons.items():
            b.setIcon(make_swatch_dot_icon(ACCENT_PALETTES[k]["swatch"], dot_sz, ring_hex))
            b.setIconSize(QSize(dot_sz, dot_sz))
        for row, (_, icon_kind) in enumerate(self._nav_specs):
            it = self.nav_list.item(row)
            if it is not None:
                it.setIcon(make_vector_icon(icon_kind, nav_fg, ico_nav, dis_fg, selected_color_hex="#FFFFFF"))
        self._update_scale_readout()


# ================= SECTION 8: MAIN APPLICATION & UI LAYOUT =================
class PhotoPrintApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui_initialized = False
        self._is_closing = False
        log_event("Application Initializing...")
        self.setWindowTitle("Linux Print Studio")
        
        self.settings = QSettings("LinuxNativePrint", "PhotoApp")
        self._load_user_preferences()
        self._apply_display_scaling()

        saved_root = self.settings.value("workspace_root", os.path.expanduser("~/Pictures"))
        if not saved_root or not os.path.isdir(saved_root):
            fallback_pic = os.path.expanduser("~/Pictures")
            saved_root = fallback_pic if os.path.isdir(fallback_pic) else os.path.expanduser("~")
        self.workspace_root = os.path.abspath(saved_root)
        self.current_folder = self.workspace_root
        
        saved_theme = self.settings.value("theme", CONFIG["DEFAULT_THEME"])
        self.is_dark_mode = (str(saved_theme).lower() == "dark"); self.custom_icc_path = ""
        saved_accent = str(self.settings.value("accent_palette", CONFIG["DEFAULT_ACCENT"])).lower()
        self.accent_key = saved_accent if saved_accent in ACCENT_PALETTES else CONFIG["DEFAULT_ACCENT"]
        saved_collapsed = self.settings.value("gallery_collapsed", False)
        self.is_gallery_collapsed = str(saved_collapsed).strip().lower() in ("true", "1", "yes")
        saved_top_collapsed = self.settings.value("top_preview_collapsed", False)
        self.is_top_preview_collapsed = str(saved_top_collapsed).strip().lower() in ("true", "1", "yes")
        try:
            self._saved_left_panel_width = max(CONFIG["LEFT_PANEL_MIN"], int(self.settings.value("left_panel_width", CONFIG["LEFT_PANEL_WIDTH"])))
        except Exception:
            self._saved_left_panel_width = CONFIG["LEFT_PANEL_WIDTH"]
        self.has_unsaved_changes = False
        self.cups_options = {}; self.cups_extra_options = {}; self.cups_all_options = []
        self.cups_option_defaults = {}; self.is_gutenprint_driver = False
        self.cups_supported = {}; self.cups_color_choices = []; self.cups_resolution_choices = []
        self.cups_borderless_opt = None; self.cups_page_sizes = []; self.cups_pagesize_key = "PageSize"
        self.cups_has_print_scaling = False; self.cups_has_ipp_margins = False; self._printer_model_info = ""
        self._loaded_ppd_printer = None
        self._printer_query_gen = 0; self._ppd_query_gen = 0
        self.selected_images_for_print = []; self.history = []; self.history_index = -1; self.MAX_HISTORY = CONFIG["MAX_UNDO_HISTORY"]
        self.current_page = 0
        
        cpu_cnt = max(1, os.cpu_count() or 2)
        self.render_thread_pool = QThreadPool(self); self.render_thread_pool.setMaxThreadCount(max(1, min(4, cpu_cnt - 1)))
        self.thumb_thread_pool = QThreadPool(self); self.thumb_thread_pool.setMaxThreadCount(1)
        self.cups_thread_pool = QThreadPool(self); self.cups_thread_pool.setMaxThreadCount(1)

        self._render_generation = 0; self.canvas_pixmap_items = {}
        self.folder_generation = 0; self.gallery_items_by_path = {}; self.thumbnail_cache = OrderedDict(); self.MAX_THUMB_CACHE = CONFIG.get("THUMBNAIL_CACHE_LIMIT", 256)
        self.pixmap_cache = OrderedDict(); self.MAX_CACHE_SIZE = CONFIG["PIXMAP_CACHE_LIMIT"]
        self._pixmap_cache_bytes = 0; self.MAX_CACHE_BYTES = CONFIG.get("PIXMAP_CACHE_MAX_MB", 128) * 1024 * 1024
        self._image_header_cache = OrderedDict()
        
        self._layout_timer = QTimer(self); self._layout_timer.setSingleShot(True); self._layout_timer.setInterval(CONFIG["DEBOUNCE_INTERVAL_MS"])
        self._layout_timer.timeout.connect(lambda: self.trigger_layout_change(preserve_zoom=True))
        self._size_debounce_timer = QTimer(self); self._size_debounce_timer.setSingleShot(True); self._size_debounce_timer.setInterval(CONFIG["DEBOUNCE_INTERVAL_MS"])
        self._size_debounce_timer.timeout.connect(self.apply_global_photo_size)
        self._text_style_timer = QTimer(self); self._text_style_timer.setSingleShot(True); self._text_style_timer.setInterval(200)
        self._text_style_timer.timeout.connect(self._apply_text_style_change)
        self._gallery_reflow_timer = QTimer(self); self._gallery_reflow_timer.setSingleShot(True); self._gallery_reflow_timer.setInterval(25)
        self._gallery_reflow_timer.timeout.connect(self._on_gallery_reflow_tick)
        self._canvas_scale_dirty = False
        self._canvas_scale_reset_zoom = False
        self._active_swatch_d = 20
        self._gallery_active_cols = 3
        self._last_gallery_vw = 240
        self._left_vsplit_user_adjusted = False
        
        self.layout_mode = "size"
        self.active_layout_source = "photo"
        self._rotate_size = False
        self._rotate_tile = False
        self.active_canvas_index = None; self.selected_canvas_indices = []
        self.clipboard_image_data = None; self.clipboard_items = []
        self._rendered_preview_pixmaps = OrderedDict()
        self._preview_base_thumb_cache = OrderedDict()
        self._inflight_render_slots = {}
        self._preview_icon_queue = []
        self._preview_icon_timer = QTimer(self); self._preview_icon_timer.setSingleShot(True); self._preview_icon_timer.setInterval(0)
        self._preview_icon_timer.timeout.connect(self._process_preview_icon_batch)
        self._last_paste_ts = 0.0
        self._screen_signal_connected = False
        self._syncing_preview_selection = False
        self.preview_strip_rows = int(CONFIG.get("PREVIEW_STRIP_DEFAULT_ROWS", 1))
        self.ruler_items = []; self.cell_border_items = []; self.guide_border_items = []
        self.crop_mark_items = []; self.guide_crop_mark_items = []
        self.paper_item = None; self.paper_shadow_item = None; self.highlight_item = None; self.highlight_items = []
        self.paper_px_width = 0; self.paper_px_height = 0; self.canvas_dpi = 300
        
        self.initUI(); self.apply_theme(skip_responsive=True); self._apply_responsive_widget_sizes()
        if os.path.isdir(self.workspace_root): self.load_images_from_folder(self.workspace_root)
        self.save_history_state(); self.ui_initialized = True
        self.update_canvas(reset_zoom=True)
        QTimer.singleShot(25, self.refresh_printers)
        QTimer.singleShot(80, self._on_startup_layout_settled)
        log_event("Studio workspace successfully ready.")

    def _load_user_preferences(self):
        s = self.settings
        def _as_bool(val, default):
            if val is None: return default
            return str(val).strip().lower() in ("true", "1", "yes")
        def _as_int(val, default, lo, hi):
            try: return max(lo, min(hi, int(val)))
            except Exception: return default
        def _as_float(val, default, lo, hi):
            try: return max(lo, min(hi, float(val)))
            except Exception: return default

        mode = str(s.value("ui_scale_mode", CONFIG["UI_SCALE_MODE"])).lower()
        CONFIG["UI_SCALE_MODE"] = mode if mode in DISPLAY_SCALE_PRESETS else "auto"
        CONFIG["UI_SCALE_PERCENT"] = _as_int(s.value("ui_scale_percent", CONFIG["UI_SCALE_PERCENT"]), 100, 65, 220)
        CONFIG["FONT_SIZE_OFFSET"] = _as_int(s.value("font_size_offset", CONFIG["FONT_SIZE_OFFSET"]), 0, -2, 6)
        wkey = str(s.value("ui_font_weight", CONFIG["UI_FONT_WEIGHT"])).lower()
        CONFIG["UI_FONT_WEIGHT"] = wkey if wkey in FONT_WEIGHT_PROFILES else "medium"
        CONFIG["PREVIEW_CARD_BASE"] = _as_int(s.value("preview_card_base", CONFIG["PREVIEW_CARD_BASE"]), 76, 56, 112)
        CONFIG["PREVIEW_STRIP_DEFAULT_ROWS"] = _as_int(s.value("preview_strip_rows", CONFIG["PREVIEW_STRIP_DEFAULT_ROWS"]), 1, 1, 2)
        CONFIG["THUMBNAIL_TARGET_PX"] = _as_int(s.value("thumbnail_target_px", CONFIG["THUMBNAIL_TARGET_PX"]), 64, 44, 150)
        CONFIG["SHOW_CANVAS_RULERS"] = _as_bool(s.value("show_canvas_rulers", CONFIG["SHOW_CANVAS_RULERS"]), True)
        CONFIG["CONFIRM_ON_EXIT"] = _as_bool(s.value("confirm_on_exit", CONFIG["CONFIRM_ON_EXIT"]), True)
        tint = str(s.value("dark_paper_tint", CONFIG["DARK_PAPER_TINT"]))
        if re.match(r'^#[0-9A-Fa-f]{6}$', tint):
            CONFIG["DARK_PAPER_TINT"] = tint
        CONFIG["CANVAS_PADDING"] = _as_int(s.value("canvas_padding", CONFIG["CANVAS_PADDING"]), 140, 60, 260)
        CONFIG["ZOOM_STEP"] = _as_float(s.value("zoom_step", CONFIG["ZOOM_STEP"]), 1.08, 1.03, 1.25)
        CONFIG["CROP_NUDGE_STEP"] = _as_float(s.value("crop_nudge_step", CONFIG["CROP_NUDGE_STEP"]), 0.03, 0.01, 0.10)
        CONFIG["LIVE_PREVIEW_INTERVAL_MS"] = _as_int(s.value("live_preview_interval_ms", CONFIG["LIVE_PREVIEW_INTERVAL_MS"]), 25, 16, 60)
        CONFIG["DEFAULT_PAPER_SIZE"] = _as_int(s.value("default_paper_size", CONFIG["DEFAULT_PAPER_SIZE"]), 0, 0, 8)
        CONFIG["DEFAULT_PHOTO_SIZE"] = _as_int(s.value("default_photo_size", CONFIG["DEFAULT_PHOTO_SIZE"]), 1, 0, 9)
        CONFIG["DEFAULT_MARGIN_MM"] = _as_int(s.value("default_margin_mm", CONFIG["DEFAULT_MARGIN_MM"]), 10, 0, 50)
        CONFIG["DEFAULT_SPACING_MM"] = _as_int(s.value("default_spacing_mm", CONFIG["DEFAULT_SPACING_MM"]), 5, 0, 50)
        CONFIG["DEFAULT_DOC_SPACING_MM"] = _as_int(s.value("default_doc_spacing_mm", CONFIG["DEFAULT_DOC_SPACING_MM"]), 4, 0, 50)
        CONFIG["DEFAULT_FIT_MODE"] = _as_int(s.value("default_fit_mode", CONFIG["DEFAULT_FIT_MODE"]), 0, 0, 2)
        CONFIG["MAX_LIVE_DPI"] = _as_int(s.value("max_live_dpi", CONFIG["MAX_LIVE_DPI"]), 300, 150, 300)
        CONFIG["PREVIEW_SHEET_DPI"] = _as_int(s.value("preview_sheet_dpi", CONFIG["PREVIEW_SHEET_DPI"]), 180, 120, 240)
        CONFIG["PIXMAP_CACHE_MAX_MB"] = _as_int(s.value("pixmap_cache_max_mb", CONFIG["PIXMAP_CACHE_MAX_MB"]), 128, 48, 512)
        CONFIG["THUMBNAIL_CACHE_LIMIT"] = _as_int(s.value("thumbnail_cache_limit", CONFIG["THUMBNAIL_CACHE_LIMIT"]), 256, 64, 1024)
        CONFIG["MAX_UNDO_HISTORY"] = _as_int(s.value("max_undo_history", CONFIG["MAX_UNDO_HISTORY"]), 50, 15, 100)
        if "--debug" not in sys.argv:
            CONFIG["ENABLE_TERMINAL_LOGS"] = _as_bool(s.value("enable_terminal_logs", CONFIG["ENABLE_TERMINAL_LOGS"]), False)

    def reset_ui_preferences_to_defaults(self):
        for k in (
            "UI_SCALE_MODE", "UI_SCALE_PERCENT", "FONT_SIZE_OFFSET", "UI_FONT_WEIGHT", "PREVIEW_CARD_BASE",
            "PREVIEW_STRIP_DEFAULT_ROWS", "THUMBNAIL_TARGET_PX", "SHOW_CANVAS_RULERS", "CONFIRM_ON_EXIT",
            "DARK_PAPER_TINT", "CANVAS_PADDING", "ZOOM_STEP", "CROP_NUDGE_STEP",
            "LIVE_PREVIEW_INTERVAL_MS", "DEFAULT_PAPER_SIZE", "DEFAULT_PHOTO_SIZE",
            "DEFAULT_MARGIN_MM", "DEFAULT_SPACING_MM", "DEFAULT_DOC_SPACING_MM", "DEFAULT_FIT_MODE",
            "MAX_LIVE_DPI", "PREVIEW_SHEET_DPI", "PIXMAP_CACHE_MAX_MB", "THUMBNAIL_CACHE_LIMIT",
            "MAX_UNDO_HISTORY", "ENABLE_TERMINAL_LOGS"
        ):
            CONFIG[k] = DEFAULT_CONFIG[k]
        s = self.settings
        for sk in (
            "ui_scale_mode", "ui_scale_percent", "font_size_offset", "ui_font_weight", "preview_card_base",
            "preview_strip_rows", "thumbnail_target_px", "show_canvas_rulers", "confirm_on_exit",
            "dark_paper_tint", "canvas_padding", "zoom_step", "crop_nudge_step",
            "live_preview_interval_ms", "default_paper_size", "default_photo_size",
            "default_margin_mm", "default_spacing_mm", "default_doc_spacing_mm", "default_fit_mode",
            "max_live_dpi", "preview_sheet_dpi", "pixmap_cache_max_mb", "thumbnail_cache_limit",
            "max_undo_history", "enable_terminal_logs", "left_vsplitter_sizes", "top_preview_collapsed",
            "splitter_sizes", "left_panel_width", "gallery_collapsed"
        ):
            s.remove(sk)
        self.MAX_CACHE_BYTES = CONFIG["PIXMAP_CACHE_MAX_MB"] * 1024 * 1024
        self.MAX_THUMB_CACHE = CONFIG["THUMBNAIL_CACHE_LIMIT"]
        self.MAX_HISTORY = CONFIG["MAX_UNDO_HISTORY"]
        if self.preview_strip_rows != CONFIG["PREVIEW_STRIP_DEFAULT_ROWS"]:
            self.toggle_preview_strip_rows()
        if self.is_gallery_collapsed:
            self.toggle_gallery_panel(collapsed=False)
        if getattr(self, 'is_top_preview_collapsed', False):
            self.toggle_top_preview_panel(collapsed=False)
        self._left_vsplit_user_adjusted = False
        self._left_vsplit_restored = False
        self._apply_default_left_vsplit()
        if hasattr(self, 'splitter'):
            tot_w = max(600, self.splitter.width() or self.width())
            lw, rw = CONFIG["LEFT_PANEL_WIDTH"], CONFIG["RIGHT_PANEL_WIDTH"]
            self._saved_left_panel_width = lw
            self.splitter.setSizes([lw, max(180, tot_w - lw - rw), rw])
        self.is_dark_mode = True
        self.accent_key = "blue"
        self.btn_theme.setText("Light Theme")
        s.setValue("theme", "dark"); s.setValue("accent_palette", "blue")
        self.refresh_full_ui_scale(reset_zoom=True)

    @staticmethod
    def compute_responsive_metrics(w, h, scale_mode=None, custom_pct=None, font_offset=None, preview_card_base=None):
        """Proportional UI scaling normalized against standard Full HD (1920x1080), spanning compact 480p up to 4K displays."""
        w = max(600, int(w))
        h = max(440, int(h))
        sm = CONFIG.get("UI_SCALE_MODE", "auto") if scale_mode is None else scale_mode
        cp = CONFIG.get("UI_SCALE_PERCENT", 100) if custom_pct is None else int(custom_pct)
        fo = CONFIG.get("FONT_SIZE_OFFSET", 0) if font_offset is None else int(font_offset)
        cb = CONFIG.get("PREVIEW_CARD_BASE", 76) if preview_card_base is None else int(preview_card_base)

        sm_low = str(sm or "auto").lower()
        preset_info = DISPLAY_SCALE_PRESETS.get(sm_low)
        if preset_info and preset_info.get("pct") is not None:
            scale = max(0.60, min(2.40, float(preset_info["pct"]) / 100.0))
        elif sm_low == "custom":
            scale = max(0.60, min(2.40, float(cp) / 100.0))
        else:
            hd_ratio = min(w / 1920.0, h / 1080.0)
            scale = max(0.58, min(2.45, hd_ratio * 1.406))

        font_size = max(10, min(28, int(round(14.0 * (scale ** 0.62))) + fo))
        left_min = max(125, min(int(w * 0.24), int(round(195 * scale))))
        left_w = max(left_min, min(int(w * 0.26), int(round(272 * scale))))
        left_max = max(left_w + 60, int(w * 0.42))
        right_min = max(175, min(int(w * 0.30), int(round(260 * scale))))
        right_w = max(right_min, min(int(w * 0.31), int(round(355 * scale))))
        right_max = max(right_w + 80, int(w * 0.48))
        preview_sb = max(190, min(int(w * 0.34), int(round(335 * scale))))
        thumb_sz = max(44, min(160, int(round(64 * scale))))
        card_sz = max(52, min(172, int(round(cb * scale))))
        return {
            "scale": scale, "font_size": font_size,
            "left_min": left_min, "left_w": left_w, "left_max": left_max,
            "right_min": right_min, "right_w": right_w, "right_max": right_max,
            "preview_sb": preview_sb, "thumb_sz": thumb_sz, "card_sz": card_sz,
        }

    def _apply_display_scaling(self, w=None, h=None):
        if w is None or h is None:
            screen = self.screen() if hasattr(self, 'screen') and self.screen() else QApplication.primaryScreen()
            if not screen: return
            geom = screen.availableGeometry()
            w, h = geom.width(), geom.height()
        m = self.compute_responsive_metrics(w, h)
        CONFIG["UI_SCALE"] = m["scale"]
        CONFIG["UI_FONT_SIZE"] = m["font_size"]
        CONFIG["LEFT_PANEL_MIN"] = m["left_min"]
        CONFIG["LEFT_PANEL_WIDTH"] = m["left_w"]
        CONFIG["LEFT_PANEL_MAX"] = m["left_max"]
        CONFIG["RIGHT_PANEL_MIN"] = m["right_min"]
        CONFIG["RIGHT_PANEL_WIDTH"] = m["right_w"]
        CONFIG["RIGHT_PANEL_MAX"] = m["right_max"]
        CONFIG["THUMBNAIL_SIZE"] = m["thumb_sz"]
        self._active_card_size = m["card_sz"]
        self._last_metric_bucket = (w // 100, h // 90)

    def _mark_canvas_dirty_or_update(self, reset_zoom=False):
        """Defer expensive canvas scene rebuilds while Settings page covers the editor; repaint immediately otherwise."""
        if not getattr(self, 'ui_initialized', False):
            return
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 2:
            self._canvas_scale_dirty = True
            if reset_zoom:
                self._canvas_scale_reset_zoom = True
        else:
            self._canvas_scale_dirty = False
            self._canvas_scale_reset_zoom = False
            self.update_canvas(reset_zoom=reset_zoom)

    def refresh_full_ui_scale(self, reset_zoom=False):
        """Immediately re-scale every panel, font, icon, splitter, preview card, and canvas chrome in a single pass."""
        w = max(600, self.width()) if self.width() > 100 else None
        h = max(440, self.height()) if self.height() > 100 else None
        self._apply_display_scaling(w, h)
        self._preview_base_thumb_cache.clear()
        self.apply_theme(skip_responsive=True)
        rebuilt = self._apply_responsive_widget_sizes(w, h)
        if not rebuilt and getattr(self, 'ui_initialized', False):
            self.sync_placed_preview_strip(rebuild_icons=True)
        if not getattr(self, 'is_gallery_collapsed', False):
            QTimer.singleShot(0, self._recalculate_gallery_grid)
        self._mark_canvas_dirty_or_update(reset_zoom=reset_zoom)

    def _ensure_button_text_fits(self, btn):
        """Guarantee full, uncut text inside every button across 480p-4K font scales without excessive horizontal slack."""
        if btn is None:
            return
        text = btn.text() or ""
        f_size = CONFIG["UI_FONT_SIZE"]
        is_theme_btn = (btn.objectName() == "ThemeToggleBtn")
        pad_h = max(5, int(round(f_size * 0.45))) if is_theme_btn else max(6, int(round(f_size * 0.72)))
        if not text:
            sq = max(24, int(round(f_size * 2.15)))
            btn.setMinimumWidth(sq)
            return
        fw = get_font_weight_profile()
        btn_f_size = (f_size + 1) if btn.objectName() == "StartPrintBtn" else f_size
        font = QFont(btn.font())
        font.setPixelSize(btn_f_size)
        font.setWeight(fw["qt_head"] if btn.objectName() in ("ActionBtn", "StartPrintBtn", "PdfBtn", "OdtBtn") else fw["qt_ctrl"])
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(text)
        icon_extra = (btn.iconSize().width() + (5 if is_theme_btn else 7)) if (not btn.icon().isNull()) else 0
        slack = 4 if is_theme_btn else 8
        min_w = text_w + icon_extra + (pad_h * 2) + slack
        btn.setMinimumWidth(min_w)
        if is_theme_btn:
            btn.setMaximumWidth(min_w + 4)

    def _apply_responsive_widget_sizes(self, w=None, h=None):
        if not hasattr(self, 'left_panel'): return False
        _strip_rebuilt = False
        if w is None or h is None:
            w = max(600, self.width())
            h = max(440, self.height())
        f_size = CONFIG["UI_FONT_SIZE"]
        scale = CONFIG["UI_SCALE"]
        compact = (w < 960 or h < 620)

        pad = max(3, int(round((4 if compact else 6) * scale)))
        spc = max(3, int(round((4 if compact else 7) * scale)))
        self.left_layout.setContentsMargins(pad, pad, pad, pad)
        self.left_layout.setSpacing(spc)
        self.right_layout.setContentsMargins(pad, pad, pad, pad)
        self.right_layout.setSpacing(spc)
        if hasattr(self, 'splitter'):
            self.splitter.setHandleWidth(max(5, min(12, int(round(6 * scale)))))
        if hasattr(self, 'left_vsplitter'):
            self.left_vsplitter.setHandleWidth(max(5, min(10, int(round(5 * scale)))))
        if hasattr(self, 'tree'):
            self.tree.setIndentation(max(11, int(round(14 * scale))))
            tree_ico = max(12, int(round(f_size * 0.90)))
            self.tree.setIconSize(QSize(tree_ico, tree_ico))
        if hasattr(self, 'folder_box'):
            self.folder_box.setMinimumHeight(max(96, int(h * 0.18)))
        if hasattr(self, 'gallery_box'):
            self.gallery_box.setMinimumHeight(max(105, int(h * 0.20)))
        self.gallery.setMinimumHeight(max(72, int(h * 0.16)))
        self.btn_choose_folder.setText("Folder..." if compact else "Choose Folder...")
        self.btn_prev_page.setText("Prev" if compact else "Prev Sheet")
        self.btn_next_page.setText("Next" if compact else "Next Sheet")

        if hasattr(self, 'btn_gallery_edge_toggle'):
            ew = max(16, min(32, int(round(20 * scale))))
            eh = max(56, min(140, int(round(76 * scale))))
            eico = max(12, min(26, int(round(14 * scale))))
            self.btn_gallery_edge_toggle.setFixedSize(ew, eh)
            self.btn_gallery_edge_toggle.setIconSize(QSize(eico, eico))
            if hasattr(self, 'edge_strip_frame'):
                self.edge_strip_frame.setFixedWidth(ew)
            self._sync_collapsed_edge_margins()
            self._update_gallery_toggle_button()

        if hasattr(self, 'btn_top_tray_toggle'):
            tw_btn = max(26, min(52, int(round(32 * scale))))
            th_btn = max(22, min(42, int(round(f_size * 1.85))))
            tico = max(12, min(24, int(round(13 * scale))))
            self.btn_top_tray_toggle.setFixedSize(tw_btn, th_btn)
            self.btn_top_tray_toggle.setIconSize(QSize(tico, tico))
            self._update_top_tray_toggle_button()

        if hasattr(self, 'placed_preview_panel'):
            bar_h = max(30, int(round(f_size * 2.55)))
            self.canvas_bottom_bar.setFixedHeight(bar_h)
            sq_sm = max(22, min(48, int(round(26 * scale))))
            sq_undo_w = max(24, min(52, int(round(30 * scale))))
            ico_bar = max(12, min(28, int(round(14 * scale))))
            for ib in (self.btn_canvas_zoom_out, self.btn_canvas_zoom_in):
                ib.setFixedSize(sq_sm, sq_sm)
                ib.setIconSize(QSize(ico_bar, ico_bar))
            for ub in (self.btn_undo, self.btn_redo):
                ub.setFixedSize(sq_undo_w, sq_sm)
                ub.setIconSize(QSize(ico_bar, ico_bar))
            self.slider_canvas_zoom.setFixedWidth(max(90, min(int(w * 0.22), int(round(150 * scale)))))
            self.btn_canvas_zoom_reset.setMinimumWidth(max(44, int(round(f_size * 3.6))))
            card_sz = getattr(self, '_active_card_size', max(52, min(172, int(round(CONFIG.get("PREVIEW_CARD_BASE", 76) * scale)))))
            old_card = getattr(self.placed_preview_list, '_card_size', 0)
            self.placed_preview_list._apply_row_mode(self.preview_strip_rows, card_size=card_sz)
            if old_card != card_sz and getattr(self, 'ui_initialized', False):
                self._preview_base_thumb_cache.clear()
                self.sync_placed_preview_strip(rebuild_icons=True)
                _strip_rebuilt = True

        swatch_d = max(16, min(32, (int(round(f_size * 1.38)) // 2) * 2))
        self._active_swatch_d = swatch_d
        sw_spc = max(3, min(8, int(round(4 * scale))))
        if hasattr(self, '_swatch_layout'):
            self._swatch_layout.setSpacing(sw_spc)
        for sw_btn in getattr(self, 'accent_swatch_buttons', {}).values():
            sw_btn.setFixedSize(swatch_d, swatch_d)
        self._style_accent_swatches(diameter=swatch_d)

        set_sq = max(26, min(52, int(round(f_size * 2.25))))
        if hasattr(self, 'btn_settings'):
            set_ico = max(14, min(30, int(round(f_size * 1.2))))
            self.btn_settings.setFixedSize(set_sq, set_sq)
            self.btn_settings.setIconSize(QSize(set_ico, set_ico))
        gap_w = max(10, min(28, int(round(12 * scale))))
        if hasattr(self, '_theme_settings_spacer'):
            self._theme_settings_spacer.changeSize(gap_w, 1, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)
            if hasattr(self, '_theme_layout'):
                self._theme_layout.setSpacing(max(4, min(10, int(round(5 * scale)))))
                self._theme_layout.invalidate()

        for btn in (
            self.btn_up_folder, self.btn_choose_folder, self.btn_refresh_folder,
            self.btn_clear, self.btn_prev_page, self.btn_next_page,
            self.btn_mode_size, self.btn_mode_tile,
            self.btn_theme, self.btn_refresh_printers, self.btn_all_driver_opts,
            self.btn_save_cups_defaults, self.btn_preview, self.btn_save_pdf, self.btn_save_odt
        ):
            self._ensure_button_text_fits(btn)

        folder_btn_need = self.btn_up_folder.minimumWidth() + self.btn_choose_folder.minimumWidth() + int(round(34 * scale))
        eff_left_min = max(CONFIG["LEFT_PANEL_MIN"], min(int(w * 0.36), folder_btn_need))
        self.left_panel.setMinimumWidth(eff_left_min)
        self.left_panel.setMaximumWidth(max(CONFIG["LEFT_PANEL_MAX"], eff_left_min + int(round(120 * scale))))

        sw_cnt = max(1, len(getattr(self, 'accent_swatch_buttons', {})))
        swatches_need = sw_cnt * swatch_d + max(0, sw_cnt - 1) * sw_spc
        theme_bar_need = swatches_need + self.btn_theme.minimumWidth() + gap_w + set_sq + (pad * 2) + int(round(26 * scale))
        eff_right_min = max(CONFIG["RIGHT_PANEL_MIN"], min(int(w * 0.38), theme_bar_need))
        self.right_panel.setMinimumWidth(eff_right_min)
        self.right_panel.setMaximumWidth(max(CONFIG["RIGHT_PANEL_MAX"], eff_right_min + int(round(120 * scale))))
        if hasattr(self, 'splitter') and getattr(self, 'ui_initialized', False):
            cur_sz = self.splitter.sizes()
            if len(cur_sz) == 3 and cur_sz[2] < eff_right_min:
                deficit = eff_right_min - cur_sz[2]
                if cur_sz[1] - deficit >= 200:
                    self.splitter.setSizes([cur_sz[0], cur_sz[1] - deficit, eff_right_min])

        spin_m_w = max(54, min(145, int(round(f_size * 5.6))))
        for sp in (self.spin_m_top, self.spin_m_left, self.spin_m_bottom, self.spin_m_right):
            sp.setFixedWidth(spin_m_w)

        popup_w = max(150, min(int(w * 0.30), int(round(265 * scale))))
        for cb in getattr(self, '_right_combos', []):
            v = cb.view()
            if v: v.setMinimumWidth(popup_w)

        self._update_brand_label()
        self._update_workspace_label()
        if hasattr(self, 'preview_page'):
            self.preview_page.apply_responsive_metrics(f_size, scale, w)
        if hasattr(self, 'settings_page'):
            self.settings_page.apply_responsive_metrics(f_size, scale, w)
        return _strip_rebuilt

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not getattr(self, 'ui_initialized', False):
            return
        w, h = event.size().width(), event.size().height()
        bucket = (w // 100, h // 90)
        if bucket != getattr(self, '_last_metric_bucket', None):
            old_font = CONFIG["UI_FONT_SIZE"]
            old_scale = CONFIG["UI_SCALE"]
            self._apply_display_scaling(w, h)
            if CONFIG["UI_FONT_SIZE"] != old_font or abs(CONFIG["UI_SCALE"] - old_scale) >= 0.08:
                self.apply_theme(skip_responsive=True)
            self._apply_responsive_widget_sizes(w, h)
            if not getattr(self, '_left_vsplit_user_adjusted', False):
                self._apply_default_left_vsplit(total_h=h)
            QTimer.singleShot(0, self._recalculate_gallery_grid)

    def _on_startup_layout_settled(self):
        if not getattr(self, '_screen_signal_connected', False):
            wh = self.windowHandle()
            if wh is not None and hasattr(wh, 'screenChanged'):
                try:
                    wh.screenChanged.connect(lambda _scr: QTimer.singleShot(50, self.refresh_full_ui_scale))
                    self._screen_signal_connected = True
                except Exception:
                    pass
        self._apply_responsive_widget_sizes()
        if not getattr(self, '_left_vsplit_restored', False):
            self._apply_default_left_vsplit()
        if not getattr(self, 'is_gallery_collapsed', False):
            self._recalculate_gallery_grid()
        if self.scene and self.scene.sceneRect().width() > 0:
            self.view.fit_canvas()

    def _configure_right_combo(self, combo):
        if not hasattr(self, '_right_combos'):
            self._right_combos = []
        self._right_combos.append(combo)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(8)
        sp = combo.sizePolicy()
        sp.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
        combo.setSizePolicy(sp)
        view = combo.view()
        if view:
            view.setMinimumWidth(max(150, int(round(265 * CONFIG.get("UI_SCALE", 1.0)))))
        combo.currentTextChanged.connect(combo.setToolTip)
        combo.setToolTip(combo.currentText())
        
    def initUI(self):
        self.main_stack = QStackedWidget()
        
        # ==================== PAGE 0: STUDIO WORKSPACE ====================
        studio_page = QWidget()
        self.studio_main_layout = QHBoxLayout(studio_page)
        main_layout = self.studio_main_layout
        main_layout.setContentsMargins(0 if self.is_gallery_collapsed else 6, 6, 6, 6); main_layout.setSpacing(0)
        
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(6)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.splitterMoved.connect(lambda _p, _i: self._gallery_reflow_timer.start())
        
        # --- LEFT PANEL ---
        self.left_panel = QWidget(); self.left_layout = QVBoxLayout(self.left_panel)
        left_panel, left_layout = self.left_panel, self.left_layout
        left_panel.setMinimumWidth(CONFIG["LEFT_PANEL_MIN"]); left_panel.setMaximumWidth(CONFIG["LEFT_PANEL_MAX"])
        left_layout.setContentsMargins(6, 6, 6, 6); left_layout.setSpacing(6)
        
        # Top-Left Program Brand Title (prominent, easy-to-read masthead)
        self.lbl_app_brand = QLabel("Linux Print Studio")
        self.lbl_app_brand.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_app_brand.setMinimumWidth(80)
        self.lbl_app_brand.setToolTip("Linux Native Document & Photo Studio")
        left_layout.addWidget(self.lbl_app_brand)
        
        # Vertical splitter balancing Folder Browser (top) & Gallery (bottom ~50% height, freely draggable)
        self.left_vsplitter = QSplitter(Qt.Orientation.Vertical)
        self.left_vsplitter.setHandleWidth(5)
        self.left_vsplitter.setChildrenCollapsible(False)
        self.left_vsplitter.splitterMoved.connect(self._on_left_vsplitter_moved)

        # Folder Box: Up + Choose Folder + Active Folder Name + Compact Folder Tree
        self.folder_box = QFrame()
        self.folder_box.setObjectName("FolderBox")
        folder_box_layout = QVBoxLayout(self.folder_box)
        folder_box_layout.setContentsMargins(4, 4, 4, 4)
        folder_box_layout.setSpacing(4)
        
        folder_top_btns = QHBoxLayout(); folder_top_btns.setContentsMargins(0, 0, 0, 0); folder_top_btns.setSpacing(5)
        self.btn_up_folder = QPushButton("Up"); self.btn_up_folder.setObjectName("AccentBtn"); self.btn_up_folder.setToolTip("Go to parent folder"); self.btn_up_folder.clicked.connect(self.go_up_folder); self.btn_up_folder.setEnabled(False)
        self.btn_choose_folder = QPushButton("Choose Folder..."); self.btn_choose_folder.setObjectName("AccentBtn"); self.btn_choose_folder.setToolTip("Select the main folder containing your photos and documents"); self.btn_choose_folder.clicked.connect(self.change_workspace)
        folder_top_btns.addWidget(self.btn_up_folder)
        folder_top_btns.addWidget(self.btn_choose_folder, stretch=1)
        folder_box_layout.addLayout(folder_top_btns)
        
        root_label_txt = os.path.basename(self.workspace_root) or self.workspace_root
        self.lbl_workspace = QLabel(root_label_txt)
        self.lbl_workspace.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_workspace.setMinimumWidth(48)
        self.lbl_workspace.setToolTip(format_safe_display_path(self.workspace_root))
        folder_box_layout.addWidget(self.lbl_workspace)
        
        self.dir_model = QFileSystemModel()
        self._dir_icon_provider = ThemedFileIconProvider("#F8FAFC" if self.is_dark_mode else "#091426", 13)
        self.dir_model.setIconProvider(self._dir_icon_provider)
        self.dir_model.setFilter(QDir.Filter.NoDotAndDotDot | QDir.Filter.AllDirs); self.dir_model.setRootPath(self.workspace_root)
        self.tree = QTreeView(); self.tree.setObjectName("FolderTree")
        self.tree.setModel(self.dir_model); self.tree.setRootIndex(self.dir_model.index(self.workspace_root)); self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True); self.tree.setIndentation(14); self.tree.setAnimated(False)
        self.tree.setIconSize(QSize(13, 13))
        self.tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        for i in range(1, 4): self.tree.hideColumn(i) 
        self.tree.clicked.connect(self.on_tree_clicked)
        folder_box_layout.addWidget(self.tree, stretch=1)
        self.left_vsplitter.addWidget(self.folder_box)

        # Gallery Box: Filter Bar + Tight Auto-Reflowing Thumbnail Grid (~50% of total left-pane height)
        self.gallery_box = QWidget(); self.gallery_box.setObjectName("scrollBg")
        gallery_box_layout = QVBoxLayout(self.gallery_box)
        gallery_box_layout.setContentsMargins(0, 2, 0, 0)
        gallery_box_layout.setSpacing(4)

        filter_row = QHBoxLayout(); filter_row.setContentsMargins(0, 0, 0, 0); filter_row.setSpacing(5)
        self.edit_gallery_filter = QLineEdit()
        self.edit_gallery_filter.setPlaceholderText("Filter files...")
        self._act_clear_gallery_filter = attach_themed_clear_action(self.edit_gallery_filter)
        self.edit_gallery_filter.textChanged.connect(self.filter_gallery_items)
        self.btn_refresh_folder = QPushButton("")
        self.btn_refresh_folder.setObjectName("AccentBtn")
        self.btn_refresh_folder.setToolTip("Refresh current folder")
        self.btn_refresh_folder.clicked.connect(lambda: self.load_images_from_folder(self.current_folder))
        filter_row.addWidget(self.edit_gallery_filter, stretch=1)
        filter_row.addWidget(self.btn_refresh_folder)
        gallery_box_layout.addLayout(filter_row)
        
        self.gallery = QListWidget(); self.gallery.setObjectName("GalleryList"); self.gallery.setViewMode(QListView.ViewMode.IconMode)
        self.gallery.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.gallery.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.gallery.setContentsMargins(0, 0, 0, 0)
        self.gallery.setGridSize(QSize(CONFIG["THUMBNAIL_SIZE"], CONFIG["THUMBNAIL_SIZE"]))
        self.gallery.setIconSize(QSize(CONFIG["THUMBNAIL_SIZE"] - 4, CONFIG["THUMBNAIL_SIZE"] - 4))
        self.gallery.setSpacing(0)
        self.gallery.setUniformItemSizes(True); self.gallery.setResizeMode(QListView.ResizeMode.Adjust); self.gallery.setMovement(QListView.Movement.Static)
        self.gallery.setDragEnabled(True); self.gallery.setMinimumHeight(80)
        self.gallery.setToolTip("Double-click or drag to Sheet • Widen panel for more columns • Ctrl + Wheel to resize thumbnails")
        self.gallery.viewport().installEventFilter(self)
        self.gallery.itemDoubleClicked.connect(lambda item: self.import_file_to_canvas(item.data(Qt.ItemDataRole.UserRole)))
        self.gallery.itemSelectionChanged.connect(self._on_gallery_selection_changed)
        gallery_box_layout.addWidget(self.gallery, stretch=1)
        self.left_vsplitter.addWidget(self.gallery_box)

        self.left_vsplitter.setStretchFactor(0, 1)
        self.left_vsplitter.setStretchFactor(1, 1)
        self._left_vsplit_restored = False
        saved_vsizes = self.settings.value("left_vsplitter_sizes")
        if saved_vsizes and len(saved_vsizes) == 2:
            try:
                v_ints = [int(x) for x in saved_vsizes]
                if v_ints[0] >= 80 and v_ints[1] >= 90:
                    self.left_vsplitter.setSizes(v_ints)
                    self._left_vsplit_restored = True
                    self._left_vsplit_user_adjusted = True
            except Exception:
                pass
        if not self._left_vsplit_restored:
            self._apply_default_left_vsplit()
        left_layout.addWidget(self.left_vsplitter, stretch=1)
        
        self.label_file_info = QLabel("Selected: None"); self.label_file_info.setWordWrap(True)
        left_layout.addWidget(self.label_file_info)

        self.btn_clear = QPushButton("Clear Sheet"); self.btn_clear.setObjectName("DangerBtn"); self.btn_clear.setToolTip("Remove all items from the sheet"); self.btn_clear.clicked.connect(self.clear_canvas); left_layout.addWidget(self.btn_clear)

        # --- CENTER CANVAS PANEL ---
        center_panel = QWidget()
        self.center_outer_layout = QHBoxLayout(center_panel)
        center_outer = self.center_outer_layout
        center_outer.setContentsMargins(0, 4, 4, 4); center_outer.setSpacing(3)
        center_panel.setMinimumWidth(220)

        # Mid-edge vertical arrow handle flush with x=0 when collapsed so maximized left-edge clicks always hit!
        self.edge_strip_frame = QWidget()
        self.edge_strip_frame.setObjectName("scrollBg")
        self.edge_strip_frame.setFixedWidth(20)
        self.edge_strip_frame.installEventFilter(self)
        edge_col = QVBoxLayout(self.edge_strip_frame); edge_col.setContentsMargins(0, 0, 0, 0); edge_col.setSpacing(0)
        edge_col.addStretch(1)
        self.btn_gallery_edge_toggle = QPushButton("")
        self.btn_gallery_edge_toggle.setObjectName("EdgeToggleBtn")
        self.btn_gallery_edge_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_gallery_edge_toggle.setFixedSize(20, 76)
        self.btn_gallery_edge_toggle.setIconSize(QSize(14, 14))
        self.btn_gallery_edge_toggle.setToolTip("Collapse Gallery Panel (Ctrl+B)")
        self.btn_gallery_edge_toggle.clicked.connect(lambda: self.toggle_gallery_panel())
        edge_col.addWidget(self.btn_gallery_edge_toggle)
        edge_col.addStretch(1)
        center_outer.addWidget(self.edge_strip_frame)

        center_layout = QVBoxLayout(); center_layout.setContentsMargins(0, 0, 0, 0); center_layout.setSpacing(5)
        center_outer.addLayout(center_layout, stretch=1)

        # 1. Symmetrical Pagination Bar (hosts compact Top Tray collapse arrow so zero canvas space is used)
        self.pagination_bar = QWidget(); page_bar_layout = QHBoxLayout(self.pagination_bar); page_bar_layout.setContentsMargins(8, 4, 8, 4); page_bar_layout.setSpacing(6)
        self.btn_prev_page = QPushButton("Prev Sheet"); self.btn_prev_page.clicked.connect(self.prev_page)
        self.lbl_page_info = QLabel("Sheet 1 of 1"); self.lbl_page_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_top_tray_toggle = QPushButton("")
        self.btn_top_tray_toggle.setObjectName("TopTrayToggleBtn")
        self.btn_top_tray_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_top_tray_toggle.setFixedSize(32, 26)
        self.btn_top_tray_toggle.setIconSize(QSize(13, 13))
        self.btn_top_tray_toggle.setToolTip("Collapse Top Preview Tray (Ctrl+T)")
        self.btn_top_tray_toggle.setVisible(False)
        self.btn_top_tray_toggle.clicked.connect(lambda: self.toggle_top_preview_panel())
        self.btn_next_page = QPushButton("Next Sheet"); self.btn_next_page.clicked.connect(self.next_page)
        page_bar_layout.addWidget(self.btn_prev_page)
        page_bar_layout.addStretch()
        page_bar_layout.addWidget(self.lbl_page_info)
        page_bar_layout.addWidget(self.btn_top_tray_toggle)
        page_bar_layout.addStretch()
        page_bar_layout.addWidget(self.btn_next_page)
        center_layout.addWidget(self.pagination_bar)

        # 2. Slim Top Placed Items Preview Tray (thumbnail strip only — reclaims maximum canvas height; right-click to edit)
        self.placed_preview_panel = QFrame(); self.placed_preview_panel.setObjectName("PlacedPreviewPanel")
        tray_layout = QVBoxLayout(self.placed_preview_panel); tray_layout.setContentsMargins(4, 3, 4, 3); tray_layout.setSpacing(0)

        self.placed_preview_list = PlacedPreviewListWidget(self)
        self.placed_preview_list.itemSelectionChanged.connect(self._on_placed_preview_selection_changed)
        tray_layout.addWidget(self.placed_preview_list)
        self.placed_preview_panel.setVisible(False)
        center_layout.addWidget(self.placed_preview_panel)

        # 3. Interactive Sheet Canvas
        self.view = CanvasView(self); self.scene = QGraphicsScene(); self.view.setScene(self.scene)
        self.view.zoomChanged.connect(self._on_canvas_zoom_changed)
        center_layout.addWidget(self.view, stretch=1)

        # 4. Bottom Canvas Toolbar (Undo / Redo arrow buttons + Zoom Slider)
        self.canvas_bottom_bar = QFrame(); self.canvas_bottom_bar.setObjectName("CanvasToolBar")
        bottom_bar_layout = QHBoxLayout(self.canvas_bottom_bar); bottom_bar_layout.setContentsMargins(8, 2, 8, 2); bottom_bar_layout.setSpacing(6)

        self.btn_undo = QPushButton(""); self.btn_undo.setObjectName("ToolIconBtn"); self.btn_undo.setFixedSize(28, 26)
        self.btn_undo.setToolTip("Undo (Ctrl+Z)"); self.btn_undo.clicked.connect(lambda: self.undo(from_button=True))
        self.btn_redo = QPushButton(""); self.btn_redo.setObjectName("ToolIconBtn"); self.btn_redo.setFixedSize(28, 26)
        self.btn_redo.setToolTip("Redo (Ctrl+Y)"); self.btn_redo.clicked.connect(lambda: self.redo(from_button=True))

        self.btn_canvas_zoom_out = QPushButton("-"); self.btn_canvas_zoom_out.setObjectName("ToolBtn"); self.btn_canvas_zoom_out.setFixedSize(26, 26)
        self.btn_canvas_zoom_out.setToolTip("Zoom Out (Ctrl+-)"); self.btn_canvas_zoom_out.clicked.connect(lambda: self._zoom_active_view_step(1.0 / 1.12))
        self.slider_canvas_zoom = SmoothSlider(Qt.Orientation.Horizontal)
        self.slider_canvas_zoom.setRange(25, 400); self.slider_canvas_zoom.setValue(100); self.slider_canvas_zoom.setSingleStep(5); self.slider_canvas_zoom.setPageStep(25)
        self.slider_canvas_zoom.setFixedWidth(145)
        self.slider_canvas_zoom.setToolTip("Canvas Zoom (25% – 400% • 100% = Fit)")
        self.slider_canvas_zoom.valueChanged.connect(self._on_zoom_slider_changed)
        self.btn_canvas_zoom_in = QPushButton("+"); self.btn_canvas_zoom_in.setObjectName("ToolBtn"); self.btn_canvas_zoom_in.setFixedSize(26, 26)
        self.btn_canvas_zoom_in.setToolTip("Zoom In (Ctrl++)"); self.btn_canvas_zoom_in.clicked.connect(lambda: self._zoom_active_view_step(1.12))
        self.btn_canvas_zoom_reset = QPushButton("Fit"); self.btn_canvas_zoom_reset.setObjectName("ToolBtn")
        self.btn_canvas_zoom_reset.setToolTip("Reset Canvas Zoom to Fit Sheet (Ctrl+0)")
        self.btn_canvas_zoom_reset.clicked.connect(self._reset_active_view_zoom)

        bottom_bar_layout.addWidget(self.btn_undo)
        bottom_bar_layout.addWidget(self.btn_redo)
        bottom_bar_layout.addStretch(1)
        bottom_bar_layout.addWidget(self.btn_canvas_zoom_out)
        bottom_bar_layout.addWidget(self.slider_canvas_zoom)
        bottom_bar_layout.addWidget(self.btn_canvas_zoom_in)
        bottom_bar_layout.addWidget(self.btn_canvas_zoom_reset)
        center_layout.addWidget(self.canvas_bottom_bar)

        # --- RIGHT SETTINGS PANEL ---
        self.right_panel = QWidget(); self.right_layout = QVBoxLayout(self.right_panel)
        right_panel, right_layout = self.right_panel, self.right_layout
        right_panel.setMinimumWidth(CONFIG["RIGHT_PANEL_MIN"]); right_panel.setMaximumWidth(CONFIG["RIGHT_PANEL_MAX"])
        right_layout.setContentsMargins(6, 6, 6, 6); right_layout.setSpacing(6)

        self._theme_layout = QHBoxLayout(); self._theme_layout.setContentsMargins(0, 0, 0, 0); self._theme_layout.setSpacing(5)
        theme_layout = self._theme_layout
        self._swatch_layout = QHBoxLayout(); self._swatch_layout.setContentsMargins(0, 0, 0, 0); self._swatch_layout.setSpacing(4)
        self.accent_swatch_buttons = {}
        for key, pal in ACCENT_PALETTES.items():
            sw = QPushButton("")
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.setFixedSize(20, 20)
            sw.setToolTip(f"Accent Palette: {pal['name']}")
            sw.clicked.connect(lambda checked=False, k=key: self.set_accent_palette(k))
            self.accent_swatch_buttons[key] = sw
            self._swatch_layout.addWidget(sw)
        theme_layout.addLayout(self._swatch_layout)
        theme_layout.addStretch(1)
        self.btn_theme = QPushButton("Light Theme" if self.is_dark_mode else "Dark Theme"); self.btn_theme.setObjectName("ThemeToggleBtn")
        self.btn_theme.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.setToolTip("Switch between Dark and Light theme")
        self.btn_theme.clicked.connect(self.toggle_theme)
        theme_layout.addWidget(self.btn_theme)
        self._theme_settings_spacer = QSpacerItem(12, 1, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)
        theme_layout.addItem(self._theme_settings_spacer)
        self.btn_settings = QPushButton("")
        self.btn_settings.setObjectName("AccentIconBtn")
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.setToolTip("Studio Settings & UI Scaling (Ctrl+,)")
        self.btn_settings.clicked.connect(self.show_settings_page)
        theme_layout.addWidget(self.btn_settings)
        right_layout.addLayout(theme_layout)

        self.tabs = QTabWidget(); self.tabs.currentChanged.connect(self._on_settings_tab_changed); right_layout.addWidget(self.tabs)
        
        # Tab 1: Photos
        tab_photo_widget = QWidget(); tab_photo_widget.setObjectName("scrollBg"); self.layout_photo = QFormLayout(tab_photo_widget)
        self.layout_photo.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.layout_photo.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.layout_photo.setContentsMargins(10, 10, 10, 10); self.layout_photo.setSpacing(11)

        # Side-by-side mode switch: Photo Sizes | Tiles (clean single-line segmented pill)
        mode_row_w = QWidget(); mode_row_w.setObjectName("scrollBg")
        mode_row = QHBoxLayout(mode_row_w); mode_row.setContentsMargins(0, 0, 0, 2); mode_row.setSpacing(0)
        self.btn_mode_size = QPushButton("Photo Sizes")
        self.btn_mode_size.setObjectName("SegLeftBtn")
        self.btn_mode_size.setCheckable(True)
        self.btn_mode_size.setChecked(True)
        self.btn_mode_size.setToolTip("Place fixed physical photo dimensions (Passport, ID, 4x6, Custom mm)")
        self.btn_mode_size.clicked.connect(lambda: self.set_layout_mode("size"))
        self.btn_mode_tile = QPushButton("Tiles")
        self.btn_mode_tile.setObjectName("SegRightBtn")
        self.btn_mode_tile.setCheckable(True)
        self.btn_mode_tile.setChecked(False)
        self.btn_mode_tile.setToolTip("Divide the entire printable sheet evenly into full-canvas tiles (1, 2, 4, 6, 8 or Custom Grid)")
        self.btn_mode_tile.clicked.connect(lambda: self.set_layout_mode("tile"))
        mode_row.addWidget(self.btn_mode_size, stretch=1)
        mode_row.addWidget(self.btn_mode_tile, stretch=1)
        self.layout_photo.addRow(mode_row_w)

        # Fixed physical photo presets (Photo Sizes mode)
        self.lbl_photo_size = QLabel("Print Size:")
        self.combo_photo = QComboBox()
        self.photo_presets = [
            ("Stamp Photo (20 x 25 mm)", 20, 25),
            ("Small ID (25 x 30 mm)", 25, 30),
            ("Medium ID (30 x 40 mm)", 30, 40),
            ("Passport - Standard (35 x 45 mm)", 35, 45),
            ("Passport - US (51 x 51 mm)", 51, 51),
            ("Passport - India (35 x 35 mm)", 35, 35),
            ("Wallet Size (64 x 89 mm)", 64, 89),
            ("Square 4x4 in (102 x 102 mm)", 102, 102),
            ("Standard 4x6 in (102 x 152 mm)", 102, 152),
            ("Custom Size", 0, 0),
        ]
        for name, w, h in self.photo_presets: self.combo_photo.addItem(name, (w, h))
        self.combo_photo.setCurrentIndex(min(CONFIG["DEFAULT_PHOTO_SIZE"], len(self.photo_presets) - 1))
        self.combo_photo.currentIndexChanged.connect(self.on_photo_type_changed)
        self._configure_right_combo(self.combo_photo)
        self.layout_photo.addRow(self.lbl_photo_size, self.combo_photo)

        self.spin_custom_w = QSpinBox(); self.spin_custom_w.setRange(10, 500); self.spin_custom_w.setValue(50); self.spin_custom_w.setSuffix(" mm"); self.spin_custom_w.valueChanged.connect(self._size_debounce_timer.start)
        self.label_custom_w = QLabel("Custom Width:")
        self.spin_custom_h = QSpinBox(); self.spin_custom_h.setRange(10, 500); self.spin_custom_h.setValue(50); self.spin_custom_h.setSuffix(" mm"); self.spin_custom_h.valueChanged.connect(self._size_debounce_timer.start)
        self.label_custom_h = QLabel("Custom Height:")
        self.layout_photo.addRow(self.label_custom_w, self.spin_custom_w); self.layout_photo.addRow(self.label_custom_h, self.spin_custom_h)

        # Full-canvas sheet tiles (Tiles mode: 1, 2, 4, 6, 8 + Custom Cols x Rows)
        self.lbl_tile_layout = QLabel("Sheet Tiles:")
        self.combo_tiles = QComboBox()
        self.tile_presets = [
            ("1 Tile (Full Sheet)", 1, 1),
            ("2 Tiles (1 x 2)", 1, 2),
            ("4 Tiles (2 x 2)", 2, 2),
            ("6 Tiles (2 x 3)", 2, 3),
            ("8 Tiles (2 x 4)", 2, 4),
            ("Custom Grid...", 0, 0),
        ]
        for name, tc, tr in self.tile_presets: self.combo_tiles.addItem(name, (tc, tr))
        self.combo_tiles.setCurrentIndex(CONFIG.get("DEFAULT_TILE_PRESET", 0))
        self.combo_tiles.currentIndexChanged.connect(self.on_tile_type_changed)
        self._configure_right_combo(self.combo_tiles)
        self.layout_photo.addRow(self.lbl_tile_layout, self.combo_tiles)

        self.label_custom_grid = QLabel("Custom Grid:")
        self.widget_custom_grid = QWidget(); self.widget_custom_grid.setObjectName("scrollBg")
        cg_row = QHBoxLayout(self.widget_custom_grid); cg_row.setContentsMargins(0, 0, 0, 0); cg_row.setSpacing(6)
        self.spin_tile_cols = QSpinBox(); self.spin_tile_cols.setRange(1, 8); self.spin_tile_cols.setValue(2); self.spin_tile_cols.setSuffix(" cols"); self.spin_tile_cols.valueChanged.connect(self._size_debounce_timer.start)
        lbl_x = QLabel("×"); lbl_x.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_tile_rows = QSpinBox(); self.spin_tile_rows.setRange(1, 8); self.spin_tile_rows.setValue(2); self.spin_tile_rows.setSuffix(" rows"); self.spin_tile_rows.valueChanged.connect(self._size_debounce_timer.start)
        cg_row.addWidget(self.spin_tile_cols, stretch=1); cg_row.addWidget(lbl_x); cg_row.addWidget(self.spin_tile_rows, stretch=1)
        self.layout_photo.addRow(self.label_custom_grid, self.widget_custom_grid)

        self.check_photo_landscape = QCheckBox("Rotate Slot (Swap W/H)"); self.check_photo_landscape.stateChanged.connect(self._on_rotate_slot_toggled)
        self.layout_photo.addRow(self.check_photo_landscape)

        self.combo_fit_mode = QComboBox(); self.combo_fit_mode.addItems(["Fill Slot (Crop Edges)", "Fit Entire Image", "Stretch to Fill"])
        self.combo_fit_mode.setCurrentIndex(CONFIG["DEFAULT_FIT_MODE"]); self.combo_fit_mode.currentIndexChanged.connect(self.apply_global_fit_mode)
        self._configure_right_combo(self.combo_fit_mode)
        self.layout_photo.addRow("Image Fit:", self.combo_fit_mode)

        self.spin_spacing = QSpinBox(); self.spin_spacing.setRange(0, 50); self.spin_spacing.setValue(CONFIG["DEFAULT_SPACING_MM"]); self.spin_spacing.valueChanged.connect(self._on_photo_spacing_changed)
        self.layout_photo.addRow("Gap Between (mm):", self.spin_spacing)
        
        self.check_print_borders = QCheckBox("Print Cell Borders (Dashed)"); self.check_print_borders.stateChanged.connect(self._on_photo_visual_setting_changed); self.layout_photo.addRow(self.check_print_borders)
        self.check_print_crop_marks = QCheckBox("Print Corner Crop Marks"); self.check_print_crop_marks.stateChanged.connect(self._on_photo_visual_setting_changed); self.layout_photo.addRow(self.check_print_crop_marks)

        self.combo_sharpen = QComboBox(); self.combo_sharpen.addItems(["None (Off)", "Low (Matte / Rag Papers)", "Standard (General Photo)", "High (Glossy / Luster)"])
        self.combo_sharpen.setCurrentIndex(CONFIG["DEFAULT_SHARPENING"]); self.combo_sharpen.currentIndexChanged.connect(self._on_photo_visual_setting_changed)
        self._configure_right_combo(self.combo_sharpen)
        self.layout_photo.addRow("Sharpening:", self.combo_sharpen)

        self.combo_icc = QComboBox(); self.combo_icc.addItem("sRGB Standard (Driver Managed)"); self.combo_icc.addItem("Simulate Matte Paper Profile")
        if self.custom_icc_path: self.combo_icc.addItem(f"Custom: {os.path.basename(self.custom_icc_path)}")
        self.combo_icc.addItem("Load Custom .ICC Profile..."); self.combo_icc.currentIndexChanged.connect(self.handle_icc_change)
        self._configure_right_combo(self.combo_icc)
        self.layout_photo.addRow("ICC Profile:", self.combo_icc)

        self.combo_intent = QComboBox(); self.combo_intent.addItems(["Perceptual (Gamut Compression)", "Relative Colorimetric (BPC)", "Saturation (Vivid Tones)", "Absolute Colorimetric"])
        self.combo_intent.currentIndexChanged.connect(self._on_photo_visual_setting_changed)
        self._configure_right_combo(self.combo_intent)
        self.layout_photo.addRow("Color Intent:", self.combo_intent)

        self.check_soft_proof = QCheckBox("Soft Proof on Canvas"); self.check_soft_proof.stateChanged.connect(self._on_photo_visual_setting_changed); self.layout_photo.addRow(self.check_soft_proof)

        scroll_photo = QScrollArea(); scroll_photo.setWidgetResizable(True); scroll_photo.setWidget(tab_photo_widget); scroll_photo.setFrameShape(QScrollArea.Shape.NoFrame)
        self.tabs.addTab(scroll_photo, "Photos"); self.on_photo_type_changed()

        # Tab 2: Documents & Plain Text (shared layout, quality, mode & text styling — isolated from Photos)
        tab_doc_widget = QWidget(); tab_doc_widget.setObjectName("scrollBg"); layout_doc = QFormLayout(tab_doc_widget)
        layout_doc.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        layout_doc.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        layout_doc.setContentsMargins(10, 10, 10, 10); layout_doc.setSpacing(12)

        self.combo_doc_layout = QComboBox()
        self.doc_layout_presets = [
            ("1 Page / Sheet (Full)", 1, 1),
            ("2 Pages / Sheet (1 x 2)", 1, 2),
            ("2 Pages / Sheet (2 x 1)", 2, 1),
            ("4 Pages / Sheet (2 x 2)", 2, 2),
        ]
        for d_name, dc, dr in self.doc_layout_presets:
            self.combo_doc_layout.addItem(d_name, (dc, dr))
        self.combo_doc_layout.setCurrentIndex(0)
        self.combo_doc_layout.currentIndexChanged.connect(self._on_doc_layout_changed)
        self._configure_right_combo(self.combo_doc_layout)
        layout_doc.addRow("Document Layout:", self.combo_doc_layout)

        self.spin_doc_spacing = QSpinBox()
        self.spin_doc_spacing.setRange(0, 50)
        self.spin_doc_spacing.setValue(CONFIG.get("DEFAULT_DOC_SPACING_MM", 4))
        self.spin_doc_spacing.setSuffix(" mm")
        self.spin_doc_spacing.valueChanged.connect(self._on_doc_spacing_changed)
        layout_doc.addRow("Document Gap:", self.spin_doc_spacing)
        
        self.combo_doc_dpi = QComboBox(); self.combo_doc_dpi.addItem("300 DPI (Standard Text)", 300); self.combo_doc_dpi.addItem("600 DPI (Ultra Sharp Text)", 600); self.combo_doc_dpi.addItem("1200 DPI (Laser / Studio Text)", 1200)
        def_doc_dpi_idx = self.combo_doc_dpi.findData(CONFIG.get("DEFAULT_DOC_DPI", 600))
        self.combo_doc_dpi.setCurrentIndex(def_doc_dpi_idx if def_doc_dpi_idx >= 0 else 1); self.combo_doc_dpi.currentIndexChanged.connect(self._on_doc_visual_setting_changed)
        self._configure_right_combo(self.combo_doc_dpi)
        layout_doc.addRow("Document DPI:", self.combo_doc_dpi)

        self.combo_doc_color = QComboBox(); self.combo_doc_color.addItems(["Normal (Original)", "High Contrast B&W (Enhance Text)", "Grayscale", "Invert (Save Ink / Dark PDF)"])
        self.combo_doc_color.currentIndexChanged.connect(self._on_doc_visual_setting_changed)
        self._configure_right_combo(self.combo_doc_color)
        layout_doc.addRow("Document Mode:", self.combo_doc_color)

        self.combo_txt_font = QComboBox(); self.combo_txt_font.addItems(["Monospace", "Sans-Serif (Clean / Modern)", "Serif (Book / Classic)"])
        def_txt_font = str(CONFIG.get("DEFAULT_TXT_FONT", "Monospace")).lower()
        for _fi in range(self.combo_txt_font.count()):
            if def_txt_font in self.combo_txt_font.itemText(_fi).lower():
                self.combo_txt_font.setCurrentIndex(_fi)
                break
        self.combo_txt_font.currentIndexChanged.connect(self._on_text_style_changed)
        self._configure_right_combo(self.combo_txt_font)
        layout_doc.addRow("Plain Text Font:", self.combo_txt_font)

        self.spin_txt_size = QSpinBox(); self.spin_txt_size.setRange(6, 24); self.spin_txt_size.setValue(CONFIG.get("DEFAULT_TXT_FONT_SIZE", 10)); self.spin_txt_size.setSuffix(" pt")
        self.spin_txt_size.valueChanged.connect(self._on_text_style_changed); layout_doc.addRow("Text Font Size:", self.spin_txt_size)

        scroll_doc = QScrollArea(); scroll_doc.setWidgetResizable(True); scroll_doc.setWidget(tab_doc_widget); scroll_doc.setFrameShape(QScrollArea.Shape.NoFrame)
        self.tabs.addTab(scroll_doc, "Docs")

        # Tab 3: Print & Sheet
        tab_universal_widget = QWidget(); tab_universal_widget.setObjectName("scrollBg"); layout_universal = QFormLayout(tab_universal_widget)
        layout_universal.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        layout_universal.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        layout_universal.setContentsMargins(10, 10, 10, 10); layout_universal.setSpacing(11)
        
        self.lbl_sec_sheet = QLabel("Sheet & Margins")
        layout_universal.addRow(self.lbl_sec_sheet)
        
        self.combo_color = QComboBox()
        self.combo_color.addItem("RGB Color", "rgb")
        self.combo_color.addItem("CMYK Color (Native Printer)", "cmyk")
        self.combo_color.addItem("Monochrome (Pigment Black)", "mono")
        self.combo_color.currentIndexChanged.connect(lambda: [self.sync_cups_options_from_ui(), log_event(f"Color mode changed to {self.combo_color.currentText()}"), self.trigger_layout_change(preserve_zoom=True)])
        self._configure_right_combo(self.combo_color)
        
        self.combo_paper = QComboBox()
        self.paper_sizes = {
            "A4 (210 x 297 mm)": (210, 297, QPageSize.PageSizeId.A4), "A3 (297 x 420 mm)": (297, 420, QPageSize.PageSizeId.A3), "A5 (148 x 210 mm)": (148, 210, QPageSize.PageSizeId.A5),
            "B5 (176 x 250 mm)": (176, 250, QPageSize.PageSizeId.B5), "Letter (216 x 279 mm)": (215.9, 279.4, QPageSize.PageSizeId.Letter), "Legal (216 x 356 mm)": (215.9, 355.6, QPageSize.PageSizeId.Legal),
            "4x6 Photo (102 x 152 mm)": (101.6, 152.4, None), "5x7 Photo (127 x 178 mm)": (127, 177.8, None), "8x10 Photo (203 x 254 mm)": (203.2, 254, None)
        }
        for name, data in self.paper_sizes.items(): self.combo_paper.addItem(name, data)
        self.combo_paper.setCurrentIndex(CONFIG["DEFAULT_PAPER_SIZE"]); self.combo_paper.currentIndexChanged.connect(lambda: [log_event("Paper size changed"), self.trigger_layout_change(preserve_zoom=False)])
        self._configure_right_combo(self.combo_paper)
        layout_universal.addRow("Paper Size:", self.combo_paper)
        
        self.check_paper_landscape = QCheckBox("Landscape Orientation"); self.check_paper_landscape.stateChanged.connect(lambda: [log_event("Paper orientation toggled"), self.trigger_layout_change(preserve_zoom=False)])
        layout_universal.addRow(self.check_paper_landscape)

        self.lbl_margin = QLabel("Page Margin (mm):")
        self.spin_margin = QSpinBox(); self.spin_margin.setRange(0, 50); self.spin_margin.setValue(CONFIG["DEFAULT_MARGIN_MM"]); self.spin_margin.valueChanged.connect(self.schedule_layout_update)
        layout_universal.addRow(self.lbl_margin, self.spin_margin)
        
        self.check_custom_margins = QCheckBox("Custom Side Margins")
        self.check_custom_margins.stateChanged.connect(self.on_custom_margins_toggled)
        layout_universal.addRow(self.check_custom_margins)
        
        self.widget_custom_margins = QWidget(); self.widget_custom_margins.setObjectName("scrollBg")
        grid_cm = QGridLayout(self.widget_custom_margins); grid_cm.setContentsMargins(0, 4, 0, 4); grid_cm.setSpacing(6)
        
        self.spin_m_top = QSpinBox(); self.spin_m_top.setRange(0, 50); self.spin_m_top.setValue(CONFIG["DEFAULT_MARGIN_MM"]); self.spin_m_top.setSuffix(" mm"); self.spin_m_top.valueChanged.connect(self.schedule_layout_update); self.spin_m_top.setFixedWidth(78)
        self.spin_m_left = QSpinBox(); self.spin_m_left.setRange(0, 50); self.spin_m_left.setValue(CONFIG["DEFAULT_MARGIN_MM"]); self.spin_m_left.setSuffix(" mm"); self.spin_m_left.valueChanged.connect(self.schedule_layout_update); self.spin_m_left.setFixedWidth(78)
        self.spin_m_bottom = QSpinBox(); self.spin_m_bottom.setRange(0, 50); self.spin_m_bottom.setValue(CONFIG["DEFAULT_MARGIN_MM"]); self.spin_m_bottom.setSuffix(" mm"); self.spin_m_bottom.valueChanged.connect(self.schedule_layout_update); self.spin_m_bottom.setFixedWidth(78)
        self.spin_m_right = QSpinBox(); self.spin_m_right.setRange(0, 50); self.spin_m_right.setValue(CONFIG["DEFAULT_MARGIN_MM"]); self.spin_m_right.setSuffix(" mm"); self.spin_m_right.valueChanged.connect(self.schedule_layout_update); self.spin_m_right.setFixedWidth(78)
        
        lbl_t = QLabel("Top:"); lbl_t.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl_l = QLabel("Left:"); lbl_l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl_b = QLabel("Bottom:"); lbl_b.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl_r = QLabel("Right:"); lbl_r.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        
        grid_cm.addWidget(lbl_t, 0, 0); grid_cm.addWidget(self.spin_m_top, 0, 1)
        grid_cm.addWidget(lbl_l, 0, 2); grid_cm.addWidget(self.spin_m_left, 0, 3)
        grid_cm.addWidget(lbl_b, 1, 0); grid_cm.addWidget(self.spin_m_bottom, 1, 1)
        grid_cm.addWidget(lbl_r, 1, 2); grid_cm.addWidget(self.spin_m_right, 1, 3)
        grid_cm.setColumnStretch(4, 1)
        
        self.widget_custom_margins.setVisible(False)
        layout_universal.addRow(self.widget_custom_margins)

        self.check_borderless = QCheckBox("Borderless (0 mm Bleed)"); self.check_borderless.setChecked(CONFIG["DEFAULT_BORDERLESS"]); self.check_borderless.stateChanged.connect(self.on_borderless_toggled)
        layout_universal.addRow(self.check_borderless)

        self.lbl_sec_cups = QLabel("Printer & CUPS Driver")
        layout_universal.addRow(self.lbl_sec_cups)

        printer_row = QHBoxLayout(); printer_row.setSpacing(5)
        self.combo_target_printer = QComboBox(); self.combo_target_printer.currentIndexChanged.connect(self.refresh_media_types)
        self._configure_right_combo(self.combo_target_printer)
        self.btn_refresh_printers = QPushButton(""); self.btn_refresh_printers.setObjectName("AccentBtn")
        self.btn_refresh_printers.setToolTip("Rescan connected USB & network CUPS printers")
        self.btn_refresh_printers.clicked.connect(self.refresh_printers)
        printer_row.addWidget(self.combo_target_printer, stretch=1)
        printer_row.addWidget(self.btn_refresh_printers)
        layout_universal.addRow("Printer:", printer_row)
        self.lbl_printer_status = QLabel("Detecting printers...")
        layout_universal.addRow("", self.lbl_printer_status)
        
        self.combo_media = QComboBox(); self.combo_media.currentIndexChanged.connect(lambda: [self.sync_cups_options_from_ui(), log_event(f"Media type selected: {self.combo_media.currentText()}")])
        self._configure_right_combo(self.combo_media)
        layout_universal.addRow("Paper Type:", self.combo_media)
        
        self.combo_quality = QComboBox(); self.combo_quality.currentIndexChanged.connect(lambda: [self.sync_cups_options_from_ui(), log_event(f"Print quality selected: {self.combo_quality.currentText()}")])
        self._configure_right_combo(self.combo_quality)
        layout_universal.addRow("Print Quality:", self.combo_quality)
        
        self.combo_duplex = QComboBox(); self.combo_duplex.currentIndexChanged.connect(lambda: [self.sync_cups_options_from_ui(), log_event(f"Two-sided mode selected: {self.combo_duplex.currentText()}")])
        self._configure_right_combo(self.combo_duplex)
        layout_universal.addRow("Two-Sided:", self.combo_duplex)
        
        self.combo_tray = QComboBox(); self.combo_tray.currentIndexChanged.connect(lambda: [self.sync_cups_options_from_ui(), log_event(f"Paper tray selected: {self.combo_tray.currentText()}")])
        self._configure_right_combo(self.combo_tray)
        layout_universal.addRow("Paper Tray:", self.combo_tray)
        
        self.combo_dpi = QComboBox()
        self._populate_default_dpi_choices()
        self.combo_dpi.currentIndexChanged.connect(self._on_dpi_changed)
        self._configure_right_combo(self.combo_dpi)
        layout_universal.addRow("Print DPI:", self.combo_dpi)

        layout_universal.addRow("Color Mode:", self.combo_color)

        cups_btn_row = QHBoxLayout(); cups_btn_row.setSpacing(6)
        self.btn_all_driver_opts = QPushButton("Driver Options...")
        self.btn_all_driver_opts.setObjectName("AccentBtn")
        self.btn_all_driver_opts.setToolTip("View and configure 100% of options exposed by the selected printer driver")
        self.btn_all_driver_opts.clicked.connect(lambda: self.open_driver_options_dialog(parent=self))
        self.btn_save_cups_defaults = QPushButton("Save Defaults"); self.btn_save_cups_defaults.setObjectName("AccentBtn")
        self.btn_save_cups_defaults.setToolTip("Save current CUPS driver settings as defaults for the selected printer")
        self.btn_save_cups_defaults.clicked.connect(self.save_cups_defaults_from_ui)
        cups_btn_row.addWidget(self.btn_all_driver_opts, stretch=1)
        cups_btn_row.addWidget(self.btn_save_cups_defaults, stretch=1)
        layout_universal.addRow(cups_btn_row)

        scroll_universal = QScrollArea(); scroll_universal.setWidgetResizable(True); scroll_universal.setWidget(tab_universal_widget); scroll_universal.setFrameShape(QScrollArea.Shape.NoFrame)
        self.tabs.addTab(scroll_universal, "Print & Sheet")
        
        self.btn_preview = QPushButton("Print Preview"); self.btn_preview.setObjectName("ActionBtn"); self.btn_preview.clicked.connect(self.show_print_preview); right_layout.addWidget(self.btn_preview)
        self.btn_save_pdf = QPushButton("Export as PDF"); self.btn_save_pdf.setObjectName("PdfBtn"); self.btn_save_pdf.clicked.connect(self.export_to_pdf); right_layout.addWidget(self.btn_save_pdf)
        self.btn_save_odt = QPushButton("Export as ODT"); self.btn_save_odt.setObjectName("OdtBtn"); self.btn_save_odt.clicked.connect(self.export_to_odt); right_layout.addWidget(self.btn_save_odt)
        
        self.splitter.addWidget(left_panel)
        self.splitter.addWidget(center_panel)
        self.splitter.addWidget(right_panel)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        
        screen = QApplication.primaryScreen()
        screen_w = screen.availableGeometry().width() if screen else 1600
        screen_h = screen.availableGeometry().height() if screen else 900
        lw = CONFIG["LEFT_PANEL_WIDTH"]
        rw = CONFIG["RIGHT_PANEL_WIDTH"]
        cw = max(200, screen_w - lw - rw - 24)
        saved_sizes = self.settings.value("splitter_sizes")
        applied_saved = False
        if saved_sizes and len(saved_sizes) == 3:
            try:
                ints = [int(x) for x in saved_sizes]
                if sum(ints) > 300 and ints[0] >= CONFIG["LEFT_PANEL_MIN"] and ints[2] >= CONFIG["RIGHT_PANEL_MIN"] and ints[1] >= 180 and sum(ints) <= screen_w + 40:
                    self.splitter.setSizes(ints)
                    applied_saved = True
            except Exception:
                pass
        if not applied_saved:
            self.splitter.setSizes([lw, cw, rw])
            self._saved_left_panel_width = lw
        else:
            self._saved_left_panel_width = ints[0]

        for _pbtn in (
            self.btn_up_folder, self.btn_choose_folder, self.btn_refresh_folder,
            self.btn_clear, self.btn_prev_page, self.btn_next_page,
            self.btn_undo, self.btn_redo, self.btn_canvas_zoom_out, self.btn_canvas_zoom_in,
            self.btn_canvas_zoom_reset, self.btn_mode_size, self.btn_mode_tile,
            self.btn_refresh_printers, self.btn_all_driver_opts, self.btn_save_cups_defaults,
            self.btn_preview, self.btn_save_pdf, self.btn_save_odt
        ):
            _pbtn.setCursor(Qt.CursorShape.PointingHandCursor)

        if self.is_gallery_collapsed:
            self.left_panel.setVisible(False)
        self._sync_collapsed_edge_margins()
        
        main_layout.addWidget(self.splitter)
        self.main_stack.addWidget(studio_page)
        
        # ==================== PAGE 1: IN-WINDOW PRINT PREVIEW ====================
        self.preview_page = StudioPrintPreviewPage(self)
        self.main_stack.addWidget(self.preview_page)

        # ==================== PAGE 2: IN-WINDOW SETTINGS ====================
        self.settings_page = StudioSettingsPage(self)
        self.main_stack.addWidget(self.settings_page)
        
        self.setMinimumSize(min(620, max(480, screen_w - 20)), min(440, max(360, screen_h - 40)))
        self.setCentralWidget(self.main_stack)
        self.showMaximized()
        
        QShortcut(QKeySequence("Esc"), self, self._handle_escape_shortcut)
        QShortcut(QKeySequence("Ctrl+A"), self, self._handle_select_all_shortcut)
        QShortcut(QKeySequence("Ctrl+B"), self, self._handle_toggle_gallery_shortcut)
        QShortcut(QKeySequence("Ctrl+T"), self, self._handle_toggle_top_preview_shortcut)
        QShortcut(QKeySequence("Ctrl+,"), self, self.show_settings_page)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.close)
        QShortcut(QKeySequence("Ctrl+Z"), self, self.undo)
        QShortcut(QKeySequence("Ctrl+Y"), self, self.redo)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self, self.redo)
        QShortcut(QKeySequence("Ctrl+C"), self, self.copy_canvas_image)
        QShortcut(QKeySequence("Ctrl+V"), self, self.paste_canvas_image)
        QShortcut(QKeySequence("Ctrl+D"), self, self.duplicate_canvas_image)
        QShortcut(QKeySequence("Delete"), self, self.remove_selected_canvas_image)
        QShortcut(QKeySequence("Backspace"), self, self.remove_selected_canvas_image)
        QShortcut(QKeySequence("Ctrl+0"), self, self._reset_active_view_zoom)
        QShortcut(QKeySequence("Ctrl++"), self, lambda: self._zoom_active_view_step(1.12))
        QShortcut(QKeySequence("Ctrl+="), self, lambda: self._zoom_active_view_step(1.12))
        QShortcut(QKeySequence("Ctrl+-"), self, lambda: self._zoom_active_view_step(1.0 / 1.12))
        
        QShortcut(QKeySequence("Shift+Left"), self, lambda: self.nudge_crop(-CONFIG["CROP_NUDGE_STEP"], 0))
        QShortcut(QKeySequence("Shift+Right"), self, lambda: self.nudge_crop(CONFIG["CROP_NUDGE_STEP"], 0))
        QShortcut(QKeySequence("Shift+Up"), self, lambda: self.nudge_crop(0, -CONFIG["CROP_NUDGE_STEP"]))
        QShortcut(QKeySequence("Shift+Down"), self, lambda: self.nudge_crop(0, CONFIG["CROP_NUDGE_STEP"]))
        QShortcut(QKeySequence("Ctrl+Shift+Left"), self, lambda: self.nudge_crop(-CONFIG["CROP_NUDGE_MICRO_STEP"], 0))
        QShortcut(QKeySequence("Ctrl+Shift+Right"), self, lambda: self.nudge_crop(CONFIG["CROP_NUDGE_MICRO_STEP"], 0))
        QShortcut(QKeySequence("Ctrl+Shift+Up"), self, lambda: self.nudge_crop(0, -CONFIG["CROP_NUDGE_MICRO_STEP"]))
        QShortcut(QKeySequence("Ctrl+Shift+Down"), self, lambda: self.nudge_crop(0, CONFIG["CROP_NUDGE_MICRO_STEP"]))

    def _handle_toggle_gallery_shortcut(self):
        if self._is_studio_shortcut_allowed():
            self.toggle_gallery_panel()

    def _handle_toggle_top_preview_shortcut(self):
        if self._is_studio_shortcut_allowed():
            self.toggle_top_preview_panel()

    def _sync_collapsed_edge_margins(self):
        collapsed = bool(getattr(self, 'is_gallery_collapsed', False))
        if hasattr(self, 'studio_main_layout'):
            self.studio_main_layout.setContentsMargins(0 if collapsed else 6, 6, 6, 6)
        if hasattr(self, 'center_outer_layout'):
            self.center_outer_layout.setContentsMargins(0, 4, 4, 4)
        if hasattr(self, 'edge_strip_frame'):
            self.edge_strip_frame.setCursor(Qt.CursorShape.PointingHandCursor if collapsed else Qt.CursorShape.ArrowCursor)

    def _update_gallery_toggle_button(self):
        if not hasattr(self, 'btn_gallery_edge_toggle'):
            return
        collapsed = bool(getattr(self, 'is_gallery_collapsed', False))
        if collapsed:
            self.btn_gallery_edge_toggle.setToolTip("Expand Gallery Panel (Ctrl+B)")
            icon_kind = "chevron_right"
        else:
            self.btn_gallery_edge_toggle.setToolTip("Collapse Gallery Panel (Ctrl+B)")
            icon_kind = "chevron_left"
        pal = self._get_active_palette()
        fg = pal["dark"]["accent_fg"] if self.is_dark_mode else pal["light"]["text"]
        dis_fg = pal["dark"]["disabled_fg"] if self.is_dark_mode else pal["light"]["disabled_fg"]
        ico_sz = max(12, self.btn_gallery_edge_toggle.iconSize().width() or 14)
        self.btn_gallery_edge_toggle.setIcon(make_vector_icon(icon_kind, fg, ico_sz, dis_fg))

    def _update_top_tray_toggle_button(self):
        if not hasattr(self, 'btn_top_tray_toggle'):
            return
        collapsed = bool(getattr(self, 'is_top_preview_collapsed', False))
        if collapsed:
            self.btn_top_tray_toggle.setToolTip("Expand Top Preview Tray (Ctrl+T)")
            icon_kind = "chevron_down"
        else:
            self.btn_top_tray_toggle.setToolTip("Collapse Top Preview Tray (Ctrl+T)")
            icon_kind = "chevron_up"
        pal = self._get_active_palette()
        fg = pal["dark"]["accent_fg"] if self.is_dark_mode else pal["light"]["text"]
        dis_fg = pal["dark"]["disabled_fg"] if self.is_dark_mode else pal["light"]["disabled_fg"]
        ico_sz = max(12, self.btn_top_tray_toggle.iconSize().width() or 13)
        self.btn_top_tray_toggle.setIcon(make_vector_icon(icon_kind, fg, ico_sz, dis_fg))

    def _reflow_canvas_after_panel_toggle(self):
        if not hasattr(self, 'view'):
            return
        self.view._reposition_banner()
        if not self.view.user_zoomed and self.scene and self.scene.sceneRect().width() > 0:
            self.view.fit_canvas()

    def _on_canvas_zoom_changed(self, pct, is_user_zoomed):
        if hasattr(self, 'slider_canvas_zoom'):
            self.slider_canvas_zoom.blockSignals(True)
            self.slider_canvas_zoom.setValue(max(25, min(400, int(pct))))
            self.slider_canvas_zoom.blockSignals(False)
        if hasattr(self, 'btn_canvas_zoom_reset'):
            self.btn_canvas_zoom_reset.setText(f"{int(pct)}%" if is_user_zoomed else "Fit")

    def _on_zoom_slider_changed(self, val):
        if hasattr(self, 'view'):
            self.view.set_zoom_percent(val)

    def _update_history_buttons(self):
        if hasattr(self, 'btn_undo'):
            self.btn_undo.setEnabled(self.history_index > 0)
        if hasattr(self, 'btn_redo'):
            self.btn_redo.setEnabled(self.history_index < (len(self.history) - 1))

    def _handle_select_all_shortcut(self):
        if not self._is_studio_shortcut_allowed():
            return
        self.select_all_canvas_items()

    def get_effective_selected_indices(self):
        n = len(self.selected_images_for_print)
        valid = sorted({int(i) for i in getattr(self, 'selected_canvas_indices', []) if 0 <= int(i) < n})
        if not valid and getattr(self, 'active_canvas_index', None) is not None and 0 <= self.active_canvas_index < n:
            valid = [int(self.active_canvas_index)]
        self.selected_canvas_indices = valid
        if not valid:
            self.active_canvas_index = None
        elif self.active_canvas_index not in valid:
            self.active_canvas_index = valid[-1]
        return valid

    def set_canvas_selection(self, indices, primary=None, jump_to_sheet=False):
        n = len(self.selected_images_for_print)
        valid = sorted({int(i) for i in (indices or []) if 0 <= int(i) < n})
        self.selected_canvas_indices = valid
        if not valid:
            self.active_canvas_index = None
        elif primary is not None and int(primary) in valid:
            self.active_canvas_index = int(primary)
        elif self.active_canvas_index in valid:
            pass
        else:
            self.active_canvas_index = valid[-1]

        if valid and hasattr(self, 'gallery'):
            self.gallery.blockSignals(True)
            self.gallery.clearSelection()
            self.gallery.blockSignals(False)

        if jump_to_sheet and self.active_canvas_index is not None:
            target_sheet = self._find_sheet_for_item(self.active_canvas_index)
            if target_sheet != self.current_page:
                self.current_page = target_sheet
                self.update_canvas(reset_zoom=False)
                self.update_selected_label(sync_strip=False)
                return
        self.update_selection_highlight()

    def select_all_canvas_items(self):
        n = len(self.selected_images_for_print)
        if n <= 0:
            return
        if hasattr(self, 'view'):
            self.view.cancel_interaction()
        primary = self.active_canvas_index if (self.active_canvas_index is not None and 0 <= self.active_canvas_index < n) else 0
        self.set_canvas_selection(list(range(n)), primary=primary, jump_to_sheet=False)

    def toggle_preview_strip_rows(self):
        self.preview_strip_rows = 2 if getattr(self, 'preview_strip_rows', 1) == 1 else 1
        CONFIG["PREVIEW_STRIP_DEFAULT_ROWS"] = self.preview_strip_rows
        if hasattr(self, 'settings'):
            self.settings.setValue("preview_strip_rows", self.preview_strip_rows)
        if hasattr(self, 'placed_preview_list'):
            card_sz = getattr(self, '_active_card_size', max(52, min(172, int(round(CONFIG.get("PREVIEW_CARD_BASE", 76) * CONFIG.get("UI_SCALE", 1.0))))))
            self.placed_preview_list._apply_row_mode(self.preview_strip_rows, card_size=card_sz)
        QTimer.singleShot(15, self._reflow_canvas_after_panel_toggle)

    def _on_placed_preview_selection_changed(self):
        if getattr(self, '_syncing_preview_selection', False) or not hasattr(self, 'placed_preview_list'):
            return
        if getattr(self.placed_preview_list, '_marquee_active', False):
            return
        sel_items = self.placed_preview_list.selectedItems()
        indices = sorted({int(it.data(Qt.ItemDataRole.UserRole)) for it in sel_items if it.data(Qt.ItemDataRole.UserRole) is not None})
        cur_it = self.placed_preview_list.currentItem()
        prim = int(cur_it.data(Qt.ItemDataRole.UserRole)) if (cur_it is not None and cur_it.data(Qt.ItemDataRole.UserRole) is not None and int(cur_it.data(Qt.ItemDataRole.UserRole)) in indices) else (indices[-1] if indices else None)
        if hasattr(self, 'view'):
            self.view.cancel_interaction()
        # Jump to sheet when clicking a single item so user sees it immediately on canvas; keep current sheet on multi-select if one selected item is already visible
        should_jump = (len(indices) == 1)
        if not should_jump and indices:
            plan = self.build_sheet_plan()
            cur_p = max(0, min(len(plan) - 1, self.current_page))
            if not any(i in plan[cur_p]["indices"] for i in indices):
                should_jump = True
        self.set_canvas_selection(indices, primary=prim, jump_to_sheet=should_jump)

    def _store_preview_thumb_pixmap(self, idx, pixmap):
        """Keep _rendered_preview_pixmaps bounded to small preview thumbnails (max 96 entries) so 100+ items stay light on RAM."""
        if pixmap is None or pixmap.isNull():
            return
        max_dim = max(96, min(180, getattr(self, '_active_card_size', 76) + 20))
        if pixmap.width() > max_dim or pixmap.height() > max_dim:
            small = pixmap.scaled(max_dim, max_dim, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        else:
            small = pixmap
        if idx in self._rendered_preview_pixmaps:
            self._rendered_preview_pixmaps.pop(idx)
        while len(self._rendered_preview_pixmaps) >= 96:
            self._rendered_preview_pixmaps.popitem(last=False)
        self._rendered_preview_pixmaps[idx] = small

    def _item_visual_sig(self, data):
        return (
            data.get('path'), int(data.get('page', 0)), bool(data.get('landscape', False)),
            bool(data.get('gray', False)), bool(data.get('sepia', False)),
            bool(data.get('high_contrast', False)),
            round(float(data.get('b', 1.0)), 2), round(float(data.get('c', 1.0)), 2), round(float(data.get('s', 1.0)), 2),
            round(float(data.get('crop_x', 0.5)), 2), round(float(data.get('crop_y', 0.5)), 2),
            round(float(data.get('zoom', 1.0)), 2), data.get('fit_mode', '')
        )

    def _get_base_preview_card(self, idx, size):
        """Return cached unbadged card QPixmap so 100+ copies of the same photo paint in O(1) without rescaling."""
        data = self.selected_images_for_print[idx]
        path = data['path']
        is_doc = is_doc_file(path)
        has_rendered = (idx in self._rendered_preview_pixmaps)
        cache_key = (self._item_visual_sig(data), size, self.is_dark_mode, self.accent_key, has_rendered)
        if cache_key in self._preview_base_thumb_cache:
            self._preview_base_thumb_cache.move_to_end(cache_key)
            return self._preview_base_thumb_cache[cache_key]

        src_pix = self._rendered_preview_pixmaps.get(idx)
        from_rendered = (src_pix is not None and not src_pix.isNull())
        if not from_rendered:
            canvas_it = self.canvas_pixmap_items.get(idx)
            if canvas_it is not None and hasattr(canvas_it, 'pixmap'):
                try:
                    cp = canvas_it.pixmap()
                    if cp is not None and not cp.isNull() and cp.width() > 4 and cp.height() > 4:
                        src_pix = cp
                        from_rendered = True
                except RuntimeError:
                    pass
        if src_pix is None or src_pix.isNull():
            try: mtime = os.path.getmtime(path)
            except OSError: mtime = 0.0
            cached_t = self.thumbnail_cache.get((path, mtime))
            if cached_t is not None and not cached_t.isNull():
                src_pix = cached_t

        pal = self._get_active_palette()
        card_bg = QColor(pal["dark"]["input_bg"]) if self.is_dark_mode else QColor(pal["light"]["panel"])
        card_border = QColor(pal["dark"]["soft_border"]) if self.is_dark_mode else QColor(pal["light"]["btn_border"])

        base_pix = QPixmap(size, size)
        base_pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(base_pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        p.setBrush(card_bg)
        p.setPen(QPen(card_border, 1.0))
        p.drawRoundedRect(QRectF(0.5, 0.5, size - 1.0, size - 1.0), 5.0, 5.0)

        if src_pix is not None and not src_pix.isNull():
            draw_src = src_pix
            if is_doc and data.get('landscape', False) and not from_rendered:
                draw_src = src_pix.transformed(QTransform().rotate(90), Qt.TransformationMode.SmoothTransformation)
            inner = max(8, size - 4)
            scaled = draw_src.scaled(inner, inner, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            ox = (size - scaled.width()) // 2
            oy = (size - scaled.height()) // 2
            p.drawPixmap(ox, oy, scaled)
        else:
            tag = "PDF" if path.lower().endswith('.pdf') else ("TXT" if path.lower().endswith(TEXT_EXTENSIONS) else ("DOC" if is_doc else "IMG"))
            p.setPen(QColor(pal["dark"]["muted_text"] if self.is_dark_mode else pal["light"]["text"]))
            p.setFont(QFont("Arial", max(8, size // 5), QFont.Weight.Bold))
            p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, tag)
        p.end()

        while len(self._preview_base_thumb_cache) >= 128:
            self._preview_base_thumb_cache.popitem(last=False)
        self._preview_base_thumb_cache[cache_key] = base_pix
        return base_pix

    def _make_placed_preview_icon(self, idx):
        """Build a crisp visual thumbnail card with slot badge using the O(1) cached base card."""
        if not (0 <= idx < len(self.selected_images_for_print)):
            return QIcon()
        data = self.selected_images_for_print[idx]
        is_doc = is_doc_file(data['path'])
        size = max(44, getattr(self.placed_preview_list, '_card_size', 76) - 4) if hasattr(self, 'placed_preview_list') else 72

        base_pix = self._get_base_preview_card(idx, size)
        canvas_pix = QPixmap(base_pix)
        p = QPainter(canvas_pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        badge_txt = f"#{idx + 1}"
        if is_doc and int(data.get('total_pages', 1)) > 1:
            badge_txt = f"#{idx + 1}·p{int(data.get('page', 0)) + 1}"
        bf = QFont("Arial", max(7, min(13, int(round(size * 0.145)))), QFont.Weight.Bold)
        p.setFont(bf)
        fm = QFontMetrics(bf)
        bw = min(size - 4, fm.horizontalAdvance(badge_txt) + 7)
        bh = fm.height() + 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(15, 23, 42, 210))
        p.drawRoundedRect(QRectF(2.0, 2.0, bw, bh), 3.0, 3.0)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(QRectF(2.0, 2.0, bw, bh), Qt.AlignmentFlag.AlignCenter, badge_txt)
        p.end()
        return QIcon(canvas_pix)

    def _build_item_sheet_map(self, plan=None):
        """Precompute item_idx -> 1-based sheet number in O(N) to avoid O(N^2) work on 100+ items."""
        if plan is None:
            plan = self.build_sheet_plan()
        smap = {}
        for p_idx, sheet in enumerate(plan):
            snum = p_idx + 1
            for gi in sheet["indices"]:
                smap[gi] = snum
        return smap

    def _build_placed_item_tooltip(self, idx, sheet_map=None):
        data = self.selected_images_for_print[idx]
        fname = os.path.basename(data['path'])
        is_doc = is_doc_file(data['path'])
        sheet_num = sheet_map.get(idx, 1) if sheet_map is not None else (self._find_sheet_for_item(idx) + 1)
        parts = [f"Slot #{idx + 1} (Sheet {sheet_num}): {fname}"]
        if is_doc:
            if int(data.get('total_pages', 1)) > 1:
                parts.append(f"Page {int(data.get('page', 0)) + 1} of {int(data.get('total_pages', 1))}")
            if data.get('landscape', False): parts.append("Rotated 90°")
            if data.get('high_contrast', False): parts.append("High-Contrast B&W")
        else:
            fm = data.get('fit_mode', self.combo_fit_mode.currentText()).split()[0]
            parts.append(f"Fit: {fm} • Zoom: {int(round(data.get('zoom', 1.0) * 100))}%")
            if data.get('gray', False): parts.append("Grayscale")
            elif data.get('sepia', False): parts.append("Sepia")
        parts.append("Drag to reorder • Shift+Drag or blank-drag to multi-select • Right-click to edit")
        return "\n".join(parts)

    def refresh_placed_preview_item(self, idx):
        """Incrementally update a single thumbnail card in O(1) without rebuilding the whole tray."""
        if not hasattr(self, 'placed_preview_list'):
            return
        if 0 <= idx < self.placed_preview_list.count() and 0 <= idx < len(self.selected_images_for_print):
            it = self.placed_preview_list.item(idx)
            if it is not None:
                it.setData(Qt.ItemDataRole.UserRole + 2, self._item_visual_sig(self.selected_images_for_print[idx]))
                it.setIcon(self._make_placed_preview_icon(idx))
                it.setToolTip(self._build_placed_item_tooltip(idx))

    def _process_preview_icon_batch(self):
        """Paint queued top-preview thumbnail icons in small non-blocking ticks so 100+ pasted items never freeze the UI."""
        if getattr(self, '_is_closing', False) or not hasattr(self, 'placed_preview_list'):
            self._preview_icon_queue = []
            return
        batch_size = 24
        n = len(self.selected_images_for_print)
        cnt = self.placed_preview_list.count()
        done = 0
        while self._preview_icon_queue and done < batch_size:
            idx = self._preview_icon_queue.pop(0)
            if 0 <= idx < n and 0 <= idx < cnt:
                it = self.placed_preview_list.item(idx)
                if it is not None:
                    it.setIcon(self._make_placed_preview_icon(idx))
            done += 1
        if self._preview_icon_queue:
            self._preview_icon_timer.start(0)

    def sync_placed_preview_strip(self, rebuild_icons=False, plan=None):
        """Keep the top Placed Items Preview Tray 100% synced (O(N), incremental append, chunked icons, NoUpdate current-item focus)."""
        if not hasattr(self, 'placed_preview_list'):
            return
        items = self.selected_images_for_print
        n = len(items)
        sel = self.get_effective_selected_indices()
        sel_set = set(sel)

        show_tray = (n > 0) and (not bool(getattr(self, 'is_top_preview_collapsed', False)))
        was_visible = self.placed_preview_panel.isVisible() if hasattr(self, 'placed_preview_panel') else show_tray
        if hasattr(self, 'placed_preview_panel'):
            self.placed_preview_panel.setVisible(show_tray)
        if hasattr(self, 'btn_top_tray_toggle'):
            self.btn_top_tray_toggle.setVisible(n > 0)
        self._refresh_page_info_label()
        if was_visible != show_tray:
            QTimer.singleShot(15, self._reflow_canvas_after_panel_toggle)

        self._syncing_preview_selection = True
        try:
            self.placed_preview_list.blockSignals(True)
            cur_cnt = self.placed_preview_list.count()
            can_append = (not rebuild_icons) and (n > cur_cnt)
            if can_append:
                for i in range(cur_cnt):
                    it = self.placed_preview_list.item(i)
                    if it is None or it.data(Qt.ItemDataRole.UserRole) != i or it.data(Qt.ItemDataRole.UserRole + 2) != self._item_visual_sig(items[i]):
                        can_append = False
                        break

            need_rebuild = rebuild_icons or (cur_cnt != n and not can_append)
            if not need_rebuild and not can_append:
                for i in range(n):
                    it = self.placed_preview_list.item(i)
                    if it is None or it.data(Qt.ItemDataRole.UserRole) != i or it.data(Qt.ItemDataRole.UserRole + 2) != self._item_visual_sig(items[i]):
                        need_rebuild = True
                        break

            if need_rebuild or can_append:
                sheet_map = self._build_item_sheet_map(plan=plan)
                start_i = cur_cnt if can_append else 0
                if need_rebuild:
                    self._preview_icon_queue = []
                    self._preview_icon_timer.stop()
                self.placed_preview_list.setUpdatesEnabled(False)
                if need_rebuild:
                    self.placed_preview_list.clear()
                immediate_cap = 28
                queued = []
                for i in range(start_i, n):
                    if (i - start_i) < immediate_cap:
                        ico = self._make_placed_preview_icon(i)
                    else:
                        ico = QIcon()
                        queued.append(i)
                    it = QListWidgetItem(ico, "")
                    it.setData(Qt.ItemDataRole.UserRole, i)
                    it.setData(Qt.ItemDataRole.UserRole + 2, self._item_visual_sig(items[i]))
                    it.setToolTip(self._build_placed_item_tooltip(i, sheet_map=sheet_map))
                    self.placed_preview_list.addItem(it)
                    it.setSelected(i in sel_set)
                if can_append:
                    for i in range(start_i):
                        it = self.placed_preview_list.item(i)
                        if it is not None:
                            it.setSelected(i in sel_set)
                self.placed_preview_list.setUpdatesEnabled(True)
                if queued:
                    self._preview_icon_queue.extend(queued)
                    if not self._preview_icon_timer.isActive():
                        self._preview_icon_timer.start(0)
            else:
                for i in range(n):
                    it = self.placed_preview_list.item(i)
                    if it is not None:
                        it.setSelected(i in sel_set)

            if self.active_canvas_index is not None and 0 <= self.active_canvas_index < self.placed_preview_list.count():
                cur_item = self.placed_preview_list.item(self.active_canvas_index)
                if cur_item is not None:
                    # CRITICAL: SelectionFlag.NoUpdate moves focus WITHOUT clearing multi-selection!
                    self.placed_preview_list.setCurrentItem(cur_item, QItemSelectionModel.SelectionFlag.NoUpdate)
        finally:
            self.placed_preview_list.blockSignals(False)
            self._syncing_preview_selection = False

    def _refresh_page_info_label(self):
        if not hasattr(self, 'lbl_page_info'):
            return
        meta = getattr(self, '_last_page_info_meta', None)
        if not meta:
            return
        page_num, total_pages, type_tag = meta
        n = len(self.selected_images_for_print)
        sel = self.get_effective_selected_indices()
        if len(sel) > 1:
            detail = f"{n} Items • {len(sel)} Selected"
        elif len(sel) == 1:
            detail = f"{n} Items • #{sel[0] + 1} Selected"
        else:
            detail = f"{n} Items"
        self.lbl_page_info.setText(f"Sheet {page_num} of {total_pages} • {type_tag} ({detail})")

    def reorder_canvas_items(self, source_indices, insert_pos):
        """Move one or more dragged items cleanly to target insertion position in sheet order."""
        arr = self.selected_images_for_print
        n = len(arr)
        valid_src = sorted({int(i) for i in (source_indices or []) if 0 <= int(i) < n})
        if not valid_src or n < 2:
            return False
        insert_pos = max(0, min(n, int(insert_pos)))
        src_set = set(valid_src)
        moving = [arr[i] for i in valid_src]
        remaining = [arr[i] for i in range(n) if i not in src_set]
        before_cnt = sum(1 for i in valid_src if i < insert_pos)
        adj_pos = max(0, min(len(remaining), insert_pos - before_cnt))
        new_arr = remaining[:adj_pos] + moving + remaining[adj_pos:]
        if new_arr == arr:
            return False

        if hasattr(self, 'view'):
            self.view.cancel_interaction()
        self.selected_images_for_print = new_arr
        self._rendered_preview_pixmaps.clear()
        new_sel = list(range(adj_pos, adj_pos + len(moving)))
        self.selected_canvas_indices = new_sel
        self.active_canvas_index = new_sel[0]
        self.current_page = self._find_sheet_for_item(self.active_canvas_index)
        self.save_history_state()
        self.update_canvas(reset_zoom=False)
        self.update_selected_label(sync_strip=False)
        return True

    def move_selected_canvas_items(self, delta):
        sel = self.get_effective_selected_indices()
        arr = self.selected_images_for_print
        n = len(arr)
        if not sel or n < 2:
            return
        if delta < 0 and min(sel) <= 0:
            return
        if delta > 0 and max(sel) >= n - 1:
            return
        if hasattr(self, 'view'):
            self.view.cancel_interaction()

        if delta < 0:
            for i in sel:
                arr[i - 1], arr[i] = arr[i], arr[i - 1]
            new_sel = [i - 1 for i in sel]
            new_prim = (self.active_canvas_index - 1) if self.active_canvas_index in sel else new_sel[0]
        else:
            for i in reversed(sel):
                arr[i + 1], arr[i] = arr[i], arr[i + 1]
            new_sel = [i + 1 for i in sel]
            new_prim = (self.active_canvas_index + 1) if self.active_canvas_index in sel else new_sel[-1]

        self._rendered_preview_pixmaps.clear()
        self.selected_canvas_indices = new_sel
        self.active_canvas_index = new_prim
        self.current_page = self._find_sheet_for_item(new_prim)
        self.save_history_state()
        self.update_canvas(reset_zoom=False)
        self.update_selected_label(sync_strip=False)

    def open_items_context_menu(self, target_indices, global_pos, from_preview_strip=False):
        """Unified editing context menu for canvas and top preview tray (omits canvas-only Pan & Zoom when invoked from preview tray)."""
        n = len(self.selected_images_for_print)
        indices = sorted({int(i) for i in (target_indices or []) if 0 <= int(i) < n})
        if not indices:
            return
        if hasattr(self, 'view'):
            self.view.cancel_interaction()

        photo_indices = [i for i in indices if not is_doc_file(self.selected_images_for_print[i]['path'])]
        doc_indices = [i for i in indices if is_doc_file(self.selected_images_for_print[i]['path'])]
        multi = (len(indices) > 1)
        is_mixed = bool(photo_indices and doc_indices)

        menu = QMenu(self)
        menu_font = QFont(self.font())
        menu_font.setPixelSize(CONFIG["UI_FONT_SIZE"])
        menu_font.setWeight(get_font_weight_profile()["qt_body"])
        menu.setFont(menu_font)
        menu.setStyleSheet(self.styleSheet())

        if multi:
            hdr_txt = f"{len(indices)} Items Selected ({len(photo_indices)} Photos, {len(doc_indices)} Docs)" if is_mixed else (
                f"{len(photo_indices)} Photos Selected" if photo_indices else f"{len(doc_indices)} Document Pages Selected"
            )
            act_hdr = menu.addAction(hdr_txt)
            act_hdr.setEnabled(False)
            menu.addSeparator()

        fit_actions = {}
        size_actions = {}
        act_custom_size = None
        tile_actions = {}
        doc_layout_actions = {}
        act_change_page = None
        act_rotate = None
        act_toggle_hc = None
        act_pan_zoom = None
        act_reset_crop = None
        act_bright = act_dark = act_deepen = act_lighten = act_sat_up = act_sat_down = None
        act_gray = act_sepia = None

        def _populate_photo_controls(target_menu, p_idxs):
            nonlocal act_custom_size, act_pan_zoom, act_reset_crop
            nonlocal act_bright, act_dark, act_deepen, act_lighten, act_sat_up, act_sat_down, act_gray, act_sepia
            fit_menu = target_menu.addMenu("Image Fit")
            fit_menu.setFont(menu_font); fit_menu.setStyleSheet(self.styleSheet())
            fit_group = QActionGroup(fit_menu); fit_group.setExclusive(True)
            first_fit = self.selected_images_for_print[p_idxs[0]].get('fit_mode', self.combo_fit_mode.currentText())
            all_same_fit = all(self.selected_images_for_print[i].get('fit_mode', self.combo_fit_mode.currentText()) == first_fit for i in p_idxs)
            for label, prefix in (("Fill Slot (Crop Edges)", "Fill"), ("Fit Entire Image", "Fit"), ("Stretch to Fill", "Stretch")):
                act = fit_menu.addAction(label)
                act.setCheckable(True)
                act.setChecked(all_same_fit and first_fit.startswith(prefix))
                fit_group.addAction(act)
                fit_actions[act] = (label, prefix)

            size_menu = target_menu.addMenu("Change Print Size")
            size_menu.setFont(menu_font); size_menu.setStyleSheet(self.styleSheet())
            for name, w, h in self.photo_presets:
                if name != "Custom Size":
                    sa = size_menu.addAction(name)
                    size_actions[sa] = name
            act_custom_size = size_menu.addAction("Set Custom Size (mm)...")

            tile_menu = target_menu.addMenu("Change Sheet Tiles")
            tile_menu.setFont(menu_font); tile_menu.setStyleSheet(self.styleSheet())
            for t_idx, (t_name, tc, tr) in enumerate(self.tile_presets):
                if tc > 0 and tr > 0:
                    ta = tile_menu.addAction(t_name)
                    tile_actions[ta] = t_idx

            target_menu.addSeparator()
            if not from_preview_strip:
                if len(p_idxs) == 1 and not is_mixed:
                    act_pan_zoom = target_menu.addAction("Pan & Zoom Image (Drag / Wheel)")
                else:
                    act_pz_dis = target_menu.addAction("Pan & Zoom (Select 1 Photo)")
                    act_pz_dis.setEnabled(False)
            act_reset_crop = target_menu.addAction("Reset Framing & Zoom")
            target_menu.addSeparator()
            act_bright = target_menu.addAction("Brighten (+10%)"); act_dark = target_menu.addAction("Darken (-10%)")
            act_deepen = target_menu.addAction("Contrast (+10%)"); act_lighten = target_menu.addAction("Contrast (-10%)")
            act_sat_up = target_menu.addAction("Saturation (+15%)"); act_sat_down = target_menu.addAction("Desaturate (-15%)")
            target_menu.addSeparator()
            act_gray = target_menu.addAction("Grayscale"); act_gray.setCheckable(True)
            act_gray.setChecked(all(bool(self.selected_images_for_print[i].get('gray', False)) for i in p_idxs))
            act_sepia = target_menu.addAction("Sepia Tone"); act_sepia.setCheckable(True)
            act_sepia.setChecked(all(bool(self.selected_images_for_print[i].get('sepia', False)) for i in p_idxs))

        def _populate_doc_controls(target_menu, d_idxs):
            nonlocal act_change_page, act_rotate, act_toggle_hc
            if len(d_idxs) == 1 and not is_mixed:
                d0 = self.selected_images_for_print[d_idxs[0]]
                tp, cp = int(d0.get('total_pages', 1)), int(d0.get('page', 0))
                if tp > 1:
                    act_change_page = target_menu.addAction(f"Change Document Page ({cp + 1} of {tp})...")
            doc_layout_menu = target_menu.addMenu("Document Layout")
            doc_layout_menu.setFont(menu_font); doc_layout_menu.setStyleSheet(self.styleSheet())
            for d_idx, (d_name, _, _) in enumerate(self.doc_layout_presets):
                da = doc_layout_menu.addAction(d_name)
                doc_layout_actions[da] = d_idx
            act_rotate = target_menu.addAction("Rotate Page (90°)" if len(d_idxs) == 1 else f"Rotate {len(d_idxs)} Pages (90°)")
            act_toggle_hc = target_menu.addAction("High-Contrast Text (B&W)")
            act_toggle_hc.setCheckable(True)
            act_toggle_hc.setChecked(all(bool(self.selected_images_for_print[i].get('high_contrast', False)) for i in d_idxs))

        if is_mixed:
            p_sub = menu.addMenu(f"Photo Edits ({len(photo_indices)} Photos)")
            p_sub.setFont(menu_font); p_sub.setStyleSheet(self.styleSheet())
            _populate_photo_controls(p_sub, photo_indices)
            d_sub = menu.addMenu(f"Document Edits ({len(doc_indices)} Docs)")
            d_sub.setFont(menu_font); d_sub.setStyleSheet(self.styleSheet())
            _populate_doc_controls(d_sub, doc_indices)
        elif doc_indices:
            _populate_doc_controls(menu, doc_indices)
        else:
            _populate_photo_controls(menu, photo_indices)

        menu.addSeparator()
        act_move_l = menu.addAction("Move Earlier in Sheet Order")
        act_move_l.setEnabled(min(indices) > 0)
        act_move_r = menu.addAction("Move Later in Sheet Order")
        act_move_r.setEnabled(max(indices) < n - 1)
        menu.addSeparator()
        act_select_all = menu.addAction("Select All Items (Ctrl+A)") if (from_preview_strip and n > 1 and len(indices) < n) else None
        act_copy = menu.addAction(f"Copy {len(indices)} Items" if multi else "Copy")
        act_paste = menu.addAction("Paste Copied Items (Ctrl+V)") if (from_preview_strip and getattr(self, 'clipboard_items', None)) else None
        act_duplicate = menu.addAction(f"Duplicate {len(indices)} Items" if multi else ("Duplicate Page" if doc_indices else "Duplicate Image"))
        act_toggle_rows = None
        act_collapse_top_tray = None
        if from_preview_strip:
            menu.addSeparator()
            act_toggle_rows = menu.addAction("2-Row Preview Strip")
            act_toggle_rows.setCheckable(True)
            act_toggle_rows.setChecked(getattr(self, 'preview_strip_rows', 1) == 2)
            act_collapse_top_tray = menu.addAction("Collapse Top Preview Tray (Ctrl+T)")
        menu.addSeparator()
        act_none = menu.addAction("Reset All Edits" if (photo_indices or multi) else "Reset Page Edits")
        act_remove = menu.addAction(f"Remove {len(indices)} Items from Sheet" if multi else "Remove from Sheet")

        action = menu.exec(global_pos)
        if action is None:
            return

        state_changed = False
        full_canvas_refresh = False

        if action == act_move_l:
            self.move_selected_canvas_items(-1)
            return
        elif action == act_move_r:
            self.move_selected_canvas_items(1)
            return
        elif act_select_all and action == act_select_all:
            self.select_all_canvas_items()
            return
        elif action == act_copy:
            self.copy_canvas_image(from_button=True)
            return
        elif act_paste and action == act_paste:
            self.paste_canvas_image(from_button=True)
            return
        elif action == act_duplicate:
            self.duplicate_canvas_image(from_menu=True)
            return
        elif act_toggle_rows and action == act_toggle_rows:
            self.toggle_preview_strip_rows()
            return
        elif act_collapse_top_tray and action == act_collapse_top_tray:
            self.toggle_top_preview_panel(collapsed=True)
            return
        elif action == act_remove:
            self.remove_selected_canvas_image(from_button=True)
            return
        elif act_pan_zoom and action == act_pan_zoom and len(photo_indices) == 1:
            p_idx = photo_indices[0]
            self.set_canvas_selection([p_idx], primary=p_idx, jump_to_sheet=True)
            self.view.activate_menu_pan_zoom(p_idx, initial_zoom_step=1.0)
            return
        elif act_change_page and action == act_change_page and len(doc_indices) == 1:
            d_idx = doc_indices[0]
            d0 = self.selected_images_for_print[d_idx]
            tp, cp = int(d0.get('total_pages', 1)), int(d0.get('page', 0))
            chosen, ok = QInputDialog.getItem(self, "Select Document Page", "Display Page:", [f"Page {i+1}" for i in range(tp)], cp, False)
            if ok and chosen:
                d0['page'] = int(chosen.split()[1]) - 1
                self._rendered_preview_pixmaps.pop(d_idx, None)
                state_changed = True
        elif action in doc_layout_actions:
            self.active_layout_source = "doc"
            self.combo_doc_layout.setCurrentIndex(doc_layout_actions[action])
            return
        elif act_rotate and action == act_rotate:
            for i in doc_indices:
                self.selected_images_for_print[i]['landscape'] = not self.selected_images_for_print[i].get('landscape', False)
                self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
            full_canvas_refresh = True
        elif act_toggle_hc and action == act_toggle_hc:
            turn_on = not all(bool(self.selected_images_for_print[i].get('high_contrast', False)) for i in doc_indices)
            for i in doc_indices:
                self.selected_images_for_print[i]['high_contrast'] = turn_on
                self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif action in fit_actions:
            chosen_label, prefix = fit_actions[action]
            for i in photo_indices:
                d = self.selected_images_for_print[i]
                d['fit_mode'] = chosen_label
                d['custom_fit_mode'] = True
                if prefix in ("Fit", "Stretch"):
                    d['zoom'] = 1.0; d['crop_x'] = 0.5; d['crop_y'] = 0.5
                self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif action == act_custom_size:
            cur_w, cur_h = self.get_current_layout_dimensions(sheet_kind="photo")
            def_w = max(10, min(500, int(round(cur_w))))
            def_h = max(10, min(500, int(round(cur_h))))
            new_w, ok1 = QInputDialog.getInt(self, "Custom Width", "Width in mm (10-500):", def_w, 10, 500)
            if ok1:
                new_h, ok2 = QInputDialog.getInt(self, "Custom Height", "Height in mm (10-500):", def_h, 10, 500)
                if ok2:
                    self.set_layout_mode("size", trigger=False)
                    self.spin_custom_w.blockSignals(True); self.spin_custom_w.setValue(new_w); self.spin_custom_w.blockSignals(False)
                    self.spin_custom_h.blockSignals(True); self.spin_custom_h.setValue(new_h); self.spin_custom_h.blockSignals(False)
                    self.combo_photo.blockSignals(True); self.combo_photo.setCurrentText("Custom Size"); self.combo_photo.blockSignals(False)
                    self._sync_photo_tile_visibility()
                    self.apply_global_photo_size()
            return
        elif action in size_actions:
            self.set_layout_mode("size", trigger=False)
            self.combo_photo.blockSignals(True); self.combo_photo.setCurrentText(size_actions[action]); self.combo_photo.blockSignals(False)
            self._sync_photo_tile_visibility()
            self.apply_global_photo_size()
            return
        elif action in tile_actions:
            self.set_layout_mode("tile", preset_index=tile_actions[action])
            return
        elif act_reset_crop and action == act_reset_crop:
            for i in photo_indices:
                d = self.selected_images_for_print[i]
                d['crop_x'] = 0.5; d['crop_y'] = 0.5; d['zoom'] = 1.0
                d.pop('fit_mode', None); d.pop('custom_fit_mode', None)
                self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif action == act_none:
            for i in indices:
                d = self.selected_images_for_print[i]
                if is_doc_file(d['path']):
                    d['landscape'] = False; d['high_contrast'] = False
                    d['crop_x'] = 0.5; d['crop_y'] = 0.5; d['zoom'] = 1.0
                    d.pop('fit_mode', None); d.pop('custom_fit_mode', None)
                else:
                    self.selected_images_for_print[i] = {
                        "path": d['path'], "page": 0, "total_pages": 1, "landscape": False,
                        "b": 1.0, "c": 1.0, "s": 1.0, "gray": False, "sepia": False,
                        "crop_x": 0.5, "crop_y": 0.5, "zoom": 1.0, "high_contrast": False
                    }
                self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
            full_canvas_refresh = bool(doc_indices)
        elif act_bright and action == act_bright:
            for i in photo_indices: self.selected_images_for_print[i]['b'] += 0.1; self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif act_dark and action == act_dark:
            for i in photo_indices: self.selected_images_for_print[i]['b'] = max(0.1, self.selected_images_for_print[i]['b'] - 0.1); self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif act_deepen and action == act_deepen:
            for i in photo_indices: self.selected_images_for_print[i]['c'] += 0.1; self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif act_lighten and action == act_lighten:
            for i in photo_indices: self.selected_images_for_print[i]['c'] = max(0.1, self.selected_images_for_print[i]['c'] - 0.1); self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif act_sat_up and action == act_sat_up:
            for i in photo_indices: self.selected_images_for_print[i]['s'] += 0.15; self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif act_sat_down and action == act_sat_down:
            for i in photo_indices: self.selected_images_for_print[i]['s'] = max(0.0, self.selected_images_for_print[i]['s'] - 0.15); self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif act_gray and action == act_gray:
            turn_on = not all(bool(self.selected_images_for_print[i].get('gray', False)) for i in photo_indices)
            for i in photo_indices:
                self.selected_images_for_print[i]['gray'] = turn_on
                if turn_on: self.selected_images_for_print[i]['sepia'] = False
                self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True
        elif act_sepia and action == act_sepia:
            turn_on = not all(bool(self.selected_images_for_print[i].get('sepia', False)) for i in photo_indices)
            for i in photo_indices:
                self.selected_images_for_print[i]['sepia'] = turn_on
                if turn_on: self.selected_images_for_print[i]['gray'] = False
                self._rendered_preview_pixmaps.pop(i, None)
            state_changed = True

        if state_changed:
            self.save_history_state()
            if full_canvas_refresh:
                self.update_canvas(reset_zoom=False)
            else:
                for i in indices:
                    if i in self.canvas_pixmap_items:
                        self.update_single_canvas_item(i)
                    else:
                        self.refresh_placed_preview_item(i)
            self.update_selected_label()

    def toggle_gallery_panel(self, collapsed=None):
        if not hasattr(self, 'left_panel') or not hasattr(self, 'splitter'):
            return
        target = (not getattr(self, 'is_gallery_collapsed', False)) if collapsed is None else bool(collapsed)
        if target == getattr(self, 'is_gallery_collapsed', False):
            self._update_gallery_toggle_button()
            return

        sizes = self.splitter.sizes()
        if target:
            if len(sizes) == 3 and sizes[0] >= CONFIG["LEFT_PANEL_MIN"]:
                self._saved_left_panel_width = sizes[0]
            self.is_gallery_collapsed = True
            self.left_panel.setVisible(False)
        else:
            self.is_gallery_collapsed = False
            self.left_panel.setVisible(True)
            total_w = max(self.splitter.width(), sum(sizes), 600)
            cur_rw = sizes[2] if (len(sizes) == 3 and sizes[2] >= CONFIG["RIGHT_PANEL_MIN"]) else CONFIG["RIGHT_PANEL_WIDTH"]
            min_lw = max(CONFIG["LEFT_PANEL_MIN"], self.left_panel.minimumWidth())
            max_lw = max(min_lw, min(self.left_panel.maximumWidth(), total_w - cur_rw - 180))
            restore_lw = max(min_lw, min(max_lw, int(getattr(self, '_saved_left_panel_width', CONFIG["LEFT_PANEL_WIDTH"]))))
            restore_cw = max(180, total_w - restore_lw - cur_rw)
            self.splitter.setSizes([restore_lw, restore_cw, cur_rw])
            QTimer.singleShot(0, self._recalculate_gallery_grid)
            QTimer.singleShot(0, self._update_workspace_label)
            QTimer.singleShot(0, self._update_brand_label)

        self._sync_collapsed_edge_margins()
        self._update_gallery_toggle_button()
        if hasattr(self, 'settings'):
            self.settings.setValue("gallery_collapsed", self.is_gallery_collapsed)
            self.settings.setValue("left_panel_width", int(getattr(self, '_saved_left_panel_width', CONFIG["LEFT_PANEL_WIDTH"])))
        QTimer.singleShot(15, self._reflow_canvas_after_panel_toggle)

    def toggle_top_preview_panel(self, collapsed=None):
        if not hasattr(self, 'placed_preview_panel'):
            return
        target = (not getattr(self, 'is_top_preview_collapsed', False)) if collapsed is None else bool(collapsed)
        if target == getattr(self, 'is_top_preview_collapsed', False):
            self._update_top_tray_toggle_button()
            return
        self.is_top_preview_collapsed = target
        has_items = bool(getattr(self, 'selected_images_for_print', []))
        self.placed_preview_panel.setVisible(has_items and not self.is_top_preview_collapsed)
        self._update_top_tray_toggle_button()
        if hasattr(self, 'settings'):
            self.settings.setValue("top_preview_collapsed", self.is_top_preview_collapsed)
        QTimer.singleShot(15, self._reflow_canvas_after_panel_toggle)

    def show_settings_page(self):
        if not hasattr(self, 'settings_page') or not hasattr(self, 'main_stack'):
            return
        if hasattr(self, 'view'):
            self.view.cancel_interaction()
        self.settings_page.sync_from_config()
        self.settings_page.apply_responsive_metrics(CONFIG["UI_FONT_SIZE"], CONFIG["UI_SCALE"], max(600, self.width()))
        self.settings_page.update_theme_icons(self.is_dark_mode)
        self.main_stack.setCurrentIndex(2)
        self.setWindowTitle("Linux Print Studio — Settings")

    def close_settings_page(self):
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 2:
            self.main_stack.setCurrentIndex(0)
            self.setWindowTitle("Linux Print Studio")
            self._style_accent_swatches(diameter=getattr(self, '_active_swatch_d', 20))
            if not getattr(self, 'is_gallery_collapsed', False):
                QTimer.singleShot(0, self._on_gallery_reflow_tick)
            if getattr(self, '_canvas_scale_dirty', False):
                do_reset = bool(getattr(self, '_canvas_scale_reset_zoom', False))
                self._canvas_scale_dirty = False
                self._canvas_scale_reset_zoom = False
                self.update_canvas(reset_zoom=do_reset)
            QTimer.singleShot(15, self._reflow_canvas_after_panel_toggle)

    def _handle_escape_shortcut(self):
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            self.close_print_preview()
            return
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 2:
            self.close_settings_page()
            return
        if hasattr(self, 'view') and getattr(self.view, '_is_dragging_swap', False):
            self.view._cancel_swap_drag()
            return
        if hasattr(self, 'view') and self.view._menu_pan_zoom_idx is not None:
            self.view._deactivate_menu_pan_zoom()
            return
        if self.active_canvas_index is not None or getattr(self, 'selected_canvas_indices', []):
            self.set_canvas_selection([], primary=None, jump_to_sheet=False)
            return

    def _reset_active_view_zoom(self):
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            self.preview_page._fit_page()
            return
        if hasattr(self, 'view'):
            self.view.fit_canvas()

    def _zoom_active_view_step(self, factor):
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            if factor > 1.0: self.preview_page._zoom_in()
            else: self.preview_page._zoom_out()
            return
        if hasattr(self, 'view'):
            self.view.zoom_by(factor)

    def _apply_default_left_vsplit(self, total_h=None):
        """Balance the left pane so the gallery section occupies ~50% of the total left-pane height while giving folders generous vertical room."""
        if not hasattr(self, 'left_vsplitter'):
            return
        pane_h = int(total_h) if total_h is not None else max(440, self.left_panel.height() if hasattr(self, 'left_panel') and self.left_panel.height() > 200 else (self.height() if self.height() > 200 else 720))
        vsplit_h = self.left_vsplitter.height()
        if vsplit_h <= 160:
            vsplit_h = max(240, pane_h - 150)
        # Target gallery section at ~50% of the total pane height (clamped cleanly so folder tree always keeps ample room)
        target_gal = max(110, min(int(round(vsplit_h * 0.60)), int(round(pane_h * 0.50))))
        target_top = max(110, vsplit_h - target_gal)
        self.left_vsplitter.setSizes([target_top, target_gal])

    def _on_left_vsplitter_moved(self, _pos, _index):
        self._left_vsplit_user_adjusted = True
        self._gallery_reflow_timer.start()

    def _on_gallery_reflow_tick(self):
        self._recalculate_gallery_grid()
        self._update_workspace_label()
        self._update_brand_label()

    def eventFilter(self, obj, event):
        if hasattr(self, 'edge_strip_frame') and obj == self.edge_strip_frame:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                if getattr(self, 'is_gallery_collapsed', False):
                    self.toggle_gallery_panel(collapsed=False)
                    event.accept()
                    return True
        if hasattr(self, 'gallery') and obj == self.gallery.viewport():
            if event.type() == QEvent.Type.Resize:
                if hasattr(self, '_gallery_reflow_timer'):
                    self._gallery_reflow_timer.start()
                else:
                    QTimer.singleShot(0, self._recalculate_gallery_grid)
            elif event.type() == QEvent.Type.Wheel and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                delta = event.angleDelta().y()
                curr_px = int(CONFIG.get("THUMBNAIL_TARGET_PX", 64))
                if delta > 0:
                    self.set_thumbnail_target_size(curr_px + 6)
                elif delta < 0:
                    self.set_thumbnail_target_size(curr_px - 6)
                event.accept()
                return True
        return super().eventFilter(obj, event)

    def estimate_gallery_columns(self):
        """Return active gallery column count (estimates cleanly from cached viewport width even when Settings covers the editor)."""
        vw = 0
        if hasattr(self, 'gallery') and self.gallery.isVisible():
            vw = self.gallery.viewport().width()
        if vw <= 20:
            vw = int(getattr(self, '_last_gallery_vw', 0) or max(140, CONFIG.get("LEFT_PANEL_WIDTH", 272) - 30))
        scale = CONFIG.get("UI_SCALE", 1.0)
        base_target = int(CONFIG.get("THUMBNAIL_TARGET_PX", 64))
        eff_target = max(44, min(170, int(round(base_target * scale))))
        avail_w = max(60, vw - 2)
        return max(2, int(avail_w // eff_target))

    def _recalculate_gallery_grid(self):
        if not hasattr(self, 'gallery'): return
        vw = self.gallery.viewport().width()
        if vw <= 20: return
        self._last_gallery_vw = vw
        scale = CONFIG.get("UI_SCALE", 1.0)
        base_target = int(CONFIG.get("THUMBNAIL_TARGET_PX", 64))
        eff_target = max(44, min(170, int(round(base_target * scale))))
        avail_w = max(60, vw - 2)
        cols = max(2, int(avail_w // eff_target))
        cell_w = max(40, avail_w // cols)
        icon_dim = max(32, cell_w - 4)
        self._gallery_active_cols = cols
        self.gallery.setSpacing(0)
        self.gallery.setGridSize(QSize(cell_w, cell_w))
        self.gallery.setIconSize(QSize(icon_dim, icon_dim))

    def set_thumbnail_target_size(self, target_px):
        target_px = max(44, min(150, int(target_px)))
        CONFIG["THUMBNAIL_TARGET_PX"] = target_px
        if hasattr(self, 'settings'):
            self.settings.setValue("thumbnail_target_px", target_px)
        self._recalculate_gallery_grid()

    def has_active_work(self):
        in_live_edit = hasattr(self, 'view') and (
            getattr(self.view, '_menu_pan_zoom_idx', None) is not None or
            getattr(self.view, '_is_crop_nudging', False) or
            getattr(self.view, '_is_dragging_crop', False) or
            getattr(self.view, '_is_dragging_swap', False)
        )
        return bool(self.selected_images_for_print) or bool(getattr(self, 'has_unsaved_changes', False)) or in_live_edit

    def closeEvent(self, event):
        # 1. Clicking title-bar X on Print Preview or Settings returns to the main Studio workspace instead of quitting
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            event.ignore()
            self.close_print_preview()
            return
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 2:
            event.ignore()
            self.close_settings_page()
            return
        # 2. Warn before closing if enabled and any document, text, or image is placed or currently being modified
        if CONFIG.get("CONFIRM_ON_EXIT", True) and self.has_active_work():
            count = len(self.selected_images_for_print)
            in_live_edit = hasattr(self, 'view') and (
                getattr(self.view, '_menu_pan_zoom_idx', None) is not None or
                getattr(self.view, '_is_crop_nudging', False)
            )
            detail = "An active edit is currently in progress and " if in_live_edit else ""
            msg = (
                f"{detail}you have {count} item(s) on your sheet.\n"
                "Closing now will discard your current layout and modifications.\n\n"
                "Are you sure you want to exit?"
            )
            ans = QMessageBox.warning(
                self, "Unsaved Work — Confirm Exit", msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self._is_closing = True
        for t_attr in ('_layout_timer', '_size_debounce_timer', '_text_style_timer', '_preview_icon_timer', '_gallery_reflow_timer'):
            tmr = getattr(self, t_attr, None)
            if tmr is not None: tmr.stop()
        if hasattr(self, 'settings') and hasattr(self, 'splitter'):
            cur_sizes = self.splitter.sizes()
            saved_lw = int(getattr(self, '_saved_left_panel_width', CONFIG["LEFT_PANEL_WIDTH"]))
            if getattr(self, 'is_gallery_collapsed', False) and len(cur_sizes) == 3:
                cur_rw = cur_sizes[2] if cur_sizes[2] >= CONFIG["RIGHT_PANEL_MIN"] else CONFIG["RIGHT_PANEL_WIDTH"]
                total_w = max(sum(cur_sizes), self.splitter.width(), 600)
                persist_sizes = [saved_lw, max(180, total_w - saved_lw - cur_rw), cur_rw]
            else:
                persist_sizes = cur_sizes
                if len(cur_sizes) == 3 and cur_sizes[0] >= CONFIG["LEFT_PANEL_MIN"]:
                    saved_lw = cur_sizes[0]
            self.settings.setValue("splitter_sizes", persist_sizes)
            self.settings.setValue("left_panel_width", saved_lw)
            if hasattr(self, 'left_vsplitter'):
                vs = self.left_vsplitter.sizes()
                if len(vs) == 2 and vs[0] >= 80 and vs[1] >= 90:
                    self.settings.setValue("left_vsplitter_sizes", vs)
            self.settings.setValue("gallery_collapsed", bool(getattr(self, 'is_gallery_collapsed', False)))
            self.settings.setValue("top_preview_collapsed", bool(getattr(self, 'is_top_preview_collapsed', False)))
            self.settings.setValue("theme", "dark" if self.is_dark_mode else "light")
            self.settings.setValue("accent_palette", getattr(self, 'accent_key', 'blue'))
        self.render_thread_pool.clear(); self.thumb_thread_pool.clear(); self.cups_thread_pool.clear()
        all_done = (
            self.render_thread_pool.waitForDone(3000) and
            self.thumb_thread_pool.waitForDone(3000) and
            self.cups_thread_pool.waitForDone(3000)
        )
        if hasattr(self, 'view'):
            self.view.clear_proxy_cache()
        if hasattr(self, 'preview_page'):
            self.preview_page.clear_preview_cache()
        if all_done and os.path.exists(DOC_CACHE_DIR):
            shutil.rmtree(DOC_CACHE_DIR, ignore_errors=True)
        super().closeEvent(event)


    # ================= SECTION 9: FILE BROWSER & THUMBNAILS =================
    def _update_brand_label(self):
        if not hasattr(self, 'lbl_app_brand'): return
        full_title = "Linux Print Studio"
        f_size = CONFIG["UI_FONT_SIZE"]
        brand_fs = max(19, int(round(f_size * 1.48)))
        fw = get_font_weight_profile()
        b_font = QFont(self.lbl_app_brand.font())
        b_font.setPixelSize(brand_fs)
        b_font.setWeight(fw["qt_head"])
        self.lbl_app_brand.setFont(b_font)
        w = self.lbl_app_brand.width()
        if w > 60:
            fm = QFontMetrics(b_font)
            self.lbl_app_brand.setText(fm.elidedText(full_title, Qt.TextElideMode.ElideRight, max(60, w - 28)))
        else:
            self.lbl_app_brand.setText(full_title)

    def _update_workspace_label(self):
        if not hasattr(self, 'lbl_workspace'): return
        raw = os.path.basename(self.workspace_root) or self.workspace_root
        fm = QFontMetrics(self.lbl_workspace.font())
        avail = max(48, self.lbl_workspace.width() - 8)
        self.lbl_workspace.setText(fm.elidedText(raw, Qt.TextElideMode.ElideMiddle, avail))
        self.lbl_workspace.setToolTip(format_safe_display_path(self.workspace_root))

    def change_workspace(self):
        folder_path = QFileDialog.getExistingDirectory(self, "Choose Media Folder", self.workspace_root)
        if folder_path:
            self.workspace_root = os.path.abspath(folder_path); self.current_folder = self.workspace_root; self.settings.setValue("workspace_root", self.workspace_root)
            self._update_workspace_label()
            self.dir_model.setRootPath(self.workspace_root); self.tree.setRootIndex(self.dir_model.index(self.workspace_root))
            self.gallery.clear(); self.btn_up_folder.setEnabled(False)
            if os.path.isdir(self.workspace_root): self.load_images_from_folder(self.workspace_root)

    def on_tree_clicked(self, index):
        path = self.dir_model.filePath(index)
        if os.path.isdir(path): self.load_images_from_folder(path)

    def go_up_folder(self):
        curr = os.path.abspath(self.current_folder); root = os.path.abspath(self.workspace_root)
        if curr == root or not curr.startswith(root): return
        parent = os.path.dirname(curr)
        if len(parent) < len(root) or not parent.startswith(root): parent = root
        self.load_images_from_folder(parent)
        idx = self.dir_model.index(parent)
        if idx.isValid(): self.tree.setCurrentIndex(idx); self.tree.scrollTo(idx)

    def create_themed_placeholder(self, tag):
        size = 128; pix = QPixmap(size, size)
        pal = self._get_active_palette()
        d, l = pal["dark"], pal["light"]
        bg_col = QColor(d["input_bg"]) if self.is_dark_mode else QColor(l["sec_bg"])
        border_col = QColor(d["soft_border"]) if self.is_dark_mode else QColor(l["soft_border"])
        text_col = QColor(d["muted_text"]) if self.is_dark_mode else QColor(l["text"])
        pix.fill(Qt.GlobalColor.transparent); p = QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(bg_col); p.setPen(QPen(border_col, 1.5)); p.drawRoundedRect(2, 2, size - 4, size - 4, 8, 8)
        p.setPen(text_col); p.setFont(QFont("Arial", 14, QFont.Weight.Bold)); p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, tag)
        p.end()
        return QIcon(pix)

    def load_images_from_folder(self, folder_path):
        self.current_folder = os.path.abspath(folder_path); root = os.path.abspath(self.workspace_root)
        if hasattr(self, 'btn_up_folder'): self.btn_up_folder.setEnabled(self.current_folder != root and self.current_folder.startswith(root))
        self.folder_generation += 1; self.thumb_thread_pool.clear(); self.gallery.clear(); self.gallery_items_by_path.clear()
        if not os.path.isdir(self.current_folder): return

        valid_entries = []
        try:
            with os.scandir(self.current_folder) as it:
                for entry in it:
                    if entry.is_file() and entry.name.lower().endswith(ALL_VALID_EXTENSIONS): valid_entries.append((entry.name, entry.path, entry.name.lower()))
        except Exception: return

        valid_entries.sort(key=lambda x: x[0].lower()); self.gallery.setUpdatesEnabled(False)
        pending_thumbs = []
        placeholder_icons = {}
        for name, full_path, lower in valid_entries:
            try: mtime = os.path.getmtime(full_path)
            except OSError: mtime = 0.0
            tkey = (full_path, mtime)
            if tkey in self.thumbnail_cache:
                self.thumbnail_cache.move_to_end(tkey)
                icon = QIcon(self.thumbnail_cache[tkey])
                tag = None
            else:
                if lower.endswith(IMG_EXTENSIONS): tag = "IMG"
                elif lower.endswith('.pdf'): tag = "PDF"
                elif lower.endswith(TEXT_EXTENSIONS): tag = "TXT"
                else: tag = "DOC"
                if tag not in placeholder_icons:
                    placeholder_icons[tag] = self.create_themed_placeholder(tag)
                icon = placeholder_icons[tag]
                if tag != "DOC":
                    pending_thumbs.append((full_path, mtime))
            item = QListWidgetItem(icon, ""); item.setToolTip(name); item.setData(Qt.ItemDataRole.UserRole, full_path)
            if tag:
                item.setData(Qt.ItemDataRole.UserRole + 1, tag)
            self.gallery.addItem(item); self.gallery_items_by_path[full_path] = item
        self.gallery.setUpdatesEnabled(True)
        if hasattr(self, 'edit_gallery_filter') and self.edit_gallery_filter.text():
            self.filter_gallery_items(self.edit_gallery_filter.text())
        self._recalculate_gallery_grid()

        for full_path, mtime in pending_thumbs:
            worker = ThumbnailWorker(self.folder_generation, full_path, mtime, 144, self)
            worker.signals.ready.connect(self.on_thumbnail_ready)
            self.thumb_thread_pool.start(worker)

    def filter_gallery_items(self, query):
        q = (query or "").strip().lower()
        for i in range(self.gallery.count()):
            item = self.gallery.item(i)
            fname = (item.toolTip() or "").lower()
            item.setHidden(bool(q) and q not in fname)

    def on_thumbnail_ready(self, gen, filepath, mtime, qimage):
        if getattr(self, '_is_closing', False) or gen != self.folder_generation: return
        pixmap = QPixmap.fromImage(qimage)
        tkey = (filepath, mtime)
        if len(self.thumbnail_cache) >= self.MAX_THUMB_CACHE: self.thumbnail_cache.popitem(last=False)
        self.thumbnail_cache[tkey] = pixmap
        if filepath in self.gallery_items_by_path:
            g_item = self.gallery_items_by_path[filepath]
            g_item.setIcon(QIcon(pixmap))
            g_item.setData(Qt.ItemDataRole.UserRole + 1, None)

    def refresh_gallery_placeholders(self):
        if not hasattr(self, 'gallery'):
            return
        cache_icons = {}
        for i in range(self.gallery.count()):
            it = self.gallery.item(i)
            tag = it.data(Qt.ItemDataRole.UserRole + 1)
            if tag:
                if tag not in cache_icons:
                    cache_icons[tag] = self.create_themed_placeholder(tag)
                it.setIcon(cache_icons[tag])


    # ================= SECTION 10: GRID, MARGINS & ITEM CONTROLS =================
    def _on_gallery_selection_changed(self):
        if self.gallery.selectedItems():
            self.selected_canvas_indices = []
            self.active_canvas_index = None
            self._clear_canvas_highlights()
        self.update_selected_label()

    def _sheet_content_flags(self):
        has_photos = False
        has_docs = False
        has_texts = False
        for it in self.selected_images_for_print:
            p = it['path']
            if is_doc_file(p):
                has_docs = True
                if p.lower().endswith(TEXT_EXTENSIONS):
                    has_texts = True
            else:
                has_photos = True
        return has_photos, has_docs, has_texts

    def build_sheet_plan(self, landscape_override=None, paper_size_override_mm=None):
        """Single source of truth for per-sheet typed pagination: Docs/Texts ALWAYS stay on doc sheets; Photos ALWAYS stay on photo sheets."""
        if not self.selected_images_for_print:
            empty_kind = "doc" if getattr(self, 'active_layout_source', 'photo') == 'doc' else "photo"
            return [{"kind": empty_kind, "indices": []}]

        doc_cap = max(1, self.compute_sheet_grid(
            dpi=300, sheet_kind="doc",
            landscape_override=landscape_override, paper_size_override_mm=paper_size_override_mm
        )["capacity"])
        photo_cap = max(1, self.compute_sheet_grid(
            dpi=300, sheet_kind="photo",
            landscape_override=landscape_override, paper_size_override_mm=paper_size_override_mm
        )["capacity"])

        plan = []
        for idx, item in enumerate(self.selected_images_for_print):
            kind = "doc" if is_doc_file(item['path']) else "photo"
            cap = doc_cap if kind == "doc" else photo_cap
            if plan and plan[-1]["kind"] == kind and len(plan[-1]["indices"]) < cap:
                plan[-1]["indices"].append(idx)
            else:
                plan.append({"kind": kind, "indices": [idx]})
        return plan

    def get_total_pages(self, landscape_override=None, paper_size_override_mm=None):
        return max(1, len(self.build_sheet_plan(
            landscape_override=landscape_override, paper_size_override_mm=paper_size_override_mm
        )))

    def _find_sheet_for_item(self, item_idx, plan=None):
        if plan is None:
            plan = self.build_sheet_plan()
        for p_idx, sheet in enumerate(plan):
            if item_idx in sheet["indices"]:
                return p_idx
        return max(0, len(plan) - 1)

    def _get_active_sheet_kind(self, page_idx=None):
        plan = self.build_sheet_plan()
        p = self.current_page if page_idx is None else page_idx
        p = max(0, min(len(plan) - 1, p))
        return plan[p]["kind"]

    def _on_settings_tab_changed(self, tab_idx):
        if not getattr(self, 'ui_initialized', False):
            return
        if not self.selected_images_for_print and tab_idx in (0, 1):
            new_src = "doc" if tab_idx == 1 else "photo"
            if new_src != getattr(self, 'active_layout_source', 'photo'):
                self.active_layout_source = new_src
                self.trigger_layout_change(preserve_zoom=True)

    def _on_photo_visual_setting_changed(self):
        has_photos, _, _ = self._sheet_content_flags()
        if has_photos:
            self.trigger_layout_change(preserve_zoom=True)

    def _on_photo_spacing_changed(self):
        has_photos, has_docs, _ = self._sheet_content_flags()
        if has_docs and not has_photos:
            return
        if not self.selected_images_for_print:
            self.active_layout_source = "photo"
        self.schedule_layout_update()

    def _on_doc_layout_changed(self):
        has_photos, has_docs, _ = self._sheet_content_flags()
        if has_photos and not has_docs:
            return
        if not self.selected_images_for_print:
            self.active_layout_source = "doc"
        if getattr(self, 'ui_initialized', False):
            self.save_history_state()
        self.trigger_layout_change(preserve_zoom=True)
        self.update_selected_label()

    def _on_doc_spacing_changed(self):
        has_photos, has_docs, _ = self._sheet_content_flags()
        if has_photos and not has_docs:
            return
        if not self.selected_images_for_print:
            self.active_layout_source = "doc"
        self.schedule_layout_update()

    def _on_doc_visual_setting_changed(self):
        _, has_docs, _ = self._sheet_content_flags()
        if has_docs:
            self.trigger_layout_change(preserve_zoom=True)

    def _on_text_style_changed(self):
        """Debounce plain-text font/size changes so spinbox stepping never blocks the UI thread."""
        _, _, has_texts = self._sheet_content_flags()
        if not has_texts:
            return
        if hasattr(self, '_text_style_timer'):
            self._text_style_timer.start()
        else:
            self._apply_text_style_change()

    def _apply_text_style_change(self):
        """Recalculate page count on placed plain-text documents after font family or size settles."""
        _, _, has_texts = self._sheet_content_flags()
        if not has_texts:
            return
        txt_font = self.combo_txt_font.currentText() if hasattr(self, 'combo_txt_font') else "Monospace"
        txt_size = self.spin_txt_size.value() if hasattr(self, 'spin_txt_size') else 10
        for item in self.selected_images_for_print:
            if item['path'].lower().endswith(TEXT_EXTENSIONS):
                new_total = get_document_page_count(item['path'], txt_font=txt_font, txt_size=txt_size)
                item['total_pages'] = new_total
                if item.get('page', 0) >= new_total:
                    item['page'] = max(0, new_total - 1)
        self.trigger_layout_change(preserve_zoom=True)
        self.update_selected_label()

    def _get_cached_image_header_size(self, filepath):
        """Cache (path, mtime) -> (w, h) in memory so 60 Hz Pan & Zoom performs zero disk I/O."""
        try: mtime = os.path.getmtime(filepath)
        except OSError: mtime = 0.0
        key = (filepath, mtime)
        cache = getattr(self, '_image_header_cache', None)
        if cache is not None and key in cache:
            cache.move_to_end(key)
            return cache[key]
        reader = QImageReader(filepath)
        reader.setAutoTransform(True)
        sz = reader.size()
        res = (float(sz.width()), float(sz.height())) if sz.isValid() else (0.0, 0.0)
        if cache is not None:
            if len(cache) >= 256:
                cache.popitem(last=False)
            cache[key] = res
        return res

    def update_selected_label(self, sync_strip=True):
        items = self.gallery.selectedItems()
        sel_indices = self.get_effective_selected_indices()
        if len(sel_indices) > 1:
            p_cnt = sum(1 for i in sel_indices if not is_doc_file(self.selected_images_for_print[i]['path']))
            d_cnt = len(sel_indices) - p_cnt
            pal = self._get_active_palette()
            c_sub = pal["dark"]["sub_text"] if self.is_dark_mode else pal["light"]["sub_text"]
            parts = []
            if p_cnt: parts.append(f"{p_cnt} Photo{'s' if p_cnt != 1 else ''}")
            if d_cnt: parts.append(f"{d_cnt} Doc{'s' if d_cnt != 1 else ''}")
            self.label_file_info.setText(
                f"<b>Selected: {len(sel_indices)} Items</b> ({', '.join(parts)})<br>"
                f"<span style='color:{c_sub};'>Right-click to batch-edit, reorder, duplicate, or remove</span>"
            )
            if sync_strip:
                self.sync_placed_preview_strip()
            return
        if self.active_canvas_index is not None and self.active_canvas_index < len(self.selected_images_for_print):
            img_data = self.selected_images_for_print[self.active_canvas_index]
            is_doc = is_doc_file(img_data['path'])
            w_mm, h_mm = self._get_item_dimensions_mm(sheet_kind="doc" if is_doc else "photo")

            fname = os.path.basename(img_data['path']); page_text = f" (Page {img_data.get('page', 0)+1}/{img_data.get('total_pages', 1)})" if is_doc else ""
            if not is_doc and w_mm > 0 and h_mm > 0:
                sw, sh = self._get_cached_image_header_size(img_data['path'])
            else:
                sw, sh = 0.0, 0.0
            
            pal = self._get_active_palette()
            c_sub = pal["dark"]["sub_text"] if self.is_dark_mode else pal["light"]["sub_text"]
            if is_doc:
                c_ok = "#34D399" if self.is_dark_mode else "#047857"
                badge = f'<span style="color:{c_ok};">Crisp Vector / Document</span>'
                rot_txt = "90° Rotated" if img_data.get('landscape', False) else "Standard"
                doc_info = f"Orientation: {rot_txt}  |  Mode: {self.combo_doc_color.currentText() if hasattr(self, 'combo_doc_color') else 'Normal'}"
                self.label_file_info.setText(f"<b>Slot #{self.active_canvas_index + 1}:</b> {fname}{page_text}<br>{badge}<br><span style='color:{c_sub};'>{doc_info}</span>")
            else:
                if sw > 0 and sh > 0 and w_mm > 0 and h_mm > 0:
                    z = max(1.0, float(img_data.get('zoom', 1.0)))
                    fm = img_data.get('fit_mode', self.combo_fit_mode.currentText())
                    w_in, h_in = w_mm / 25.4, h_mm / 25.4
                    if fm.startswith("Stretch"):
                        eff_ppi = int(min(sw / w_in, sh / h_in))
                    elif fm.startswith("Fit"):
                        scale_s = min(w_in / sw, h_in / sh) * z
                        eff_ppi = int(1.0 / scale_s) if scale_s > 0 else 0
                    else:
                        scale_s = max(w_in / sw, h_in / sh) * z
                        eff_ppi = int(1.0 / scale_s) if scale_s > 0 else 0
                    c_ok = "#34D399" if self.is_dark_mode else "#047857"
                    c_warn = "#FBBF24" if self.is_dark_mode else "#B45309"
                    c_bad = "#F87171" if self.is_dark_mode else "#B91C1C"
                    if eff_ppi >= 300: badge = f'<span style="color:{c_ok};">{eff_ppi} PPI (Optimal Print)</span>'
                    elif eff_ppi >= 200: badge = f'<span style="color:{c_warn};">{eff_ppi} PPI (Good Quality)</span>'
                    else: badge = f'<span style="color:{c_bad};">{eff_ppi} PPI (Low Resolution)</span>'
                else:
                    c_ok = "#34D399" if self.is_dark_mode else "#047857"
                    badge = f'<span style="color:{c_ok};">Photo Ready</span>'
                zoom_val = int(img_data.get('zoom', 1.0) * 100)
                crop_info = f"Pan: {int(img_data.get('crop_x', 0.5)*100)}%, {int(img_data.get('crop_y', 0.5)*100)}%  |  Zoom: {zoom_val}%"
                self.label_file_info.setText(f"<b>Slot #{self.active_canvas_index + 1}:</b> {fname}<br>{badge}<br><span style='color:{c_sub};'>{crop_info}</span>")
        elif items:
            self.label_file_info.setText(f"<b>Folder File:</b> {os.path.basename(items[0].data(Qt.ItemDataRole.UserRole))}")
        else:
            self.label_file_info.setText("Selected: None")
        if sync_strip:
            self.sync_placed_preview_strip()

    def get_margins_mm(self):
        if self.check_borderless.isChecked(): return 0.0, 0.0, 0.0, 0.0
        if self.check_custom_margins.isChecked():
            return float(self.spin_m_left.value()), float(self.spin_m_top.value()), float(self.spin_m_right.value()), float(self.spin_m_bottom.value())
        m = float(self.spin_margin.value())
        return m, m, m, m

    def on_custom_margins_toggled(self):
        is_custom = self.check_custom_margins.isChecked()
        self.lbl_margin.setVisible(not is_custom)
        self.spin_margin.setVisible(not is_custom)
        self.widget_custom_margins.setVisible(is_custom)
        self.schedule_layout_update()

    def on_borderless_toggled(self):
        is_borderless = self.check_borderless.isChecked()
        self.spin_margin.setEnabled(not is_borderless)
        self.check_custom_margins.setEnabled(not is_borderless)
        self.widget_custom_margins.setEnabled(not is_borderless)
        if hasattr(self, 'check_print_crop_marks'):
            self.check_print_crop_marks.setEnabled(not is_borderless)
            self.check_print_crop_marks.setToolTip(
                "Crop marks are unavailable in Borderless (0 mm Bleed) mode" if is_borderless else "Draw corner crop marks around placed photos"
            )
        self.sync_cups_options_from_ui()
        log_event(f"Borderless printing {'enabled' if is_borderless else 'disabled'}")
        self.trigger_layout_change(preserve_zoom=True)

    def schedule_layout_update(self): self._layout_timer.start()

    def _on_rotate_slot_toggled(self):
        if getattr(self, 'layout_mode', 'size') == 'tile':
            self._rotate_tile = self.check_photo_landscape.isChecked()
        else:
            self._rotate_size = self.check_photo_landscape.isChecked()
        self.apply_global_photo_size()

    def _sync_photo_tile_visibility(self):
        """Show only the active mode's controls in Photos tab so the UI stays clean and uncluttered."""
        is_tile = (getattr(self, 'layout_mode', 'size') == 'tile')
        is_custom_size = (not is_tile) and (self.combo_photo.currentText() == "Custom Size")
        is_custom_grid = is_tile and (self.combo_tiles.currentText().startswith("Custom"))

        self.btn_mode_size.blockSignals(True); self.btn_mode_tile.blockSignals(True)
        self.btn_mode_size.setChecked(not is_tile); self.btn_mode_tile.setChecked(is_tile)
        self.btn_mode_size.blockSignals(False); self.btn_mode_tile.blockSignals(False)

        self.check_photo_landscape.blockSignals(True)
        self.check_photo_landscape.setText("Swap Tile Grid (Cols ↔ Rows)" if is_tile else "Rotate Slot (Swap W/H)")
        self.check_photo_landscape.setChecked(getattr(self, '_rotate_tile', False) if is_tile else getattr(self, '_rotate_size', False))
        self.check_photo_landscape.blockSignals(False)

        rows_vis = [
            (self.lbl_photo_size, self.combo_photo, not is_tile),
            (self.label_custom_w, self.spin_custom_w, is_custom_size),
            (self.label_custom_h, self.spin_custom_h, is_custom_size),
            (self.lbl_tile_layout, self.combo_tiles, is_tile),
            (self.label_custom_grid, self.widget_custom_grid, is_custom_grid),
        ]
        for lbl, fld, vis in rows_vis:
            lbl.setVisible(vis)
            fld.setVisible(vis)
            if hasattr(self, 'layout_photo'):
                try:
                    self.layout_photo.setRowVisible(fld, vis)
                except Exception:
                    pass

    def set_layout_mode(self, mode, preset_index=None, trigger=True):
        self.layout_mode = "tile" if mode == "tile" else "size"
        if preset_index is not None:
            if self.layout_mode == "tile" and 0 <= preset_index < self.combo_tiles.count():
                self.combo_tiles.blockSignals(True)
                self.combo_tiles.setCurrentIndex(preset_index)
                self.combo_tiles.blockSignals(False)
            elif self.layout_mode == "size" and 0 <= preset_index < self.combo_photo.count():
                self.combo_photo.blockSignals(True)
                self.combo_photo.setCurrentIndex(preset_index)
                self.combo_photo.blockSignals(False)
        self._sync_photo_tile_visibility()
        if trigger:
            self.apply_global_photo_size()

    def apply_global_fit_mode(self):
        mode = self.combo_fit_mode.currentText()
        has_photos, _, _ = self._sheet_content_flags()
        if not has_photos:
            return
        for img in self.selected_images_for_print:
            if not is_doc_file(img['path']) and not img.get('custom_fit_mode', False):
                img['fit_mode'] = mode
        if getattr(self, 'ui_initialized', False):
            self.save_history_state()
        self.trigger_layout_change(preserve_zoom=True)

    def get_active_tile_grid(self):
        """Return (cols, rows) for Photos Tiles mode, respecting independent Tile Grid swap flag."""
        tc, tr = self.combo_tiles.currentData()
        if tc <= 0 or tr <= 0:
            tc, tr = self.spin_tile_cols.value(), self.spin_tile_rows.value()
        tc, tr = max(1, int(tc)), max(1, int(tr))
        if getattr(self, '_rotate_tile', False):
            tc, tr = tr, tc
        return tc, tr

    def get_active_doc_grid(self):
        """Return (cols, rows) for Docs & Text mode."""
        if hasattr(self, 'combo_doc_layout') and self.combo_doc_layout.currentData():
            dc, dr = self.combo_doc_layout.currentData()
            return max(1, int(dc)), max(1, int(dr))
        return 1, 1

    def apply_global_photo_size(self):
        has_photos, has_docs, _ = self._sheet_content_flags()
        if has_docs and not has_photos:
            return
        if not self.selected_images_for_print:
            self.active_layout_source = "photo"
        if getattr(self, 'ui_initialized', False):
            self.save_history_state()
        self.trigger_layout_change(preserve_zoom=True)
        self.update_selected_label()

    def on_photo_type_changed(self):
        self._sync_photo_tile_visibility()
        self.apply_global_photo_size()

    def on_tile_type_changed(self):
        self._sync_photo_tile_visibility()
        self.apply_global_photo_size()

    def import_file_to_canvas(self, path):
        was_empty = (len(self.selected_images_for_print) == 0)
        first_new_idx = len(self.selected_images_for_print)
        if is_doc_file(path):
            txt_font = self.combo_txt_font.currentText() if hasattr(self, 'combo_txt_font') else "Monospace"
            txt_size = self.spin_txt_size.value() if hasattr(self, 'spin_txt_size') else 10
            total_pages = get_document_page_count(path, txt_font=txt_font, txt_size=txt_size)
            if total_pages > 1:
                options = [f"All Pages (1 to {total_pages})"] + [f"Page {i+1}" for i in range(total_pages)]
                choice, ok = QInputDialog.getItem(self, "Document Import", f"{os.path.basename(path)} contains {total_pages} pages.\nChoose pages to place:", options, 0, False)
                if not ok: return
                pages_to_add = list(range(total_pages)) if choice.startswith("All") else [int(choice.split()[1]) - 1]
            else: pages_to_add = [0]

            if was_empty:
                self.active_layout_source = "doc"

            for p in pages_to_add:
                self.selected_images_for_print.append({
                    "path": path, "page": p, "total_pages": total_pages, "landscape": False,
                    "b": 1.0, "c": 1.0, "s": 1.0, "gray": False, "sepia": False,
                    "crop_x": 0.5, "crop_y": 0.5, "zoom": 1.0, "high_contrast": False
                })
        else:
            if was_empty:
                self.active_layout_source = "photo"
            self.selected_images_for_print.append({
                "path": path, "page": 0, "total_pages": 1, "landscape": False,
                "b": 1.0, "c": 1.0, "s": 1.0, "gray": False, "sepia": False,
                "crop_x": 0.5, "crop_y": 0.5, "zoom": 1.0, "high_contrast": False
            })

        if hasattr(self, 'gallery'):
            self.gallery.blockSignals(True); self.gallery.clearSelection(); self.gallery.blockSignals(False)
        self.selected_canvas_indices = [first_new_idx]
        self.active_canvas_index = first_new_idx
        self.current_page = self._find_sheet_for_item(first_new_idx)
        self.save_history_state(); self.update_canvas(reset_zoom=False); self.update_selected_label(sync_strip=False)

    def _is_studio_shortcut_allowed(self, allow_text_focus=False):
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() != 0:
            return False
        if not allow_text_focus:
            fw = QApplication.focusWidget()
            if isinstance(fw, (QAbstractSpinBox, QLineEdit)):
                return False
        return True

    def remove_selected_canvas_image(self, from_button=False):
        if not from_button and not self._is_studio_shortcut_allowed():
            return
        sel = self.get_effective_selected_indices()
        if sel:
            if hasattr(self, 'view'): self.view.cancel_interaction()
            for idx in reversed(sel):
                self.selected_images_for_print.pop(idx)
            self._rendered_preview_pixmaps.clear()
            self.selected_canvas_indices = []
            self.active_canvas_index = None
            self.save_history_state(); self.update_canvas(reset_zoom=False); self.update_selected_label(sync_strip=False)

    def clear_canvas(self):
        if self.selected_images_for_print:
            if hasattr(self, 'view'): self.view.cancel_interaction()
            self._render_generation += 1; self.render_thread_pool.clear(); self.selected_images_for_print.clear()
            self.canvas_pixmap_items.clear(); self._rendered_preview_pixmaps.clear()
            self.pixmap_cache.clear(); self._pixmap_cache_bytes = 0
            self.selected_canvas_indices = []; self.active_canvas_index = None; self.current_page = 0; self.has_unsaved_changes = False
            if hasattr(self, 'view'): self.view.clear_proxy_cache()
            self.save_history_state(); self.update_canvas(reset_zoom=False); self.update_selected_label(sync_strip=False)

    def nudge_crop(self, dx, dy):
        if not self._is_studio_shortcut_allowed():
            return
        idx = self.active_canvas_index
        if idx is not None and idx < len(self.selected_images_for_print):
            data = self.selected_images_for_print[idx]
            if is_doc_file(data['path']):
                return
            zoom_scale = data.get('zoom', 1.0)
            item_fit_mode = data.get('fit_mode', self.combo_fit_mode.currentText())
            if not item_fit_mode.startswith("Fill"):
                data['fit_mode'] = "Fill Slot (Crop Edges)"
                
            data['crop_x'] = max(0.0, min(1.0, data.get('crop_x', 0.5) + (dx / zoom_scale)))
            data['crop_y'] = max(0.0, min(1.0, data.get('crop_y', 0.5) + (dy / zoom_scale)))
            if self.view._ensure_fast_preview_loaded(idx):
                self.view._is_crop_nudging = True
                self.view._update_live_preview()
                self.view._interact_timer.start(260)
            else:
                self.save_history_state()
                self.update_single_canvas_item(idx)
                self.update_selected_label()

    def prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self.selected_canvas_indices = []
            self.active_canvas_index = None
            self.update_canvas(reset_zoom=False)
            self.update_selected_label(sync_strip=False)

    def next_page(self):
        total_pages = self.get_total_pages()
        if self.current_page < total_pages - 1:
            self.current_page += 1
            self.selected_canvas_indices = []
            self.active_canvas_index = None
            self.update_canvas(reset_zoom=False)
            self.update_selected_label(sync_strip=False)

    def _get_paper_and_margins_mm(self, landscape_override=None, paper_size_override_mm=None):
        if paper_size_override_mm is not None:
            paper_w_mm, paper_h_mm = float(paper_size_override_mm[0]), float(paper_size_override_mm[1])
            use_landscape = self.check_paper_landscape.isChecked() if landscape_override is None else bool(landscape_override)
            if use_landscape and paper_h_mm > paper_w_mm:
                paper_w_mm, paper_h_mm = paper_h_mm, paper_w_mm
            elif (not use_landscape) and paper_w_mm > paper_h_mm:
                paper_w_mm, paper_h_mm = paper_h_mm, paper_w_mm
        else:
            paper_w_mm, paper_h_mm, _ = self.combo_paper.currentData()
            use_landscape = self.check_paper_landscape.isChecked() if landscape_override is None else bool(landscape_override)
            if use_landscape:
                paper_w_mm, paper_h_mm = paper_h_mm, paper_w_mm
        m_left, m_top, m_right, m_bottom = self.get_margins_mm()
        max_h_sum = max(0.0, paper_w_mm - 10.0)
        if (m_left + m_right) > max_h_sum and (m_left + m_right) > 0:
            scale_x = max_h_sum / (m_left + m_right)
            m_left *= scale_x; m_right *= scale_x
        max_v_sum = max(0.0, paper_h_mm - 10.0)
        if (m_top + m_bottom) > max_v_sum and (m_top + m_bottom) > 0:
            scale_y = max_v_sum / (m_top + m_bottom)
            m_top *= scale_y; m_bottom *= scale_y
        pw = max(1.0, paper_w_mm - (m_left + m_right))
        ph = max(1.0, paper_h_mm - (m_top + m_bottom))
        return paper_w_mm, paper_h_mm, m_left, m_top, m_right, m_bottom, pw, ph

    def _get_item_dimensions_mm(self, sheet_kind=None):
        _, _, _, _, _, _, pw, ph = self._get_paper_and_margins_mm()
        w_mm, h_mm = self.get_current_layout_dimensions(sheet_kind=sheet_kind)
        return min(w_mm, pw), min(h_mm, ph)

    def get_current_layout_dimensions(self, sheet_kind=None):
        _, _, _, _, _, _, pw, ph = self._get_paper_and_margins_mm()
        use_doc = (sheet_kind == "doc") if sheet_kind is not None else (self._get_active_sheet_kind() == "doc")
        if use_doc:
            spacing = float(self.spin_doc_spacing.value()) if hasattr(self, 'spin_doc_spacing') else 4.0
            cols, rows = self.get_active_doc_grid()
            return max(1.0, (pw - max(0, cols - 1) * spacing) / cols), max(1.0, (ph - max(0, rows - 1) * spacing) / rows)
        spacing = float(self.spin_spacing.value())
        if getattr(self, 'layout_mode', 'size') == 'tile':
            cols, rows = self.get_active_tile_grid()
            return max(1.0, (pw - max(0, cols - 1) * spacing) / cols), max(1.0, (ph - max(0, rows - 1) * spacing) / rows)
        if self.combo_photo.currentText() == "Custom Size":
            w, h = float(self.spin_custom_w.value()), float(self.spin_custom_h.value())
        else:
            w, h = self.combo_photo.currentData()
            w, h = float(w), float(h)
        if getattr(self, '_rotate_size', False):
            w, h = h, w
        return max(1.0, w), max(1.0, h)

    def compute_sheet_grid(self, dpi=300, sheet_kind=None, landscape_override=None, paper_size_override_mm=None):
        """Single source of truth for per-sheet typed geometry (DPI-invariant cols/rows + zero-drift edge-to-edge slot rectangles)."""
        ppm = float(dpi) / 25.4
        paper_w_mm, paper_h_mm, m_left, m_top, m_right, m_bottom, pw_mm, ph_mm = self._get_paper_and_margins_mm(
            landscape_override=landscape_override, paper_size_override_mm=paper_size_override_mm
        )
        if sheet_kind is None:
            use_doc_layout = (getattr(self, 'active_layout_source', 'photo') == 'doc')
        else:
            use_doc_layout = (sheet_kind == "doc")
        spacing_mm = float(self.spin_doc_spacing.value()) if (use_doc_layout and hasattr(self, 'spin_doc_spacing')) else float(self.spin_spacing.value())

        px_width = max(10, int(round(paper_w_mm * ppm)))
        px_height = max(10, int(round(paper_h_mm * ppm)))
        margin_l_px = min(px_width - 2, max(0, int(round(m_left * ppm))))
        margin_r_px = min(px_width - margin_l_px - 1, max(0, int(round(m_right * ppm))))
        margin_t_px = min(px_height - 2, max(0, int(round(m_top * ppm))))
        margin_b_px = min(px_height - margin_t_px - 1, max(0, int(round(m_bottom * ppm))))
        printable_w = max(1, px_width - (margin_l_px + margin_r_px))
        printable_h = max(1, px_height - (margin_t_px + margin_b_px))
        spacing_px = max(0, int(round(spacing_mm * ppm)))

        if use_doc_layout or getattr(self, 'layout_mode', 'size') == 'tile':
            cols, rows = self.get_active_doc_grid() if use_doc_layout else self.get_active_tile_grid()
            eff_sp_x = min(spacing_px, max(0, (printable_w - cols) // max(1, cols - 1))) if cols > 1 else 0
            eff_sp_y = min(spacing_px, max(0, (printable_h - rows) // max(1, rows - 1))) if rows > 1 else 0
            avail_w = max(cols, printable_w - eff_sp_x * (cols - 1))
            avail_h = max(rows, printable_h - eff_sp_y * (rows - 1))

            col_ws = [(avail_w // cols) + (1 if c < (avail_w % cols) else 0) for c in range(cols)]
            row_hs = [(avail_h // rows) + (1 if r < (avail_h % rows) else 0) for r in range(rows)]

            slots = []
            cur_y = margin_t_px
            for r in range(rows):
                cur_x = margin_l_px
                for c in range(cols):
                    slots.append((cur_x, cur_y, max(1, col_ws[c]), max(1, row_hs[r])))
                    cur_x += col_ws[c] + eff_sp_x
                cur_y += row_hs[r] + eff_sp_y
        else:
            def_w_mm, def_h_mm = self.get_current_layout_dimensions(sheet_kind="photo")
            eff_w_mm = min(def_w_mm, pw_mm)
            eff_h_mm = min(def_h_mm, ph_mm)
            eps = 1e-6

            cols = 1
            while ((cols + 1) * eff_w_mm) + (cols * spacing_mm) <= pw_mm + eps:
                cols += 1
            rows = 1
            while ((rows + 1) * eff_h_mm) + (rows * spacing_mm) <= ph_mm + eps:
                rows += 1

            cell_w = max(1, min(printable_w, int(round(eff_w_mm * ppm))))
            cell_h = max(1, min(printable_h, int(round(eff_h_mm * ppm))))
            if cols * cell_w + (cols - 1) * spacing_px > printable_w:
                cell_w = max(1, (printable_w - (cols - 1) * spacing_px) // cols)
            if rows * cell_h + (rows - 1) * spacing_px > printable_h:
                cell_h = max(1, (printable_h - (rows - 1) * spacing_px) // rows)

            grid_w = cols * cell_w + (cols - 1) * spacing_px
            grid_h = rows * cell_h + (rows - 1) * spacing_px
            offset_x = margin_l_px + max(0, (printable_w - grid_w) // 2)
            offset_y = margin_t_px + max(0, (printable_h - grid_h) // 2)

            slots = []
            for r in range(rows):
                for c in range(cols):
                    sx = offset_x + c * (cell_w + spacing_px)
                    sy = offset_y + r * (cell_h + spacing_px)
                    slots.append((sx, sy, cell_w, cell_h))

        return {
            "paper_w_mm": paper_w_mm, "paper_h_mm": paper_h_mm,
            "px_width": px_width, "px_height": px_height,
            "margin_l_px": margin_l_px, "margin_t_px": margin_t_px,
            "printable_w": printable_w, "printable_h": printable_h,
            "cols": cols, "rows": rows, "capacity": cols * rows,
            "slots": slots, "ppm": ppm,
            "sheet_kind": "doc" if use_doc_layout else "photo",
        }


    # ================= SECTION 11: PRINTER, CUPS, ICC & THEME STYLING =================
    def handle_icc_change(self):
        text = self.combo_icc.currentText()
        if text == "Load Custom .ICC Profile...":
            search_path = "/usr/share/color/icc" if os.path.exists("/usr/share/color/icc") else os.path.expanduser("~")
            path, _ = QFileDialog.getOpenFileName(self, "Select ICC/ICM Profile", search_path, "Color Profiles (*.icc *.icm)")
            if path:
                self.custom_icc_path = path; self.combo_icc.blockSignals(True); self.combo_icc.clear()
                self.combo_icc.addItem("sRGB Standard (Driver Managed)"); self.combo_icc.addItem("Simulate Matte Paper Profile")
                self.combo_icc.addItem(f"Custom: {os.path.basename(path)}"); self.combo_icc.addItem("Load Custom .ICC Profile...")
                self.combo_icc.setCurrentIndex(2); self.combo_icc.blockSignals(False)
            else: self.combo_icc.setCurrentIndex(0)
        self._on_photo_visual_setting_changed()

    # Universal open-source & proprietary CUPS PPD alias tables:
    # Covers IPP Everywhere/AirPrint, Gutenprint, HPLIP, Foomatic, brlaser, splix, foo2zjs,
    # plus proprietary Canon (cnijfilter2 / cnijfilter / UFR II / LIPSLX), Epson (ESC/P-R / escpr2 / LSB),
    # Brother (CUPSwrapper), Samsung ULD, Ricoh, Xerox, Konica Minolta, Kyocera, Lexmark, Pantum, Sharp, Toshiba, Oki.
    PPD_ALIASES = {
        "media": (
            "mediatype", "media-type", "papertype", "brmediatype", "stpmediatype",
            "cnmediatype", "cnijmediatype", "hpmediatype", "epmediatype", "xrmediatype",
            "kmpapertype", "ripapertype", "efmediatype", "okmediatype", "media"
        ),
        "resolution": (
            "resolution", "printer-resolution", "cnresolution", "cnijresolution",
            "brresolution", "jclresolution", "stpresolution", "hpresolution",
            "epresolution", "xrresolution", "riresolution", "kmresolution",
            "hwresolution", "setresolution"
        ),
        "quality": (
            "cupsprintquality", "printquality", "print-quality", "outputmode", "printoutmode",
            "quality", "stpquality", "cnquality", "cnprintquality", "cnijprintquality",
            "cnijquality", "hpprintquality", "epquality", "xrprintquality",
            "riprintmode", "printmode"
        ),
        "duplex": (
            "duplex", "brduplex", "efduplex", "kmduplex", "xrduplex", "cnduplex",
            "cnijduplex", "sides", "duplexmode", "twosided", "jcljduplex", "okduplex", "kduplex"
        ),
        "tray": (
            "inputslot", "mediasource", "media-source", "papersource", "brinputslot",
            "cninputslot", "cnijinputslot", "hpinputslot", "stpinputslot", "xrinputslot",
            "trayswitch", "tray", "feedslot", "mediaposition"
        ),
        "color": (
            "colormodel", "colormode", "print-color-mode", "brmonocolor", "stpcolormodel",
            "cncolor", "cncolormode", "cngrayscale", "cnijgrayscale", "hpcolormode",
            "epcolor", "ink", "selectcolor", "efcolormode", "kmcolormode", "ricolormode",
            "xrcolormode", "jclcolormode", "arcmode", "outputcolor", "colorspace", "color"
        ),
        "borderless": (
            "borderless", "stpfullbleed", "stpborderless", "fullbleed", "cnextension",
            "cnborderless", "hpborderless", "epborderless", "brborderless", "bleed"
        ),
        "pagesize": ("pagesize", "media"),
    }

    FRIENDLY_CHOICE_LABELS = {
        "one-sided": "One-Sided (Off)",
        "two-sided-long-edge": "Two-Sided (Long Edge)",
        "two-sided-short-edge": "Two-Sided (Short Edge)",
        "duplexnotumble": "DuplexNoTumble (Long Edge)",
        "duplextumble": "DuplexTumble (Short Edge)",
    }

    @classmethod
    def _format_choice_label(cls, raw_choice, option_key=""):
        low = (raw_choice or "").strip().lower()
        k_low = (option_key or "").strip().lower()
        if k_low in ("print-quality", "cupsprintquality"):
            ipp_q = {"3": "3 (Draft)", "4": "4 (Normal)", "5": "5 (High)"}
            if low in ipp_q:
                return ipp_q[low]
        if k_low in ("cnquality", "cnijquality", "cnprintquality", "cnijprintquality"):
            cn_q = {"1": "1 (Highest / Fine)", "2": "2 (High)", "3": "3 (Standard)", "4": "4 (Fast)", "5": "5 (Draft)"}
            if low in cn_q:
                return cn_q[low]
        return cls.FRIENDLY_CHOICE_LABELS.get(low, raw_choice)

    @staticmethod
    def _clean_printer_model_name(model_str):
        """Strip driver/firmware version numbers (e.g. Ver.5.70, v5.3.4, 3.22.10) from printer model labels."""
        if not model_str:
            return ""
        s = str(model_str).strip()
        s = re.sub(r'\s*[-,]?\s*(?:ver\.?|version|v)\s*\d+(?:\.\d+)*[a-z0-9._-]*', '', s, flags=re.IGNORECASE)
        s = re.sub(r',\s*\d+(?:\.\d+)+\b', '', s)
        s = re.sub(r'\s{2,}', ' ', s).strip(" -,:;")
        return s

    @staticmethod
    def extract_dpi_number(token):
        """Extract effective integer DPI from any open-source or proprietary PPD resolution token."""
        if not token:
            return None
        s = str(token).strip()
        m_xy = re.search(r'(\d{2,4})\s*[xX×]\s*(\d{2,4})', s)
        if m_xy:
            a, b = int(m_xy.group(1)), int(m_xy.group(2))
            val = max(a, b)
            if 72 <= val <= 9600:
                return val
        m_one = re.search(r'(\d{2,4})\s*(?:dpi|ppi)?', s, re.IGNORECASE)
        if m_one:
            val = int(m_one.group(1))
            if 72 <= val <= 9600:
                return val
        return None

    @staticmethod
    def parse_ppd_file_metadata(ppd_text):
        """Parse human-readable UI labels, choice translations, and option groups from /etc/cups/ppd/<printer>.ppd."""
        option_labels = {}
        option_groups = {}
        choice_labels = {}
        if not ppd_text:
            return option_labels, option_groups, choice_labels

        current_group = "General"
        current_opt = None
        for raw_line in ppd_text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("*%"):
                continue
            if line.startswith("*OpenGroup:"):
                g_body = line.split(":", 1)[1].strip()
                current_group = g_body.split("/", 1)[1].strip() if "/" in g_body else g_body
                continue
            if line.startswith("*CloseGroup:"):
                current_group = "General"
                continue
            if line.startswith("*OpenUI"):
                m = re.match(r'^\*OpenUI\s+\*([^/:]+)(?:/([^:]+))?:', line)
                if m:
                    opt_key = m.group(1).strip()
                    opt_lbl = (m.group(2) or opt_key).strip()
                    current_opt = opt_key
                    option_labels[opt_key] = opt_lbl
                    option_groups[opt_key] = current_group
                    choice_labels.setdefault(opt_key, {})
                continue
            if line.startswith("*CloseUI:"):
                current_opt = None
                continue
            if current_opt and line.startswith(f"*{current_opt} "):
                rest = line[len(current_opt) + 2:]
                if ":" in rest:
                    left = rest.split(":", 1)[0].strip()
                    if "/" in left:
                        c_tok, c_lbl = left.split("/", 1)
                        c_tok, c_lbl = c_tok.strip(), c_lbl.strip()
                        if c_tok and c_lbl:
                            choice_labels[current_opt][c_tok] = c_lbl
        return option_labels, option_groups, choice_labels

    def _populate_default_dpi_choices(self):
        self.combo_dpi.blockSignals(True)
        self.combo_dpi.clear()
        for label, dpi in (
            ("300 DPI (Standard Quality)", 300),
            ("600 DPI (High Quality)", 600),
            ("1200 DPI (Ultra / Studio)", 1200),
        ):
            self.combo_dpi.addItem(label, {"dpi": dpi, "display_dpi": str(dpi), "ppd_key": None, "ppd_val": None})
        self.combo_dpi.blockSignals(False)

    def get_selected_dpi(self):
        """Return safe integer render DPI from combo_dpi (works for both PPD-driven and fallback items)."""
        if not hasattr(self, 'combo_dpi'):
            return 300
        data = self.combo_dpi.currentData()
        if isinstance(data, dict):
            raw_dpi = int(data.get("dpi", 300) or 300)
        elif isinstance(data, (int, float)):
            raw_dpi = int(data)
        else:
            raw_dpi = self.extract_dpi_number(self.combo_dpi.currentText()) or 300
        return max(150, min(1200, raw_dpi))

    def get_selected_dpi_summary(self):
        """Return exact human-readable DPI label for Print Preview summary (shows real driver DPI)."""
        if not hasattr(self, 'combo_dpi'):
            return "300 DPI"
        data = self.combo_dpi.currentData()
        if isinstance(data, dict):
            disp_dpi = data.get("display_dpi") or data.get("dpi")
            if disp_dpi:
                return f"{disp_dpi} DPI"
        return f"{self.get_selected_dpi()} DPI"

    def _on_dpi_changed(self):
        self.sync_cups_options_from_ui()
        log_event(f"Print DPI changed to {self.combo_dpi.currentText()}")
        if hasattr(self, 'preview_page') and hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            self.preview_page.sync_from_main_window()
            return
        self.trigger_layout_change(preserve_zoom=True)

    def get_selected_printer_name(self):
        printer_info = self.combo_target_printer.currentData()
        printer_name = printer_info.printerName() if printer_info else self.combo_target_printer.currentText()
        return "" if (not printer_name or printer_name == "No Printers Found") else printer_name

    def ensure_ppd_loaded_sync(self):
        """Guarantee PPD capabilities are synchronously loaded for the active printer before printing or opening Driver Options."""
        pname = self.get_selected_printer_name()
        if not pname or getattr(self, '_loaded_ppd_printer', None) == pname:
            return
        self._ppd_query_gen += 1
        ppd_out, opts_out, ppd_file_text = query_cups_printer_raw(pname)
        self._apply_parsed_ppd(self._ppd_query_gen, pname, ppd_out, opts_out, ppd_file_text)

    @staticmethod
    def parse_saved_lpoptions(opts_stdout):
        """Parse `lpoptions -p <printer>` key=value pairs (supports quoted values like printer-make-and-model='...')."""
        parsed = {}
        if not opts_stdout:
            return parsed
        for m in re.finditer(r'([A-Za-z0-9_.-]+)=(?:\'([^\']*)\'|"([^"]*)"|(\S+))', opts_stdout):
            k = m.group(1)
            v = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else m.group(4))
            parsed[k] = v
            parsed[k.lower()] = v
        return parsed

    def refresh_printers(self):
        self._printer_query_gen += 1
        if hasattr(self, 'lbl_printer_status'):
            self.lbl_printer_status.setText("Scanning CUPS printers...")
        worker = PrinterListWorker(self._printer_query_gen)
        worker.signals.printers_ready.connect(self._on_printers_discovered)
        self.cups_thread_pool.start(worker)

    def _on_printers_discovered(self, gen, cups_names, cups_default, statuses):
        if getattr(self, '_is_closing', False) or gen != self._printer_query_gen:
            return
        self._printer_statuses = statuses or {}
        prev_selected = self.combo_target_printer.currentText()
        self.combo_target_printer.blockSignals(True)
        self.combo_target_printer.clear()

        qt_printers = {p.printerName(): p for p in QPrinterInfo.availablePrinters()}
        default_printer = QPrinterInfo.defaultPrinter().printerName() or cups_default

        all_names = list(qt_printers.keys())
        for n in cups_names:
            if n not in qt_printers:
                all_names.append(n)

        if not all_names:
            self.combo_target_printer.addItem("No Printers Found", None)
            if hasattr(self, 'lbl_printer_status'):
                self.lbl_printer_status.setText("No CUPS printers detected")
        else:
            for pname in all_names:
                p_info = qt_printers.get(pname)
                if p_info is None:
                    cand = QPrinterInfo.printerInfo(pname)
                    p_info = cand if not cand.isNull() else None
                self.combo_target_printer.addItem(pname, p_info)
            target = prev_selected if prev_selected in all_names else default_printer
            idx = self.combo_target_printer.findText(target)
            if idx >= 0:
                self.combo_target_printer.setCurrentIndex(idx)

        self.combo_target_printer.blockSignals(False)
        self.refresh_media_types()

    @staticmethod
    def _parse_ppd_line(line):
        if ':' not in line: return None, "", "", "", [], None
        left, right = line.split(':', 1)
        key_part = left.strip()
        if '/' in key_part:
            key, display_label = key_part.split('/', 1)
        else:
            key, display_label = key_part, key_part
        choices = []
        default_choice = None
        for tok in right.strip().split():
            if tok.startswith('*'):
                clean = tok[1:]
                default_choice = clean
                choices.append(clean)
            else:
                choices.append(tok)
        return key.strip(), key.strip().lower(), display_label.strip(), display_label.strip().lower(), choices, default_choice

    @classmethod
    def parse_ppd_capabilities(cls, stdout_text, saved_opts_text="", ppd_file_text=""):
        """Parse `lpoptions -l` + `lpoptions -p` + `.ppd` file across ALL open-source & proprietary CUPS drivers."""
        saved_map = cls.parse_saved_lpoptions(saved_opts_text)
        ppd_opt_labels, ppd_opt_groups, ppd_choice_labels = cls.parse_ppd_file_metadata(ppd_file_text)
        found = {}
        all_options = []
        cmyk_supported = False
        color_choices = []
        resolution_choices = []
        borderless_opt = None
        page_sizes = []
        pagesize_key = "PageSize"
        has_print_scaling = False
        has_ipp_margins = False

        for line in (stdout_text or "").splitlines():
            key, norm, disp_raw, disp, choices, default_choice = cls._parse_ppd_line(line)
            if not key or not choices:
                continue

            if norm == "print-scaling" and any(c.lower() == "none" for c in choices):
                has_print_scaling = True
            if norm in ("media-top-margin", "media-bottom-margin", "media-left-margin", "media-right-margin"):
                has_ipp_margins = True

            is_pagesize_line = False
            if norm in cls.PPD_ALIASES["pagesize"] and not page_sizes:
                if norm == "pagesize" or ("size" in disp or any(tok in c.lower() for c in choices for tok in ("a4", "letter", "legal", "iso_", "na_", "ta4", "bra4"))):
                    page_sizes = choices
                    pagesize_key = key
                    is_pagesize_line = True

            if any("cmyk" in c.lower() or "cymk" in c.lower() for c in choices):
                cmyk_supported = True

            matched_cat = "pagesize" if is_pagesize_line else None
            if not matched_cat:
                for cat in ("media", "resolution", "quality", "duplex", "tray", "color", "borderless"):
                    if cat in found:
                        continue
                    if norm in cls.PPD_ALIASES[cat]:
                        matched_cat = cat
                        break
            if not matched_cat:
                if "media" not in found and ("media type" in disp or "paper type" in disp):
                    matched_cat = "media"
                elif "resolution" not in found and ("resolution" in disp or "dpi" in disp):
                    matched_cat = "resolution"
                elif "quality" not in found and ("print quality" in disp or "output mode" in disp or "printout mode" in disp):
                    matched_cat = "quality"
                elif "duplex" not in found and ("two-sided" in disp or "2-sided" in disp or "duplex" in disp):
                    matched_cat = "duplex"
                elif "tray" not in found and ("paper source" in disp or "input slot" in disp or "paper tray" in disp or "media source" in disp):
                    matched_cat = "tray"
                elif "color" not in found and ("color model" in disp or "color mode" in disp or "grayscale" in disp or "ink" == disp or "mono" in disp):
                    matched_cat = "color"
                elif "borderless" not in found and ("borderless" in disp or "full bleed" in disp):
                    matched_cat = "borderless"

            if matched_cat == "media" and norm == "media" and ("size" in disp or any(tok in c.lower() for c in choices for tok in ("a4", "letter", "legal", "iso_", "na_", "ta4", "bra4"))):
                matched_cat = "pagesize"

            saved_val = saved_map.get(key) or saved_map.get(norm)
            eff_default = saved_val if (saved_val in choices) else (default_choice or choices[0])

            raw_clabels = ppd_choice_labels.get(key, {})
            choice_labels = {c: (raw_clabels.get(c) or cls._format_choice_label(c, key)) for c in choices}

            all_options.append({
                "key": key,
                "norm": norm,
                "label": ppd_opt_labels.get(key) or disp_raw or key,
                "group": ppd_opt_groups.get(key, "General"),
                "choices": choices,
                "choice_labels": choice_labels,
                "default": eff_default,
                "mapped_cat": matched_cat,
            })

            if matched_cat and matched_cat != "pagesize" and matched_cat not in found:
                found[matched_cat] = (key, choices, eff_default, choice_labels)
                if matched_cat == "color":
                    color_choices = choices
                elif matched_cat == "resolution":
                    resolution_choices = choices
                elif matched_cat == "borderless":
                    on_tokens = ("true", "on", "yes", "borderless", "fullbleed", "2", "1", "3")
                    off_tokens = ("false", "off", "no", "none", "standard", "normal", "0")
                    if eff_default and eff_default.lower() in on_tokens:
                        on_val = eff_default
                    else:
                        on_val = next((c for c in choices if c.lower() in on_tokens), None)
                    off_val = next((c for c in choices if c.lower() in off_tokens), None)
                    if on_val or off_val:
                        borderless_opt = (key, on_val, off_val, eff_default)

        return {
            "found": found,
            "all_options": all_options,
            "cmyk_supported": cmyk_supported,
            "color_choices": color_choices,
            "resolution_choices": resolution_choices,
            "borderless_opt": borderless_opt,
            "page_sizes": page_sizes,
            "pagesize_key": pagesize_key,
            "has_print_scaling": has_print_scaling,
            "has_ipp_margins": has_ipp_margins,
            "make_and_model": saved_map.get("printer-make-and-model", ""),
        }

    def refresh_media_types(self):
        printer_name = self.get_selected_printer_name()
        self._loaded_ppd_printer = None
        self.cups_extra_options = {}

        if hasattr(self, 'lbl_printer_status'):
            st = getattr(self, '_printer_statuses', {}).get(printer_name, "")
            self.lbl_printer_status.setText(f"Status: {st}" if st else ("Ready" if printer_name else "No printer selected"))

        self._ppd_query_gen += 1
        if not printer_name:
            self._apply_parsed_ppd(self._ppd_query_gen, "", "", "", "")
            return
        worker = PrinterPpdWorker(self._ppd_query_gen, printer_name)
        worker.signals.ppd_ready.connect(self._apply_parsed_ppd)
        self.cups_thread_pool.start(worker)

    def _populate_dpi_from_ppd(self, res_entry):
        """Populate combo_dpi with real PPD resolutions (works cleanly for Gutenprint, Canon cnijfilter2/UFR II, HP, Brother, Epson, IPP)."""
        prev_dpi = self.get_selected_dpi()
        self.combo_dpi.blockSignals(True)
        self.combo_dpi.clear()

        if res_entry:
            res_key, res_choices, res_default, res_labels = res_entry
            if len(res_choices) >= 2:
                def_idx = 0
                for i, raw_c in enumerate(res_choices):
                    num_dpi = self.extract_dpi_number(raw_c) or 600
                    nice_lbl = res_labels.get(raw_c) or raw_c
                    if "dpi" not in nice_lbl.lower() and "ppi" not in nice_lbl.lower():
                        disp = f"{num_dpi} DPI ({nice_lbl})"
                    else:
                        disp = nice_lbl
                    m_xy = re.search(r'(\d{2,4})\s*[xX×]\s*(\d{2,4})', raw_c)
                    disp_dpi = f"{m_xy.group(1)}×{m_xy.group(2)}" if (m_xy and m_xy.group(1) != m_xy.group(2)) else str(num_dpi)
                    self.combo_dpi.addItem(disp, {
                        "dpi": num_dpi, "display_dpi": disp_dpi,
                        "ppd_key": res_key, "ppd_val": raw_c
                    })
                    if raw_c == res_default:
                        def_idx = i
                self.combo_dpi.setCurrentIndex(def_idx)
            else:
                # Single fixed PPD resolution (very common in Canon cnijfilter2 e.g. *600dpi)
                fixed_tok = res_choices[0]
                native_dpi = self.extract_dpi_number(fixed_tok) or 600
                std_dpis = sorted({300, 600, 1200, native_dpi})
                sel_idx = 0
                for i, d_val in enumerate(std_dpis):
                    tag = "Driver Native" if d_val == native_dpi else ("Standard" if d_val == 300 else ("High Quality" if d_val == 600 else "Ultra / Studio"))
                    self.combo_dpi.addItem(f"{d_val} DPI ({tag})", {
                        "dpi": d_val, "display_dpi": str(d_val),
                        "ppd_key": res_key, "ppd_val": fixed_tok
                    })
                    if d_val == native_dpi:
                        sel_idx = i
                self.combo_dpi.setCurrentIndex(sel_idx)
        else:
            sel_idx = 0
            for i, (label, d_val) in enumerate((
                ("300 DPI (Standard Quality)", 300),
                ("600 DPI (High Quality)", 600),
                ("1200 DPI (Ultra / Studio)", 1200),
            )):
                self.combo_dpi.addItem(label, {"dpi": d_val, "display_dpi": str(d_val), "ppd_key": None, "ppd_val": None})
                if d_val == prev_dpi:
                    sel_idx = i
            self.combo_dpi.setCurrentIndex(sel_idx)

        self.combo_dpi.blockSignals(False)
        self.combo_dpi.setToolTip(self.combo_dpi.currentText())

    def _apply_parsed_ppd(self, gen, printer_name, stdout_text, saved_opts_text="", ppd_file_text=""):
        if getattr(self, '_is_closing', False) or gen != self._ppd_query_gen:
            return
        parsed = self.parse_ppd_capabilities(stdout_text, saved_opts_text, ppd_file_text)
        found = parsed["found"]
        self.cups_all_options = parsed["all_options"]
        cmyk_supported = parsed["cmyk_supported"]
        self.cups_color_choices = parsed["color_choices"]
        self.cups_resolution_choices = parsed["resolution_choices"]
        self.cups_borderless_opt = parsed["borderless_opt"]
        self.cups_page_sizes = parsed["page_sizes"]
        self.cups_pagesize_key = parsed["pagesize_key"]
        self.cups_has_print_scaling = parsed["has_print_scaling"]
        self.cups_has_ipp_margins = parsed["has_ipp_margins"]
        self._printer_model_info = parsed["make_and_model"]
        self._loaded_ppd_printer = printer_name or None
        self.cups_option_defaults = {o["key"]: o.get("default") for o in self.cups_all_options}
        self.is_gutenprint_driver = (
            "gutenprint" in (self._printer_model_info or "").lower() or
            any(o["key"].lower().startswith("stp") for o in self.cups_all_options)
        )
        self.cups_options.clear()
        self.cups_ppd_keys = {}
        self.cups_supported = {}

        if hasattr(self, 'lbl_printer_status') and printer_name:
            st = getattr(self, '_printer_statuses', {}).get(printer_name, "Ready")
            clean_model = self._clean_printer_model_name(self._printer_model_info)
            if clean_model:
                short_m = clean_model if len(clean_model) <= 34 else clean_model[:31] + "..."
                self.lbl_printer_status.setText(f"{st} • {short_m}")
                self.lbl_printer_status.setToolTip(f"{st} — {clean_model}")
            else:
                self.lbl_printer_status.setText(f"Status: {st}")

        combo_map = [
            ("media", self.combo_media),
            ("quality", self.combo_quality),
            ("duplex", self.combo_duplex),
            ("tray", self.combo_tray),
        ]
        for cat, cb in combo_map:
            cb.blockSignals(True)
            cb.clear()
            if cat in found:
                key, choices, default_choice, choice_labels = found[cat]
                self.cups_ppd_keys[cat] = key
                self.cups_supported[cat] = True
                def_idx = 0
                for i, raw_c in enumerate(choices):
                    cb.addItem(choice_labels.get(raw_c) or self._format_choice_label(raw_c, key), raw_c)
                    if raw_c == default_choice:
                        def_idx = i
                cb.setCurrentIndex(def_idx)
                cb.setEnabled(True)
            else:
                self.cups_supported[cat] = False
                cb.addItem("Not Supported by Driver", None)
                cb.setEnabled(False)
            cb.blockSignals(False)
            cb.setToolTip(cb.currentText())

        if "resolution" in found:
            self.cups_ppd_keys["resolution"] = found["resolution"][0]
            self.cups_supported["resolution"] = True
            self._populate_dpi_from_ppd(found["resolution"])
        else:
            self.cups_supported["resolution"] = False
            self._populate_dpi_from_ppd(None)

        if "color" in found:
            self.cups_ppd_keys["color"] = found["color"][0]
            self.cups_supported["color"] = True
        else:
            self.cups_supported["color"] = False

        if "borderless" in found:
            self.cups_ppd_keys["borderless"] = found["borderless"][0]
            self.cups_supported["borderless"] = True
        else:
            self.cups_supported["borderless"] = False

        has_any_driver_opts = bool(printer_name and (any(self.cups_supported.values()) or self.cups_all_options))
        if hasattr(self, 'btn_save_cups_defaults'):
            self.btn_save_cups_defaults.setEnabled(has_any_driver_opts)
        if hasattr(self, 'btn_all_driver_opts'):
            self.btn_all_driver_opts.setEnabled(bool(printer_name and self.cups_all_options))

        cmyk_idx = self.combo_color.findData("cmyk")
        if cmyk_idx >= 0:
            item = self.combo_color.model().item(cmyk_idx)
            if item:
                item.setEnabled(cmyk_supported)
                item.setToolTip("" if cmyk_supported else "CMYK not reported by printer driver")
            if not cmyk_supported and self.combo_color.currentIndex() == cmyk_idx:
                self.combo_color.setCurrentIndex(0)

        self.sync_cups_options_from_ui()
        if hasattr(self, 'preview_page') and hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            self.preview_page.sync_from_main_window()

    def _resolve_driver_color_value(self, cm_data):
        """Map RGB/CMYK/Mono to the exact raw choice token supported by any open-source or proprietary PPD."""
        choices = getattr(self, 'cups_color_choices', [])
        if not choices:
            return None
        key_low = self.cups_ppd_keys.get("color", "").lower()
        if "grayscale" in key_low:
            if cm_data == "mono":
                return next((c for c in choices if c.lower() in ("true", "on", "yes", "1")), None)
            return next((c for c in choices if c.lower() in ("false", "off", "no", "0")), None)
        if cm_data == "cmyk":
            return next((c for c in choices if "cmyk" in c.lower() or "cymk" in c.lower()), None)
        if cm_data == "mono":
            return next((c for c in choices if any(t in c.lower() for t in ("gray", "grey", "mono", "black", "kgray", "bw"))), None)
        return next((c for c in choices if any(t in c.lower() for t in ("rgb", "color", "fullcolor", "colour", "auto"))), choices[0])

    def sync_cups_options_from_ui(self):
        if not hasattr(self, 'cups_ppd_keys'): return
        opts = {}
        for ek, ev in getattr(self, 'cups_extra_options', {}).items():
            if ev and "Not Supported" not in str(ev):
                opts[ek] = str(ev)
        for cat, cb in (("media", self.combo_media), ("quality", self.combo_quality), ("duplex", self.combo_duplex), ("tray", self.combo_tray)):
            if self.cups_supported.get(cat) and cat in self.cups_ppd_keys:
                raw_val = cb.currentData()
                val = raw_val if raw_val else cb.currentText()
                if val and "Not Supported" not in str(val):
                    opts[self.cups_ppd_keys[cat]] = str(val)
        dpi_data = self.combo_dpi.currentData() if hasattr(self, 'combo_dpi') else None
        if isinstance(dpi_data, dict) and dpi_data.get("ppd_key") and dpi_data.get("ppd_val"):
            opts[dpi_data["ppd_key"]] = str(dpi_data["ppd_val"])
        if self.cups_supported.get("color") and "color" in self.cups_ppd_keys:
            cm_val = self._resolve_driver_color_value(self.combo_color.currentData())
            if cm_val:
                opts[self.cups_ppd_keys["color"]] = cm_val
        bl_opt = getattr(self, 'cups_borderless_opt', None)
        if bl_opt:
            bk, on_val, off_val, def_val = bl_opt
            if self.check_borderless.isChecked():
                if on_val:
                    opts[bk] = on_val
            else:
                if off_val and def_val and def_val.lower() not in ("false", "off", "no", "none", "standard", "normal", "0"):
                    opts[bk] = off_val
        self.cups_options = opts

    def get_all_active_cups_options(self):
        self.sync_cups_options_from_ui()
        return dict(self.cups_options)

    def open_driver_options_dialog(self, parent=None):
        self.ensure_ppd_loaded_sync()
        if not getattr(self, 'cups_all_options', []):
            QMessageBox.information(parent or self, "Printer Driver Options", "No CUPS driver options were reported for the currently selected printer.")
            return
        dlg = DriverOptionsDialog(self, parent=parent or self)
        dlg.exec()

    def apply_driver_options_from_dialog(self, selected_map):
        """Sync values chosen in DriverOptionsDialog back into both primary UI controls and extra PPD options."""
        if not selected_map:
            return
        key_to_cat = {v: k for k, v in getattr(self, 'cups_ppd_keys', {}).items()}
        cat_to_cb = {
            "media": self.combo_media,
            "quality": self.combo_quality,
            "duplex": self.combo_duplex,
            "tray": self.combo_tray,
        }
        extra = {}
        opt_defaults = {o["key"]: o.get("default") for o in getattr(self, 'cups_all_options', [])}

        for k, val in selected_map.items():
            cat = key_to_cat.get(k)
            if cat in cat_to_cb:
                cb = cat_to_cb[cat]
                cb.blockSignals(True)
                for i in range(cb.count()):
                    if cb.itemData(i) == val:
                        cb.setCurrentIndex(i)
                        break
                cb.blockSignals(False)
                cb.setToolTip(cb.currentText())
            elif cat == "resolution":
                self.combo_dpi.blockSignals(True)
                for i in range(self.combo_dpi.count()):
                    d = self.combo_dpi.itemData(i)
                    if isinstance(d, dict) and d.get("ppd_val") == val:
                        self.combo_dpi.setCurrentIndex(i)
                        break
                self.combo_dpi.blockSignals(False)
                self.combo_dpi.setToolTip(self.combo_dpi.currentText())
            elif cat == "color":
                vl = val.lower()
                if "cmyk" in vl or "cymk" in vl:
                    t_mode = "cmyk"
                elif ("grayscale" in k.lower() and vl in ("true", "on", "yes", "1")) or any(t in vl for t in ("gray", "grey", "mono", "black", "kgray", "bw")):
                    t_mode = "mono"
                else:
                    t_mode = "rgb"
                ci = self.combo_color.findData(t_mode)
                if ci >= 0:
                    self.combo_color.setCurrentIndex(ci)
            elif cat == "borderless":
                bl_is_on = val.lower() in ("true", "on", "yes", "borderless", "fullbleed", "2", "1", "3")
                if self.check_borderless.isChecked() != bl_is_on:
                    self.check_borderless.setChecked(bl_is_on)
            else:
                if val != opt_defaults.get(k):
                    extra[k] = val

        self.cups_extra_options = extra
        self.sync_cups_options_from_ui()
        if hasattr(self, 'preview_page') and hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            self.preview_page.sync_from_main_window()

    def save_cups_defaults_from_ui(self):
        self.ensure_ppd_loaded_sync()
        printer_name = self.get_selected_printer_name()
        if not printer_name: return
        self.sync_cups_options_from_ui()
        if not self.cups_options:
            QMessageBox.information(self, "CUPS Defaults", "No driver-supported options available to save for this printer.")
            return
        cmd = ['lpoptions', '-p', printer_name]
        for k, v in self.cups_options.items():
            cmd.extend(['-o', f"{k}={v}"])
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=4, check=True, env=_c_locale_env())
            QMessageBox.information(self, "CUPS Defaults Saved", f"Saved CUPS driver defaults for {printer_name}.")
        except Exception as e:
            QMessageBox.warning(self, "CUPS Warning", f"Could not save CUPS defaults:\n{sanitize_text(e)}")

    def _get_active_palette(self):
        key = getattr(self, 'accent_key', CONFIG["DEFAULT_ACCENT"])
        return ACCENT_PALETTES.get(key, ACCENT_PALETTES["blue"])

    def set_accent_palette(self, key):
        if key not in ACCENT_PALETTES:
            return
        self.accent_key = key
        if hasattr(self, 'settings'):
            self.settings.setValue("accent_palette", key)
        self.apply_theme()
        self.update_selected_label()
        self.update_selection_highlight()
        self._mark_canvas_dirty_or_update(reset_zoom=False)

    def _style_accent_swatches(self, diameter=None):
        if not hasattr(self, 'accent_swatch_buttons'):
            return
        d_px = int(diameter) if diameter is not None else int(getattr(self, '_active_swatch_d', 20))
        d_px = max(16, (d_px // 2) * 2)
        rad = d_px // 2
        ring_col = "#F8FAFC" if self.is_dark_mode else "#0B172A"
        idle_border = "#475569" if self.is_dark_mode else "#7C93B0"
        for k, btn in self.accent_swatch_buttons.items():
            col = ACCENT_PALETTES[k]["swatch"]
            if k == self.accent_key:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: {col}; border: 2px solid {ring_col}; border-radius: {rad}px; min-width: 0px; min-height: 0px; padding: 0px; margin: 0px; }}"
                    f"QPushButton:hover {{ background-color: {col}; border: 2px solid {ring_col}; border-radius: {rad}px; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: {col}; border: 1px solid {idle_border}; border-radius: {rad}px; min-width: 0px; min-height: 0px; padding: 0px; margin: 0px; }}"
                    f"QPushButton:hover {{ background-color: {col}; border: 2px solid {ring_col}; border-radius: {rad}px; }}"
                )

    def toggle_theme(self):
        self.is_dark_mode = not self.is_dark_mode
        self.btn_theme.setText("Light Theme" if self.is_dark_mode else "Dark Theme")
        if hasattr(self, 'settings'):
            self.settings.setValue("theme", "dark" if self.is_dark_mode else "light")
        self.apply_theme()
        self.update_selected_label()
        self._mark_canvas_dirty_or_update(reset_zoom=False)

    def apply_theme(self, skip_responsive=False):
        f_size = CONFIG["UI_FONT_SIZE"]
        fw = get_font_weight_profile()
        w_body, w_ctrl, w_head = fw["body"], fw["control"], fw["heading"]
        pad_v = max(4, int(round(f_size * 0.48)))
        pad_h = max(7, int(round(f_size * 0.72)))
        theme_pad_h = max(5, int(round(f_size * 0.45)))
        brand_fs = max(19, int(round(f_size * 1.48)))
        tab_pv = max(5, int(round(f_size * 0.52)))
        tab_ph = max(7, int(round(f_size * 0.76)))
        chk_sz = max(14, int(round(f_size * 1.25)))
        sc = CONFIG.get("UI_SCALE", 1.0)
        sb_sz = max(7, min(22, int(round(10 * sc))))
        cb_dd_w = max(18, min(48, int(round(24 * sc))))
        sp_btn_w = max(16, min(40, int(round(20 * sc))))
        sl_gr_h = max(4, min(12, int(round(5 * sc))))
        sl_hd = max(11, min(28, int(round(14 * sc))))
        sl_mg = max(3, (sl_hd - sl_gr_h) // 2)
        sl_rad = sl_hd // 2
        ico_sm = max(12, int(round(f_size * 1.05)))
        ico_md = max(13, int(round(f_size * 1.18)))
        sec_fs = max(11, f_size)
        sub_fs = max(11, f_size - 1)
        combo_item_h = max(24, int(round(f_size * 1.85)))
        folder_row_h = max(18, int(round(f_size * 1.30)))
        tree_ico = max(12, int(round(f_size * 0.90)))
        menu_pv = max(6, int(round(f_size * 0.50)))
        chk_img_path = ensure_checkmark_icon_path("#FFFFFF", max(14, chk_sz))
        chk_img_rule = f'image: url("{chk_img_path}");' if chk_img_path else ""
        pal = self._get_active_palette()
        chev_col = pal["dark"]["text"] if self.is_dark_mode else pal["light"]["text"]
        chev_sz = max(11, int(round(f_size * 0.85)))
        chev_dn = ensure_chevron_icon_path("down", chev_col, chev_sz)
        chev_up = ensure_chevron_icon_path("up", chev_col, chev_sz)
        chev_rt = ensure_chevron_icon_path("right", chev_col, chev_sz)
        cb_arrow_rule = f'QComboBox::down-arrow {{ image: url("{chev_dn}"); width: {chev_sz}px; height: {chev_sz}px; }}' if chev_dn else ""
        sp_up_rule = f'QSpinBox::up-arrow {{ image: url("{chev_up}"); width: {max(9, chev_sz - 2)}px; height: {max(9, chev_sz - 2)}px; }}' if chev_up else ""
        sp_dn_rule = f'QSpinBox::down-arrow {{ image: url("{chev_dn}"); width: {max(9, chev_sz - 2)}px; height: {max(9, chev_sz - 2)}px; }}' if chev_dn else ""
        tv_cl_rule = f'QTreeView::branch:has-children:!has-siblings:closed, QTreeView::branch:closed:has-children:has-siblings {{ image: url("{chev_rt}"); }}' if chev_rt else ""
        tv_op_rule = f'QTreeView::branch:open:has-children:!has-siblings, QTreeView::branch:open:has-children:has-siblings {{ image: url("{chev_dn}"); }}' if chev_dn else "" 

        app_inst = QApplication.instance()
        if app_inst is not None:
            app_font = QFont(app_inst.font())
            app_font.setPixelSize(f_size)
            app_font.setWeight(fw["qt_body"])
            app_inst.setFont(app_font)
            self.setFont(app_font)
            if hasattr(self, 'tree'):
                tree_font = QFont(app_font)
                tree_font.setPixelSize(f_size)
                tree_font.setWeight(fw["qt_body"])
                self.tree.setFont(tree_font)

        if self.is_dark_mode:
            d = pal["dark"]
            stylesheet = f"""
                QWidget {{ background-color: {d['shell']}; color: {d['text']}; font-family: system-ui, -apple-system, sans-serif; font-size: {f_size}px; }}
                QLabel {{ color: {d['text']}; font-weight: {w_body}; font-size: {f_size}px; background: transparent; }}
                QCheckBox {{ color: {d['text']}; font-weight: {w_body}; font-size: {f_size}px; spacing: 8px; background: transparent; }}
                QCheckBox::indicator {{ width: {chk_sz}px; height: {chk_sz}px; border-radius: 5px; border: 1px solid {d['chk_border']}; background-color: {d['input_bg']}; }}
                QCheckBox::indicator:hover {{ border-color: {d['bright']}; background-color: {d['input_hover']}; }}
                QCheckBox:disabled {{ color: {d['disabled_fg']}; }}
                QCheckBox::indicator:checked {{ background-color: {d['primary']}; border-color: {d['border']}; {chk_img_rule} }}
                QCheckBox::indicator:disabled {{ background-color: {d['disabled_bg']}; border-color: {d['disabled_border']}; }}
                QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['btn_top']}, stop:1 {d['btn_bot']}); border: 1px solid {d['btn_border']}; border-radius: 7px; padding: {pad_v}px {pad_h}px; font-weight: {w_ctrl}; font-size: {f_size}px; color: {d['text']}; }}
                QPushButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['btn_hover_top']}, stop:1 {d['btn_hover_bot']}); border-color: {d['bright']}; color: #FFFFFF; }}
                QPushButton:pressed {{ background-color: {d['btn_pressed']}; border-color: {d['bright']}; color: {d['bright']}; }}
                QPushButton:checked {{ background-color: {d['primary']}; border-color: {d['border']}; color: #FFFFFF; }}
                QPushButton:disabled {{ background-color: {d['disabled_bg']}; color: {d['disabled_fg']}; border-color: {d['disabled_border']}; }}
                QPushButton#AccentBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_top']}, stop:1 {d['accent_btn_bot']}); border: 1px solid {d['border']}; color: {d['accent_fg']}; font-weight: {w_ctrl}; }}
                QPushButton#AccentBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_hover_top']}, stop:1 {d['accent_btn_hover_bot']}); border-color: {d['bright']}; color: #FFFFFF; }}
                QPushButton#AccentBtn:pressed {{ background-color: {d['btn_pressed']}; border-color: {d['bright']}; color: {d['bright']}; }}
                QPushButton#AccentBtn:disabled {{ background-color: {d['disabled_bg']}; color: {d['disabled_fg']}; border-color: {d['disabled_border']}; }}
                QPushButton#AccentIconBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_top']}, stop:1 {d['accent_btn_bot']}); border: 1px solid {d['border']}; border-radius: 7px; padding: 0px; }}
                QPushButton#AccentIconBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_hover_top']}, stop:1 {d['accent_btn_hover_bot']}); border-color: {d['bright']}; }}
                QPushButton#AccentIconBtn:pressed {{ background-color: {d['btn_pressed']}; border-color: {d['bright']}; }}
                QPushButton#ThemeToggleBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_top']}, stop:1 {d['accent_btn_bot']}); border: 1px solid {d['border']}; border-radius: 7px; padding: {pad_v}px {theme_pad_h}px; color: {d['accent_fg']}; font-weight: {w_ctrl}; font-size: {f_size}px; }}
                QPushButton#ThemeToggleBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_hover_top']}, stop:1 {d['accent_btn_hover_bot']}); border-color: {d['bright']}; color: #FFFFFF; }}
                QPushButton#ThemeToggleBtn:pressed {{ background-color: {d['btn_pressed']}; border-color: {d['bright']}; color: {d['bright']}; }}
                QPushButton#DangerBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4A1D2B, stop:1 #3A1520); border: 1px solid #B91C4A; color: #FFE4E6; font-weight: {w_ctrl}; }}
                QPushButton#DangerBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9F1239, stop:1 #881337); border-color: #FB7185; color: #FFFFFF; }}
                QPushButton#SegLeftBtn {{ background: {d['tab_bg']}; border: 1px solid {d['btn_border']}; border-right: none; border-top-left-radius: 7px; border-bottom-left-radius: 7px; border-top-right-radius: 0px; border-bottom-right-radius: 0px; padding: {pad_v}px {pad_h}px; font-size: {f_size}px; font-weight: {w_ctrl}; color: {d['muted_text']}; }}
                QPushButton#SegRightBtn {{ background: {d['tab_bg']}; border: 1px solid {d['btn_border']}; border-top-left-radius: 0px; border-bottom-left-radius: 0px; border-top-right-radius: 7px; border-bottom-right-radius: 7px; padding: {pad_v}px {pad_h}px; font-size: {f_size}px; font-weight: {w_ctrl}; color: {d['muted_text']}; }}
                QPushButton#SegLeftBtn:hover, QPushButton#SegRightBtn:hover {{ background: {d['btn_hover_bot']}; color: #FFFFFF; border-color: {d['bright']}; }}
                QPushButton#SegLeftBtn:checked {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['primary_top']}, stop:1 {d['primary']}); color: #FFFFFF; border: 1px solid {d['border']}; border-right: none; font-weight: {w_head}; }}
                QPushButton#SegRightBtn:checked {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['primary_top']}, stop:1 {d['primary']}); color: #FFFFFF; border: 1px solid {d['border']}; font-weight: {w_head}; }}
                QPushButton#ActionBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['primary_top']}, stop:1 {d['primary']}); color: #FFFFFF; border: 1px solid {d['border']}; padding: {pad_v + 2}px {pad_h}px; font-size: {f_size}px; font-weight: {w_head}; margin-top: 4px; }}
                QDialog QPushButton#ActionBtn {{ margin-top: 0px; }}
                QPushButton#ActionBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['primary']}, stop:1 {d['primary_hover']}); border-color: {d['bright']}; }}
                QPushButton#ActionBtn:pressed {{ background-color: {d['primary_pressed']}; }}
                QPushButton#StartPrintBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #22C55E, stop:1 #16A34A); color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 8px; padding: {pad_v + 4}px {pad_h}px; font-size: {f_size + 1}px; font-weight: {w_head}; }}
                QPushButton#StartPrintBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #16A34A, stop:1 #15803D); border-color: #86EFAC; }}
                QPushButton#StartPrintBtn:pressed {{ background-color: #166534; }}
                QPushButton#PdfBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #10B981, stop:1 #059669); color: #FFFFFF; border: 1px solid #34D399; padding: {pad_v + 2}px {pad_h}px; font-size: {f_size}px; font-weight: {w_head}; }}
                QPushButton#PdfBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #059669, stop:1 #047857); border-color: #6EE7B7; }}
                QPushButton#PdfBtn:pressed {{ background-color: #064E3B; }}
                QPushButton#OdtBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #84CC16, stop:1 #65A30D); color: #FFFFFF; border: 1px solid #A3E635; padding: {pad_v + 2}px {pad_h}px; font-size: {f_size}px; font-weight: {w_head}; }}
                QPushButton#OdtBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #65A30D, stop:1 #4D7C0F); border-color: #BEF264; }}
                QPushButton#OdtBtn:pressed {{ background-color: #3F6212; }}
                QSplitter::handle:horizontal {{ background-color: {d['input_bg']}; border-left: 1px solid {d['splitter_border']}; border-right: 1px solid {d['splitter_border']}; }}
                QSplitter::handle:vertical {{ background-color: {d['input_bg']}; border-top: 1px solid {d['splitter_border']}; border-bottom: 1px solid {d['splitter_border']}; border-radius: 2px; }}
                QSplitter::handle:hover {{ background-color: {d['bright']}; }}
                QFrame#FolderBox {{ background-color: {d['panel']}; border: 1px solid {d['soft_border']}; border-radius: 8px; }}
                QTreeView#FolderTree {{ background-color: {d['tree_bg']}; border: none; border-radius: 5px; outline: none; color: {d['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QTreeView#FolderTree::branch {{ padding: 0px; margin: 0px; }}
                QListWidget {{ background-color: {d['list_bg']}; border: 1px solid {d['soft_border']}; border-radius: 7px; outline: none; color: {d['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QListWidget#GalleryList::item {{ border: 1px solid transparent; border-radius: 5px; }}
                QListWidget#GalleryList::item:hover {{ background-color: {d['input_bg']}; border: 1px solid {d['border']}; }}
                QTreeView::item {{ padding: 1px 5px; margin: 0px; min-height: {folder_row_h}px; color: {d['text']}; font-size: {f_size}px; font-weight: {w_body}; border-radius: 4px; }}
                QListWidget::item {{ margin: 0px; padding: 0px; border: none; border-radius: 4px; }}
                QListWidget::item:hover, QTreeView::item:hover {{ background-color: {d['input_bg']}; color: #FFFFFF; border-radius: 4px; }}
                QListWidget::item:selected, QTreeView::item:selected {{ background-color: {d['primary']}; color: #FFFFFF; border-radius: 4px; }}
                QComboBox, QSpinBox, QLineEdit {{ background-color: {d['input_bg']}; border: 1px solid {d['input_border']}; border-radius: 7px; padding: {max(4, pad_v - 1)}px {max(6, pad_h - 2)}px; color: {d['text']}; font-weight: {w_body}; font-size: {f_size}px; }}
                QComboBox {{ padding-right: {cb_dd_w}px; }}
                QSpinBox {{ padding-right: {sp_btn_w + 2}px; }}
                QComboBox:hover, QSpinBox:hover, QLineEdit:hover {{ border-color: {d['scroll_hover']}; background-color: {d['input_hover']}; }}
                QComboBox:focus, QSpinBox:focus, QLineEdit:focus {{ border: 1.5px solid {d['bright']}; background-color: {d['input_bg']}; }}
                QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled {{ background-color: {d['disabled_bg']}; color: {d['disabled_fg']}; border-color: {d['disabled_border']}; }}
                QComboBox::drop-down {{ border: none; width: {cb_dd_w}px; subcontrol-position: right center; }}
                {cb_arrow_rule}
                QSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: {sp_btn_w}px; border-left: 1px solid {d['input_border']}; border-top-right-radius: 6px; background: transparent; }}
                QSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: {sp_btn_w}px; border-left: 1px solid {d['input_border']}; border-bottom-right-radius: 6px; background: transparent; }}
                QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background-color: {d['spin_hover']}; }}
                {sp_up_rule}
                {sp_dn_rule}
                {tv_cl_rule}
                {tv_op_rule}
                QComboBox QAbstractItemView {{ background-color: {d['input_bg']}; border: 1.5px solid {d['bright']}; color: {d['text']}; font-size: {f_size}px; font-weight: {w_body}; outline: none; border-radius: 7px; padding: 4px 0px; }}
                QComboBox QAbstractItemView::item {{ padding: 7px 14px; min-height: {combo_item_h}px; background-color: transparent; color: {d['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{ background-color: {d['primary']}; color: #FFFFFF; }}
                QComboBox QAbstractItemView::item:disabled {{ color: {d['disabled_fg']}; background-color: transparent; }}
                QTabWidget::pane {{ border: 1px solid {d['soft_border']}; background: {d['panel']}; border-radius: 7px; }}
                QTabBar::tab {{ background: {d['tab_bg']}; padding: {tab_pv}px {tab_ph}px; margin-right: 3px; border-top-left-radius: 7px; border-top-right-radius: 7px; font-weight: {w_ctrl}; font-size: {f_size}px; color: {d['muted_text']}; border: 1px solid {d['soft_border']}; }}
                QTabBar::tab:hover {{ color: #FFFFFF; background-color: {d['tab_hover']}; border-color: {d['tab_hover_border']}; }}
                QTabBar::tab:selected {{ background: {d['primary']}; color: #FFFFFF; border-color: {d['border']}; }}
                QScrollBar:vertical {{ background: transparent; width: {sb_sz}px; margin: 0px; }}
                QScrollBar::handle:vertical {{ background: {d['scroll_handle']}; min-height: 25px; border-radius: 5px; }}
                QScrollBar::handle:vertical:hover {{ background: {d['scroll_hover']}; }}
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; border: none; height: 0px; }}
                QScrollBar:horizontal {{ background: transparent; height: {sb_sz}px; margin: 0px; }}
                QScrollBar::handle:horizontal {{ background: {d['scroll_handle']}; min-width: 25px; border-radius: 5px; }}
                QScrollBar::handle:horizontal:hover {{ background: {d['scroll_hover']}; }}
                QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal, QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; border: none; width: 0px; }}
                QDialog {{ background-color: {d['shell']}; }}
                QFrame#PreviewTopBar {{ background-color: {d['panel']}; border-bottom: 1px solid {d['soft_border']}; }}
                QFrame#PreviewRightSidebar {{ background-color: {d['panel']}; border-left: 1px solid {d['soft_border']}; }}
                QFrame#SettingsNavSidebar {{ background-color: {d['panel']}; border-right: 1px solid {d['soft_border']}; }}
                QListWidget#SettingsNavList {{ background-color: transparent; border: none; outline: none; font-size: {f_size}px; font-weight: {w_body}; }}
                QListWidget#SettingsNavList::item {{ padding: {max(8, int(round(f_size * 0.72)))}px {max(10, int(round(f_size * 0.85)))}px; border-radius: 7px; color: {d['muted_text']}; }}
                QListWidget#SettingsNavList::item:hover {{ background-color: {d['input_bg']}; color: #FFFFFF; }}
                QListWidget#SettingsNavList::item:selected {{ background-color: {d['primary']}; color: #FFFFFF; font-weight: {w_head}; }}
                QFrame#SettingsCard {{ background-color: {d['panel']}; border: 1px solid {d['soft_border']}; border-radius: 10px; }}
                QFrame#CanvasToolBar, QFrame#PlacedPreviewPanel {{ background-color: {d['panel']}; border: 1px solid {d['soft_border']}; border-radius: 7px; }}
                QListWidget#PlacedPreviewList {{ background-color: {d['tree_bg']}; border: 1px solid {d['soft_border']}; border-radius: 6px; padding: 2px; outline: none; }}
                QListWidget#PlacedPreviewList::item {{ border: 2px solid transparent; border-radius: 6px; padding: 1px; background: transparent; }}
                QListWidget#PlacedPreviewList::item:hover {{ border: 2px solid {d['border']}; background-color: {d['input_bg']}; }}
                QListWidget#PlacedPreviewList::item:selected {{ border: 2px solid {d['bright']}; background-color: {d['soft_bg']}; }}
                QFrame#ToolSep {{ background-color: {d['sep']}; margin: 4px 2px; }}
                QPushButton#EdgeToggleBtn {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {d['accent_btn_bot']}, stop:1 {d['accent_btn_top']}); border: 1px solid {d['border']}; border-left: none; border-top-left-radius: 0px; border-bottom-left-radius: 0px; border-top-right-radius: 8px; border-bottom-right-radius: 8px; padding: 0px; }}
                QPushButton#EdgeToggleBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {d['accent_btn_hover_bot']}, stop:1 {d['accent_btn_hover_top']}); border-color: {d['bright']}; }}
                QPushButton#TopTrayToggleBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_top']}, stop:1 {d['accent_btn_bot']}); border: 1px solid {d['border']}; border-radius: 6px; padding: 0px; }}
                QPushButton#TopTrayToggleBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {d['accent_btn_hover_top']}, stop:1 {d['accent_btn_hover_bot']}); border-color: {d['bright']}; }}
                QPushButton#TopTrayToggleBtn:pressed {{ background-color: {d['btn_pressed']}; border-color: {d['bright']}; }}
                QPushButton#ToolIconBtn {{ background-color: {d['input_bg']}; border: 1px solid {d['soft_border']}; border-radius: 5px; padding: 0px; }}
                QPushButton#ToolIconBtn:hover {{ background-color: {d['btn_hover_top']}; border-color: {d['bright']}; }}
                QPushButton#ToolIconBtn:pressed {{ background-color: {d['btn_pressed']}; border-color: {d['bright']}; }}
                QPushButton#ToolIconBtn:disabled {{ background-color: {d['disabled_bg']}; border-color: {d['disabled_border']}; }}
                QPushButton#ToolBtn {{ background-color: {d['input_bg']}; border: 1px solid {d['soft_border']}; border-radius: 5px; padding: 2px 7px; font-size: {sub_fs}px; font-weight: {w_ctrl}; color: {d['text']}; }}
                QPushButton#ToolBtn:hover {{ background-color: {d['btn_hover_top']}; border-color: {d['bright']}; color: #FFFFFF; }}
                QPushButton#ToolBtn:checked {{ background-color: {d['primary']}; border-color: {d['border']}; color: #FFFFFF; }}
                QPushButton#ToolBtn:disabled {{ background-color: {d['disabled_bg']}; color: {d['disabled_fg']}; border-color: {d['disabled_border']}; }}
                QPushButton#DangerIconBtn {{ background-color: #3A1520; border: 1px solid #9F1239; border-radius: 5px; padding: 0px; }}
                QPushButton#DangerIconBtn:hover {{ background-color: #9F1239; border-color: #FB7185; }}
                QPushButton#DangerIconBtn:disabled {{ background-color: {d['disabled_bg']}; border-color: {d['disabled_border']}; }}
                QComboBox#BarCombo {{ padding: 2px 22px 2px 6px; font-size: {sub_fs}px; border-radius: 5px; }}
                QSlider::groove:horizontal {{ height: {sl_gr_h}px; background: {d['input_bg']}; border: 1px solid {d['soft_border']}; border-radius: {max(2, sl_gr_h // 2)}px; }}
                QSlider::sub-page:horizontal {{ background: {d['primary']}; border-radius: {max(2, sl_gr_h // 2)}px; }}
                QSlider::handle:horizontal {{ width: {sl_hd}px; height: {sl_hd}px; margin: -{sl_mg}px 0px; border-radius: {sl_rad}px; background: {d['bright']}; border: 1.5px solid {d['shell']}; }}
                QSlider::handle:horizontal:hover {{ background: #FFFFFF; border-color: {d['bright']}; }}
                QGraphicsView {{ border: none; }}
                QScrollArea {{ border: none; background-color: transparent; }}
                QWidget#scrollBg {{ background-color: transparent; }}
                QToolTip {{ background-color: {d['tip_bg']}; color: {d['text']}; border: 1px solid {d['bright']}; border-radius: 5px; padding: 5px 8px; font-size: {sub_fs}px; font-weight: {w_body}; }}
                QMenu {{ background-color: {d['menu_bg']}; color: {d['text']}; font-size: {f_size}px; font-weight: {w_body}; border: 1.5px solid {d['bright']}; border-radius: 8px; padding: 6px 4px; }}
                QMenu::item {{ padding: {menu_pv}px 28px {menu_pv}px 14px; margin: 2px 4px; border-radius: 5px; background-color: transparent; color: {d['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QMenu::item:selected {{ background-color: {d['primary']}; color: #FFFFFF; }}
                QMenu::item:disabled {{ color: {d['disabled_fg']}; }}
                QMenu::indicator {{ width: {chk_sz}px; height: {chk_sz}px; margin-left: 6px; border-radius: 4px; border: 1px solid {d['scroll_hover']}; background-color: {d['btn_pressed']}; }}
                QMenu::indicator:checked {{ background-color: {d['primary']}; border-color: {d['border']}; {chk_img_rule} }}
                QMenu::separator {{ height: 1px; background-color: {d['sep']}; margin: 5px 8px; }}
            """
            self.scene.setBackgroundBrush(QColor(d["desk"]))
            if hasattr(self, 'view') and hasattr(self.view, '_mode_banner'):
                self.view._mode_banner.setStyleSheet(
                    f"background-color: {d['banner_bg']}; color: {d['bright']}; "
                    f"border: 1.5px solid {d['bright']}; border-radius: 6px; padding: 7px 14px; font-weight: {w_ctrl}; font-size: {sub_fs}px;"
                )
            self.pagination_bar.setStyleSheet(f"background-color: {d['panel']}; border-radius: 7px; border: 1px solid {d['soft_border']};")
            self.lbl_page_info.setStyleSheet(f"font-weight: {w_ctrl}; color: {d['text']}; background: transparent;")
            self.lbl_app_brand.setStyleSheet(f"font-weight: {w_head}; font-size: {brand_fs}px; letter-spacing: 0.4px; color: {d['bright']}; background-color: {d['soft_bg']}; border: 1px solid {d['soft_border']}; border-left: 4px solid {d['bright']}; border-radius: 7px; padding: 8px 11px;")
            self.lbl_workspace.setStyleSheet(f"font-weight: {w_head}; font-size: {sub_fs}px; color: {d['muted_text']}; background-color: {d['workspace_bg']}; border-radius: 4px; padding: 2px 6px;")
            self.lbl_sec_sheet.setStyleSheet(f"color: {d['bright']}; font-weight: {w_head}; font-size: {sec_fs}px; background-color: {d['soft_bg']}; border-left: 3px solid {d['bright']}; border-radius: 4px; padding: 3px 7px;")
            self.lbl_sec_cups.setStyleSheet(f"color: {d['bright']}; font-weight: {w_head}; font-size: {sec_fs}px; background-color: {d['soft_bg']}; border-left: 3px solid {d['bright']}; border-radius: 4px; padding: 3px 7px; margin-top: 4px;")
            self.label_file_info.setStyleSheet(f"font-weight: {w_body}; font-size: {sub_fs}px; color: {d['text']}; background-color: {d['panel']}; border: 1px solid {d['soft_border']}; border-radius: 6px; padding: 6px 8px;")
            self.lbl_printer_status.setStyleSheet(f"color: {d['sub_text']}; font-weight: {w_body}; font-size: {sub_fs}px;")
            d_dis = d["disabled_fg"]
            self.btn_theme.setIcon(make_vector_icon("sun", d["accent_fg"], ico_md, d_dis))
            self.btn_theme.setIconSize(QSize(ico_md, ico_md))
            if hasattr(self, 'btn_settings'):
                self.btn_settings.setIcon(make_vector_icon("settings", d["accent_fg"], ico_md, d_dis))
                self.btn_settings.setIconSize(QSize(ico_md, ico_md))
            for _btn, _ik in (
                (self.btn_up_folder, "up"), (self.btn_choose_folder, "folder"),
                (self.btn_refresh_folder, "refresh"), (self.btn_refresh_printers, "refresh"),
            ):
                _btn.setIcon(make_vector_icon(_ik, d["accent_fg"], ico_sm, d_dis))
                _btn.setIconSize(QSize(ico_sm, ico_sm))
            if hasattr(self, '_dir_icon_provider'):
                self._dir_icon_provider.set_theme_color(d["bright"], tree_ico)
                self.tree.setIconSize(QSize(tree_ico, tree_ico))
                self.tree.viewport().update()
            if hasattr(self, '_act_clear_gallery_filter'):
                self._act_clear_gallery_filter.setIcon(make_vector_icon("close", d["muted_text"], max(12, f_size)))
            if hasattr(self, 'btn_undo'):
                self.btn_undo.setIcon(make_vector_icon("undo", d["text"], ico_sm, d_dis))
                self.btn_redo.setIcon(make_vector_icon("redo", d["text"], ico_sm, d_dis))
        else:
            # Shaded Palette-Tinted Light Mode with soft low-contrast 1px borders and distinct surface vs button depth.
            # Pure #FFFFFF is strictly reserved for the Canvas Paper Sheet (and crisp white text on dark accent buttons).
            l = pal["light"]
            stylesheet = f"""
                QWidget {{ background-color: {l['shell']}; color: {l['text']}; font-family: system-ui, -apple-system, sans-serif; font-size: {f_size}px; }}
                QLabel {{ color: {l['text']}; font-weight: {w_body}; font-size: {f_size}px; background: transparent; }}
                QCheckBox {{ color: {l['text']}; font-weight: {w_body}; font-size: {f_size}px; spacing: 8px; background: transparent; }}
                QCheckBox::indicator {{ width: {chk_sz}px; height: {chk_sz}px; border-radius: 5px; border: 1px solid {l['btn_border']}; background-color: {l['input_bg']}; }}
                QCheckBox::indicator:hover {{ border-color: {l['primary']}; background-color: {l['input_hover']}; }}
                QCheckBox:disabled {{ color: {l['disabled_fg']}; }}
                QCheckBox::indicator:checked {{ background-color: {l['primary']}; border-color: {l['primary_pressed']}; {chk_img_rule} }}
                QCheckBox::indicator:disabled {{ background-color: {l['disabled_bg']}; border-color: {l['soft_border']}; }}
                QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['btn_top']}, stop:1 {l['btn_bot']}); border: 1px solid {l['btn_border']}; border-radius: 7px; padding: {pad_v}px {pad_h}px; font-weight: {w_ctrl}; font-size: {f_size}px; color: {l['text']}; }}
                QPushButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['btn_hover_top']}, stop:1 {l['btn_hover_bot']}); border-color: {l['accent_border']}; color: {l['text']}; }}
                QPushButton:pressed {{ background-color: {l['btn_pressed']}; border-color: {l['primary']}; color: {l['text']}; }}
                QPushButton:checked {{ background-color: {l['primary']}; border-color: {l['primary_pressed']}; color: #FFFFFF; }}
                QPushButton:disabled {{ background-color: {l['disabled_bg']}; color: {l['disabled_fg']}; border-color: {l['soft_border']}; }}
                QPushButton#AccentBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_top']}, stop:1 {l['accent_btn_bot']}); border: 1px solid {l['accent_border']}; color: {l['text']}; font-weight: {w_ctrl}; }}
                QPushButton#AccentBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_hover_top']}, stop:1 {l['accent_btn_hover_bot']}); border-color: {l['primary']}; color: {l['text']}; }}
                QPushButton#AccentBtn:pressed {{ background-color: {l['btn_pressed']}; border-color: {l['primary_pressed']}; }}
                QPushButton#AccentBtn:disabled {{ background-color: {l['disabled_bg']}; color: {l['disabled_fg']}; border-color: {l['soft_border']}; }}
                QPushButton#AccentIconBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_top']}, stop:1 {l['accent_btn_bot']}); border: 1px solid {l['accent_border']}; border-radius: 7px; padding: 0px; }}
                QPushButton#AccentIconBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_hover_top']}, stop:1 {l['accent_btn_hover_bot']}); border-color: {l['primary']}; }}
                QPushButton#AccentIconBtn:pressed {{ background-color: {l['btn_pressed']}; border-color: {l['primary_pressed']}; }}
                QPushButton#ThemeToggleBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_top']}, stop:1 {l['accent_btn_bot']}); border: 1px solid {l['accent_border']}; border-radius: 7px; padding: {pad_v}px {theme_pad_h}px; color: {l['text']}; font-weight: {w_ctrl}; font-size: {f_size}px; }}
                QPushButton#ThemeToggleBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_hover_top']}, stop:1 {l['accent_btn_hover_bot']}); border-color: {l['primary']}; color: {l['text']}; }}
                QPushButton#ThemeToggleBtn:pressed {{ background-color: {l['btn_pressed']}; border-color: {l['primary_pressed']}; }}
                QPushButton#DangerBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #DDBEC8, stop:1 #CAA0AF); border: 1px solid #A86B7D; color: #470B1D; font-weight: {w_ctrl}; }}
                QPushButton#DangerBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #BE123C, stop:1 #9F1239); border-color: #881337; color: #FFFFFF; }}
                QPushButton#DangerBtn:pressed {{ background-color: #881337; color: #FFFFFF; }}
                QPushButton#SegLeftBtn {{ background: {l['tab_bg']}; border: 1px solid {l['soft_border']}; border-right: none; border-top-left-radius: 7px; border-bottom-left-radius: 7px; border-top-right-radius: 0px; border-bottom-right-radius: 0px; padding: {pad_v}px {pad_h}px; font-size: {f_size}px; font-weight: {w_ctrl}; color: {l['sub_text']}; }}
                QPushButton#SegRightBtn {{ background: {l['tab_bg']}; border: 1px solid {l['soft_border']}; border-top-left-radius: 0px; border-bottom-left-radius: 0px; border-top-right-radius: 7px; border-bottom-right-radius: 7px; padding: {pad_v}px {pad_h}px; font-size: {f_size}px; font-weight: {w_ctrl}; color: {l['sub_text']}; }}
                QPushButton#SegLeftBtn:hover, QPushButton#SegRightBtn:hover {{ background: {l['tab_hover']}; color: {l['text']}; border-color: {l['accent_border']}; }}
                QPushButton#SegLeftBtn:checked {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['primary_top']}, stop:1 {l['primary']}); color: #FFFFFF; border: 1px solid {l['primary_pressed']}; border-right: none; font-weight: {w_head}; }}
                QPushButton#SegRightBtn:checked {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['primary_top']}, stop:1 {l['primary']}); color: #FFFFFF; border: 1px solid {l['primary_pressed']}; font-weight: {w_head}; }}
                QPushButton#ActionBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['primary_top']}, stop:1 {l['primary']}); color: #FFFFFF; border: 1px solid {l['primary_pressed']}; padding: {pad_v + 2}px {pad_h}px; font-size: {f_size}px; font-weight: {w_head}; margin-top: 4px; }}
                QDialog QPushButton#ActionBtn {{ margin-top: 0px; }}
                QPushButton#ActionBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['primary']}, stop:1 {l['primary_hover']}); border-color: {l['primary_pressed']}; }}
                QPushButton#ActionBtn:pressed {{ background-color: {l['primary_pressed']}; }}
                QPushButton#StartPrintBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #16A34A, stop:1 #15803D); color: #FFFFFF; border: 1.5px solid #166534; border-radius: 8px; padding: {pad_v + 4}px {pad_h}px; font-size: {f_size + 1}px; font-weight: {w_head}; }}
                QPushButton#StartPrintBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #15803D, stop:1 #166534); border-color: #14532D; }}
                QPushButton#StartPrintBtn:pressed {{ background-color: #14532D; }}
                QPushButton#PdfBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0D9488, stop:1 #0F766E); color: #FFFFFF; border: 1px solid #115E59; padding: {pad_v + 2}px {pad_h}px; font-size: {f_size}px; font-weight: {w_head}; }}
                QPushButton#PdfBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0F766E, stop:1 #115E59); border-color: #134E4A; }}
                QPushButton#PdfBtn:pressed {{ background-color: #134E4A; }}
                QPushButton#OdtBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4D7C0F, stop:1 #3F6212); color: #FFFFFF; border: 1px solid #365314; padding: {pad_v + 2}px {pad_h}px; font-size: {f_size}px; font-weight: {w_head}; }}
                QPushButton#OdtBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3F6212, stop:1 #365314); border-color: #1A2E05; }}
                QPushButton#OdtBtn:pressed {{ background-color: #1A2E05; }}
                QSplitter::handle:horizontal {{ background-color: {l['bar_top']}; border-left: 1px solid {l['soft_border']}; border-right: 1px solid {l['soft_border']}; }}
                QSplitter::handle:vertical {{ background-color: {l['bar_top']}; border-top: 1px solid {l['soft_border']}; border-bottom: 1px solid {l['soft_border']}; border-radius: 2px; }}
                QSplitter::handle:hover {{ background-color: {l['primary']}; }}
                QFrame#FolderBox {{ background-color: {l['panel']}; border: 1px solid {l['soft_border']}; border-radius: 8px; }}
                QTreeView#FolderTree {{ background-color: {l['list_bg']}; border: none; border-radius: 5px; outline: none; color: {l['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QTreeView#FolderTree::branch {{ padding: 0px; margin: 0px; }}
                QListWidget {{ background-color: {l['list_bg']}; border: 1px solid {l['soft_border']}; border-radius: 7px; outline: none; color: {l['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QListWidget#GalleryList {{ background-color: {l['gallery_bg']}; border: 1px solid {l['btn_border']}; border-radius: 7px; }}
                QListWidget#GalleryList::item {{ border: 1px solid transparent; border-radius: 5px; }}
                QListWidget#GalleryList::item:hover {{ background-color: {l['btn_hover_top']}; border: 1px solid {l['accent_border']}; }}
                QTreeView::item {{ padding: 1px 5px; margin: 0px; min-height: {folder_row_h}px; color: {l['text']}; font-size: {f_size}px; font-weight: {w_body}; border-radius: 4px; }}
                QListWidget::item {{ margin: 0px; padding: 0px; border: none; border-radius: 4px; }}
                QListWidget::item:hover, QTreeView::item:hover {{ background-color: {l['btn_top']}; color: {l['text']}; border-radius: 4px; }}
                QListWidget::item:selected, QTreeView::item:selected {{ background-color: {l['primary']}; color: #FFFFFF; border-radius: 4px; }}
                QComboBox, QSpinBox, QLineEdit {{ background-color: {l['input_bg']}; border: 1px solid {l['input_border']}; border-radius: 7px; padding: {max(4, pad_v - 1)}px {max(6, pad_h - 2)}px; color: {l['text']}; font-weight: {w_body}; font-size: {f_size}px; }}
                QComboBox {{ padding-right: {cb_dd_w}px; }}
                QSpinBox {{ padding-right: {sp_btn_w + 2}px; }}
                QComboBox:hover, QSpinBox:hover, QLineEdit:hover {{ border-color: {l['accent_border']}; background-color: {l['input_hover']}; }}
                QComboBox:focus, QSpinBox:focus, QLineEdit:focus {{ border: 1.5px solid {l['primary']}; background-color: {l['input_focus']}; }}
                QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled {{ background-color: {l['disabled_bg']}; color: {l['disabled_fg']}; border-color: {l['soft_border']}; }}
                QComboBox::drop-down {{ border: none; width: {cb_dd_w}px; subcontrol-position: right center; }}
                {cb_arrow_rule}
                QSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: {sp_btn_w}px; border-left: 1px solid {l['soft_border']}; border-top-right-radius: 6px; background: transparent; }}
                QSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: {sp_btn_w}px; border-left: 1px solid {l['soft_border']}; border-bottom-right-radius: 6px; background: transparent; }}
                QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background-color: {l['btn_top']}; }}
                {sp_up_rule}
                {sp_dn_rule}
                {tv_cl_rule}
                {tv_op_rule}
                QComboBox QAbstractItemView {{ background-color: {l['menu_bg']}; border: 1.5px solid {l['primary']}; color: {l['text']}; font-size: {f_size}px; font-weight: {w_body}; outline: none; border-radius: 7px; padding: 4px 0px; }}
                QComboBox QAbstractItemView::item {{ padding: 7px 14px; min-height: {combo_item_h}px; background-color: transparent; color: {l['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{ background-color: {l['primary']}; color: #FFFFFF; }}
                QComboBox QAbstractItemView::item:disabled {{ color: {l['disabled_fg']}; background-color: transparent; }}
                QTabWidget::pane {{ border: 1px solid {l['soft_border']}; background: {l['panel']}; border-radius: 7px; }}
                QTabBar::tab {{ background: {l['tab_bg']}; padding: {tab_pv}px {tab_ph}px; margin-right: 3px; border-top-left-radius: 7px; border-top-right-radius: 7px; font-weight: {w_ctrl}; font-size: {f_size}px; color: {l['sub_text']}; border: 1px solid {l['soft_border']}; }}
                QTabBar::tab:hover {{ color: {l['text']}; background-color: {l['tab_hover']}; border-color: {l['accent_border']}; }}
                QTabBar::tab:selected {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['primary_top']}, stop:1 {l['primary']}); color: #FFFFFF; border-color: {l['primary_pressed']}; }}
                QScrollBar:vertical {{ background: transparent; width: {sb_sz}px; margin: 0px; }}
                QScrollBar::handle:vertical {{ background: {l['btn_border']}; min-height: 25px; border-radius: 5px; }}
                QScrollBar::handle:vertical:hover {{ background: {l['accent_border']}; }}
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; border: none; height: 0px; }}
                QScrollBar:horizontal {{ background: transparent; height: {sb_sz}px; margin: 0px; }}
                QScrollBar::handle:horizontal {{ background: {l['btn_border']}; min-width: 25px; border-radius: 5px; }}
                QScrollBar::handle:horizontal:hover {{ background: {l['accent_border']}; }}
                QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal, QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; border: none; width: 0px; }}
                QDialog {{ background-color: {l['shell']}; }}
                QFrame#PreviewTopBar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['bar_top']}, stop:1 {l['bar_bot']}); border-bottom: 1px solid {l['soft_border']}; }}
                QFrame#PreviewRightSidebar {{ background-color: {l['panel']}; border-left: 1px solid {l['soft_border']}; }}
                QFrame#SettingsNavSidebar {{ background-color: {l['panel']}; border-right: 1px solid {l['soft_border']}; }}
                QListWidget#SettingsNavList {{ background-color: transparent; border: none; outline: none; font-size: {f_size}px; font-weight: {w_body}; }}
                QListWidget#SettingsNavList::item {{ padding: {max(8, int(round(f_size * 0.72)))}px {max(10, int(round(f_size * 0.85)))}px; border-radius: 7px; color: {l['sub_text']}; }}
                QListWidget#SettingsNavList::item:hover {{ background-color: {l['btn_top']}; color: {l['text']}; }}
                QListWidget#SettingsNavList::item:selected {{ background-color: {l['primary']}; color: #FFFFFF; font-weight: {w_head}; }}
                QFrame#SettingsCard {{ background-color: {l['panel']}; border: 1px solid {l['soft_border']}; border-radius: 10px; }}
                QFrame#CanvasToolBar, QFrame#PlacedPreviewPanel {{ background-color: {l['panel']}; border: 1px solid {l['soft_border']}; border-radius: 7px; }}
                QListWidget#PlacedPreviewList {{ background-color: {l['gallery_bg']}; border: 1px solid {l['btn_border']}; border-radius: 6px; padding: 2px; outline: none; }}
                QListWidget#PlacedPreviewList::item {{ border: 2px solid transparent; border-radius: 6px; padding: 1px; background: transparent; }}
                QListWidget#PlacedPreviewList::item:hover {{ border: 2px solid {l['accent_border']}; background-color: {l['btn_hover_top']}; }}
                QListWidget#PlacedPreviewList::item:selected {{ border: 2px solid {l['primary']}; background-color: {l['sec_bg']}; }}
                QFrame#ToolSep {{ background-color: {l['soft_border']}; margin: 4px 2px; }}
                QPushButton#EdgeToggleBtn {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {l['accent_btn_bot']}, stop:1 {l['accent_btn_top']}); border: 1px solid {l['accent_border']}; border-left: none; border-top-left-radius: 0px; border-bottom-left-radius: 0px; border-top-right-radius: 8px; border-bottom-right-radius: 8px; padding: 0px; }}
                QPushButton#EdgeToggleBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {l['accent_btn_hover_bot']}, stop:1 {l['accent_btn_hover_top']}); border-color: {l['primary']}; }}
                QPushButton#TopTrayToggleBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_top']}, stop:1 {l['accent_btn_bot']}); border: 1px solid {l['accent_border']}; border-radius: 6px; padding: 0px; }}
                QPushButton#TopTrayToggleBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['accent_btn_hover_top']}, stop:1 {l['accent_btn_hover_bot']}); border-color: {l['primary']}; }}
                QPushButton#TopTrayToggleBtn:pressed {{ background-color: {l['btn_pressed']}; border-color: {l['primary_pressed']}; }}
                QPushButton#ToolIconBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['btn_top']}, stop:1 {l['btn_bot']}); border: 1px solid {l['btn_border']}; border-radius: 5px; padding: 0px; }}
                QPushButton#ToolIconBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['btn_hover_top']}, stop:1 {l['btn_hover_bot']}); border-color: {l['primary']}; }}
                QPushButton#ToolIconBtn:pressed {{ background-color: {l['btn_pressed']}; border-color: {l['primary']}; }}
                QPushButton#ToolIconBtn:disabled {{ background-color: {l['disabled_bg']}; border-color: {l['soft_border']}; }}
                QPushButton#ToolBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['btn_top']}, stop:1 {l['btn_bot']}); border: 1px solid {l['btn_border']}; border-radius: 5px; padding: 2px 7px; font-size: {sub_fs}px; font-weight: {w_ctrl}; color: {l['text']}; }}
                QPushButton#ToolBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['btn_hover_top']}, stop:1 {l['btn_hover_bot']}); border-color: {l['primary']}; color: {l['text']}; }}
                QPushButton#ToolBtn:checked {{ background-color: {l['primary']}; border-color: {l['primary_pressed']}; color: #FFFFFF; }}
                QPushButton#ToolBtn:disabled {{ background-color: {l['disabled_bg']}; color: {l['disabled_fg']}; border-color: {l['soft_border']}; }}
                QPushButton#DangerIconBtn {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #DDBEC8, stop:1 #CAA0AF); border: 1px solid #A86B7D; border-radius: 5px; padding: 0px; }}
                QPushButton#DangerIconBtn:hover {{ background-color: #BE123C; border-color: #881337; }}
                QPushButton#DangerIconBtn:disabled {{ background-color: {l['disabled_bg']}; border-color: {l['soft_border']}; }}
                QComboBox#BarCombo {{ padding: 2px 22px 2px 6px; font-size: {sub_fs}px; border-radius: 5px; }}
                QSlider::groove:horizontal {{ height: {sl_gr_h}px; background: {l['tab_bg']}; border: 1px solid {l['btn_border']}; border-radius: {max(2, sl_gr_h // 2)}px; }}
                QSlider::sub-page:horizontal {{ background: {l['primary']}; border-radius: {max(2, sl_gr_h // 2)}px; }}
                QSlider::handle:horizontal {{ width: {sl_hd}px; height: {sl_hd}px; margin: -{sl_mg}px 0px; border-radius: {sl_rad}px; background: {l['primary']}; border: 1.5px solid {l['panel']}; }}
                QSlider::handle:horizontal:hover {{ background: {l['primary_hover']}; border-color: {l['text']}; }}
                QGraphicsView {{ border: none; }}
                QScrollArea {{ border: none; background-color: transparent; }}
                QWidget#scrollBg {{ background-color: transparent; }}
                QToolTip {{ background-color: {l['tip_bg']}; color: {l['text']}; border: 1px solid {l['primary']}; border-radius: 5px; padding: 5px 8px; font-size: {sub_fs}px; font-weight: {w_body}; }}
                QMenu {{ background-color: {l['menu_bg']}; color: {l['text']}; font-size: {f_size}px; font-weight: {w_body}; border: 1.5px solid {l['primary']}; border-radius: 8px; padding: 6px 4px; }}
                QMenu::item {{ padding: {menu_pv}px 28px {menu_pv}px 14px; margin: 2px 4px; border-radius: 5px; background-color: transparent; color: {l['text']}; font-size: {f_size}px; font-weight: {w_body}; }}
                QMenu::item:selected {{ background-color: {l['primary']}; color: #FFFFFF; }}
                QMenu::item:disabled {{ color: {l['disabled_fg']}; }}
                QMenu::indicator {{ width: {chk_sz}px; height: {chk_sz}px; margin-left: 6px; border-radius: 4px; border: 1px solid {l['btn_border']}; background-color: {l['tab_bg']}; }}
                QMenu::indicator:checked {{ background-color: {l['primary']}; border-color: {l['primary_pressed']}; {chk_img_rule} }}
                QMenu::separator {{ height: 1px; background-color: {l['soft_border']}; margin: 5px 8px; }}
            """
            self.scene.setBackgroundBrush(QColor(l["desk"]))
            if hasattr(self, 'view') and hasattr(self.view, '_mode_banner'):
                self.view._mode_banner.setStyleSheet(
                    f"background-color: {l['sec_bg']}; color: {l['sec_fg']}; "
                    f"border: 1.5px solid {l['primary']}; border-radius: 6px; padding: 7px 14px; font-weight: {w_ctrl}; font-size: {sub_fs}px;"
                )
            self.pagination_bar.setStyleSheet(f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {l['bar_top']}, stop:1 {l['bar_bot']}); border-radius: 7px; border: 1px solid {l['soft_border']};")
            self.lbl_page_info.setStyleSheet(f"font-weight: {w_ctrl}; color: {l['text']}; background: transparent;")
            self.lbl_app_brand.setStyleSheet(f"font-weight: {w_head}; font-size: {brand_fs}px; letter-spacing: 0.4px; color: {l['sec_fg']}; background-color: {l['panel']}; border: 1px solid {l['soft_border']}; border-left: 4px solid {l['primary']}; border-radius: 7px; padding: 8px 11px;")
            self.lbl_workspace.setStyleSheet(f"font-weight: {w_head}; font-size: {sub_fs}px; color: {l['sec_fg']}; background-color: {l['sec_bg']}; border-radius: 4px; padding: 2px 6px;")
            self.lbl_sec_sheet.setStyleSheet(f"color: {l['sec_fg']}; font-weight: {w_head}; font-size: {sec_fs}px; background-color: {l['sec_bg']}; border-left: 3px solid {l['primary']}; border-radius: 4px; padding: 3px 7px;")
            self.lbl_sec_cups.setStyleSheet(f"color: {l['sec_fg']}; font-weight: {w_head}; font-size: {sec_fs}px; background-color: {l['sec_bg']}; border-left: 3px solid {l['primary']}; border-radius: 4px; padding: 3px 7px; margin-top: 4px;")
            self.label_file_info.setStyleSheet(f"font-weight: {w_body}; font-size: {sub_fs}px; color: {l['text']}; background-color: {l['list_bg']}; border: 1px solid {l['soft_border']}; border-radius: 6px; padding: 6px 8px;")
            self.lbl_printer_status.setStyleSheet(f"color: {l['sub_text']}; font-weight: {w_body}; font-size: {sub_fs}px;")
            l_dis = l["disabled_fg"]
            self.btn_theme.setIcon(make_vector_icon("moon", l["text"], ico_md, l_dis))
            self.btn_theme.setIconSize(QSize(ico_md, ico_md))
            if hasattr(self, 'btn_settings'):
                self.btn_settings.setIcon(make_vector_icon("settings", l["text"], ico_md, l_dis))
                self.btn_settings.setIconSize(QSize(ico_md, ico_md))
            for _btn, _ik in (
                (self.btn_up_folder, "up"), (self.btn_choose_folder, "folder"),
                (self.btn_refresh_folder, "refresh"), (self.btn_refresh_printers, "refresh"),
            ):
                _btn.setIcon(make_vector_icon(_ik, l["text"], ico_sm, l_dis))
                _btn.setIconSize(QSize(ico_sm, ico_sm))
            if hasattr(self, '_dir_icon_provider'):
                self._dir_icon_provider.set_theme_color(l["sec_fg"], tree_ico)
                self.tree.setIconSize(QSize(tree_ico, tree_ico))
                self.tree.viewport().update()
            if hasattr(self, '_act_clear_gallery_filter'):
                self._act_clear_gallery_filter.setIcon(make_vector_icon("close", l["text"], max(12, f_size)))
            if hasattr(self, 'btn_undo'):
                self.btn_undo.setIcon(make_vector_icon("undo", l["text"], ico_sm, l_dis))
                self.btn_redo.setIcon(make_vector_icon("redo", l["text"], ico_sm, l_dis))
        self.setStyleSheet(stylesheet)
        self._style_accent_swatches(diameter=getattr(self, '_active_swatch_d', 20))
        self._update_gallery_toggle_button()
        self._update_top_tray_toggle_button()
        self.refresh_gallery_placeholders()
        if not skip_responsive:
            self.sync_placed_preview_strip(rebuild_icons=True)
        if hasattr(self, 'preview_page'):
            self.preview_page.update_theme_icons(self.is_dark_mode)
        if hasattr(self, 'settings_page'):
            self.settings_page.update_theme_icons(self.is_dark_mode)
        if getattr(self, 'ui_initialized', False) and not skip_responsive:
            self._apply_responsive_widget_sizes()

    # ================= SECTION 12: HISTORY, CLIPBOARD & SELECTION =================
    @staticmethod
    def _clone_items_fast(items):
        return [dict(it) for it in items]

    def copy_canvas_image(self, from_button=False):
        if not from_button and not self._is_studio_shortcut_allowed():
            return
        sel = self.get_effective_selected_indices()
        if sel:
            self.clipboard_items = [dict(self.selected_images_for_print[i]) for i in sel]
            self.clipboard_image_data = self.clipboard_items[0]

    def paste_canvas_image(self, from_button=False):
        if not from_button and not self._is_studio_shortcut_allowed():
            return
        now = time.monotonic()
        if not from_button and (now - getattr(self, '_last_paste_ts', 0.0)) < 0.12:
            return
        self._last_paste_ts = now
        clips = getattr(self, 'clipboard_items', None) or ([self.clipboard_image_data] if getattr(self, 'clipboard_image_data', None) else [])
        if clips:
            if hasattr(self, 'view'): self.view.cancel_interaction()
            start_idx = len(self.selected_images_for_print)
            self.selected_images_for_print.extend(dict(item) for item in clips)
            new_indices = list(range(start_idx, len(self.selected_images_for_print)))
            self.selected_canvas_indices = new_indices
            self.active_canvas_index = new_indices[0]
            self.current_page = self._find_sheet_for_item(self.active_canvas_index)
            self.save_history_state(); self.update_canvas(reset_zoom=False); self.update_selected_label(sync_strip=False)

    def duplicate_canvas_image(self, from_menu=False):
        if not from_menu and not self._is_studio_shortcut_allowed():
            return
        sel = self.get_effective_selected_indices()
        if sel:
            if hasattr(self, 'view'): self.view.cancel_interaction()
            dups = [dict(self.selected_images_for_print[i]) for i in sel]
            insert_pos = max(sel) + 1
            self.selected_images_for_print[insert_pos:insert_pos] = dups
            self._rendered_preview_pixmaps.clear()
            new_indices = list(range(insert_pos, insert_pos + len(dups)))
            self.selected_canvas_indices = new_indices
            self.active_canvas_index = new_indices[0]
            self.current_page = self._find_sheet_for_item(self.active_canvas_index)
            self.save_history_state(); self.update_canvas(reset_zoom=False); self.update_selected_label(sync_strip=False)

    def _capture_layout_state(self):
        return {
            "layout_mode": getattr(self, 'layout_mode', 'size'),
            "active_layout_source": getattr(self, 'active_layout_source', 'photo'),
            "photo_idx": self.combo_photo.currentIndex() if hasattr(self, 'combo_photo') else 0,
            "custom_w": self.spin_custom_w.value() if hasattr(self, 'spin_custom_w') else 50,
            "custom_h": self.spin_custom_h.value() if hasattr(self, 'spin_custom_h') else 50,
            "tile_idx": self.combo_tiles.currentIndex() if hasattr(self, 'combo_tiles') else 0,
            "tile_cols": self.spin_tile_cols.value() if hasattr(self, 'spin_tile_cols') else 2,
            "tile_rows": self.spin_tile_rows.value() if hasattr(self, 'spin_tile_rows') else 2,
            "doc_layout_idx": self.combo_doc_layout.currentIndex() if hasattr(self, 'combo_doc_layout') else 0,
            "doc_spacing": self.spin_doc_spacing.value() if hasattr(self, 'spin_doc_spacing') else 4,
            "rotate_size": bool(getattr(self, '_rotate_size', False)),
            "rotate_tile": bool(getattr(self, '_rotate_tile', False)),
            "fit_idx": self.combo_fit_mode.currentIndex() if hasattr(self, 'combo_fit_mode') else 0,
        }

    def _restore_layout_state(self, state):
        if not isinstance(state, dict):
            return
        self.layout_mode = state.get("layout_mode", "size")
        self.active_layout_source = state.get("active_layout_source", "photo")
        self._rotate_size = bool(state.get("rotate_size", False))
        self._rotate_tile = bool(state.get("rotate_tile", False))
        for w, key, setter in (
            (getattr(self, 'combo_photo', None), "photo_idx", "setCurrentIndex"),
            (getattr(self, 'spin_custom_w', None), "custom_w", "setValue"),
            (getattr(self, 'spin_custom_h', None), "custom_h", "setValue"),
            (getattr(self, 'combo_tiles', None), "tile_idx", "setCurrentIndex"),
            (getattr(self, 'spin_tile_cols', None), "tile_cols", "setValue"),
            (getattr(self, 'spin_tile_rows', None), "tile_rows", "setValue"),
            (getattr(self, 'combo_doc_layout', None), "doc_layout_idx", "setCurrentIndex"),
            (getattr(self, 'spin_doc_spacing', None), "doc_spacing", "setValue"),
            (getattr(self, 'combo_fit_mode', None), "fit_idx", "setCurrentIndex"),
        ):
            if w is not None and key in state:
                w.blockSignals(True)
                getattr(w, setter)(state[key])
                w.blockSignals(False)
        if hasattr(self, '_sync_photo_tile_visibility'):
            self._sync_photo_tile_visibility()

    def save_history_state(self):
        self.history = self.history[:self.history_index + 1]
        self.history.append({
            "items": self._clone_items_fast(self.selected_images_for_print),
            "layout": self._capture_layout_state(),
        })
        while len(self.history) > self.MAX_HISTORY:
            self.history.pop(0)
        self.history_index = len(self.history) - 1
        if getattr(self, 'ui_initialized', False):
            self.has_unsaved_changes = bool(self.selected_images_for_print)
        self._update_history_buttons()

    def _apply_history_entry(self, entry):
        if isinstance(entry, dict) and "items" in entry:
            self.selected_images_for_print = self._clone_items_fast(entry["items"])
            self._restore_layout_state(entry.get("layout"))
        else:
            self.selected_images_for_print = self._clone_items_fast(entry)

    def undo(self, from_button=False):
        if not from_button and not self._is_studio_shortcut_allowed():
            return
        if self.history_index > 0:
            if hasattr(self, 'view'): self.view.cancel_interaction()
            self.history_index -= 1
            self._apply_history_entry(self.history[self.history_index])
            self.has_unsaved_changes = bool(self.selected_images_for_print)
            self._rendered_preview_pixmaps.clear()
            self.selected_canvas_indices = []; self.active_canvas_index = None
            self.update_canvas(reset_zoom=False); self.update_selected_label(sync_strip=False)
            self._update_history_buttons()

    def redo(self, from_button=False):
        if not from_button and not self._is_studio_shortcut_allowed():
            return
        if self.history_index < len(self.history) - 1:
            if hasattr(self, 'view'): self.view.cancel_interaction()
            self.history_index += 1
            self._apply_history_entry(self.history[self.history_index])
            self.has_unsaved_changes = bool(self.selected_images_for_print)
            self._rendered_preview_pixmaps.clear()
            self.selected_canvas_indices = []; self.active_canvas_index = None
            self.update_canvas(reset_zoom=False); self.update_selected_label(sync_strip=False)
            self._update_history_buttons()

    def trigger_layout_change(self, preserve_zoom=False):
        self._mark_canvas_dirty_or_update(reset_zoom=not preserve_zoom)

    def _clear_canvas_highlights(self):
        for hl in getattr(self, 'highlight_items', []):
            if hl is not None and hl.scene() == self.scene:
                self.scene.removeItem(hl)
        self.highlight_items = []
        if self.highlight_item is not None and self.highlight_item.scene() == self.scene:
            self.scene.removeItem(self.highlight_item)
        self.highlight_item = None

    def update_selection_highlight(self):
        self._clear_canvas_highlights()
        sel_indices = self.get_effective_selected_indices()
        if not sel_indices:
            return self.update_selected_label()
        pal = self._get_active_palette()
        highlight_color = QColor(pal['dark']['highlight'] if self.is_dark_mode else pal['light']['highlight'])
        for idx in sel_indices:
            pixmap_item = self.canvas_pixmap_items.get(idx)
            if pixmap_item:
                rect = pixmap_item.boundingRect(); pos = pixmap_item.pos()
                hl = QGraphicsRectItem(pos.x(), pos.y(), rect.width(), rect.height())
                width_px = 2.8 if idx == self.active_canvas_index else 2.0
                pen = QPen(highlight_color, width_px); pen.setCosmetic(True); pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
                hl.setPen(pen); hl.setBrush(QBrush(Qt.BrushStyle.NoBrush))
                hl.setData(0, idx); hl.setZValue(1000)
                hl.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                self.scene.addItem(hl)
                self.highlight_items.append(hl)
                if idx == self.active_canvas_index or self.highlight_item is None:
                    self.highlight_item = hl
        self.update_selected_label()


    # ================= SECTION 13: CANVAS SCENE RENDERING =================
    def _put_pixmap_cache(self, cache_key, pixmap):
        if cache_key in self.pixmap_cache:
            old = self.pixmap_cache.pop(cache_key)
            self._pixmap_cache_bytes = max(0, self._pixmap_cache_bytes - (old.width() * old.height() * 4))
        p_bytes = max(1, pixmap.width() * pixmap.height() * 4)
        while self.pixmap_cache and (len(self.pixmap_cache) >= self.MAX_CACHE_SIZE or (self._pixmap_cache_bytes + p_bytes) > self.MAX_CACHE_BYTES):
            _, evicted = self.pixmap_cache.popitem(last=False)
            self._pixmap_cache_bytes = max(0, self._pixmap_cache_bytes - (evicted.width() * evicted.height() * 4))
        self.pixmap_cache[cache_key] = pixmap
        self._pixmap_cache_bytes += p_bytes

    def on_async_render_finished(self, gen, idx, cache_key, qimage):
        if getattr(self, '_is_closing', False): return
        pixmap = QPixmap.fromImage(qimage)
        self._put_pixmap_cache(cache_key, pixmap)
        # Guard strictly by render generation so stale workers after delete/reorder/undo never overwrite newer slots
        if gen != self._render_generation:
            return
        target_slots = self._inflight_render_slots.pop((gen, cache_key), None)
        if not target_slots:
            target_slots = [idx]
        for s_idx in target_slots:
            if getattr(self.view, '_is_crop_nudging', False) and self.view._interact_idx == s_idx:
                continue
            self._store_preview_thumb_pixmap(s_idx, pixmap)
            c_item = self.canvas_pixmap_items.get(s_idx)
            if c_item is not None:
                try:
                    c_item.setPixmap(pixmap)
                except RuntimeError:
                    pass
            if getattr(self.view, '_is_dragging_swap', False) and self.view._swap_src_idx == s_idx:
                self.view.refresh_swap_ghost_pixmap(pixmap)
            self.refresh_placed_preview_item(s_idx)

    def on_async_render_failed(self, gen, idx, error_msg): log_event(f"Async render error {idx}: {error_msg}")

    def _build_item_render_params(self, img_data, img_w_px, img_h_px, for_output=False, color_mode_override=None):
        """Unified render parameter & isolated cache-key builder: Photo keys never depend on Doc/Text controls and vice versa."""
        path = img_data['path']
        is_doc = is_doc_file(path)
        is_txt = path.lower().endswith(TEXT_EXTENSIONS)
        try: mtime = os.path.getmtime(path)
        except OSError: mtime = 0
        color_mode_str = color_mode_override if color_mode_override is not None else self.combo_color.currentData()

        if is_doc:
            doc_render_dpi = int(self.combo_doc_dpi.currentData()) if hasattr(self, 'combo_doc_dpi') else 600
            doc_color_mode = self.combo_doc_color.currentText() if hasattr(self, 'combo_doc_color') else "Normal (Original)"
            txt_font = self.combo_txt_font.currentText() if (is_txt and hasattr(self, 'combo_txt_font')) else "Monospace"
            txt_size = self.spin_txt_size.value() if (is_txt and hasattr(self, 'spin_txt_size')) else 10
            page_num = img_data.get('page', 0)
            high_contrast = bool(img_data.get('high_contrast', False))
            doc_rot = bool(img_data.get('landscape', False))

            cache_key = (
                "doc", path, page_num, mtime, img_w_px, img_h_px, color_mode_str,
                doc_color_mode, high_contrast, doc_render_dpi, txt_font, txt_size, doc_rot, for_output
            )
            return {
                "item_fit_mode": "Fit Entire Image", "sharp_mode": "None (Off)", "soft_proof_active": False,
                "active_icc_path": "", "render_intent_text": "Perceptual (Gamut Compression)", "color_mode_str": color_mode_str,
                "is_matte_simulation": False, "doc_render_dpi": doc_render_dpi, "doc_color_mode": doc_color_mode,
                "txt_font": txt_font, "txt_size": txt_size, "cache_key": cache_key,
            }

        global_fit_mode = self.combo_fit_mode.currentText()
        sharp_mode = self.combo_sharpen.currentText()
        soft_proof_active = (False if for_output else self.check_soft_proof.isChecked())
        render_intent_text = self.combo_intent.currentText()
        icc_selection = self.combo_icc.currentText()
        active_icc_path = self.custom_icc_path if icc_selection.startswith("Custom:") else ""
        is_matte_simulation = ("Matte" in icc_selection)

        gray = bool(img_data.get('gray', False)); sepia = bool(img_data.get('sepia', False))
        b = round(img_data.get('b', 1.0), 2); c_val = round(img_data.get('c', 1.0), 2); s = round(img_data.get('s', 1.0), 2)
        crop_x = round(img_data.get('crop_x', 0.5), 3); crop_y = round(img_data.get('crop_y', 0.5), 3)
        zoom_scale = img_data.get('zoom', 1.0)
        item_fit_mode = img_data.get('fit_mode', global_fit_mode)
        custom_fit_flag = bool(img_data.get('custom_fit_mode', False))

        cache_key = (
            "photo", path, mtime, img_w_px, img_h_px, item_fit_mode, custom_fit_flag, gray, sepia, b, c_val, s,
            sharp_mode, soft_proof_active, active_icc_path, render_intent_text, crop_x, crop_y, zoom_scale,
            color_mode_str, is_matte_simulation, for_output
        )
        return {
            "item_fit_mode": item_fit_mode, "sharp_mode": sharp_mode, "soft_proof_active": soft_proof_active,
            "active_icc_path": active_icc_path, "render_intent_text": render_intent_text, "color_mode_str": color_mode_str,
            "is_matte_simulation": is_matte_simulation, "doc_render_dpi": 300, "doc_color_mode": "Normal (Original)",
            "txt_font": "Monospace", "txt_size": 10, "cache_key": cache_key,
        }

    def update_single_canvas_item(self, idx):
        if not getattr(self, 'ui_initialized', False): return
        if idx is None or idx < 0 or idx >= len(self.selected_images_for_print): return
        pixmap_item = self.canvas_pixmap_items.get(idx)
        if not pixmap_item:
            self.update_canvas(reset_zoom=False)
            return
            
        img_data = self.selected_images_for_print[idx]
        img_w_px = max(1, int(pixmap_item.boundingRect().width()))
        img_h_px = max(1, int(pixmap_item.boundingRect().height()))
        rp = self._build_item_render_params(img_data, img_w_px, img_h_px, for_output=False)
        cache_key = rp["cache_key"]
        if cache_key in self.pixmap_cache:
            self.pixmap_cache.move_to_end(cache_key)
            cached_pix = self.pixmap_cache[cache_key]
            try:
                pixmap_item.setPixmap(cached_pix)
            except RuntimeError:
                return
            self._store_preview_thumb_pixmap(idx, cached_pix)
            self.refresh_placed_preview_item(idx)
        else:
            inflight_k = (self._render_generation, cache_key)
            if inflight_k in self._inflight_render_slots:
                if idx not in self._inflight_render_slots[inflight_k]:
                    self._inflight_render_slots[inflight_k].append(idx)
            else:
                self._inflight_render_slots[inflight_k] = [idx]
                worker = ImageRenderWorker(
                    self._render_generation, idx, dict(img_data), img_w_px, img_h_px,
                    rp["item_fit_mode"], rp["sharp_mode"], rp["soft_proof_active"], rp["active_icc_path"],
                    rp["render_intent_text"], rp["color_mode_str"], rp["is_matte_simulation"],
                    min(self.DPI, rp["doc_render_dpi"]), rp["doc_color_mode"], rp["txt_font"], rp["txt_size"], cache_key
                )
                worker.signals.finished.connect(self.on_async_render_finished)
                worker.signals.failed.connect(self.on_async_render_failed)
                self.render_thread_pool.start(worker)

    def draw_rulers(self, px_width, px_height, paper_w_mm, paper_h_mm, cm_px):
        if not CONFIG.get("SHOW_CANVAS_RULERS", True):
            return
        dpi_k = max(0.5, float(getattr(self, 'DPI', 300)) / 300.0)
        sc_k = max(0.7, min(1.8, CONFIG.get("UI_SCALE", 1.0) ** 0.45))
        r_mult = dpi_k * sc_k
        thick = max(32, int(round(45 * r_mult)))
        t_maj = max(10, int(round(15 * r_mult)))
        t_min = max(5, int(round(8 * r_mult)))
        pal = self._get_active_palette()
        ruler_color = QColor(pal["dark"]["ruler_bg"]) if self.is_dark_mode else QColor(pal["light"]["ruler_bg"])
        tick_color = QColor(pal["dark"]["text"]) if self.is_dark_mode else QColor(pal["light"]["text"])
        half_tick = QColor(pal["dark"]["sub_text"]) if self.is_dark_mode else QColor(pal["light"]["sub_text"])
        
        top_bg = QGraphicsRectItem(0, -thick, px_width, thick); top_bg.setBrush(ruler_color); top_bg.setPen(QPen(Qt.PenStyle.NoPen)); self.scene.addItem(top_bg); self.ruler_items.append(top_bg)
        left_bg = QGraphicsRectItem(-thick, 0, thick, px_height); left_bg.setBrush(ruler_color); left_bg.setPen(QPen(Qt.PenStyle.NoPen)); self.scene.addItem(left_bg); self.ruler_items.append(left_bg)
        font = QFont("Arial", max(8, int(round(11 * r_mult))), QFont.Weight.Bold)
        tick_pen = QPen(tick_color, 1.5); tick_pen.setCosmetic(True)
        half_tick_pen = QPen(half_tick, 1.0); half_tick_pen.setCosmetic(True)
        
        for i in range(int(paper_w_mm / 10) + 1):
            x = i * cm_px
            tick = self.scene.addLine(x, -t_maj, x, 0, tick_pen); self.ruler_items.append(tick)
            if i > 0:
                txt = self.scene.addText(str(i), font); txt.setDefaultTextColor(tick_color); txt.setPos(x - int(round(8 * r_mult)), -int(round(42 * r_mult))); self.ruler_items.append(txt)
            half_x = x + (cm_px / 2)
            if half_x < px_width: htick = self.scene.addLine(half_x, -t_min, half_x, 0, half_tick_pen); self.ruler_items.append(htick)

        for i in range(int(paper_h_mm / 10) + 1):
            y = i * cm_px
            tick = self.scene.addLine(-t_maj, y, 0, y, tick_pen); self.ruler_items.append(tick)
            if i > 0:
                txt = self.scene.addText(str(i), font); txt.setDefaultTextColor(tick_color); txt.setPos(-int(round(40 * r_mult)), y - int(round(12 * r_mult))); self.ruler_items.append(txt)
            half_y = y + (cm_px / 2)
            if half_y < px_height: htick = self.scene.addLine(-t_min, half_y, 0, half_y, half_tick_pen); self.ruler_items.append(htick)

    def draw_corner_crop_marks(self, x, y, w, h, occupied=True):
        """Draw subtle neutral dark-grey corner crop marks strictly clipped inside paper bounds at every zoom level."""
        gap = int(round(1.5 * self.PPM)); length = int(round(4.0 * self.PPM))
        pen = QPen(QColor("#334155"), 1.0)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        max_w = max(1, int(getattr(self, 'paper_px_width', x + w)))
        max_h = max(1, int(getattr(self, 'paper_px_height', y + h)))
        segments = [
            (x - gap - length, y, x - gap, y),
            (x, y - gap - length, x, y - gap),
            (x + w + gap, y, x + w + gap + length, y),
            (x + w, y - gap - length, x + w, y - gap),
            (x - gap - length, y + h, x - gap, y + h),
            (x, y + h + gap, x, y + h + gap + length),
            (x + w + gap, y + h, x + w + gap + length, y + h),
            (x + w, y + h + gap, x + w, y + h + gap + length),
        ]
        target_list = self.crop_mark_items if occupied else self.guide_crop_mark_items
        for x1, y1, x2, y2 in segments:
            if y1 == y2:
                if y1 < 0 or y1 > max_h: continue
                cx1, cx2 = max(0, min(x1, x2)), min(max_w, max(x1, x2))
                if cx2 - cx1 >= 2:
                    ln = self.scene.addLine(cx1, y1, cx2, y2, pen)
                    ln.setZValue(15)
                    ln.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                    target_list.append(ln)
            else:
                if x1 < 0 or x1 > max_w: continue
                cy1, cy2 = max(0, min(y1, y2)), min(max_h, max(y1, y2))
                if cy2 - cy1 >= 2:
                    ln = self.scene.addLine(x1, cy1, x2, cy2, pen)
                    ln.setZValue(15)
                    ln.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                    target_list.append(ln)

    def update_canvas(self, reset_zoom=False):
        if not getattr(self, 'ui_initialized', False): return
        if not hasattr(self, 'combo_dpi'): return 
            
        if hasattr(self, 'view'):
            self.view.cancel_interaction()
        self._render_generation += 1
        current_gen = self._render_generation
        self._inflight_render_slots.clear()
        self.render_thread_pool.clear()
            
        old_pixmaps = {}
        for idx, item in self.canvas_pixmap_items.items():
            if item.pixmap() and not item.pixmap().isNull(): old_pixmaps[idx] = item.pixmap()

        self.scene.clear(); self.ruler_items.clear()
        self.cell_border_items.clear(); self.guide_border_items.clear()
        self.crop_mark_items.clear(); self.guide_crop_mark_items.clear()
        self.canvas_pixmap_items.clear(); self.highlight_item = None; self.highlight_items = []
        
        selected_dpi = self.get_selected_dpi()
        self.DPI = min(selected_dpi, CONFIG["MAX_LIVE_DPI"])
        self.canvas_dpi = self.DPI
        
        plan = self.build_sheet_plan()
        total_pages = max(1, len(plan))
        if self.current_page >= total_pages:
            self.current_page = max(0, total_pages - 1)
        page_to_draw = self.current_page

        active_sheet = plan[page_to_draw]
        sheet_kind = active_sheet["kind"]
        sheet_indices = active_sheet["indices"]

        grid = self.compute_sheet_grid(dpi=self.DPI, sheet_kind=sheet_kind)
        self.PPM = grid["ppm"]
        paper_w_mm, paper_h_mm = grid["paper_w_mm"], grid["paper_h_mm"]
        px_width, px_height = grid["px_width"], grid["px_height"]
        self.paper_px_width = px_width; self.paper_px_height = px_height
        slots = grid["slots"]

        type_tag = "Doc" if sheet_kind == "doc" else "Photo"
        self._last_page_info_meta = (page_to_draw + 1, total_pages, type_tag)
        self._refresh_page_info_label()
        self.btn_prev_page.setEnabled(page_to_draw > 0)
        self.btn_next_page.setEnabled(page_to_draw < total_pages - 1)

        pad = CONFIG["CANVAS_PADDING"]
        self.scene.setSceneRect(-pad, -pad, px_width + (pad * 2), px_height + (pad * 2))
        
        pal = self._get_active_palette()
        self.dimmed_paper_color = QColor(CONFIG.get("DARK_PAPER_TINT", "#CBD5E1")) if self.is_dark_mode else QColor(CONFIG.get("LIGHT_PAPER_TINT", "#FFFFFF"))
        self.paper_shadow_item = QGraphicsRectItem(8, 10, px_width, px_height)
        self.paper_shadow_item.setBrush(QColor(15, 23, 42, 48 if not self.is_dark_mode else 75))
        self.paper_shadow_item.setPen(QPen(Qt.PenStyle.NoPen))
        self.scene.addItem(self.paper_shadow_item)
        self.paper_item = QGraphicsRectItem(0, 0, px_width, px_height)
        self.paper_item.setBrush(self.dimmed_paper_color)
        paper_pen = QPen(QColor("#64748B") if self.is_dark_mode else QColor("#94A3B8"), 1.0)
        paper_pen.setCosmetic(True)
        self.paper_item.setPen(paper_pen)
        self.scene.addItem(self.paper_item)
        self.draw_rulers(px_width, px_height, paper_w_mm, paper_h_mm, int(round(10 * self.PPM)))

        # Neutral dark-grey guide borders independent of theme accent palettes
        dash_col = QColor("#475569") if self.is_dark_mode else QColor("#525B66")
        dash_pen = QPen(dash_col, 1.0, Qt.PenStyle.CustomDashLine)
        dash_pen.setDashPattern([4.0, 4.0])
        dash_pen.setCosmetic(True)
        dash_pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        selected_set = set(self.get_effective_selected_indices())
        highlight_color = QColor(pal['dark']['highlight'] if self.is_dark_mode else pal['light']['highlight'])
        
        for local_slot, (draw_x, draw_y, img_w_px, img_h_px) in enumerate(slots):
            if local_slot < len(sheet_indices):
                global_idx = sheet_indices[local_slot]
                img_data = self.selected_images_for_print[global_idx]
                item_is_doc = is_doc_file(img_data['path'])

                cell = QGraphicsRectItem(draw_x, draw_y, img_w_px, img_h_px)
                cell.setPen(dash_pen); cell.setBrush(QBrush(Qt.BrushStyle.NoBrush))
                cell.setZValue(10)
                cell.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                self.scene.addItem(cell)
                # Photo cut guides (Print Cell Borders / Crop Marks) apply ONLY to photo items, never documents/texts
                if item_is_doc:
                    self.guide_border_items.append(cell)
                else:
                    self.cell_border_items.append(cell)
                    if not self.check_borderless.isChecked():
                        self.draw_corner_crop_marks(draw_x, draw_y, img_w_px, img_h_px, occupied=True)

                rp = self._build_item_render_params(img_data, img_w_px, img_h_px, for_output=False)
                cache_key = rp["cache_key"]

                if cache_key in self.pixmap_cache:
                    self.pixmap_cache.move_to_end(cache_key)
                    cached_pix = self.pixmap_cache[cache_key]
                    self._store_preview_thumb_pixmap(global_idx, cached_pix)
                    item = self.scene.addPixmap(cached_pix)
                else:
                    if global_idx in old_pixmaps:
                        old_pix = old_pixmaps[global_idx]
                        if old_pix.width() != img_w_px or old_pix.height() != img_h_px:
                            old_pix = old_pix.scaled(img_w_px, img_h_px, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
                        item = self.scene.addPixmap(old_pix)
                    else:
                        placeholder = QPixmap(img_w_px, img_h_px)
                        placeholder.fill(QColor(0, 0, 0, 0))
                        item = self.scene.addPixmap(placeholder)

                    # Deduplicate identical in-flight renders (e.g. 50 pasted copies of same photo decode ONCE and fan out!)
                    inflight_k = (current_gen, cache_key)
                    if inflight_k in self._inflight_render_slots:
                        self._inflight_render_slots[inflight_k].append(global_idx)
                    else:
                        self._inflight_render_slots[inflight_k] = [global_idx]
                        worker = ImageRenderWorker(
                            current_gen, global_idx, dict(img_data), img_w_px, img_h_px,
                            rp["item_fit_mode"], rp["sharp_mode"], rp["soft_proof_active"], rp["active_icc_path"],
                            rp["render_intent_text"], rp["color_mode_str"], rp["is_matte_simulation"],
                            min(self.DPI, rp["doc_render_dpi"]), rp["doc_color_mode"], rp["txt_font"], rp["txt_size"], cache_key
                        )
                        worker.signals.finished.connect(self.on_async_render_finished)
                        worker.signals.failed.connect(self.on_async_render_failed)
                        self.render_thread_pool.start(worker)

                item.setShapeMode(QGraphicsPixmapItem.ShapeMode.BoundingRectShape)
                item.setPos(draw_x, draw_y); item.setData(0, global_idx); self.canvas_pixmap_items[global_idx] = item
                
                if global_idx in selected_set:
                    hl = QGraphicsRectItem(draw_x, draw_y, img_w_px, img_h_px)
                    width_px = 2.8 if global_idx == self.active_canvas_index else 2.0
                    pen = QPen(highlight_color, width_px); pen.setCosmetic(True); pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin); hl.setPen(pen)
                    hl.setBrush(QBrush(Qt.BrushStyle.NoBrush)); hl.setData(0, global_idx); hl.setZValue(1000)
                    hl.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                    self.scene.addItem(hl)
                    self.highlight_items.append(hl)
                    if global_idx == self.active_canvas_index or self.highlight_item is None:
                        self.highlight_item = hl

            else:
                cell = QGraphicsRectItem(draw_x, draw_y, img_w_px, img_h_px)
                cell.setPen(dash_pen); cell.setBrush(QBrush(Qt.BrushStyle.NoBrush))
                cell.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                self.scene.addItem(cell)
                self.guide_border_items.append(cell)
                if sheet_kind == "photo" and not self.check_borderless.isChecked():
                    self.draw_corner_crop_marks(draw_x, draw_y, img_w_px, img_h_px, occupied=False)
            
        if reset_zoom and not self.view.user_zoomed:
            self.view.fit_canvas()
        self.sync_placed_preview_strip(rebuild_icons=False, plan=plan)


    # ================= SECTION 14: PRINT SPOOLER & EXPORT (PDF / ODT) =================
    def render_sheet_direct_to_painter(self, target_painter, target_rect, page_idx, target_dpi, for_output=True, color_mode_override=None, landscape_override=None, paper_size_override_mm=None):
        """Low-RAM direct slot-to-QPainter sheet renderer (supports full 1200 DPI without mutating the live canvas or caching giant pixmaps)."""
        plan = self.build_sheet_plan(landscape_override=landscape_override, paper_size_override_mm=paper_size_override_mm)
        p_idx = max(0, min(len(plan) - 1, int(page_idx)))
        sheet = plan[p_idx]
        sheet_kind = sheet["kind"]
        sheet_indices = sheet["indices"]

        grid = self.compute_sheet_grid(
            dpi=target_dpi, sheet_kind=sheet_kind,
            landscape_override=landscape_override, paper_size_override_mm=paper_size_override_mm
        )
        px_width = max(1, grid["px_width"])
        px_height = max(1, grid["px_height"])
        ppm = grid["ppm"]
        slots = grid["slots"]

        dest_rect = target_rect if target_rect is not None else QRectF(0, 0, px_width, px_height)
        target_painter.save()
        try:
            target_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            target_painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            if hasattr(QPainter.RenderHint, 'LosslessImageRendering'):
                target_painter.setRenderHint(QPainter.RenderHint.LosslessImageRendering)

            # Paint crisp pure-white paper base across full target rect
            target_painter.fillRect(dest_rect, QColor("white"))
            sx = dest_rect.width() / float(px_width)
            sy = dest_rect.height() / float(px_height)
            target_painter.translate(dest_rect.left(), dest_rect.top())
            target_painter.scale(sx, sy)

            draw_borders = bool(self.check_print_borders.isChecked())
            draw_crops = bool(self.check_print_crop_marks.isChecked()) and (not self.check_borderless.isChecked())
            dash_pen = QPen(QColor(120, 134, 152), max(1.5, 2.0 * (target_dpi / 300.0)), Qt.PenStyle.DashLine)
            crop_pen = QPen(QColor(0, 0, 0), max(1.0, 1.5 * (target_dpi / 300.0)))

            for local_slot, (draw_x, draw_y, img_w_px, img_h_px) in enumerate(slots):
                if local_slot >= len(sheet_indices):
                    break
                global_idx = sheet_indices[local_slot]
                if not (0 <= global_idx < len(self.selected_images_for_print)):
                    continue
                img_data = self.selected_images_for_print[global_idx]
                item_is_doc = is_doc_file(img_data['path'])
                rp = self._build_item_render_params(
                    img_data, img_w_px, img_h_px, for_output=for_output, color_mode_override=color_mode_override
                )
                doc_render_dpi = rp["doc_render_dpi"]
                if for_output:
                    eff_doc_dpi = min(1200, max(int(target_dpi), doc_render_dpi))
                    if max(grid["paper_w_mm"], grid["paper_h_mm"]) >= 350:
                        eff_doc_dpi = min(eff_doc_dpi, 600)
                else:
                    eff_doc_dpi = min(300, max(int(target_dpi), min(doc_render_dpi, 300)))
                try:
                    qim = process_image_pipeline(
                        img_data, img_w_px, img_h_px, rp["item_fit_mode"], rp["sharp_mode"], rp["soft_proof_active"],
                        rp["active_icc_path"], rp["render_intent_text"], rp["color_mode_str"], rp["is_matte_simulation"],
                        render_dpi=eff_doc_dpi, doc_color_mode=rp["doc_color_mode"], txt_font=rp["txt_font"],
                        txt_size=rp["txt_size"], for_output=for_output
                    )
                    target_painter.drawImage(QRectF(draw_x, draw_y, img_w_px, img_h_px), qim)
                    del qim
                except Exception as e:
                    log_event(f"Direct output slot render error: {e}")
                    continue

                if not item_is_doc:
                    if draw_borders:
                        target_painter.setPen(dash_pen)
                        target_painter.setBrush(Qt.BrushStyle.NoBrush)
                        target_painter.drawRect(QRectF(draw_x, draw_y, img_w_px, img_h_px))
                    if draw_crops:
                        gap = 1.5 * ppm
                        length = 4.0 * ppm
                        target_painter.setPen(crop_pen)
                        segs = (
                            (draw_x - gap - length, draw_y, draw_x - gap, draw_y),
                            (draw_x, draw_y - gap - length, draw_x, draw_y - gap),
                            (draw_x + img_w_px + gap, draw_y, draw_x + img_w_px + gap + length, draw_y),
                            (draw_x + img_w_px, draw_y - gap - length, draw_x + img_w_px, draw_y - gap),
                            (draw_x - gap - length, draw_y + img_h_px, draw_x - gap, draw_y + img_h_px),
                            (draw_x, draw_y + img_h_px + gap, draw_x, draw_y + img_h_px + gap + length),
                            (draw_x + img_w_px + gap, draw_y + img_h_px, draw_x + img_w_px + gap + length, draw_y + img_h_px),
                            (draw_x + img_w_px, draw_y + img_h_px + gap, draw_x + img_w_px, draw_y + img_h_px + gap + length),
                        )
                        for x1, y1, x2, y2 in segs:
                            if y1 == y2:
                                if 0 <= y1 <= px_height:
                                    cx1, cx2 = max(0.0, min(x1, x2)), min(float(px_width), max(x1, x2))
                                    if cx2 - cx1 >= 1.5:
                                        target_painter.drawLine(QPointF(cx1, y1), QPointF(cx2, y2))
                            else:
                                if 0 <= x1 <= px_width:
                                    cy1, cy2 = max(0.0, min(y1, y2)), min(float(px_height), max(y1, y2))
                                    if cy2 - cy1 >= 1.5:
                                        target_painter.drawLine(QPointF(x1, cy1), QPointF(x2, cy2))
        finally:
            target_painter.restore()
        return px_width, px_height

    def configure_printer_settings(self, printer):
        self.sync_cups_options_from_ui()
        paper_w_mm, paper_h_mm, page_size_id = self.combo_paper.currentData()
        if page_size_id is not None: printer.setPageSize(QPageSize(page_size_id))
        else: printer.setPageSize(QPageSize(QSizeF(paper_w_mm, paper_h_mm), QPageSize.Unit.Millimeter))
        if self.check_paper_landscape.isChecked(): printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        else: printer.setPageOrientation(QPageLayout.Orientation.Portrait)
        printer.setFullPage(True)
        printer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
        printer.setResolution(self.get_selected_dpi())
        
        color_mode_str = self.combo_color.currentData()
        if color_mode_str == "mono": printer.setColorMode(QPrinter.ColorMode.GrayScale)
        else: printer.setColorMode(QPrinter.ColorMode.Color)
        
        duplex_raw = (self.combo_duplex.currentData() or self.combo_duplex.currentText()) if hasattr(self, 'combo_duplex') else ""
        d_low = str(duplex_raw).lower()
        if "notumble" in d_low or "long" in d_low:
            printer.setDuplex(QPrinter.DuplexMode.DuplexLongSide)
        elif "tumble" in d_low or "short" in d_low:
            printer.setDuplex(QPrinter.DuplexMode.DuplexShortSide)
        else:
            printer.setDuplex(QPrinter.DuplexMode.DuplexNone)
            
        tray_raw = (self.combo_tray.currentData() or self.combo_tray.currentText()) if hasattr(self, 'combo_tray') else ""
        tray_opt = str(tray_raw).lower()
        if "manual" in tray_opt:
            printer.setPaperSource(QPrinter.PaperSource.Manual)
        elif "auto" in tray_opt:
            printer.setPaperSource(QPrinter.PaperSource.Auto)
        elif "upper" in tray_opt or "main" in tray_opt:
            printer.setPaperSource(QPrinter.PaperSource.Upper)
        elif "lower" in tray_opt:
            printer.setPaperSource(QPrinter.PaperSource.Lower)

    def _validate_placed_files(self):
        missing = sorted({os.path.basename(it['path']) for it in self.selected_images_for_print if not os.path.isfile(it['path'])})
        if missing:
            QMessageBox.warning(
                self, "Missing Source Files",
                "The following files could not be found on disk (moved, deleted, or drive unmounted):\n\n• " + "\n• ".join(missing[:12])
            )
            return False
        return True

    def _get_default_export_dir(self):
        saved = self.settings.value("last_export_dir", "")
        if saved and os.path.isdir(saved):
            return saved
        for cand in (os.path.expanduser("~/Documents"), os.path.expanduser("~/Desktop"), os.path.expanduser("~")):
            if os.path.isdir(cand):
                return cand
        return os.path.expanduser("~")

    @staticmethod
    def match_cups_pagesize(paper_label, choices, borderless=False):
        """Boundary-aware paper size matcher across IPP Everywhere, Canon .bl, HP .FB, Epson T-prefix, Brother _B, and Gutenprint."""
        if not choices:
            return None
        pl = (paper_label or "").split()[0].lower()
        aliases = [pl]
        if pl == "a4":
            aliases.extend(["iso_a4", "210x297", "w595h842"])
        elif pl == "a3":
            aliases.extend(["iso_a3", "297x420", "w842h1191"])
        elif pl == "a5":
            aliases.extend(["iso_a5", "148x210", "w420h595"])
        elif pl == "b5":
            aliases.extend(["iso_b5", "jis_b5", "176x250", "w499h709"])
        elif pl == "letter":
            aliases.extend(["na_letter"])
        elif pl == "legal":
            aliases.extend(["na_legal"])
        elif pl == "4x6":
            aliases.extend(["4r", "kg", "100x150", "4x6in", "na_index-4x6", "oe_4x6", "w288h432"])
        elif pl == "5x7":
            aliases.extend(["2l", "5x7in", "na_5x7", "oe_5x7", "w360h504"])
        elif pl == "8x10":
            aliases.extend(["8x10in", "na_govt-letter", "oe_8x10", "w576h720"])

        def _is_borderless_tok(tl):
            return (
                any(k in tl for k in ("borderless", ".fb", "fullbleed", "bleed", ".bl")) or
                tl.endswith("_b") or
                (tl.startswith("t") and any(tl == f"t{a}" for a in aliases))
            )

        def _matches_size(tok):
            tl = tok.lower()
            if tl in aliases:
                return True
            if pl != "8x10" and ("govt-letter" in tl or "govtletter" in tl):
                return False
            if any(bad in tl for bad in ("extra", "envelope", "env", "transverse", "plus", "small", "super")):
                return False
            if tl.startswith("t") and any(tl == f"t{a}" for a in aliases):
                return True
            parts = [p for p in re.split(r'[._\-/]+', tl) if p]
            for a in aliases:
                if a in parts or tl.startswith(f"{a}_") or tl.startswith(f"{a}."):
                    return True
                if "_" in a or "-" in a:
                    if tl == a or tl.startswith(f"{a}_") or tl.startswith(f"{a}."):
                        return True
            return False

        if borderless:
            bl = next((c for c in choices if _matches_size(c) and _is_borderless_tok(c.lower())), None)
            if bl:
                return bl
        exact = next((c for c in choices if c.lower() in aliases), None)
        if exact:
            return exact
        non_bl = next((c for c in choices if _matches_size(c) and not _is_borderless_tok(c.lower())), None)
        if non_bl:
            return non_bl
        return next((c for c in choices if _matches_size(c)), None)

    def _resolve_cups_media_option(self):
        return self.match_cups_pagesize(
            self.combo_paper.currentText(),
            getattr(self, 'cups_page_sizes', []),
            borderless=self.check_borderless.isChecked()
        )

    def show_print_preview(self):
        log_event("Opening In-Window Multi-Page Print Preview...")
        if self.selected_images_for_print and not self._validate_placed_files():
            return
        if hasattr(self, 'view'):
            self.view.cancel_interaction()
        printer_info = self.combo_target_printer.currentData()
        printer_name = printer_info.printerName() if printer_info else self.combo_target_printer.currentText()
        self.ensure_ppd_loaded_sync()
        self.main_stack.setCurrentIndex(1)
        self.setWindowTitle(f"Linux Print Studio — Print Preview ({printer_name})")
        self.preview_page.apply_responsive_metrics(CONFIG["UI_FONT_SIZE"], CONFIG["UI_SCALE"], max(600, self.width()))
        self.preview_page.build_preview()

    def close_print_preview(self):
        if hasattr(self, 'main_stack') and self.main_stack.currentIndex() == 1:
            self.main_stack.setCurrentIndex(0)
            self.preview_page.clear_preview_cache()
            self.setWindowTitle("Linux Print Studio")
            self.update_canvas(reset_zoom=False)
            log_event("Returned to Studio Workspace.")

    def _get_page_range_to_render(self, printer, total_pages, current_sheet_override=None, custom_pages=None):
        if custom_pages is not None:
            valid = sorted({p for p in custom_pages if 0 <= p < total_pages})
            if valid:
                return valid
        pr = printer.printRange()
        if pr == QPrinter.PrintRange.PageRange:
            start_p = max(0, printer.fromPage() - 1)
            end_p = min(total_pages - 1, printer.toPage() - 1)
            if start_p <= end_p:
                return list(range(start_p, end_p + 1))
        elif pr == QPrinter.PrintRange.CurrentPage:
            src_page = self.current_page if current_sheet_override is None else current_sheet_override
            curr = min(total_pages - 1, max(0, src_page))
            return [curr]
        return list(range(total_pages))

    def _render_pages_to_pdf_file(self, out_pdf, pages, target_dpi, override_printer=None, atomic=True):
        dest_dir = os.path.dirname(os.path.abspath(out_pdf)) or "."
        tmp_pdf = out_pdf
        if atomic:
            try:
                fd, tmp_pdf = tempfile.mkstemp(prefix=".lps_pdf_", suffix=".tmp", dir=dest_dir)
                os.close(fd)
            except OSError:
                tmp_pdf = out_pdf
                atomic = False

        pdf_printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        pdf_printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        pdf_printer.setOutputFileName(tmp_pdf)
        self.configure_printer_settings(pdf_printer)

        color_override = None
        land_override = None
        paper_override_mm = None
        if override_printer is not None:
            try:
                layout = override_printer.pageLayout()
                pdf_printer.setPageLayout(layout)
                pdf_printer.setFullPage(True)
                pdf_printer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
                land_override = (layout.orientation() == QPageLayout.Orientation.Landscape)
                sz_mm = layout.pageSize().size(QPageSize.Unit.Millimeter)
                if sz_mm.width() > 10 and sz_mm.height() > 10:
                    paper_override_mm = (sz_mm.width(), sz_mm.height())
            except Exception:
                pass
            if override_printer.colorMode() == QPrinter.ColorMode.GrayScale:
                pdf_printer.setColorMode(QPrinter.ColorMode.GrayScale)
                color_override = "mono"
            elif self.combo_color.currentData() == "mono":
                pdf_printer.setColorMode(QPrinter.ColorMode.Color)
                color_override = "rgb"

        pdf_printer.setResolution(target_dpi)
        pdf_painter = QPainter()
        if not pdf_painter.begin(pdf_printer):
            if atomic and os.path.exists(tmp_pdf):
                try: os.remove(tmp_pdf)
                except OSError: pass
            return False
        ok = False
        try:
            target_rect = QRectF(pdf_printer.paperRect(QPrinter.Unit.DevicePixel))
            for idx, p in enumerate(pages):
                if idx > 0: pdf_printer.newPage()
                self.render_sheet_direct_to_painter(
                    pdf_painter, target_rect, p, target_dpi, for_output=True,
                    color_mode_override=color_override, landscape_override=land_override, paper_size_override_mm=paper_override_mm
                )
            ok = True
        except Exception as e:
            log_event(f"PDF page render failed: {e}")
            ok = False
        finally:
            pdf_painter.end()

        if ok and os.path.isfile(tmp_pdf) and os.path.getsize(tmp_pdf) > 0:
            if atomic and tmp_pdf != out_pdf:
                try:
                    _fsync_file_safe(tmp_pdf)
                    os.replace(tmp_pdf, out_pdf)
                except OSError as e:
                    log_event(f"Atomic PDF commit failed: {e}")
                    try: os.remove(tmp_pdf)
                    except OSError: pass
                    return False
            return True
        if atomic and os.path.exists(tmp_pdf):
            try: os.remove(tmp_pdf)
            except OSError: pass
        return False

    def _resolve_driver_duplex_value(self, duplex_mode):
        if not self.cups_supported.get("duplex") or "duplex" not in getattr(self, 'cups_ppd_keys', {}):
            return None
        key = self.cups_ppd_keys["duplex"]
        opt = next((o for o in getattr(self, 'cups_all_options', []) if o["key"] == key), None)
        choices = opt["choices"] if opt else []
        if not choices:
            return None
        if duplex_mode == QPrinter.DuplexMode.DuplexLongSide:
            return next((c for c in choices if any(t in c.lower() for t in ("notumble", "long"))), None)
        if duplex_mode == QPrinter.DuplexMode.DuplexShortSide:
            return next((c for c in choices if any(t in c.lower() for t in ("tumble", "short")) and "notumble" not in c.lower()), None)
        return next((c for c in choices if any(t in c.lower() for t in ("none", "off", "one-sided", "simplex", "false"))), choices[0])

    def build_lp_command(self, printer_name, copies, spool_pdf_path, printer=None, from_native_dialog=False):
        """Build exact CUPS `lp` command with all active open-source & proprietary driver options (honoring System Print Dialog overrides)."""
        self.sync_cups_options_from_ui()
        copies = max(1, int(copies))
        cmd = ['lp', '-d', printer_name, '-t', 'Linux Print Studio', '-n', str(copies)]
        if copies > 1:
            use_collate = bool(printer.collateCopies()) if (from_native_dialog and printer is not None) else True
            cmd.extend(['-o', 'collate=true' if use_collate else 'collate=false'])
        media_opt = self._resolve_cups_media_option()
        ps_key = getattr(self, 'cups_pagesize_key', 'PageSize') or 'PageSize'
        if media_opt:
            cmd.extend(['-o', f"{ps_key}={media_opt}"])
        if getattr(self, 'cups_has_print_scaling', False):
            cmd.extend(['-o', 'print-scaling=none'])
        if self.check_borderless.isChecked() and getattr(self, 'cups_has_ipp_margins', False):
            for side in ('top', 'bottom', 'left', 'right'):
                cmd.extend(['-o', f"media-{side}-margin=0"])

        eff_opts = dict(self.cups_options)
        if from_native_dialog and printer is not None:
            if self.cups_supported.get("color") and "color" in getattr(self, 'cups_ppd_keys', {}):
                dlg_cm = "mono" if printer.colorMode() == QPrinter.ColorMode.GrayScale else (
                    "cmyk" if self.combo_color.currentData() == "cmyk" else "rgb"
                )
                cm_val = self._resolve_driver_color_value(dlg_cm)
                if cm_val:
                    eff_opts[self.cups_ppd_keys["color"]] = cm_val
            dup_val = self._resolve_driver_duplex_value(printer.duplex())
            if dup_val:
                eff_opts[self.cups_ppd_keys["duplex"]] = dup_val

        defaults_map = getattr(self, 'cups_option_defaults', {})
        is_gp = bool(getattr(self, 'is_gutenprint_driver', False))
        res_key = getattr(self, 'cups_ppd_keys', {}).get("resolution")
        qual_key = getattr(self, 'cups_ppd_keys', {}).get("quality")
        bl_key = getattr(self, 'cups_ppd_keys', {}).get("borderless")

        # Gutenprint safety: Resolution='None' means Automatic (governed by StpQuality).
        # Passing both a concrete Resolution and StpQuality can violate PPD UIConstraints.
        explicit_gp_res = False
        if is_gp and res_key and res_key in eff_opts:
            rval = str(eff_opts[res_key]).strip()
            if rval.lower() == "none":
                eff_opts.pop(res_key, None)
            elif rval != defaults_map.get(res_key):
                explicit_gp_res = True
        if is_gp and explicit_gp_res and qual_key and qual_key in eff_opts:
            eff_opts.pop(qual_key, None)

        for k, v in eff_opts.items():
            if not v or "Not Supported" in str(v):
                continue
            if media_opt and k.lower() == ps_key.lower():
                continue
            # Only pass non-default options (plus explicit borderless toggle) so untouched defaults never trigger driver UIConstraints
            is_borderless_key = (bl_key is not None and k == bl_key and self.check_borderless.isChecked())
            if (k in defaults_map) and (str(v) == str(defaults_map[k])) and (not is_borderless_key):
                continue
            cmd.extend(['-o', f"{k}={v}"])
        cmd.append(spool_pdf_path)
        return cmd

    def handle_print(self, printer, use_lp_direct=True, current_sheet_override=None, respect_dialog_dpi=False, from_native_dialog=False, custom_pages=None):
        log_event("Rendering pure-white internal canvas to target spooler...")
        self.ensure_ppd_loaded_sync()
        if (respect_dialog_dpi or not use_lp_direct) and printer.outputFormat() != QPrinter.OutputFormat.PdfFormat:
            dlg_dpi = printer.resolution()
            target_dpi = max(150, min(1200, int(dlg_dpi))) if (dlg_dpi and dlg_dpi >= 150) else self.get_selected_dpi()
        else:
            target_dpi = self.get_selected_dpi()
        dlg_land_ov = None
        dlg_paper_ov = None
        if from_native_dialog and printer is not None:
            try:
                lyt = printer.pageLayout()
                dlg_land_ov = (lyt.orientation() == QPageLayout.Orientation.Landscape)
                sz = lyt.pageSize().size(QPageSize.Unit.Millimeter)
                if sz.width() > 10 and sz.height() > 10:
                    dlg_paper_ov = (sz.width(), sz.height())
            except Exception:
                pass
        total_pages = self.get_total_pages(landscape_override=dlg_land_ov, paper_size_override_mm=dlg_paper_ov)
        pages = self._get_page_range_to_render(printer, total_pages, current_sheet_override, custom_pages=custom_pages)

        dlg_override = printer if from_native_dialog else None
        if printer.outputFormat() == QPrinter.OutputFormat.PdfFormat:
            ok = self._render_pages_to_pdf_file(printer.outputFileName(), pages, target_dpi, override_printer=dlg_override, atomic=True)
            if not ok:
                QMessageBox.warning(self, "PDF Export Failed", "Could not write PDF file. Check folder permissions and disk space.")
            return ok

        printer_name = printer.printerName()
        if use_lp_direct and printer_name and printer_name != "No Printers Found" and shutil.which('lp'):
            # Pre-flight CUPS queue status check so disabled/paused queues are surfaced cleanly
            try:
                q_chk = subprocess.run(['lpstat', '-p', printer_name], capture_output=True, text=True, timeout=2, env=_c_locale_env())
                q_low = (q_chk.stdout or "").lower()
                if "disabled" in q_low or "paused" in q_low:
                    ans = QMessageBox.warning(
                        self, "Printer Queue Paused",
                        f"Printer '{printer_name}' is currently paused or disabled in CUPS.\n"
                        "Jobs sent now will stay queued until the printer is resumed.\n\n"
                        "Send print job anyway?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                        QMessageBox.StandardButton.Cancel
                    )
                    if ans != QMessageBox.StandardButton.Yes:
                        return False
            except Exception:
                pass

            fd, tmp_spool_pdf = tempfile.mkstemp(prefix="spool_", suffix=".pdf", dir=DOC_CACHE_DIR)
            os.close(fd)
            try:
                os.chmod(tmp_spool_pdf, 0o600)
            except OSError:
                pass
            try:
                if not self._render_pages_to_pdf_file(tmp_spool_pdf, pages, target_dpi, override_printer=dlg_override, atomic=False):
                    raise RuntimeError("Could not generate print spool PDF.")
                cmd = self.build_lp_command(printer_name, printer.copyCount(), tmp_spool_pdf, printer=printer, from_native_dialog=from_native_dialog)
                log_event(f"CUPS lp flags: {' '.join(cmd[:-1])}")
                lp_res = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=True, env=_c_locale_env())
                job_info = (lp_res.stdout or "").strip()
                if job_info:
                    log_event(f"CUPS spool accepted: {job_info}")
                # Brief post-submit check for immediate driver filter failures (e.g. Gutenprint Filter failed)
                try:
                    post_q = subprocess.run(['lpstat', '-p', printer_name], capture_output=True, text=True, timeout=2, env=_c_locale_env())
                    pq_out = (post_q.stdout or "").strip()
                    if "filter failed" in pq_out.lower() or "stopped" in pq_out.lower():
                        QMessageBox.warning(
                            self, "Printer Driver Error",
                            f"CUPS reported a driver error on '{printer_name}':\n\n{sanitize_text(pq_out)}"
                        )
                        return False
                except Exception:
                    pass
                return True
            except Exception as e:
                log_event(f"CUPS lp direct spool warning, falling back to Qt QPainter: {e}")
            finally:
                if os.path.exists(tmp_spool_pdf):
                    try: os.remove(tmp_spool_pdf)
                    except Exception: pass

        painter = QPainter()
        if painter.begin(printer):
            try:
                target_rect = QRectF(printer.paperRect(QPrinter.Unit.DevicePixel)) if printer.fullPage() else QRectF(printer.pageRect(QPrinter.Unit.DevicePixel))
                qt_color_ov = ("mono" if (from_native_dialog and printer.colorMode() == QPrinter.ColorMode.GrayScale) else None)
                qt_land_ov = ((printer.pageLayout().orientation() == QPageLayout.Orientation.Landscape) if from_native_dialog else None)
                for idx, p in enumerate(pages):
                    if idx > 0: printer.newPage()
                    self.render_sheet_direct_to_painter(
                        painter, target_rect, p, target_dpi, for_output=True,
                        color_mode_override=qt_color_ov, landscape_override=qt_land_ov, paper_size_override_mm=dlg_paper_ov
                    )
                return True
            finally:
                painter.end()

        QMessageBox.warning(self, "Printer Unavailable", f"Could not send print job to '{printer_name or 'selected printer'}'.")
        return False

    def _is_source_file_conflict(self, target_path):
        try:
            target_real = os.path.realpath(os.path.abspath(target_path))
        except OSError:
            return False
        for it in self.selected_images_for_print:
            try:
                if os.path.realpath(os.path.abspath(it['path'])) == target_real:
                    return True
            except OSError:
                pass
        return False

    def export_to_pdf(self):
        if not self.selected_images_for_print:
            QMessageBox.information(self, "Empty Sheet", "Add at least one photo or document to the sheet before exporting.")
            return
        if not self._validate_placed_files():
            return
        default_path = os.path.join(self._get_default_export_dir(), "print_layout.pdf")
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Document as PDF", default_path, "PDF Files (*.pdf)")
        if file_path:
            if not file_path.lower().endswith('.pdf'):
                file_path += '.pdf'
            if self._is_source_file_conflict(file_path):
                QMessageBox.warning(self, "Protected Source File", "Cannot overwrite a source file currently placed on your sheet. Please choose a different output filename.")
                return
            self.settings.setValue("last_export_dir", os.path.dirname(file_path))
            log_event(f"Initiated PDF Multi-Page Export: {os.path.basename(file_path)}")
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(file_path)
            self.configure_printer_settings(printer)
            total_pages = self.get_total_pages()
            if self.handle_print(printer, use_lp_direct=False):
                QMessageBox.information(self, "Export Complete", f"Successfully exported {total_pages} sheet(s) to PDF:\n{os.path.basename(file_path)}")

    def export_to_odt(self):
        if not self.selected_images_for_print:
            QMessageBox.information(self, "Empty Sheet", "Add at least one photo or document to the sheet before exporting.")
            return
        if not self._validate_placed_files():
            return
        default_path = os.path.join(self._get_default_export_dir(), "print_layout.odt")
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Document as ODT", default_path, "ODT Files (*.odt)")
        if file_path:
            if not file_path.lower().endswith('.odt'):
                file_path += '.odt'
            if self._is_source_file_conflict(file_path):
                QMessageBox.warning(self, "Protected Source File", "Cannot overwrite a source file currently placed on your sheet. Please choose a different output filename.")
                return
            self.settings.setValue("last_export_dir", os.path.dirname(file_path))
            log_event(f"Initiated Multi-Page ODT Export: {os.path.basename(file_path)}")
            total_pages = self.get_total_pages()
            
            paper_w_mm, paper_h_mm, _ = self.combo_paper.currentData()
            if self.check_paper_landscape.isChecked(): paper_w_mm, paper_h_mm = paper_h_mm, paper_w_mm
            odt_dpi_cap = 300 if max(paper_w_mm, paper_h_mm) >= 350 else 600
            target_dpi = min(self.get_selected_dpi(), odt_dpi_cap)

            tmp_paths = []
            tmp_odt_path = None
            try:
                content_frames = []
                manifest_entries = []
                plan = self.build_sheet_plan()
                for p in range(total_pages):
                    grid = self.compute_sheet_grid(dpi=target_dpi, sheet_kind=plan[min(p, len(plan) - 1)]["kind"])
                    w_px, h_px = max(10, grid["px_width"]), max(10, grid["px_height"])
                    tmp_img_path = os.path.join(DOC_CACHE_DIR, f"odt_export_{os.getpid()}_p{p}.png")
                    tmp_paths.append(tmp_img_path)
                    image = QImage(w_px, h_px, QImage.Format.Format_ARGB32)
                    image.fill(Qt.GlobalColor.white)
                    painter = QPainter(image)
                    try:
                        self.render_sheet_direct_to_painter(painter, QRectF(0, 0, w_px, h_px), p, target_dpi, for_output=True)
                    finally:
                        painter.end()
                    if not image.save(tmp_img_path, "PNG"):
                        raise IOError(f"Failed to encode temporary PNG for sheet {p + 1}.")
                    del image
                    
                    rel_img_path = f"Pictures/layout_p{p}.png"
                    p_style = "PFirst" if p == 0 else "PPage"
                    content_frames.append(f'<text:p text:style-name="{p_style}"><draw:frame draw:name="LayoutImage_P{p}" text:anchor-type="as-char" svg:width="{paper_w_mm}mm" svg:height="{paper_h_mm}mm"><draw:image xlink:href="{rel_img_path}" xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/></draw:frame></text:p>')
                    manifest_entries.append(f'  <manifest:file-entry manifest:full-path="{rel_img_path}" manifest:media-type="image/png"/>')

                orient_str = "landscape" if paper_w_mm > paper_h_mm else "portrait"
                styles_xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<office:document-styles '
                    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
                    'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
                    'office:version="1.2">'
                    '<office:automatic-styles>'
                    '<style:page-layout style:name="pm1">'
                    f'<style:page-layout-properties fo:page-width="{paper_w_mm}mm" fo:page-height="{paper_h_mm}mm" '
                    f'style:print-orientation="{orient_str}" '
                    'fo:margin-top="0mm" fo:margin-bottom="0mm" fo:margin-left="0mm" fo:margin-right="0mm"/>'
                    '</style:page-layout>'
                    '</office:automatic-styles>'
                    '<office:master-styles>'
                    '<style:master-page style:name="Standard" style:page-layout-name="pm1"/>'
                    '</office:master-styles>'
                    '</office:document-styles>'
                )
                content_xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<office:document-content '
                    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
                    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
                    'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
                    'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatibility:1.0" '
                    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
                    'xmlns:xlink="http://www.w3.org/1999/xlink" '
                    'office:version="1.2">'
                    '<office:automatic-styles>'
                    '<style:style style:name="PPage" style:family="paragraph" style:master-page-name="Standard">'
                    '<style:paragraph-properties fo:margin-top="0mm" fo:margin-bottom="0mm" fo:break-before="page"/>'
                    '</style:style>'
                    '<style:style style:name="PFirst" style:family="paragraph" style:master-page-name="Standard">'
                    '<style:paragraph-properties fo:margin-top="0mm" fo:margin-bottom="0mm"/>'
                    '</style:style>'
                    '</office:automatic-styles>'
                    f'<office:body><office:text>{"".join(content_frames)}</office:text></office:body>'
                    '</office:document-content>'
                )
                manifest_xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
                    '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text"/>'
                    '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                    '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
                    f'{"".join(manifest_entries)}'
                    '</manifest:manifest>'
                )

                dest_dir = os.path.dirname(os.path.abspath(file_path)) or "."
                fd, tmp_odt_path = tempfile.mkstemp(prefix=".lps_odt_", suffix=".tmp", dir=dest_dir)
                os.close(fd)
                with zipfile.ZipFile(tmp_odt_path, 'w', zipfile.ZIP_DEFLATED) as odt:
                    odt.writestr("mimetype", "application/vnd.oasis.opendocument.text", compress_type=zipfile.ZIP_STORED)
                    odt.writestr("content.xml", content_xml)
                    odt.writestr("styles.xml", styles_xml)
                    odt.writestr("META-INF/manifest.xml", manifest_xml)
                    for p, pth in enumerate(tmp_paths):
                        odt.write(pth, f"Pictures/layout_p{p}.png")
                _fsync_file_safe(tmp_odt_path)
                os.replace(tmp_odt_path, file_path)
                tmp_odt_path = None
                
                log_event("ODT Export Complete.")
                QMessageBox.information(self, "Export Complete", f"Successfully exported {total_pages} sheet(s) to ODT:\n{os.path.basename(file_path)}")
            except Exception as e:
                QMessageBox.warning(self, "ODT Export Failed", f"Could not export ODT file:\n{sanitize_text(e)}")
            finally:
                if tmp_odt_path and os.path.exists(tmp_odt_path):
                    try: os.remove(tmp_odt_path)
                    except OSError: pass
                for pth in tmp_paths:
                    if os.path.exists(pth):
                        try: os.remove(pth)
                        except Exception: pass


# ================= SECTION 15: APPLICATION ENTRY POINT =================
if __name__ == '__main__':
    if hasattr(QApplication, 'setHighDpiScaleFactorRoundingPolicy'):
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    if HAS_OPENGL_WIDGET and hasattr(Qt.ApplicationAttribute, 'AA_ShareOpenGLContexts'):
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication(sys.argv)
    app.setDesktopFileName("linux-print-studio")
    gpu_info = detect_gpu_acceleration()
    log_event(f"Display backend initialized: {gpu_info['backend']} ({gpu_info['vendor']})")
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for icon_name in ("app_icon.png", "icon.png", "logo.png"):
        icon_path = os.path.join(base_dir, icon_name)
        if os.path.exists(icon_path):
            app.setWindowIcon(QIcon(icon_path))
            break
            
    window = PhotoPrintApp()
    if not app.windowIcon().isNull(): window.setWindowIcon(app.windowIcon())
    sys.exit(app.exec())
