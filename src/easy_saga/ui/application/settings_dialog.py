"""Settings…: what belongs to the app, not to a project.

Tabs: General (language, look: theme, appearance, accent color; AI analysis; the arrows' jump in the audio players;
take colors, shared or per feature),
Shortcuts, Highlight (the colors of the characters selected in a Script tab), Edit and Mix (the clip margin and fades,
sound design, plugins, colors, places, tidying), Reaper, Finish and Dictate (`dictation_settings_page.py`: the
cues of the script's dictation, its language and checks). The dialog only emits the choices:
the window applies them; the montage's clip margin and fades are only stored values, so the dialog saves them (read
when a montage is built).
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from easy_saga.i18n import LANGUAGES
from easy_saga.ui.application.dictation_settings_page import DictationSettingsPage
from easy_saga.ui.application.highlight_colors_page import HighlightColorsPage
from easy_saga.ui.application.reaper_settings_page import ReaperSettingsPage
from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.application.shortcuts_page import ShortcutsPage
from easy_saga.ui.application.take_color_settings import TakeColorSettings
from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.audio_block import (
    JUMP_IN_PERCENT,
    JUMP_IN_SECONDS,
    get_jump_limits,
    read_jump_unit,
    read_jump_value,
    save_jump_unit,
    save_jump_value,
)
from easy_saga.ui.common.color_choice import ask_color
from easy_saga.ui.common.color_theme import COLOR_THEMES
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon
from easy_saga.ui.common.montage_color_buttons import MontageColorButtons
from easy_saga.ui.common.montage_places_choices import MontagePlacesChoices
from easy_saga.ui.common.montage_settings import (
    read_clip_fade_seconds,
    read_clip_margin_seconds,
    read_is_new_project_created_when_tidying,
    read_is_plugins_reused,
    read_is_sound_design_added,
    save_clip_fade_seconds,
    save_clip_margin_seconds,
    save_is_new_project_created_when_tidying,
    save_is_plugins_reused,
    save_is_sound_design_added,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.subtitle_grouping_choices import SubtitleGroupingChoices
from easy_saga.ui.common.theme.spacing import SPACING_S, apply_dialog_margins, apply_form_spacing, apply_page_margins
from easy_saga.ui.common.theme.style_state import set_text_role

GENERAL_TAB_INDEX, SHORTCUTS_TAB_INDEX, HIGHLIGHT_TAB_INDEX, MONTAGE_TAB_INDEX, REAPER_TAB_INDEX = range(5)
_MAX_CLIP_MARGIN_SECONDS = 5.0
_MAX_CLIP_FADE_SECONDS = 2.0


class SettingsDialog(QDialog):
    """Non-modal settings window: changes apply at once."""

    language_chosen = Signal(str)  # language code
    color_theme_chosen = Signal(str)  # appearance code: "system", "light" or "dark"
    theme_chosen = Signal(str)  # theme id ("studio", a user theme's file name…)
    accent_color_chosen = Signal(str)  # "#rrggbb", "" for the theme's own accent
    themes_folder_requested = Signal()
    themes_reload_requested = Signal()
    ai_analysis_requested = Signal()
    speech_settings_requested = Signal()  # Dictate's link to Tools ▸ Rush analysis… (the speech model)

    def __init__(self, shortcut_registry: ShortcutRegistry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.language_combo = QComboBox()
        for language_code, language_name in LANGUAGES.items():
            self.language_combo.addItem(language_name, language_code)
        self.language_combo.activated.connect(
            lambda _index: self.language_chosen.emit(self.language_combo.currentData())
        )
        self._build_look_controls()
        self.ai_analysis_button = QPushButton()
        self.ai_analysis_button.clicked.connect(self.ai_analysis_requested)
        self._build_jump_controls()
        self._build_montage_controls()
        self.shortcuts_page = ShortcutsPage(shortcut_registry)
        self.highlight_colors_page = HighlightColorsPage()
        self.settings_tabs = QTabWidget()
        self.settings_tabs.addTab(self._build_general_tab(), "")
        self.settings_tabs.addTab(self.shortcuts_page, "")
        self.settings_tabs.addTab(self.highlight_colors_page, "")
        self.settings_tabs.addTab(self._build_montage_tab(), "")
        self.reaper_page = ReaperSettingsPage()
        self.settings_tabs.addTab(self.reaper_page, "")
        self.settings_tabs.addTab(self._build_finish_tab(), "")
        self.dictation_page = DictationSettingsPage()
        self.dictation_page.ai_settings_requested.connect(self.ai_analysis_requested)
        self.dictation_page.speech_settings_requested.connect(self.speech_settings_requested)
        self.settings_tabs.addTab(self.dictation_page, "")
        close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_buttons.rejected.connect(self.close)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.settings_tabs)
        dialog_layout.addWidget(close_buttons)
        self.resize(720, 560)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def _build_jump_controls(self) -> None:
        """How ← and → jump in the audio players: the unit, and its value (each unit keeps its own)."""
        self.jump_unit_combo = QComboBox()
        for unit in (JUMP_IN_SECONDS, JUMP_IN_PERCENT):
            self.jump_unit_combo.addItem("", unit)  # texts in retranslate
        self.jump_unit_combo.setCurrentIndex(max(self.jump_unit_combo.findData(read_jump_unit()), 0))
        self.jump_unit_combo.activated.connect(self._on_jump_unit_chosen)
        self.jump_value_spin_box = QDoubleSpinBox()
        self.jump_value_spin_box.setDecimals(1)
        self.jump_value_spin_box.setSingleStep(0.5)
        self._show_jump_value()
        self.jump_value_spin_box.valueChanged.connect(
            lambda value: save_jump_value(self.jump_unit_combo.currentData(), value)
        )

    def _on_jump_unit_chosen(self, _index: int) -> None:
        save_jump_unit(self.jump_unit_combo.currentData())
        self._show_jump_value()

    def _show_jump_value(self) -> None:
        """The value of the chosen unit, its limits and suffix (without saving)."""
        unit = self.jump_unit_combo.currentData()
        self.jump_value_spin_box.blockSignals(True)
        self.jump_value_spin_box.setRange(*get_jump_limits(unit))
        self.jump_value_spin_box.setValue(read_jump_value(unit))
        self.jump_value_spin_box.setSuffix(self.tr(" %") if unit == JUMP_IN_PERCENT else self.tr(" s"))
        self.jump_value_spin_box.blockSignals(False)

    def _build_montage_controls(self) -> None:
        """The Edit and Mix tab: margin, fades, sound design, plugins re-use, colors, take colors, tidying."""
        self.clip_margin_spin_box = QDoubleSpinBox()
        self.clip_margin_spin_box.setRange(0.0, _MAX_CLIP_MARGIN_SECONDS)
        self.clip_margin_spin_box.setSingleStep(0.1)
        self.clip_margin_spin_box.setDecimals(2)
        self.clip_margin_spin_box.setValue(read_clip_margin_seconds())
        self.clip_margin_spin_box.valueChanged.connect(save_clip_margin_seconds)
        self.clip_fade_spin_box = QDoubleSpinBox()
        self.clip_fade_spin_box.setRange(0.0, _MAX_CLIP_FADE_SECONDS)
        self.clip_fade_spin_box.setSingleStep(0.05)
        self.clip_fade_spin_box.setDecimals(2)
        self.clip_fade_spin_box.setValue(read_clip_fade_seconds())
        self.clip_fade_spin_box.valueChanged.connect(save_clip_fade_seconds)
        self.sound_design_check_box = QCheckBox()
        self.sound_design_check_box.setChecked(read_is_sound_design_added())
        self.sound_design_check_box.toggled.connect(save_is_sound_design_added)
        self.reuse_plugins_check_box = QCheckBox()
        self.reuse_plugins_check_box.setChecked(read_is_plugins_reused())
        self.reuse_plugins_check_box.toggled.connect(save_is_plugins_reused)
        self.character_colors = MontageColorButtons(
            ("good_track", "bad_track", "improvisation_track", "character_folder")
        )
        self.sound_design_colors = MontageColorButtons(("sound_track", "sound_folder"))
        self.take_color_settings = TakeColorSettings()
        self.places_choices = MontagePlacesChoices()
        self.tidying_combo = QComboBox()
        self.tidying_combo.addItems(["", ""])  # edit the original, create a new project (texts in retranslate)
        self.tidying_combo.setCurrentIndex(int(read_is_new_project_created_when_tidying()))
        self.tidying_combo.activated.connect(lambda index: save_is_new_project_created_when_tidying(index == 1))

    def show_choices(self, language_code: str, theme_code: str) -> None:
        """Show the current language and appearance (without emitting)."""
        self.language_combo.setCurrentIndex(max(self.language_combo.findData(language_code), 0))
        self.color_theme_combo.setCurrentIndex(max(self.color_theme_combo.findData(theme_code), 0))
        # The Montage tab may have changed these.
        self.sound_design_check_box.setChecked(read_is_sound_design_added())
        self.reuse_plugins_check_box.setChecked(read_is_plugins_reused())
        self.character_colors.show_saved_colors()
        self.sound_design_colors.show_saved_colors()
        self.subtitle_grouping_choices.show_saved_choices()  # Finish ▸ SRT Analysis may have changed it
        self.take_color_settings.show_saved_colors()
        self.reaper_page.show_choices()
        self.tidying_combo.setCurrentIndex(int(read_is_new_project_created_when_tidying()))
        self.places_choices.show_saved_choices()

    def show_look(self, theme_names: dict[str, str], theme_id: str, accent_color: str) -> None:
        """List the themes (id -> name), select the current one and show the accent color (without emitting)."""
        self.theme_combo.clear()
        for listed_theme_id, theme_name in theme_names.items():
            self.theme_combo.addItem(theme_name, listed_theme_id)
        self.theme_combo.setCurrentIndex(max(self.theme_combo.findData(theme_id), 0))
        self._accent_color = accent_color
        self._show_accent_color()

    def show_tab(self, tab_index: int) -> None:
        """Show the settings tab at that index."""
        self.settings_tabs.setCurrentIndex(tab_index)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Settings"))
        self.language_label.setText(self.tr("Language:"))
        self.look_header.setText(self.tr("Look"))
        self.theme_label.setText(self.tr("Theme:"))
        self.themes_folder_button.setText(self.tr("Open themes folder"))
        self.themes_folder_button.setToolTip(
            self.tr("Add your own theme: put a .json theme file in this folder, then click Reload.")
        )
        self.themes_reload_button.setText(self.tr("Reload"))
        self.themes_reload_button.setToolTip(self.tr("Read the theme files again"))
        self.color_theme_label.setText(self.tr("Appearance:"))
        appearance_names = {"system": self.tr("System"), "light": self.tr("Light"), "dark": self.tr("Dark")}
        for appearance_index in range(self.color_theme_combo.count()):
            appearance_code = self.color_theme_combo.itemData(appearance_index)
            self.color_theme_combo.setItemText(appearance_index, appearance_names.get(appearance_code, appearance_code))
        self.accent_label.setText(self.tr("Accent color:"))
        self.accent_reset_button.setText(self.tr("Reset"))
        self.accent_reset_button.setToolTip(self.tr("Use the accent color of the theme"))
        self._show_accent_color()
        self.other_header.setText(self.tr("Analysis"))
        self.ai_analysis_label.setText(self.tr("AI analysis:"))
        self.ai_analysis_button.setText(self.tr("AI analysis settings…"))
        self._retranslate_jump()
        self.take_colors_header.setText(self.tr("Take colors"))
        self._retranslate_montage()
        tab_titles = (
            self.tr("General"),
            self.tr("Shortcuts"),
            self.tr("Highlight"),
            self.tr("Edit and Mix"),
            self.tr("Reaper"),
            self.tr("Finish"),
            self.tr("Dictate"),
        )
        for tab_index, tab_title in enumerate(tab_titles):
            self.settings_tabs.setTabText(tab_index, tab_title)

    def _retranslate_jump(self) -> None:
        self.audio_header.setText(self.tr("Audio players"))
        self.jump_unit_label.setText(self.tr("Arrow keys jump:"))
        self.jump_unit_combo.setItemText(0, self.tr("By seconds"))
        self.jump_unit_combo.setItemText(1, self.tr("By a percentage of the sound"))
        self.jump_unit_combo.setToolTip(
            self.tr(
                "← and → move back and forward in the sound playing, else in the one used last "
                "(a percentage of the clip in a clip)."
            )
        )
        self.jump_value_label.setText(self.tr("Jump:"))
        self._show_jump_value()

    def _retranslate_montage(self) -> None:
        """The Edit and Mix rows: clip margin, fades, sound design, colors and how a Reaper project is tidied."""
        self.clip_margin_label.setText(self.tr("Clip margin:"))
        self.clip_margin_spin_box.setSuffix(self.tr(" s"))
        self.clip_margin_spin_box.setToolTip(
            self.tr(
                "Every clip of the montage starts this much earlier and ends this much later than its take, "
                "so no breath or word ending is cut."
            )
        )
        self.clip_fade_label.setText(self.tr("Fades:"))
        self.clip_fade_spin_box.setSuffix(self.tr(" s"))
        self.clip_fade_spin_box.setToolTip(
            self.tr(
                "Every clip of the montage fades in and out over this time "
                "(0: no fade; never more than half of the clip)."
            )
        )
        self.reuse_plugins_check_box.setText(self.tr("Re-use the plugins of earlier episodes"))
        self.reuse_plugins_check_box.setToolTip(
            self.tr(
                "A character (or setup) without plugins of its own in an episode uses those of the closest earlier "
                "episode (Edit and Mix ▸ Characters)."
            )
        )
        self.sound_design_check_box.setText(self.tr("Add the sound design"))
        self.sound_design_check_box.setToolTip(
            self.tr(
                "The generated Reaper project gets a Sound design folder with the sounds to use of the script's "
                "sound cues (also in Edit and Mix ▸ Before)."
            )
        )
        self.character_colors_label.setText(self.tr("Character colors:"))
        self.sound_design_colors_label.setText(self.tr("Sound design colors:"))
        self.tidying_label.setText(self.tr("Tidying a Reaper project:"))
        self.tidying_combo.setItemText(0, self.tr("Edit the original project"))
        self.tidying_combo.setItemText(1, self.tr("Create a new project"))
        self.tidying_combo.setToolTip(
            self.tr("Edit and Mix ▸ Ongoing: a backup is always kept in the Easy Saga project (also in the tab).")
        )

    def _build_look_controls(self) -> None:
        """Theme (with its folder and reload buttons), appearance, accent color."""
        self.theme_combo = QComboBox()
        self.theme_combo.activated.connect(lambda _index: self.theme_chosen.emit(self.theme_combo.currentData()))
        self.themes_folder_button = QPushButton()
        self.themes_folder_button.clicked.connect(self.themes_folder_requested)
        self.themes_reload_button = QPushButton()
        self.themes_reload_button.clicked.connect(self.themes_reload_requested)
        self.color_theme_combo = QComboBox()
        for appearance_code in COLOR_THEMES:
            self.color_theme_combo.addItem("", appearance_code)
        self.color_theme_combo.activated.connect(
            lambda _index: self.color_theme_chosen.emit(self.color_theme_combo.currentData())
        )
        self._accent_color = ""
        self.accent_button = QPushButton()
        self.accent_button.clicked.connect(self._on_accent_button_clicked)
        self.accent_reset_button = QPushButton()
        self.accent_reset_button.clicked.connect(self._on_accent_reset_clicked)

    def _build_general_tab(self) -> QWidget:
        self.language_label, self.theme_label, self.color_theme_label = QLabel(), QLabel(), QLabel()
        self.accent_label, self.ai_analysis_label = QLabel(), QLabel()
        self.look_header, self.other_header, self.take_colors_header = QLabel(), QLabel(), QLabel()
        self.audio_header, self.jump_unit_label, self.jump_value_label = QLabel(), QLabel(), QLabel()
        for header_label in (self.look_header, self.other_header, self.take_colors_header, self.audio_header):
            set_text_role(header_label, "section")
        general_tab = QWidget()
        general_layout = QFormLayout(general_tab)
        apply_page_margins(general_layout)
        apply_form_spacing(general_layout)
        general_layout.addRow(self.language_label, self.language_combo)
        general_layout.addRow(self.look_header)
        theme_row = _build_button_row(self.theme_combo, self.themes_folder_button, self.themes_reload_button)
        general_layout.addRow(self.theme_label, theme_row)
        general_layout.addRow(self.color_theme_label, self.color_theme_combo)
        accent_row = _build_button_row(self.accent_button, self.accent_reset_button, is_field_stretched=False)
        general_layout.addRow(self.accent_label, accent_row)
        general_layout.addRow(self.other_header)
        general_layout.addRow(self.ai_analysis_label, self.ai_analysis_button)
        general_layout.addRow(self.audio_header)
        general_layout.addRow(self.jump_unit_label, self.jump_unit_combo)
        general_layout.addRow(self.jump_value_label, self.jump_value_spin_box)
        general_layout.addRow(self.take_colors_header)
        general_layout.addRow(self.take_color_settings)
        link_form_labels(general_layout)
        return general_tab

    def _build_montage_tab(self) -> QWidget:
        self.clip_margin_label, self.clip_fade_label = QLabel(), QLabel()
        self.character_colors_label, self.sound_design_colors_label = QLabel(), QLabel()
        self.tidying_label = QLabel()
        montage_tab = QWidget()
        montage_layout = QFormLayout(montage_tab)
        apply_page_margins(montage_layout)
        apply_form_spacing(montage_layout)
        montage_layout.addRow(self.clip_margin_label, self.clip_margin_spin_box)
        montage_layout.addRow(self.clip_fade_label, self.clip_fade_spin_box)
        montage_layout.addRow(self.sound_design_check_box)
        montage_layout.addRow(self.reuse_plugins_check_box)
        montage_layout.addRow(self.character_colors_label, self.character_colors)
        montage_layout.addRow(self.sound_design_colors_label, self.sound_design_colors)
        montage_layout.addRow(self.places_choices)
        montage_layout.addRow(self.tidying_label, self.tidying_combo)
        link_form_labels(montage_layout)
        return montage_tab

    def _build_finish_tab(self) -> QWidget:
        """Finish: the quick lines of the SRT grouped or not, and how (also in Finish ▸ SRT Analysis)."""
        self.subtitle_grouping_choices = SubtitleGroupingChoices()
        finish_tab = QWidget()
        finish_layout = QFormLayout(finish_tab)
        apply_page_margins(finish_layout)
        apply_form_spacing(finish_layout)
        finish_layout.addRow(self.subtitle_grouping_choices)
        return finish_tab

    def _show_accent_color(self) -> None:
        if self._accent_color:
            self.accent_button.setIcon(build_color_swatch_icon(self._accent_color))
            self.accent_button.setText(self._accent_color)
        else:
            self.accent_button.setIcon(build_color_swatch_icon(self.palette().highlight().color().name()))
            self.accent_button.setText(self.tr("Theme default"))
        self.accent_reset_button.setEnabled(bool(self._accent_color))

    def _on_accent_button_clicked(self) -> None:
        current_color = self._accent_color or self.palette().highlight().color().name()
        chosen_color = ask_color(self, current_color, self.tr("Accent color"))
        if chosen_color is not None:
            self._accent_color = chosen_color
            self._show_accent_color()
            self.accent_color_chosen.emit(chosen_color)

    def _on_accent_reset_clicked(self) -> None:
        self._accent_color = ""
        self.accent_color_chosen.emit("")
        self._show_accent_color()


def _build_button_row(main_widget: QWidget, *buttons: QPushButton, is_field_stretched: bool = True) -> QWidget:
    """A field followed by its buttons, on one form row (the field takes the width, or the row stays compact)."""
    row = QWidget()
    row_layout = QHBoxLayout(row)
    row_layout.setContentsMargins(0, 0, 0, 0)
    row_layout.setSpacing(SPACING_S)
    row_layout.addWidget(main_widget, 1 if is_field_stretched else 0)
    for button in buttons:
        row_layout.addWidget(button)
    if not is_field_stretched:
        row_layout.addStretch()
    return row
