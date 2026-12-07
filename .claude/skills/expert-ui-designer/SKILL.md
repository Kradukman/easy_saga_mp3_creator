---
name: expert-ui-designer
description: Expert UI / graphic designer of this project (Easy Saga MP3 Creator). Use for any visual or design work on the PySide6 app — styling, colors, spacing, typography, icons, a new screen, panel or dialog, a theme to add or change, "make it prettier", "it looks cramped", a design review or a UI pass. Holds the design system (theme tokens, spacing scale, type scale), how themes work and can be added or customized, and a review checklist. Builds on expert-gui-pyside-developer, which keeps the code rules.
---

# Expert UI / graphic designer

**First apply the `expert-gui-pyside-developer` skill** (and through it `expert-python-developer`):
code architecture, translations, performance. This skill adds the visual design rules.

## 1. Design principles

- **The script is the hero.** The chrome (sidebar, toolbars, tabs, status bar) stays calm and quiet so the
  text and the audio stand out. No decoration that does not help the user act.
- **Hierarchy by size, weight and contrast**, not by boxes and borders. Prefer whitespace to separators;
  use a 1 px `border` line only where two surfaces meet.
- **One accent color**: primary buttons, selection, focus ring, the current tab. Everything else is neutral.
  Semantic colors (`danger`, `warning`, `success`) only for what they mean.
- **Generous, regular spacing** on a 4 px grid (scale below). Aligned edges: labels, fields and buttons of a
  panel line up on the same left edge.
- **Consistency over novelty**: the same kind of control looks and behaves the same everywhere.
- **Light and dark are equal citizens**: every change is checked in both.

## 2. Design tokens (the only source of colors, spacing and type)

Colors come from the active theme: `current_tokens()` in `ui/common/theme/active_theme.py` (the `ThemeTokens`
fields are defined in `theme_tokens.py`). A widget drawn in code (not by the QSS) reads them again on a palette
change: `follow_changes(self, on_palette_change=self.apply_theme_colors)`.

| Role | Used for |
|---|---|
| `window` | window background, page background |
| `surface` | inputs, lists, tables, the editor paper |
| `surface_alt` | sidebar, toolbars, headers, find bar |
| `border` | lines between surfaces, input outlines |
| `text`, `text_muted` | main text; secondary text, placeholders, status bar |
| `accent`, `accent_text`, `accent_soft` | primary action, selection, focus; text on accent; hover / soft selection |
| `danger`, `warning`, `success` | errors, spelling; "to check"; done (a character whose every dialog is recorded) |
| `match`, `match_current` | find results; the current result |

Spacing: `ui/common/theme/spacing.py` — `SPACING_XS=4`, `SPACING_S=8`, `SPACING_M=12`, `SPACING_L=16`,
`SPACING_XL=24`. Pages and dialogs use `apply_page_margins(layout)` / `apply_dialog_margins(layout)`.

Waveform (`waveform_view.py`): `surface` background, `accent` line and fill (alpha 170), `text` playhead
(never red: it must stand out from the saturations), `border` / `text_muted` for the time axis, `danger` for the
saturated (clipped) parts. A problem found in content is told with the `"danger"` text role (a label or a flat
button, e.g. "3 saturations", which goes to the next one).

Radius: from the theme (`radius`, default 6 px; small elements use `radius - 2`).

Type scale (relative to the app font): base; small (0.9×, muted); section header (bold);
title (1.25×, bold) — set through the `role` property (`"title"`, `"section"`, `"muted"`), styled in the QSS.

## 3. Rules

- **Never write a hex color or a pixel margin in a feature file.** Use the tokens and the spacing constants.
  Exceptions, because they are content and not chrome: line-type colors (`line_type_presentation.py`),
  the user's highlight and text colors. `tests/test_code_quality.py` checks it.
- **All QSS lives in `ui/common/theme/`** (`theme_base.qss` for every theme, `theme_custom.qss` for the custom-styled
  ones, filled with the tokens by `theme_stylesheet.py`), applied once to the whole app. A widget never
  calls `setStyleSheet`; for a variant or a state it sets a dynamic property and the QSS styles it:
  `widget.setProperty("role", "primary")`, `"title"`, `"section"`, `"muted"`, `"toolbar"`;
  for a state that changes, `set_style_state(widget, "dropTarget", True)` (it repolishes).
