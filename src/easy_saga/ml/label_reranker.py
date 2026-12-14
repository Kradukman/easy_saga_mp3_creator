"""Ask a small local LLM which of a few labels fits a text best.

Re-ranking, not free generation: the model reads the question, and we compare the
probabilities it gives to the first token of each allowed label. The answer is
therefore always one of the labels, with a confidence, in a single forward pass
(~0.3 s on a laptop CPU with Qwen2.5-0.5B-Instruct int8).
It can also answer freely (`answer`, `answer_briefly`): used to propose the English of a word, which the user then
checks, and to check a dictated sentence. Each word piece of the answer is one forward pass over that piece only: the
model keeps what it computed for the earlier ones (its key/value cache), so a sentence takes 0.5–1 s, not 10 s.
The model is loaded on the first call, not when the app starts.
"""

import threading
from pathlib import Path

import numpy
import onnxruntime
from tokenizers import Tokenizer

from easy_saga.ml.model_files import ONNX_MODEL_FILE_NAME, TOKENIZER_FILE_NAME
from easy_saga.ml.onnx_session import build_cpu_session, load_tokenizer

# Qwen2.5 chat format; the answer starts right after the assistant header.
_CHAT_PROMPT_TEMPLATE = (
    "<|im_start|>system\n{system_message}<|im_end|>\n<|im_start|>user\n{question}<|im_end|>\n<|im_start|>assistant\n"
)
_SYSTEM_MESSAGE = "You classify short texts. Answer with exactly one of the allowed words."
_MAX_PROMPT_TOKENS = 1024


