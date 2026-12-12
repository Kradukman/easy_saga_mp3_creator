"""The waveform of an audio file (a rush, a sound of the library), its playhead, and the zoom in time (pyqtgraph).

The peaks (min/max per 256 samples) are drawn as two filled curves; pyqtgraph draws only what is in view
and reduces it to the screen's width (`clipToView`, peak downsampling), so zooming a long rush stays smooth.
Only the time axis zooms (mouse wheel, around the pointer) and pans (Shift-drag, middle-drag, horizontal swipe);
the view never leaves the file. A left-drag selects a passage (`get_selection`); the mouse rules are in
`waveform_view_box.py`.
The peaks are drawn as heard: with the rush's volume changes (`set_gain`); a drag up or down asks to change the
volume of the clip, the selection or the whole rush (`gain_change_requested`), a label showing the dB.
Everything the mouse does has keys (`waveform_keyboard.py`), and a screen reader hears its name, its state and the
keys' results (`waveform_accessibility.py`); the focus is drawn by the theme.
The saturated peaks (and those the gain makes clip) are drawn again on top in the danger (red) color: 0 elsewhere
and no outline, so only they show; the peak downsampling keeps them visible at any zoom.
"""

import numpy
import pyqtgraph
from pyqtgraph.GraphicsScene.mouseEvents import HoverEvent, MouseDragEvent
from PySide6.QtCore import QPoint, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QContextMenuEvent, QFocusEvent, QKeyEvent

from easy_saga.audio.time_code import format_time_code
from easy_saga.audio.waveform_peaks import WaveformPeaks
from easy_saga.core.episode.rushes.rush_gain import RushGain, apply_gain_to_peaks
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.common.waveform_accessibility import WaveformState, announce, describe_span, describe_waveform
from easy_saga.ui.common.waveform_keyboard import handle_waveform_key
from easy_saga.ui.common.waveform_view_box import WaveformViewBox

_ZOOM_STEP = 2.0
_SHORTEST_VIEW_SECONDS = 0.05
# Where the playhead lands when the zoomed view follows it: near the left, to see what comes.
_FOLLOW_LEFT_MARGIN = 0.1
_SELECTION_ALPHA = 60
CLIP_MARGIN_SECONDS = 1.0  # shown around a clip, to hear and see what comes before and after
_SMALLEST_SELECTION_SECONDS = 0.02  # a shorter drag is a click that moved a little


class _TimeAxisItem(pyqtgraph.AxisItem):
    """Ticks as hh:mm:ss, with milliseconds once zoomed under a second between ticks."""

    def tickStrings(self, values: list[float], scale: float, spacing: float) -> list[str]:
        is_under_a_second = spacing * scale < 1
        return [_format_tick(value * scale, is_under_a_second) for value in values]


class _EdgesOnlyRegion(pyqtgraph.LinearRegionItem):
    """A band on the waveform (a clip, a selection) whose two edges are dragged; the band itself does not move,
    so a drag inside it is the waveform's (a volume change, a new selection)."""

    def hoverEvent(self, event: HoverEvent) -> None:
        """Never claim the drag: pyqtgraph would give it to the band (which refuses it) and to nothing else.
        The edges are lines of their own: they still highlight and are still dragged."""
        self.setMouseHover(False)

    def mouseDragEvent(self, event: MouseDragEvent) -> None:
        event.ignore()


