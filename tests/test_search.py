"""Tests for hybrid search, the reranker step and the gate. A fake reranker stands in for the real model."""

import pytest

import src.docs_agent.search as search
from src.docs_agent.search import RRF_K, rerank, rrf_fuse, search_policies


def hit(chunk_id, **labels):
    return {"id": chunk_id, "text": f"text of {chunk_id}", **labels}


class FakeReranker:
    """Gives each (question, text) pair a fixed score, looked up by the chunk's text."""

    def __init__(self, scores):
        self.scores = scores

    def predict(self, pairs):
        return [self.scores[text] for _question, text in pairs]


def use_fake_reranker(monkeypatch, scores):
    monkeypatch.setattr(search, "get_reranker", lambda: FakeReranker(scores))


def test_rrf_gives_one_over_k_plus_rank_points():
    fused = rrf_fuse([[hit("a"), hit("b")]])
    assert [c["rrf_score"] for c in fused] == [round(1 / (RRF_K + 1), 5), round(1 / (RRF_K + 2), 5)]


def test_rrf_puts_a_chunk_found_by_both_lists_above_a_chunk_found_by_one():
    by_meaning = [hit("x"), hit("y")]
    by_words = [hit("y"), hit("z")]
    assert [c["id"] for c in rrf_fuse([by_meaning, by_words])] == ["y", "x", "z"]


def test_rrf_keeps_the_labels_from_both_lists():
    fused = rrf_fuse([[hit("a", similarity=0.8)], [hit("a", score=4.2)]])
    assert fused[0]["similarity"] == 0.8
    assert fused[0]["score"] == 4.2


def test_rerank_sorts_by_the_reranker_and_keeps_only_top_n(monkeypatch):
    use_fake_reranker(monkeypatch, {"text of a": -3.0, "text of b": 5.0, "text of c": 1.0})
    best = rerank("question?", [hit("a"), hit("b"), hit("c")], top_n=2)
    assert [(c["id"], c["rerank_score"]) for c in best] == [("b", 5.0), ("c", 1.0)]


def test_rerank_of_nothing_is_nothing_and_loads_no_model(monkeypatch):
    monkeypatch.setattr(search, "get_reranker", lambda: pytest.fail("the model should not be loaded"))
    assert rerank("question?", []) == []


@pytest.mark.parametrize("best, found", [(2.5, True), (-7.0, True), (-7.5, False)])
def test_the_gate_decides_found_from_the_best_score(monkeypatch, best, found):
    monkeypatch.setattr(search, "hybrid_search", lambda question, path: [hit("a"), hit("b")])
    use_fake_reranker(monkeypatch, {"text of a": best, "text of b": best - 1})
    result = search_policies("question?", gate=-7.0)
    assert result["found"] is found
    assert result["best_score"] == best
    assert [c["id"] for c in result["chunks"]] == ["a", "b"]


def test_an_empty_index_means_not_found(monkeypatch):
    monkeypatch.setattr(search, "hybrid_search", lambda question, path: [])
    result = search_policies("question?")
    assert result == {"question": "question?", "found": False, "best_score": None, "chunks": []}