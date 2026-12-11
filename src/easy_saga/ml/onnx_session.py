"""ONNX models and their tokenizers loaded one way: on the CPU, with the number of cores the user chose."""

from pathlib import Path

import onnxruntime
from tokenizers import Tokenizer


def build_cpu_session(model_path: Path, cpu_thread_count: int | None = None) -> onnxruntime.InferenceSession:
    """`cpu_thread_count` None: onnxruntime's own choice (every core)."""
    session_options = onnxruntime.SessionOptions()
    if cpu_thread_count is not None:
        session_options.intra_op_num_threads = max(1, cpu_thread_count)
    return onnxruntime.InferenceSession(str(model_path), session_options, providers=["CPUExecutionProvider"])


def load_tokenizer(tokenizer_path: Path) -> Tokenizer:
    """The tokenizer of a model, from its `tokenizer.json`."""
    return Tokenizer.from_file(str(tokenizer_path))
