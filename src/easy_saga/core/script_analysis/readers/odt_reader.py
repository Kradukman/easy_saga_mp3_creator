"""Reader for OpenDocument / LibreOffice scripts (.odt), keeping alignment, bold, italic, indent, style and runs."""

import re
from collections.abc import Iterator
from pathlib import Path

from odf import teletype
from odf.element import Element
from odf.namespaces import TEXTNS
from odf.opendocument import OpenDocument, load
from odf.style import ParagraphProperties, Style, TextProperties

from easy_saga.core.script_analysis.script_line import ScriptLine, TextRun, locate_text_runs

# Local names of the ODF elements holding one line of text: <text:h> and <text:p>.
_TEXT_BLOCK_LOCAL_NAMES = {"h", "p"}
# A margin such as "1.25cm" or "0.5in" is an indent when its number is above zero.
_POSITIVE_LENGTH_PATTERN = re.compile(r"^\s*0*[.,]?0*[1-9]")
# A font size such as "12pt" (sizes in other units or in percent are ignored).
_POINT_SIZE_PATTERN = re.compile(r"^\s*([0-9.]+)\s*pt\s*$")


def read_odt_file(path: Path) -> list[ScriptLine]:
    """Return one ScriptLine per heading, paragraph or soft line break of an .odt file, in order."""
    document = load(str(path))
    styles_by_name = _collect_styles_by_name(document)
    return [
        script_line
        for text_block in _iterate_text_blocks(document.text)
        for script_line in _convert_text_block_to_script_line(text_block, styles_by_name).split_soft_line_breaks()
    ]


def _convert_text_block_to_script_line(
    text_block: Element, styles_by_name: dict[str, Style]
) -> ScriptLine:
    """Read the text and the layout clues of one <text:p> or <text:h>."""
    style_name = text_block.getAttribute("stylename") or ""
    text_alignment = _find_style_property(styles_by_name, style_name, ParagraphProperties, "textalign")
    left_margin = _find_style_property(styles_by_name, style_name, ParagraphProperties, "marginleft")
    block_text = teletype.extractText(text_block)
    return ScriptLine(
        text=block_text,
        is_centered=text_alignment == "center",
        is_bold=_is_text_styled(text_block, styles_by_name, "fontweight", "bold"),
        is_italic=_is_text_styled(text_block, styles_by_name, "fontstyle", "italic"),
        is_indented=bool(_POSITIVE_LENGTH_PATTERN.match(left_margin)),
        style_name=_get_style_display_name(styles_by_name, style_name),
        runs=_read_text_runs(text_block, block_text, styles_by_name),
    )


def _read_text_runs(text_block: Element, block_text: str, styles_by_name: dict[str, Style]) -> tuple[TextRun, ...]:
    """Formatting of each piece of the block: a <text:span> has its style, other text the paragraph's."""
    paragraph_style_name = text_block.getAttribute("stylename") or ""
    formatted_pieces = []
    for child in text_block.childNodes:
        is_span = child.nodeType == child.ELEMENT_NODE and child.qname == (TEXTNS, "span")
        piece_text = teletype.extractText(child) if child.nodeType == child.ELEMENT_NODE else str(child)
        span_style_name = (child.getAttribute("stylename") or "") if is_span else ""
        formatted_pieces.append((piece_text, _build_run_format(styles_by_name, span_style_name, paragraph_style_name)))
    return locate_text_runs(block_text, formatted_pieces)


