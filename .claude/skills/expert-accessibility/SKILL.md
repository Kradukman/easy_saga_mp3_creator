---
name: expert-accessibility
description: Accessibility rules of this project (Easy Saga MP3 Creator), from EN 301 549 v3.2.1 (WCAG 2.1 AA for software). Use before adding or changing any widget, dialog, menu, color, icon, drag and drop or keyboard behavior under src/easy_saga/ui/, and for any theme work. Holds what the standard asks of this app, how the app meets it (screen reader names, keyboard ways, focus, color never alone, contrast, text size, the Accessible theme, the system's contrast preference) and the checks. Builds on expert-gui-pyside-developer and expert-ui-designer.
---

# Expert accessibility

**First apply `expert-gui-pyside-developer` and `expert-ui-designer`.** This skill adds what makes the app usable
with a screen reader, a keyboard only, low vision or color blindness. These rules hold in **every** theme: only the
look (contrast, focus width, text size, symbols) is the Accessible theme's job.

## 1. What the standard asks of this app

EN 301 549 v3.2.1 (2021-03), the European standard for public procurement of ICT:
- **5.2** an accessibility feature may be switched on, if the switch itself is reachable without the need it serves
  (Settings ▸ General ▸ Theme is a labelled combo box: it is);
- **11.1–11.4** = WCAG 2.1 level A and AA applied to software (text alternatives, keyboard, contrast, focus, names);
- **11.5** the app works with assistive technology through the platform's accessibility API (Qt's `QAccessible`:
  VoiceOver on macOS, NVDA / Narrator on Windows): every control has a name, a role, a state and a value;
- **11.7** the app follows the user's system settings (contrast preference, text size);
- **12** documentation says how to use the accessibility features: the accessibility statement,
  `src/easy_saga/help/accessibility.<language>.md` (Help ▸ Accessibility…, `ui/application/accessibility_dialog.py`).
  **Keep it true**: a new accessibility feature, key or known limit goes in both files (English and French).

Out of scope today (say so if asked): a manual audit with VoiceOver / NVDA.
Not required by AA: bigger click targets (WCAG 2.5.5 is AAA).

## 2. Names: every control is read by a screen reader

- A control's name comes from, in order: its own text (a button's, a check box's), its form label (`QFormLayout`
  row label or `QLabel.setBuddy`), else `setAccessibleName(...)`.
- An icon-only button, a color swatch, a search field without a label, a spin box outside a form: set
  `setAccessibleName` **in `retranslate`**, with the same words as its tooltip (translated, follows the language).
- Shared widgets name themselves (swatches, table buttons, search fields, area bars): a feature only gives the words.
- `tests/test_accessible_names.py` walks the main window, Settings and the Sound library and fails on any visible
  focusable control whose accessible name is empty. Never weaken it: name the control.

## 3. Keyboard: everything works without a mouse

- Every action has a keyboard way: a button reachable with Tab, a menu item, or a shortcut.
- **Every drag and drop has a keyboard way** (a right-click action, a Move up / Move down, a "Move to ▸" menu):
  - context menus open from the keyboard: Shift+F10 and the Menu key, app-wide (`ui/common/keyboard_context_menu.py`);
  - reorderable lists and tables: Alt+↑ / Alt+↓ (`ui/common/tables/row_drag.py` and the navigation tree);
  - docking: the area bar's menu ▸ Move to ▸ (`ui/common/docking/`);
  - dropped files: the matching Open / Add / Browse… action;
  - the waveform (`ui/common/waveform_keyboard.py`): Shift+←/→ select, ↑/↓ volume, [ / ] clip edges, Home / End,
    + − 0 zoom; its state and each key's result are said (`waveform_accessibility.py`): a new waveform gesture gets
    a key there.
- No keyboard trap: Esc closes what opened, and the focus can always leave a widget by the keyboard (a widget that
  uses Tab itself, as the script editor for line types, needs another way out: check it when changing its keys).
- Tab order follows the reading order (left to right, top to bottom); fix it with `QWidget.setTabOrder` when a layout
  is built out of order.

## 4. Focus is always visible

- The focused control has an outline from the theme (`$focus`, `${focus_width}px` in the QSS templates). Never
  remove it, never `outline: none`, never `setFocusPolicy(NoFocus)` on something that acts.
- Custom painted widgets draw their own focus (a rectangle in `$focus`) when they take focus.

## 5. Color is never alone

- A color that means something (take kind, completeness, line type, danger / warning / success) always comes with a
  word, a symbol or a shape: the kind's name beside its dot, the counts beside a completeness mark and a symbol on
  it (`color_icons` symbols, drawn when the theme has `marks_with_symbols`), the line type's tag or name.
- Colors with meaning are **theme tokens** (`theme_tokens.ThemeTokens`), never a hex in a feature file. The user's own
  colors (color picker, highlight colors) stay the user's.

## 6. Contrast

- Text (and icons that carry meaning without a word) ≥ 4.5:1 on its background; large text (≥ 18 pt, or 14 pt bold)
  ≥ 3:1; borders of fields and buttons, focus outline, marks ≥ 3:1 against what is around them.
- Disabled controls are exempt (WCAG), but stay readable.
- The **Accessible** theme meets every ratio in light and dark; `tests/test_theme_tokens.py` checks it with
  `contrast_ratio`. Other themes keep their look (they are not claimed to conform).

## 7. Text size

- Sizes are relative to the app font (`pointSizeF() * factor`), never fixed pixels or points in a widget: they follow
  the theme's `text_scale` (Accessible: larger) and the system's text size.
- Layouts must not clip at a larger size: no fixed heights or widths on text; check French and the Accessible theme.

## 8. The user's system settings

- No theme chosen by the user: the app uses Accessible when the system asks for more contrast
  (`QStyleHints.accessibility().contrastPreference()`, followed live); a theme chosen in Settings always wins.
- Light / dark follows the system (Appearance: System), as today.

## 9. Announcements and changing content

- A result that appears without the focus moving (an analysis done, a project written) is said in a visible status
  text the screen reader can reach (a label, the status bar), not only by a color or an icon.
- Never convey a state only by a change of color (selected, done, failed): add a word or a symbol.

## 10. Review checklist (with the ones of expert-ui-designer)

1. Every new control has a name (text, form label or `setAccessibleName` in `retranslate`); the names test passes.
2. Every new action, drag and drop included, has a keyboard way; Tab reaches it; Shift+F10 opens its menu.
3. Focus visible on it in Studio and Accessible.
4. No color alone; colors with meaning are tokens.
5. Accessible theme: light and dark screenshots (`scripts/screenshot_ui.py`), text not clipped at its larger size.
6. Quick real check when a screen changes a lot: VoiceOver (Cmd+F5) reads it in order, with names.
7. The accessibility statement still says what the app does (§1, clause 12).
