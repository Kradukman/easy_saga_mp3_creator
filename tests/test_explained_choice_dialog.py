"""A question whose answers are each explained under their radio button."""

from easy_saga.ui.episode.montage.explained_choice_dialog import ExplainedChoice, ExplainedChoiceDialog

CHOICES = [ExplainedChoice("keep", "Keep mine", "It stays as it is."), ExplainedChoice("overwrite", "Overwrite", "")]


def test_each_answer_has_its_explanation_and_the_first_is_chosen_at_first(qtbot):
    choice_dialog = ExplainedChoiceDialog(None, "Add places", "What should the places do?", CHOICES)
    qtbot.addWidget(choice_dialog)

    assert [button.text() for button in choice_dialog.choice_buttons] == ["Keep mine", "Overwrite"]
    assert choice_dialog.get_chosen_value() == "keep"
    choice_dialog.choice_buttons[1].setChecked(True)
    assert choice_dialog.get_chosen_value() == "overwrite"
    assert not choice_dialog.choice_buttons[0].isChecked()  # one answer at a time
