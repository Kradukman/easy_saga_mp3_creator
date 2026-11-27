"""Ask a small local LLM which of a few labels fits a text best.

Re-ranking, not free generation: the model reads the question, and we compare the
probabilities it gives to the first token of each allowed label. The answer is
therefore always one of the labels, with a confidence, in a single forward pass
(~0.3 s on a laptop CPU with Qwen2.5-0.5B-Instruct int8).
It can also answer a few words freely (`answer_briefly`: one forward pass per word piece, ~0.1 s each), used to
propose the English of a word, which the user then checks.
The model is loaded on the first call, not when the app starts.
"""

import threading
from pathlib import Path

import numpy
import onnxruntime
from tokenizers import Tokenizer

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

    model_name = "qwen2.5-0.5b-instruct-int8"

    def __init__(self, model_folder: Path) -> None:
        self._model_folder = model_folder
        self._loading_lock = threading.Lock()
        self._session: onnxruntime.InferenceSession | None = None
        self._tokenizer: Tokenizer | None = None

    def answer_briefly(self, system_message: str, question: str, largest_token_count: int = 8) -> str:
        """The model's short answer (greedy, up to `largest_token_count` tokens, stopped at a line end or a full
        stop)."""
        self._load_model_once()
        prompt_text = _CHAT_PROMPT_TEMPLATE.format(system_message=system_message, question=question)
        prompt_token_ids = self._tokenizer.encode(prompt_text).ids[-_MAX_PROMPT_TOKENS:]
        end_token_id = self._tokenizer.token_to_id("<|im_end|>")
        answer_token_ids: list[int] = []
        for _ in range(largest_token_count):
            next_token_id = int(self._compute_next_token_logits(prompt_token_ids + answer_token_ids).argmax())
            next_text = self._tokenizer.decode([next_token_id])
            if next_token_id == end_token_id or "\n" in next_text or next_text.strip() == ".":
                break
            answer_token_ids.append(next_token_id)
        return self._tokenizer.decode(answer_token_ids).strip()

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
            self._tokenizer = Tokenizer.from_file(str(self._model_folder / "tokenizer.json"))
            self._session = onnxruntime.InferenceSession(
                str(self._model_folder / "model.onnx"), providers=["CPUExecutionProvider"]
            )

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
        expected_input_names = {model_input.name for model_input in self._session.get_inputs()}
        model_inputs = {name: value for name, value in model_inputs.items() if name in expected_input_names}
        logits = self._session.run(["logits"], model_inputs)[0]  # (1, tokens, vocabulary)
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