class LabelReranker:
    """Ranks labels with a Qwen-style ONNX model stored in `model_folder` (model.onnx + tokenizer.json).

    Thread-safe: the model may be loaded and used from a background thread.
    """

    def __init__(self, model_folder: Path) -> None:
        self.model_name = model_folder.name  # the cache's key: answers of another model are not reused
        self._model_folder = model_folder
        self._loading_lock = threading.Lock()
        self._session: onnxruntime.InferenceSession | None = None
        self._tokenizer: Tokenizer | None = None

    def answer_briefly(self, system_message: str, question: str, largest_token_count: int = 8) -> str:
        """The model's short answer (greedy, up to `largest_token_count` tokens, stopped at a line end or a full
        stop)."""
        return self._generate(system_message, question, largest_token_count, is_stopped_at_full_stop=True)

    def answer(self, system_message: str, question: str, largest_token_count: int) -> str:
        """The model's answer (greedy, up to `largest_token_count` tokens, stopped at its end or a line end): a
        sentence or more."""
        return self._generate(system_message, question, largest_token_count, is_stopped_at_full_stop=False)

    def _generate(
        self, system_message: str, question: str, largest_token_count: int, is_stopped_at_full_stop: bool
    ) -> str:
        self._load_model_once()
        prompt_text = _CHAT_PROMPT_TEMPLATE.format(system_message=system_message, question=question)
        new_token_ids = self._tokenizer.encode(prompt_text).ids[-_MAX_PROMPT_TOKENS:]
        end_token_id = self._tokenizer.token_to_id("<|im_end|>")
        past_key_values = self._build_empty_past_key_values()
        past_token_count = 0
        answer_token_ids: list[int] = []
        for _ in range(largest_token_count):
            next_token_logits, past_key_values = self._run_step(new_token_ids, past_token_count, past_key_values)
            past_token_count += len(new_token_ids)
            next_token_id = int(next_token_logits.argmax())
            next_text = self._tokenizer.decode([next_token_id])
            if next_token_id == end_token_id or "\n" in next_text:
                break
            if is_stopped_at_full_stop and next_text.strip() == ".":
                break
            answer_token_ids.append(next_token_id)
            new_token_ids = [next_token_id]
        return self._tokenizer.decode(answer_token_ids).strip()

    def _run_step(
        self, new_token_ids: list[int], past_token_count: int, past_key_values: dict[str, numpy.ndarray]
    ) -> tuple[numpy.ndarray, dict[str, numpy.ndarray]]:
        """One forward pass over the new tokens only, after the `past_token_count` ones the cache holds.

        Returns the scores of the next token, and the cache now holding the new tokens too.
        """
        input_ids = numpy.array([new_token_ids], dtype=numpy.int64)
        total_token_count = past_token_count + len(new_token_ids)
        model_inputs = {
            "input_ids": input_ids,
            "attention_mask": numpy.ones((1, total_token_count), dtype=numpy.int64),
            "position_ids": numpy.arange(past_token_count, total_token_count, dtype=numpy.int64)[numpy.newaxis, :],
            **past_key_values,
        }
        output_names = [model_output.name for model_output in self._session.get_outputs()]
        model_outputs = dict(
            zip(output_names, self._session.run(output_names, self._keep_expected(model_inputs)), strict=True)
        )
        # The exported model gives the cache back as "present.<layer>.<key|value>", taken as "past_key_values.…".
        next_past_key_values = {
            output_name.replace("present", "past_key_values", 1): output_value
            for output_name, output_value in model_outputs.items()
            if output_name.startswith("present")
        }
        return model_outputs["logits"][0, -1], next_past_key_values

    def _keep_expected(self, model_inputs: dict[str, numpy.ndarray]) -> dict[str, numpy.ndarray]:
        """Only the inputs this exported model asks for (some have no position ids)."""
        expected_input_names = {model_input.name for model_input in self._session.get_inputs()}
        return {name: value for name, value in model_inputs.items() if name in expected_input_names}

    def rank_labels(self, question: str, labels: list[str]) -> list[float]:
        """Probability of each label as the answer to `question` (same order, summing to 1).

        The question must tell the model to answer with one of `labels`.

        Raises:
            ValueError: Two labels start with the same token, so they cannot be told apart.
        """
        self._load_model_once()
        label_token_ids = self._get_first_token_ids(labels)
        prompt_text = _CHAT_PROMPT_TEMPLATE.format(system_message=_SYSTEM_MESSAGE, question=question)
        prompt_token_ids = self._tokenizer.encode(prompt_text).ids[-_MAX_PROMPT_TOKENS:]
        next_token_logits = self._compute_next_token_logits(prompt_token_ids)
        label_logits = next_token_logits[label_token_ids]
        label_probabilities = numpy.exp(label_logits - label_logits.max())
        return (label_probabilities / label_probabilities.sum()).tolist()

    def _load_model_once(self) -> None:
        with self._loading_lock:
            if self._session is not None:
                return
            self._tokenizer = load_tokenizer(self._model_folder / TOKENIZER_FILE_NAME)
            self._session = build_cpu_session(self._model_folder / ONNX_MODEL_FILE_NAME)

    def _get_first_token_ids(self, labels: list[str]) -> list[int]:
        """Token that starts each label; they must all differ."""
        first_token_ids = [self._tokenizer.encode(label, add_special_tokens=False).ids[0] for label in labels]
        if len(set(first_token_ids)) != len(first_token_ids):
            raise ValueError(f"Labels must start with different tokens: {labels}")
        return first_token_ids

    def _compute_next_token_logits(self, prompt_token_ids: list[int]) -> numpy.ndarray:
        """One forward pass over the prompt; return the scores of the token that would come next."""
        input_ids = numpy.array([prompt_token_ids], dtype=numpy.int64)
        model_inputs = {
            "input_ids": input_ids,
            "attention_mask": numpy.ones_like(input_ids),
            "position_ids": numpy.arange(len(prompt_token_ids), dtype=numpy.int64)[numpy.newaxis, :],
        }
        model_inputs.update(self._build_empty_past_key_values())
        logits = self._session.run(["logits"], self._keep_expected(model_inputs))[0]  # (1, tokens, vocabulary)
        return logits[0, -1]

    def _build_empty_past_key_values(self) -> dict[str, numpy.ndarray]:
        """The exported model also expects a (here empty) cache of previous tokens, one per layer."""
        empty_past_key_values = {}
        for model_input in self._session.get_inputs():
            if model_input.name.startswith("past_key_values"):
                # Shape (batch, heads, past tokens, head size): batch 1, no past tokens.
                _batch, head_count, _past_tokens, head_size = model_input.shape
                empty_past_key_values[model_input.name] = numpy.zeros(
                    (1, head_count, 0, head_size), dtype=numpy.float32
                )
        return empty_past_key_values
