"""How well a sound matches its script line, said the same way by every player: "Match: 74 %", "Added by you"."""

from PySide6.QtWidgets import QLabel

from easy_saga.ui.common.theme.style_state import set_text_role


class MatchLabel(QLabel):
    """How well a sound matches its line, said the same way by every player."""

    def __init__(self) -> None:
        super().__init__()
        set_text_role(self, "muted")

    def show_match(self, score: float | None, users_text: str = "") -> None:
        """`score`: 0 to 1 (None: not measured); `users_text`: said when the user decided."""
        texts = [self.tr("Match: {0} %").format(round(score * 100))] if score is not None else []
        if users_text:
            texts.append(users_text)
        self.setText(" · ".join(texts))
        self.setVisible(bool(texts))
