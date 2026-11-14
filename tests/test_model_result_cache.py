"""Tests for the cache of model answers."""

from easy_saga.ml.model_result_cache import CachingLabelReranker, CachingTextEmbedder, ModelResultCache


class CountingEmbedder:
    model_name = "fake-embedder"

    def __init__(self) -> None:
        self.embedded_texts: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.embedded_texts.extend(texts)
        return [[float(len(text)), 0.0] for text in texts]


class CountingReranker:
    model_name = "fake-reranker"

    def __init__(self) -> None:
        self.question_count = 0

    def rank_labels(self, question: str, labels: list[str]) -> list[float]:
        self.question_count += 1
        return [0.8, 0.2]


def test_embeddings_are_computed_once_and_survive_a_restart(tmp_path):
    cache_path = tmp_path / "ai_cache.json"
    counting_embedder = CountingEmbedder()
    result_cache = ModelResultCache(cache_path)
    caching_embedder = CachingTextEmbedder(counting_embedder, result_cache)
    assert caching_embedder.embed(["porte", "pluie", "porte"]) == [[5.0, 0.0], [5.0, 0.0], [5.0, 0.0]]
    assert counting_embedder.embedded_texts == ["porte", "pluie"]
    caching_embedder.embed(["pluie"])
    assert counting_embedder.embedded_texts == ["porte", "pluie"]
    result_cache.save()

    restarted_embedder = CountingEmbedder()
    CachingTextEmbedder(restarted_embedder, ModelResultCache(cache_path)).embed(["porte"])
    assert restarted_embedder.embedded_texts == []


def test_reranker_answers_are_cached_per_question_and_labels(tmp_path):
    counting_reranker = CountingReranker()
    caching_reranker = CachingLabelReranker(counting_reranker, ModelResultCache(tmp_path / "ai_cache.json"))
    assert caching_reranker.rank_labels("Question?", ["sound", "indication"]) == [0.8, 0.2]
    caching_reranker.rank_labels("Question?", ["sound", "indication"])
    assert counting_reranker.question_count == 1
    caching_reranker.rank_labels("Question?", ["music", "indication"])
    assert counting_reranker.question_count == 2


def test_unreadable_cache_file_starts_empty(tmp_path):
    cache_path = tmp_path / "ai_cache.json"
    cache_path.write_text("not json", encoding="utf-8")
    assert ModelResultCache(cache_path).get("model", "text") is None
