"""Tools ▸ AI analysis…: the LLM is chosen there, and every feature using it then gets the chosen one."""

from easy_saga.ml.model_files import BETTER_LANGUAGE_MODEL, EMBEDDING_MODEL, LIGHT_LANGUAGE_MODEL
from easy_saga.ui.application.ai_analysis_dialog import AiAnalysisDialog
from easy_saga.ui.common.ai_models import get_chosen_language_model, get_shared_ai_models


def test_the_light_llm_is_chosen_by_default(qtbot):
    dialog = AiAnalysisDialog()
    qtbot.addWidget(dialog)
    assert get_chosen_language_model() == LIGHT_LANGUAGE_MODEL
    assert dialog.models_box._models == (EMBEDDING_MODEL, LIGHT_LANGUAGE_MODEL.spec)


def test_choosing_the_better_llm_shows_its_download_and_is_used_everywhere(qtbot):
    dialog = AiAnalysisDialog()
    qtbot.addWidget(dialog)
    dialog._language_model_radios[BETTER_LANGUAGE_MODEL.key].setChecked(True)

    assert get_chosen_language_model() == BETTER_LANGUAGE_MODEL
    assert dialog.models_box._models == (EMBEDDING_MODEL, BETTER_LANGUAGE_MODEL.spec)
    assert "1.5B" in dialog._language_model_radios[BETTER_LANGUAGE_MODEL.key].text()
    assert get_shared_ai_models().label_reranker.model_name == BETTER_LANGUAGE_MODEL.spec.name


def test_both_llms_share_one_answer_cache(qtbot):
    light_models = get_shared_ai_models()
    dialog = AiAnalysisDialog()
    qtbot.addWidget(dialog)
    dialog._language_model_radios[BETTER_LANGUAGE_MODEL.key].setChecked(True)
    better_models = get_shared_ai_models()

    assert better_models.result_cache is light_models.result_cache  # one writer of the cache file
    assert better_models.label_reranker.model_name != light_models.label_reranker.model_name