- **Primary action**: one per dialog, `role="primary"`, on the right of the button row (Qt's
  `QDialogButtonBox` already orders buttons per platform).
- **Dialogs**: `apply_dialog_margins`, a `QFormLayout` for label/field pairs, `QGroupBox` only when there are
  2 or more groups.
- **Toolbars**: a `QFrame` with `role="toolbar"`, label/field pairs grouped, `SPACING_M` between groups,
  `QToolButton.setAutoRaise(True)` for icon or text actions.
- **Transient tools float over the content, on demand** (find / replace, like VS Code): a `role="bar"` panel
  in no layout, opened by its shortcut and a button, closed by Esc and ×. They never take a toolbar row nor
  add to a minimum width; toolbars go above splitters so they never limit how wide a side panel can be.
- **Rows of controls wrap** (`ui/common/flow_layout.py`: `FlowLayout`, `build_control_group` for a label and its
  field): a narrow area gives taller rows, never a minimum width that blocks a splitter. Long texts that would
  widen a panel (a font list, a section title) get a compact width (`compact_font_combo`, a minimum width).
- **Text columns shrink with their area** (e.g. the editor wraps at the page width or narrower): never a
  side scroll bar, never a minimum width that blocks a splitter.
- **Tables look and behave alike** (`ui/common/tables/`, see `expert-gui-pyside-developer` § 1b): resizable columns
  fitted to their content, whole-row selection, alternating rows; a value picked from a set opens as a list by a click
  on its cell and in the right-click menu; kinds of take show their color dot (`take_kind_presentation.py`).
- **Icons**: from `QStyle.standardIcon` or drawn once in code (color squares); never a mix of icon sets.
- **Focus is always visible** (accent ring on inputs, keyboard rows).
- **Performance first** (see `expert-gui-pyside-developer` § 7): no `QGraphicsEffect`, no per-item
  stylesheet, no animation on lists, the editor or the waveform.

## 4. Themes: switch, add, customize

- A theme is a JSON file: `{"name": "...", "radius": 6, "light": {tokens}, "dark": {tokens}}`.
  Every key is optional: a missing token falls back to the built-in **Studio** theme.
- Built-in themes: `src/easy_saga/ui/common/theme/themes/` (`studio.json` default, `classic.json` near-native).
- User themes: the folder opened by Settings ▸ General ▸ **Open themes folder** (`AppDataLocation/themes/`);
  drop a `.json` there, then **Reload themes**. The file name is the theme id.
- The appearance (System / Light / Dark) picks the `light` or `dark` set; the **Accent color** setting
  overrides `accent` for any theme.
- Adding a token: add it to `ThemeTokens`, to both sets of `studio.json` (and `classic.json`), then use it in
  the QSS as `{token_name}`.

## 5. Review checklist (before finishing any UI change)

1. Light **and** dark checked (screenshots below).
2. Contrast ≥ 4.5:1 for text on its background and for `accent_text` on `accent` (`tests/test_theme_tokens.py`).
3. Hover, pressed, disabled and focus states exist and are distinguishable.
4. French strings (longer) do not truncate: labels have room, no fixed widths on text.
5. Spacing on the scale, edges aligned, one primary action per dialog.
6. No hex color or `setStyleSheet` added in a feature file.
6c. A new audio block inherits `AudioBlock` (same card, waveform, controller and volume as the others).
6b. A new table is a `DataTable` (or has `attach_table_behavior`): its columns can be dragged, its lists open the same
    way as the others.
7. Scrolling a long script and switching tabs are still instant.
8. The `expert-accessibility` checklist (names, keyboard way, focus, color never alone, Accessible theme).

## 6. Look at it

`.venv/bin/python scripts/screenshot_ui.py <out_dir>` builds the window offscreen with a sample episode
and saves PNGs of the main screens and dialogs, for every theme in light and dark. Read the PNGs and iterate.
Offscreen rendering uses Fusion and a generic font: confirm the final look in the real app (`.venv/bin/easy-saga`).