class WaveformView(pyqtgraph.PlotWidget):
    """Shows the peaks of one file; a click or a drag of the playhead asks to seek there."""

    seek_requested = Signal(float)  # seconds
    context_menu_requested = Signal(QPoint)  # right-click, global position
    clip_edges_changed = Signal(float, float)  # a clip edge was dropped: (start, end) in seconds
    gain_change_requested = Signal(float, float, float, bool)  # (start, end, dB added, is the drag finished)
    selecting_jump_requested = Signal(int)  # Shift+← (-1) or Shift+→ (1): jump and select

    def __init__(self) -> None:
        super().__init__(viewBox=WaveformViewBox(), axisItems={"bottom": _TimeAxisItem("bottom")})
        for drop_taker in (self, self.viewport()):  # files dropped go to what holds the block
            drop_taker.setAcceptDrops(False)
        self._duration_seconds = 0.0
        self._clip_band: _EdgesOnlyRegion | None = None
        self._peaks: WaveformPeaks | None = None
        self._rush_gain = RushGain()
        self._dragged_gain_db = 0.0  # added by the drag going on (for its label)
        self._audio_name = ""  # the file's name, for screen readers
        self._selection_anchor: float | None = None  # where a selection made with Shift+arrows started
        self.plot_item = self.getPlotItem()
        self.view_box = self.plot_item.getViewBox()
        self._set_up_plot()
        self._maximum_curve = self.plot_item.plot(fillLevel=0)
        self._minimum_curve = self.plot_item.plot(fillLevel=0)
        self._saturated_maximum_curve = self.plot_item.plot(fillLevel=0)
        self._saturated_minimum_curve = self.plot_item.plot(fillLevel=0)
        self.playhead = pyqtgraph.InfiniteLine(pos=0, angle=90, movable=True)
        self.playhead.setZValue(10)  # over the waveform
        self.plot_item.addItem(self.playhead)
        self.selection = _EdgesOnlyRegion(movable=True)
        self.selection.setZValue(5)  # over the waveform, under the playhead
        self.selection.setVisible(False)
        self.plot_item.addItem(self.selection)
        self.view_box.selection_dragged.connect(self._on_selection_dragged)
        self.view_box.context_menu_requested.connect(self.context_menu_requested)
        self.view_box.gain_dragged.connect(self._on_gain_dragged)
        self.gain_label = pyqtgraph.TextItem(anchor=(0, 0))
        self.gain_label.setZValue(20)
        self.gain_label.setVisible(False)
        self.plot_item.addItem(self.gain_label, ignoreBounds=True)
        self.playhead.sigPositionChangeFinished.connect(self._on_playhead_dropped)
        self.scene().sigMouseClicked.connect(self._on_scene_clicked)
        self.apply_theme_colors()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self.apply_theme_colors)

    def show_peaks(self, peaks: WaveformPeaks, duration_seconds: float) -> None:
        """Draw `peaks` and show the whole file."""
        self._duration_seconds = duration_seconds
        self._peaks = peaks
        self._draw_peaks()
        self.view_box.setLimits(
            xMin=0,
            xMax=max(duration_seconds, _SHORTEST_VIEW_SECONDS),
            minXRange=min(_SHORTEST_VIEW_SECONDS, max(duration_seconds, _SHORTEST_VIEW_SECONDS)),
        )
        self.playhead.setBounds((0, duration_seconds))
        self.selection.setBounds((0, duration_seconds))
        self.clear_selection()
        self.playhead.setValue(0)
        self.fit_whole_file()
        self.refresh_description()

    def set_gain(self, rush_gain: RushGain) -> None:
        """Draw the peaks with these volume changes."""
        self._rush_gain = rush_gain
        self._draw_peaks()
        self.refresh_description()

    def get_gain(self) -> RushGain:
        """The volume changes drawn."""
        return self._rush_gain

    def get_drawn_maximums(self) -> numpy.ndarray:
        """The highest values drawn (the peaks with the gain, clipped to full scale)."""
        _times, drawn_maximums = self._maximum_curve.getOriginalDataset()
        return drawn_maximums if drawn_maximums is not None else numpy.zeros(0)

    def _draw_peaks(self) -> None:
        if self._peaks is None:
            return
        peak_times = self._peaks.get_peak_times()
        maximums, minimums, is_clipped = apply_gain_to_peaks(
            self._peaks.maximums, self._peaks.minimums, peak_times, self._rush_gain
        )
        is_shown_red = self._peaks.saturated_peaks | is_clipped
        self._maximum_curve.setData(peak_times, maximums)
        self._minimum_curve.setData(peak_times, minimums)
        self._saturated_maximum_curve.setData(peak_times, numpy.where(is_shown_red, maximums, 0))
        self._saturated_minimum_curve.setData(peak_times, numpy.where(is_shown_red, minimums, 0))

    def get_gain_span(self) -> tuple[float, float]:
        """What a volume drag changes: the clip (a clip block), else the selection, else the whole rush."""
        return self.get_clip_band() or self.get_selection() or (0.0, self._duration_seconds)

    def _on_gain_dragged(self, added_db: float, is_finished: bool) -> None:
        if self._duration_seconds <= 0:
            return
        span_start, span_end = self.get_gain_span()
        self._dragged_gain_db += added_db
        self.gain_label.setText(f"{self._dragged_gain_db:+.1f} dB")
        visible_start, _visible_end = self.get_visible_time_range()
        self.gain_label.setPos(max(span_start, visible_start), 1.0)
        self.gain_label.setVisible(not is_finished)
        if is_finished:
            self._dragged_gain_db = 0.0
        self.gain_change_requested.emit(span_start, span_end, added_db, is_finished)

    def clear_peaks(self) -> None:
        """Show no waveform, the playhead at the start."""
        self._duration_seconds = 0.0
        self._peaks = None
        for curve in self._list_curves():
            curve.setData([], [])
        self.playhead.setValue(0)

    def show_clip(self, start_seconds: float, end_seconds: float) -> None:
        """Mark a clip with a band whose edges can be dragged, and show it with a margin on each side."""
        if self._clip_band is None:
            self._clip_band = _EdgesOnlyRegion(movable=True)
            self._clip_band.setZValue(4)  # over the waveform, under the selection and the playhead
            self._clip_band.setBounds((0, self._duration_seconds))
            self.plot_item.addItem(self._clip_band)
            self._clip_band.sigRegionChanged.connect(self._keep_clip_edges_in_view)
            self._clip_band.sigRegionChangeFinished.connect(self._on_clip_edges_dropped)
            self.apply_theme_colors()
        self._clip_band.blockSignals(True)
        self._clip_band.setRegion((start_seconds, end_seconds))
        self._clip_band.blockSignals(False)
        self.view_box.setXRange(
            max(0.0, start_seconds - CLIP_MARGIN_SECONDS),
            min(self._duration_seconds, end_seconds + CLIP_MARGIN_SECONDS),
            padding=0,
        )
        self.refresh_description()

    def set_clip_band(self, start_seconds: float, end_seconds: float) -> None:
        """Move the clip's edges (from the keyboard), as a drag of them would: `clip_edges_changed` is sent (pyqtgraph
        ends `setRegion` as a drop)."""
        self._clip_band.setRegion((start_seconds, end_seconds))

    def get_clip_band(self) -> tuple[float, float] | None:
        """The start and end of the clip's band, in seconds, or None."""
        if self._clip_band is None:
            return None
        band_start, band_end = self._clip_band.getRegion()
        return float(band_start), float(band_end)

    def _keep_clip_edges_in_view(self) -> None:
        """Dragging an edge past the view widens it: the extended part of the waveform shows."""
        band_start, band_end = self.get_clip_band()
        visible_start, visible_end = self.get_visible_time_range()
        if band_start < visible_start or band_end > visible_end:
            self.view_box.setXRange(
                max(0.0, min(visible_start, band_start - CLIP_MARGIN_SECONDS)),
                min(self._duration_seconds, max(visible_end, band_end + CLIP_MARGIN_SECONDS)),
                padding=0,
            )

    def _on_clip_edges_dropped(self) -> None:
        band_start, band_end = self.get_clip_band()
        self.clip_edges_changed.emit(band_start, band_end)
        self.refresh_description()

    def get_selection(self) -> tuple[float, float] | None:
        """The selected passage (start, end in seconds), or None."""
        if not self.selection.isVisible():
            return None
        selection_start, selection_end = self.selection.getRegion()
        return float(selection_start), float(selection_end)

    def clear_selection(self) -> None:
        """Hide the selection."""
        self.selection.setVisible(False)
        self._selection_anchor = None
        self.refresh_description()

    def extend_selection_to(self, playhead_before: float, playhead_after: float) -> None:
        """Shift+arrows: select from where the first of them found the playhead to where it is now."""
        if self._selection_anchor is None or self.get_selection() is None:
            self._selection_anchor = playhead_before
        selection_start, selection_end = sorted((self._selection_anchor, playhead_after))
        if selection_end - selection_start < _SMALLEST_SELECTION_SECONDS:
            self.clear_selection()
            announce(self, self.tr("No selection"))
            return
        self.selection.setRegion((selection_start, selection_end))
        self.selection.setVisible(True)
        self.refresh_description()
        announce(self, self.tr("Selection {0}").format(describe_span(selection_start, selection_end)))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self.selection.isVisible():
            self.clear_selection()
            announce(self, self.tr("No selection"))
            return
        if handle_waveform_key(self, event):
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        """The menu key or Shift+F10: the waveform's menu, at the playhead (a right-click is the view box's)."""
        if event.reason() == QContextMenuEvent.Reason.Mouse:
            super().contextMenuEvent(event)
            return
        event.accept()
        playhead_point = self.mapFromScene(self.view_box.mapViewToScene(QPointF(self.playhead.value(), 0)))
        self.context_menu_requested.emit(self.viewport().mapToGlobal(playhead_point))

    def focusInEvent(self, event: QFocusEvent) -> None:
        self.refresh_description()
        super().focusInEvent(event)

    def has_audio(self) -> bool:
        """True once a file's peaks are shown."""
        return self._peaks is not None and self._duration_seconds > 0

    def get_duration_seconds(self) -> float:
        """The length of the file shown."""
        return self._duration_seconds

    def get_playhead_seconds(self) -> float:
        """Where the playhead is."""
        return float(self.playhead.value())

    def set_audio_name(self, audio_name: str) -> None:
        """The file's name, said by screen readers with the waveform's name."""
        self._audio_name = audio_name
        self.retranslate()

    def retranslate(self) -> None:
        if self._audio_name:
            self.setAccessibleName(self.tr("Waveform of {0}").format(self._audio_name))
        else:
            self.setAccessibleName(self.tr("Waveform"))
        self.refresh_description()

    def refresh_description(self) -> None:
        """What a screen reader says about the waveform now (after an action; not at each tick of the playback)."""
        if not self.has_audio():
            self.setAccessibleDescription("")
            return
        waveform_state = WaveformState(
            playhead_seconds=self.get_playhead_seconds(),
            duration_seconds=self._duration_seconds,
            selection=self.get_selection(),
            clip=self.get_clip_band(),
            changed_volume_passages=len(self._rush_gain.passages),
            saturated_passages=len(self._peaks.saturations),
        )
        description = describe_waveform(waveform_state)
        if description != self.accessibleDescription():
            self.setAccessibleDescription(description)

    def get_visible_time_range(self) -> tuple[float, float]:
        """The start and end of what is shown, in seconds."""
        visible_start, visible_end = self.view_box.viewRange()[0]
        return visible_start, visible_end

    def set_playhead(self, seconds: float, is_playing: bool) -> None:
        """Move the playhead (not while the user drags it); while playing, a zoomed view follows it."""
        if self.playhead.moving:
            return
        self.playhead.setValue(seconds)
        if is_playing:
            self._follow_playhead(seconds)
        else:
            self.refresh_description()

    def zoom_in(self) -> None:
        """Zoom in around the playhead."""
        self._zoom_around_playhead(1 / _ZOOM_STEP)

    def zoom_out(self) -> None:
        """Zoom out around the playhead."""
        self._zoom_around_playhead(_ZOOM_STEP)

    def center_on(self, seconds: float) -> None:
        """Show `seconds` in the middle of the view, keeping the zoom level (the limits keep the view in the file)."""
        visible_start, visible_end = self.get_visible_time_range()
        half_width = (visible_end - visible_start) / 2
        self.view_box.setXRange(seconds - half_width, seconds + half_width, padding=0)

    def fit_whole_file(self) -> None:
        """Show the whole file."""
        self.view_box.setXRange(0, max(self._duration_seconds, _SHORTEST_VIEW_SECONDS), padding=0)

    def apply_theme_colors(self) -> None:
        """Colors of the theme in use: called again when the palette changes (light / dark, another theme)."""
        theme_tokens = current_tokens()
        self.setBackground(theme_tokens.surface)
        waveform_fill = QColor(theme_tokens.accent)
        waveform_fill.setAlpha(170)
        for curve in (self._maximum_curve, self._minimum_curve):
            curve.setPen(pyqtgraph.mkPen(theme_tokens.accent, width=1))
            curve.setBrush(pyqtgraph.mkBrush(waveform_fill))
        for saturated_curve in (self._saturated_maximum_curve, self._saturated_minimum_curve):
            saturated_curve.setPen(None)
            saturated_curve.setBrush(pyqtgraph.mkBrush(theme_tokens.danger))
        # The text color, not red: the playhead must stand out from the red saturations.
        self.playhead.setPen(pyqtgraph.mkPen(theme_tokens.text, width=2))
        self.playhead.setHoverPen(pyqtgraph.mkPen(theme_tokens.text, width=4))
        selection_fill = QColor(theme_tokens.accent)
        selection_fill.setAlpha(_SELECTION_ALPHA)
        self.selection.setBrush(pyqtgraph.mkBrush(selection_fill))
        selection_hover = QColor(theme_tokens.accent)
        selection_hover.setAlpha(_SELECTION_ALPHA * 2)
        self.selection.setHoverBrush(pyqtgraph.mkBrush(selection_hover))
        for selection_edge in self.selection.lines:
            selection_edge.setPen(pyqtgraph.mkPen(theme_tokens.accent, width=1))
        if self._clip_band is not None:
            clip_fill = QColor(theme_tokens.accent)
            clip_fill.setAlpha(_SELECTION_ALPHA // 2)
            self._clip_band.setBrush(pyqtgraph.mkBrush(clip_fill))
            for clip_edge in self._clip_band.lines:
                clip_edge.setPen(pyqtgraph.mkPen(theme_tokens.accent, width=2))
        self.gain_label.setColor(theme_tokens.text)
        bottom_axis = self.plot_item.getAxis("bottom")
        bottom_axis.setPen(pyqtgraph.mkPen(theme_tokens.border))
        bottom_axis.setTextPen(pyqtgraph.mkPen(theme_tokens.text_muted))

    def get_saturated_curve_values(self) -> numpy.ndarray:
        """The highest values of the saturated curve (0 where the rush is not saturated)."""
        _times, saturated_maximums = self._saturated_maximum_curve.getOriginalDataset()
        return saturated_maximums if saturated_maximums is not None else numpy.zeros(0)

    def _list_curves(self) -> tuple[pyqtgraph.PlotDataItem, ...]:
        return (
            self._maximum_curve,
            self._minimum_curve,
            self._saturated_maximum_curve,
            self._saturated_minimum_curve,
        )

    def _set_up_plot(self) -> None:
        self.plot_item.hideAxis("left")
        self.plot_item.hideButtons()  # pyqtgraph's own "auto range" button
        self.plot_item.setMenuEnabled(False)
        self.plot_item.setClipToView(True)
        self.plot_item.setDownsampling(auto=True, mode="peak")
        self.view_box.setLimits(yMin=-1.05, yMax=1.05)
        self.view_box.setYRange(-1, 1, padding=0.02)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _zoom_around_playhead(self, scale_factor: float) -> None:
        self.view_box.scaleBy(x=scale_factor, y=1, center=QPointF(self.playhead.value(), 0))

    def _follow_playhead(self, seconds: float) -> None:
        visible_start, visible_end = self.get_visible_time_range()
        if visible_start <= seconds <= visible_end:
            return
        visible_width = visible_end - visible_start
        new_start = seconds - visible_width * _FOLLOW_LEFT_MARGIN
        self.view_box.setXRange(new_start, new_start + visible_width, padding=0)

    def _on_selection_dragged(self, drag_start: float, drag_now: float, is_finished: bool) -> None:
        """A left-drag draws the selection; a drag too short to mean a passage clears it."""
        selection_start, selection_end = sorted(
            (_clamp(drag_start, self._duration_seconds), _clamp(drag_now, self._duration_seconds))
        )
        if is_finished and selection_end - selection_start < _SMALLEST_SELECTION_SECONDS:
            self.clear_selection()
            return
        self._selection_anchor = None
        self.selection.setRegion((selection_start, selection_end))
        self.selection.setVisible(True)
        if is_finished:
            self.refresh_description()

    def _on_playhead_dropped(self) -> None:
        self.seek_requested.emit(float(self.playhead.value()))

    def _on_scene_clicked(self, mouse_event: object) -> None:
        """A left click on the waveform (not a drag, which selects) seeks there and clears the selection."""
        if mouse_event.button() != Qt.MouseButton.LeftButton or self._duration_seconds <= 0:
            return
        clicked_point = self.view_box.mapSceneToView(mouse_event.scenePos())
        self.clear_selection()
        self.seek_requested.emit(_clamp(clicked_point.x(), self._duration_seconds))


def _format_tick(seconds: float, is_under_a_second: bool) -> str:
    time_code = format_time_code(seconds)
    if is_under_a_second:
        return time_code
    whole_seconds_code, _milliseconds = time_code.split(".")
    return whole_seconds_code


def _clamp(seconds: float, duration_seconds: float) -> float:
    return min(max(seconds, 0.0), duration_seconds)
