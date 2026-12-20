"""The look of Python Canvas: colours, fonts and the Qt style sheet.

Every colour comes from the dark "Canvas" design in ``docs/design``. Widgets
should take colours from here instead of writing hex codes of their own, so
the whole app stays consistent.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette

UI_FAMILY = "Poppins"
CODE_FAMILY = "DejaVu Sans Mono"


class Colors:
    """Named colours from the design."""

    # Background and surfaces
    CANVAS = "#0E0D15"
    CANVAS_DOT = QColor(190, 180, 255, 26)
    GLOW_VIOLET = QColor(122, 111, 240, 51)
    GLOW_CORAL = QColor(255, 110, 90, 33)
    CARD = "#17161F"
    CARD_EDGE = QColor(255, 255, 255, 15)
    SURFACE = "#201F2B"
    SURFACE_LOW = "#1D1C27"
    WELL = "#100F17"

    # Text
    TEXT = "#ECEAF6"
    TEXT_STRONG = "#F1EFFA"
    TEXT_SOFT = "#C9C5E0"
    TEXT_MUTED = "#8A86A6"
    TEXT_FAINT = "#6F6B8A"
    TEXT_GHOST = "#5F5B78"
    CODE_TEXT = "#E6E3F3"
    OUTPUT_TEXT = "#D9D6E8"

    # Accents
    VIOLET = "#8B80FF"
    VIOLET_SOFT = "#A99BFF"
    VIOLET_DEEP = "#7A6FF0"
    VIOLET_BRIGHT = "#9A8FFF"
    LAVENDER = "#B66CF5"
    SELECTED_FILE_BG = QColor(122, 111, 240, 43)
    SELECTED_FILE_TEXT = "#D6D0FF"
    ORANGE = "#FF8A5B"
    PINK = "#FF5F7E"
    CORAL = "#FF7A93"
    CORAL_SOFT = "#FF9C7A"
    PEACH = "#FF9466"
    ROSE = "#FF8FA3"
    GREEN = "#3CC98F"
    SKY = "#6CC4FF"
    TEAL = "#4FD1C5"

    # Editor
    LINE_NUMBER = "#45425C"
    LINE_NUMBER_CURRENT = "#6F6B8A"
    ERROR_LINE_NUMBER = "#FF7A93"
    ERROR_UNDERLINE = "#FF6F8A"
    CURRENT_LINE = QColor(255, 255, 255, 7)
    SELECTION = QColor(122, 111, 240, 72)

    # Error explanation bubble
    BUBBLE_TITLE = "#FFE7DF"
    BUBBLE_TEXT = "#CFC3CC"
    BUBBLE_EDGE = QColor(255, 120, 110, 46)
    BUBBLE_POINTER = "#382427"
    INLINE_CODE_TEXT = "#FF9FB0"
    INLINE_CODE_BG = QColor(255, 255, 255, 18)
    BUBBLE_FOOT = "#8F7F8E"
    BUBBLE_FOOT_CODE = "#A897A6"
    BUBBLE_ALT = "#9D8C9A"


class Syntax:
    """Colours for Python code, matching the design's code samples."""

    COMMENT = "#5D5A78"
    KEYWORD = "#A99BFF"
    BUILTIN = "#6CC4FF"
    STRING = "#FF9C7A"
    STRING_BRACE = "#A99BFF"
    NUMBER = "#4FD1C5"
    OPERATOR = "#8A86A6"
    NAME = "#E6E3F3"
    DEFINITION = "#6CC4FF"
    DECORATOR = "#A99BFF"
    SELF = "#C9C5E0"


class Sizes:
    """Spacing, corner radii and font sizes in logical pixels."""

    CARD_RADIUS = 24
    CARD_GAP = 18
    WINDOW_MARGIN = 22
    HEADER_HEIGHT = 60
    FILES_WIDTH = 216
    OUTPUT_WIDTH = 452

    CODE_FONT = 15
    CODE_LINE = 27
    OUTPUT_FONT = 14
    OUTPUT_LINE = 25


