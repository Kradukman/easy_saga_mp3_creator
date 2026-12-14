"""What a column of a `DataTable` shows and lets the user do, described once per table.

A table is a list of `TableColumn`s over rows of any type (a take, a character, a sound…): each column says how to
read its cell from a row (text, sort value, tooltip, italics, icon, alignment). Two kinds of change, the same in every
table of the app:
- **re-assign**: a value picked from a set (a kind, a voice, an actor…) — the column's `choices`. A click on the cell
  opens the list as a menu, and the row's right-click menu has the same list as a submenu;
- **free text** typed in place (a name, a line's text) — the column's `edit_text`, edited by a double-click or F2.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

Row = Any  # whatever the table lists


@dataclass(frozen=True)
class Choice:
    """One entry of a re-assign list.

    Attributes:
        text: Shown in the menu.
        value: Given to `ColumnChoices.choose` when picked.
        icon: Shown before the text (e.g. a kind's color dot).
        is_current: The row's value now (checked, or in bold when the entry has an icon: a menu draws an icon in
            place of the check mark).
        is_enabled: False: shown, not pickable (with `tooltip` saying why).
    """

    text: str
    value: Any
    icon: QIcon | None = None
    is_current: bool = False
    is_enabled: bool = True
    tooltip: str = ""


SEPARATOR = Choice("", None)  # a line between groups of entries


@dataclass(frozen=True)
class ColumnChoices:
    """The re-assign list of a column: its title (the submenu's, in the right-click menu), its entries for a row, and
    what picking one does.

    `choose_rows`, when given, is called instead of `choose` with every row to change: the selected rows when the
    clicked one is among them (a table where several rows can be selected), else the clicked row alone.
    """

    title: Callable[[], str]
    list_choices: Callable[[Row], list[Choice]]
    choose: Callable[[Row, Any], None] = lambda _row, _value: None
    choose_rows: Callable[[list[Row], Any], None] | None = None


@dataclass(frozen=True)
class TableColumn:
    """One column: how its cell reads a row, and how the user may change it (`choices` or `edit_text`).

    Attributes:
        title: The header text (called again at each language change).
        text: The cell's text.
        sort_value: What a click on the header sorts by (default: the text, ignoring case).
        tooltip, is_italic, icon: The cell's tooltip, italics (e.g. found automatically), icon.
        alignment: Of the text (numbers right-aligned).
        choices: The column's re-assign list, or None.
        edit_text: Called with the row and the typed text when the cell is edited in place; None: not editable.
        width_cap: The widest the column starts (pixels); the user can drag it wider.
        is_wrappable: A long text (a dialog, a line): the table offers "Wrap long texts" (`text_wrap.py`).
        is_multiline: Its `edit_text` is typed over several lines (Enter adds a line break).
    """

    title: Callable[[], str]
    text: Callable[[Row], str]
    sort_value: Callable[[Row], object] | None = None
    tooltip: Callable[[Row], str] | None = None
    is_italic: Callable[[Row], bool] | None = None
    icon: Callable[[Row], QIcon | None] | None = None
    alignment: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    choices: ColumnChoices | None = None
    edit_text: Callable[[Row, str], None] | None = None
    width_cap: int = 360
    is_hidden: Callable[[], bool] = field(default=lambda: False)
    is_wrappable: bool = False
    is_multiline: bool = False

    def read_sort_value(self, row: Row) -> object:
        """What the row sorts by in the column: its sort value, else its text (any case)."""
        if self.sort_value is not None:
            return self.sort_value(row)
        return self.text(row).casefold()
