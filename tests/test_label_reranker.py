"""The local LLM's free answers: each step runs on the new word piece only, with the cache of the earlier ones."""

from types import SimpleNamespace

import numpy

from easy_saga.ml.label_reranker import LabelReranker
from easy_saga.ml.model_files import LABEL_MODEL, get_model_folder

_END_TOKEN_ID = 0
_VOCABULARY_SIZE = 10


class _FakeTokenizer:
    """Token n is the text "w<n>"; the prompt is 3 tokens; token 0 is the end of the answer."""

    def encode(self, _text, add_special_tokens=True):
        return SimpleNamespace(ids=[7, 8, 9])

    def token_to_id(self, _token):
        return _END_TOKEN_ID

    def decode(self, token_ids):
        return " ".join(f"w{token_id}" for token_id in token_ids)


class _FakeSession:
    """Answers tokens 1, 2, 3 then the end; remembers what each step was given."""

    def __init__(self):
        self.steps = []

    def get_inputs(self):
        return [
            SimpleNamespace(name=name, shape=[1, 2, "past", 4])
            for name in ("input_ids", "attention_mask", "position_ids", "past_key_values.0.key")
        ]

    def get_outputs(self):
        return [SimpleNamespace(name="logits"), SimpleNamespace(name="present.0.key")]

    def run(self, _output_names, model_inputs):
        self.steps.append(model_inputs)
        past_count = model_inputs["past_key_values.0.key"].shape[2]
        new_count = model_inputs["input_ids"].shape[1]
        answer_index = len(self.steps)  # the n-th step gives token n, the 4th the end
        logits = numpy.zeros((1, new_count, _VOCABULARY_SIZE), dtype=numpy.float32)
        logits[0, -1, answer_index if answer_index <= 3 else _END_TOKEN_ID] = 1.0
        present = numpy.zeros((1, 2, past_count + new_count, 4), dtype=numpy.float32)
        return [logits, present]


def _build_fake_reranker(tmp_path):
    reranker = LabelReranker(tmp_path / "qwen-test")
    reranker._session = _FakeSession()
    reranker._tokenizer = _FakeTokenizer()
    return reranker


def test_each_word_piece_is_computed_once_with_the_cache_of_the_earlier_ones(tmp_path):
    reranker = _build_fake_reranker(tmp_path)

    assert reranker.answer("system", "question", largest_token_count=10) == "w1 w2 w3"

    steps = reranker._session.steps
    assert [step["input_ids"].tolist() for step in steps] == [[[7, 8, 9]], [[1]], [[2]], [[3]]]
    assert [step["past_key_values.0.key"].shape[2] for step in steps] == [0, 3, 4, 5]
    assert [step["position_ids"].tolist() for step in steps] == [[[0, 1, 2]], [[3]], [[4]], [[5]]]
    assert [step["attention_mask"].shape[1] for step in steps] == [3, 4, 5, 6]


def test_an_answer_stops_at_the_largest_token_count(tmp_path):
    assert _build_fake_reranker(tmp_path).answer("system", "question", largest_token_count=2) == "w1 w2"


def test_the_model_name_is_its_folder_so_answers_of_another_model_are_not_reused(tmp_path):
    assert LabelReranker(tmp_path / "qwen2.5-1.5b-instruct-int8").model_name == "qwen2.5-1.5b-instruct-int8"


def test_the_real_model_answers_the_same_with_the_cache(real_ai_models_folder):
    """The cached steps give the same words as running the whole text at each step (the former way)."""
    reranker = LabelReranker(get_model_folder(LABEL_MODEL, real_ai_models_folder))
    system_message = "Translate the French word into English. Answer with the English word only."
    cached_answer = reranker.answer_briefly(system_message, "grincement", largest_token_count=6)

    prompt_text = (
        f"<|im_start|>system\n{system_message}<|im_end|>\n<|im_start|>user\ngrincement<|im_end|>\n"
        "<|im_start|>assistant\n"
    )
    token_ids = reranker._tokenizer.encode(prompt_text).ids
    answer_token_ids = []
    for _ in range(6):
        next_token_id = int(reranker._compute_next_token_logits(token_ids + answer_token_ids).argmax())
        next_text = reranker._tokenizer.decode([next_token_id])
        if next_token_id == reranker._tokenizer.token_to_id("<|im_end|>") or next_text.strip() in (".", ""):
            break
        answer_token_ids.append(next_token_id)
    assert cached_answer == reranker._tokenizer.decode(answer_token_ids).strip()
