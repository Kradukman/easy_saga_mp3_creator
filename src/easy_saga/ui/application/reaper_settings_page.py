"""Settings ▸ Reaper: how Reaper talks to the app, and what the app does with it.

- **Reaper's playhead (OSC):** the steps to add an OSC device in Reaper, the port Reaper sends to (9000 at first: the
  playhead read), the port Reaper listens on (8000 at first: the playhead moved, Script ▸ Go to the dialog in Reaper),
  and a live status (receiving, nothing yet, port taken).
- **Follow the script with Reaper's playhead:** Script ▸ Script highlights the lines under the playhead, in the color
  chosen here.
- **Reaper's folder:** where Reaper keeps its plugin lists and presets (the Plugins panel of Edit and Mix ▸ Characters).
- **Reaper's program:** what Edit and Mix ▸ Open in Reaper opens projects with (where Reaper's installer puts it at
  first); without it, the app the system gives `.rpp` files.
"""

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.color_swatch import ColorSwatch
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.reaper.reaper_osc_listener import (
    get_osc_listener,
    read_osc_port,
    read_reaper_listen_port,
    save_osc_port,
    save_reaper_listen_port,
)
from easy_saga.ui.common.reaper.reaper_settings import (
    read_is_playhead_followed,
    read_playhead_color,
    read_reaper_program,
    read_reaper_resource_folder,
    save_is_playhead_followed,
    save_playhead_color,
    save_reaper_program,
    save_reaper_resource_folder,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.style_state import set_text_role

_LOWEST_PORT = 1024  # below: the system's ports
_HIGHEST_PORT = 65535


class ReaperSettingsPage(QWidget):
    """The OSC steps, port and status; the follow check box and its color; Reaper's folder and program."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.osc_header = QLabel()
        set_text_role(self.osc_header, "section")
        self.osc_steps_label = build_hint_label()
        self.port_spin_box = QSpinBox()
        self.port_spin_box.setRange(_LOWEST_PORT, _HIGHEST_PORT)
        self.port_spin_box.setValue(read_osc_port())
        self.port_spin_box.valueChanged.connect(self._on_port_changed)
        self.listen_port_spin_box = QSpinBox()
        self.listen_port_spin_box.setRange(_LOWEST_PORT, _HIGHEST_PORT)
        self.listen_port_spin_box.setValue(read_reaper_listen_port())
        self.listen_port_spin_box.valueChanged.connect(save_reaper_listen_port)
        self.status_label = QLabel()
        self.follow_header = QLabel()
        set_text_role(self.follow_header, "section")
        self.follow_check_box = QCheckBox()
        self.follow_check_box.setChecked(read_is_playhead_followed())
        self.follow_check_box.toggled.connect(save_is_playhead_followed)
        self.color_swatch = ColorSwatch(read_playhead_color, save_playhead_color)
        self.folder_label = QLabel()
        self.folder_label.setWordWrap(True)
        self.choose_folder_button = QPushButton()
        self.choose_folder_button.clicked.connect(self._on_choose_folder_clicked)
        self.program_label = QLabel()
        self.program_label.setWordWrap(True)
        self.choose_program_button = QPushButton()
        self.choose_program_button.clicked.connect(self._on_choose_program_clicked)
        self._lay_out()
        get_osc_listener().receiving_changed.connect(self.show_status)
        self.show_choices()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_choices(self) -> None:
        """The settings as saved (they may have changed elsewhere), and the listener's status."""
        self.follow_check_box.blockSignals(True)
        self.follow_check_box.setChecked(read_is_playhead_followed())
        self.follow_check_box.blockSignals(False)
        self.color_swatch.show_saved_color()
        self.folder_label.setText(str(read_reaper_resource_folder()))
        self.program_label.setText(str(read_reaper_program()))
        self.show_status()

    def show_status(self) -> None:
        """Say what the link with Reaper does: port error, receiving, listening, or off."""
        listener = get_osc_listener()
        if listener.port_error:
            text = self.tr("Port {0} can't be opened (another program uses it?): {1}").format(
                read_osc_port(), listener.port_error
            )
        elif listener.is_receiving:
            text = self.tr("Receiving Reaper's playhead.")
        elif listener.is_listening:
            text = self.tr("Listening on port {0}: nothing from Reaper yet. Press play in Reaper to check.").format(
                read_osc_port()
            )
        else:
            text = self.tr('Not listening: turn on "Follow the script" below.')
        self.status_label.setText(text)

    def retranslate(self) -> None:
        self.osc_header.setText(self.tr("Reaper's playhead (OSC)"))
        self.osc_steps_label.setText(
            self.tr(
                "Once in Reaper: Preferences ▸ Control/OSC/web ▸ Add. Control surface mode: OSC (Open Sound Control); "
                "pattern config: Default; mode: Configure device IP + local port; device IP: 127.0.0.1; device port: "
                "the first port below; local listen port: the second port below. OK, then OK."
            )
        )
        self.port_label.setText(self.tr("Port Reaper sends to:"))
        self.listen_port_label.setText(self.tr("Port Reaper listens on:"))
        self.listen_port_spin_box.setToolTip(
            self.tr(
                'Reaper\'s "local listen port": where the app sends the playhead (Script ▸ Go to the dialog in Reaper)'
            )
        )
        self.status_title_label.setText(self.tr("Status:"))
        self.follow_header.setText(self.tr("Script"))
        self.follow_check_box.setText(self.tr("Follow the script with Reaper's playhead"))
        self.follow_check_box.setToolTip(
            self.tr(
                "Script ▸ Script highlights the dialog Reaper plays, and between two dialogs the indications, sounds, "
                "music, places and notes between them"
            )
        )
        self.color_label.setText(self.tr("Highlight color:"))
        self.folder_title_label.setText(self.tr("Reaper's folder:"))
        self.choose_folder_button.setText(self.tr("Choose…"))
        self.program_title_label.setText(self.tr("Reaper's program:"))
        self.choose_program_button.setText(self.tr("Choose…"))
        self.choose_program_button.setToolTip(self.tr("What Edit and Mix ▸ Open in Reaper opens projects with"))
        self.show_status()

    def _lay_out(self) -> None:
        self.port_label, self.status_title_label, self.listen_port_label = QLabel(), QLabel(), QLabel()
        self.color_label, self.folder_title_label, self.program_title_label = QLabel(), QLabel(), QLabel()
        folder_row = _build_choice_row(self.folder_label, self.choose_folder_button)
        program_row = _build_choice_row(self.program_label, self.choose_program_button)
        form_layout = QFormLayout()
        form_layout.addRow(self.port_label, self.port_spin_box)
        form_layout.addRow(self.listen_port_label, self.listen_port_spin_box)
        form_layout.addRow(self.status_title_label, self.status_label)
        link_form_labels(form_layout)
        follow_layout = QFormLayout()
        follow_layout.addRow(self.follow_check_box)
        follow_layout.addRow(self.color_label, self.color_swatch)
        follow_layout.addRow(self.folder_title_label, folder_row)
        follow_layout.addRow(self.program_title_label, program_row)
        link_form_labels(follow_layout)
        page_layout = QVBoxLayout(self)
        spacing.apply_page_margins(page_layout)
        page_layout.addWidget(self.osc_header)
        page_layout.addWidget(self.osc_steps_label)
        page_layout.addLayout(form_layout)
        page_layout.addWidget(self.follow_header)
        page_layout.addLayout(follow_layout)
        page_layout.addStretch(1)

    def _on_port_changed(self, port: int) -> None:
        save_osc_port(port)
        listener = get_osc_listener()
        if listener.is_listening or listener.port_error:
            listener.start(port)  # again, on the new port
        self.show_status()

    def _on_choose_folder_clicked(self) -> None:
        chosen_folder = QFileDialog.getExistingDirectory(
            self, self.tr("Choose Reaper's folder"), str(read_reaper_resource_folder())
        )
        if chosen_folder:
            save_reaper_resource_folder(chosen_folder)
            self.folder_label.setText(chosen_folder)

    def _on_choose_program_clicked(self) -> None:
        # On macOS the file dialog lets the user pick an app (REAPER.app) as one file.
        chosen_program, _selected_filter = QFileDialog.getOpenFileName(
            self, self.tr("Choose Reaper's program"), str(read_reaper_program().parent)
        )
        if chosen_program:
            save_reaper_program(chosen_program)
            self.program_label.setText(chosen_program)


def _build_choice_row(value_label: QLabel, choose_button: QPushButton) -> QHBoxLayout:
    """A chosen path and its Choose… button, on one row."""
    choice_row = QHBoxLayout()
    choice_row.addWidget(value_label, stretch=1)
    choice_row.addWidget(choose_button)
    return choice_row
