"""The default color of each kind of take: Good green, Bad red, Improvisation orange, Blooper yellow, Not a take black,
Outtake grey. The Rushes dots and the montage's take tracks and clips start with them; the user may change them
(`ui/common/take_colors.py`)."""

from easy_saga.core.episode.rushes.rush_transcript import TakeKind

DEFAULT_TAKE_KIND_COLORS = {
    TakeKind.GOOD: "#2e9e44",
    TakeKind.BAD: "#d64541",
    TakeKind.IMPROVISATION: "#f08c00",
    TakeKind.BLOOPER: "#f2c200",
    TakeKind.NOT_A_TAKE: "#000000",
    TakeKind.OUTTAKE: "#9aa0a6",
}