def _build_run_format(styles_by_name: dict[str, Style], span_style_name: str, paragraph_style_name: str) -> TextRun:
    """Text properties of a span style, falling back on the paragraph style for unset ones."""

    def find_text_property(attribute: str) -> str:
        span_value = _find_style_property(styles_by_name, span_style_name, TextProperties, attribute)
        return span_value or _find_style_property(styles_by_name, paragraph_style_name, TextProperties, attribute)

    underline_style = find_text_property("textunderlinestyle")
    font_size_match = _POINT_SIZE_PATTERN.match(find_text_property("fontsize"))
    return TextRun(
        start=0,
        end=0,
        is_bold=find_text_property("fontweight") == "bold",
        is_italic=find_text_property("fontstyle") == "italic",
        is_underlined=bool(underline_style) and underline_style != "none",
        font_family=find_text_property("fontname") or find_text_property("fontfamily"),
        font_size=float(font_size_match.group(1)) if font_size_match else 0.0,
    )


def _is_text_styled(
    text_block: Element, styles_by_name: dict[str, Style], attribute: str, expected_value: str
) -> bool:
    """True if all visible text of the block has `attribute == expected_value` (e.g. bold).

    The value comes from the paragraph style, or else from the style of the
    <text:span> elements, when every piece of visible text is inside such a span.
    """
    paragraph_style_name = text_block.getAttribute("stylename") or ""
    if _find_style_property(styles_by_name, paragraph_style_name, TextProperties, attribute) == expected_value:
        return True
    has_visible_text = False
    for child in text_block.childNodes:
        if not _has_visible_text(child):
            continue
        has_visible_text = True
        if child.nodeType != child.ELEMENT_NODE or child.qname != (TEXTNS, "span"):
            return False
        span_style_name = child.getAttribute("stylename") or ""
        if _find_style_property(styles_by_name, span_style_name, TextProperties, attribute) != expected_value:
            return False
    return has_visible_text


def _has_visible_text(node: Element) -> bool:
    """True if the node (element or raw text) contains non-blank text."""
    if node.nodeType == node.ELEMENT_NODE:
        node_text = teletype.extractText(node)
    else:
        node_text = str(node)
    return bool(node_text.strip())


def _collect_styles_by_name(document: OpenDocument) -> dict[str, Style]:
    """Index the named styles and the automatic styles (created by direct formatting)."""
    styles_by_name = {}
    for styles_container in (document.styles, document.automaticstyles):
        for style in styles_container.getElementsByType(Style):
            styles_by_name[style.getAttribute("name")] = style
    return styles_by_name


def _find_style_property(
    styles_by_name: dict[str, Style], style_name: str, property_type: type, attribute: str
) -> str:
    """Return a style property (e.g. text alignment), following parent styles; "" if unset."""
    visited_style_names = set()
    while style_name and style_name in styles_by_name and style_name not in visited_style_names:
        visited_style_names.add(style_name)
        style = styles_by_name[style_name]
        for properties in style.getElementsByType(property_type):
            value = properties.getAttribute(attribute)
            if value:
                return value
        style_name = style.getAttribute("parentstylename") or ""
    return ""


def _get_style_display_name(styles_by_name: dict[str, Style], style_name: str) -> str:
    """Return the style name the writer sees in LibreOffice.

    Automatic styles ("P1", "P2"...) only wrap direct formatting: their parent is the real style.
    """
    style = styles_by_name.get(style_name)
    if style is None:
        return style_name
    if style.parentNode is not None and style.parentNode.qname[1] == "automatic-styles":
        parent_style_name = style.getAttribute("parentstylename") or ""
        return _get_style_display_name(styles_by_name, parent_style_name) if parent_style_name else ""
    return style.getAttribute("displayname") or style_name


def _iterate_text_blocks(parent_element: Element) -> Iterator[Element]:
    """Yield every heading and paragraph below `parent_element`, in document order.

    Containers (lists, tables, sections) are explored recursively. A paragraph is
    not explored further: its nested text is already extracted with it.
    """
    for child in parent_element.childNodes:
        if child.nodeType != child.ELEMENT_NODE:
            continue
        namespace, local_name = child.qname
        if namespace == TEXTNS and local_name in _TEXT_BLOCK_LOCAL_NAMES:
            yield child
        else:
            yield from _iterate_text_blocks(child)