def ui_font(pixel_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """A Poppins font at *pixel_size* logical pixels."""
    font = QFont(UI_FAMILY)
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def code_font(pixel_size: int = Sizes.CODE_FONT) -> QFont:
    """The monospace font used for code and program output."""
    font = QFont(CODE_FAMILY)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFixedPitch(True)
    font.setPixelSize(pixel_size)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def color(value: str | QColor) -> QColor:
    """Turn a colour from :class:`Colors` into a ``QColor``."""
    return QColor(value)


def rgba(value: QColor) -> str:
    """Write a ``QColor`` the way Qt style sheets expect."""
    return f"rgba({value.red()}, {value.green()}, {value.blue()}, {value.alpha()})"


def palette() -> QPalette:
    """A dark palette so that standard Qt widgets fit the design too."""
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: Colors.CANVAS,
        QPalette.ColorRole.WindowText: Colors.TEXT,
        QPalette.ColorRole.Base: Colors.WELL,
        QPalette.ColorRole.AlternateBase: Colors.SURFACE_LOW,
        QPalette.ColorRole.Text: Colors.TEXT,
        QPalette.ColorRole.Button: Colors.SURFACE,
        QPalette.ColorRole.ButtonText: Colors.TEXT,
        QPalette.ColorRole.BrightText: "#FFFFFF",
        QPalette.ColorRole.ToolTipBase: Colors.SURFACE,
        QPalette.ColorRole.ToolTipText: Colors.TEXT,
        QPalette.ColorRole.PlaceholderText: Colors.TEXT_FAINT,
        QPalette.ColorRole.Link: Colors.VIOLET_SOFT,
        QPalette.ColorRole.Highlight: Colors.VIOLET_DEEP,
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
    }
    for role, value in roles.items():
        pal.setColor(role, QColor(value))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(Colors.TEXT_GHOST))
    return pal


def stylesheet() -> str:
    """The application-wide Qt style sheet."""
    c = Colors
    return f"""
    QWidget {{
        color: {c.TEXT};
    }}
    QToolTip {{
        color: {c.TEXT};
        background-color: {c.SURFACE};
        border: 1px solid {rgba(c.CARD_EDGE)};
        border-radius: 8px;
        padding: 6px 9px;
        font-size: 12px;
    }}

    /* Cards */
    QFrame#card {{
        background-color: {c.CARD};
        border: 1px solid {rgba(c.CARD_EDGE)};
        border-radius: {Sizes.CARD_RADIUS}px;
    }}

    /* Menus */
    QMenu {{
        background-color: {c.SURFACE};
        border: 1px solid rgba(255, 255, 255, 20);
        border-radius: 12px;
        padding: 6px;
        font-size: 13px;
    }}
    QMenu::item {{
        color: {c.TEXT_SOFT};
        padding: 7px 26px 7px 12px;
        border-radius: 8px;
    }}
    QMenu::item:selected {{
        background-color: {rgba(c.SELECTED_FILE_BG)};
        color: {c.SELECTED_FILE_TEXT};
    }}
    QMenu::item:disabled {{
        color: {c.TEXT_GHOST};
    }}
    QMenu::separator {{
        height: 1px;
        background: rgba(255, 255, 255, 18);
        margin: 5px 8px;
    }}

    /* Scroll bars: thin and quiet */
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 4px 2px 4px 0;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 0 4px 2px 4px;
    }}
    QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
        background: rgba(255, 255, 255, 22);
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical {{ min-height: 28px; }}
    QScrollBar::handle:horizontal {{ min-width: 28px; }}
    QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{
        background: rgba(255, 255, 255, 40);
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0; height: 0; border: none; background: none;
    }}
    QScrollBar::add-page, QScrollBar::sub-page {{
        background: none;
    }}

    /* Text inputs */
    QLineEdit {{
        background-color: {c.WELL};
        color: {c.TEXT};
        border: 1px solid rgba(255, 255, 255, 18);
        border-radius: 12px;
        padding: 8px 12px;
        font-size: 14px;
        selection-background-color: {c.VIOLET_DEEP};
    }}
    QLineEdit:focus {{
        border: 1px solid {c.VIOLET_DEEP};
    }}
    QLineEdit:disabled {{
        color: {c.TEXT_GHOST};
        border-color: rgba(255, 255, 255, 8);
    }}

    /* Dialogs */
    QDialog {{
        background-color: {c.CARD};
    }}
    QPushButton {{
        background-color: {c.SURFACE};
        color: {c.TEXT_SOFT};
        border: none;
        border-radius: 15px;
        padding: 8px 18px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: #292837;
        color: {c.TEXT};
    }}
    QPushButton:pressed {{
        background-color: #1A1924;
    }}
    QPushButton:disabled {{
        color: {c.TEXT_GHOST};
    }}
    QPushButton[accent="true"] {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c.VIOLET_DEEP}, stop:1 {c.LAVENDER});
        color: #FFFFFF;
    }}
    QPushButton[accent="true"]:hover {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #8A80F5, stop:1 #C07CF7);
    }}
    QPushButton[danger="true"] {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c.ORANGE}, stop:1 {c.PINK});
        color: #FFFFFF;
    }}
    QPushButton[danger="true"]:hover {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FF9A70, stop:1 #FF7390);
    }}
    """
