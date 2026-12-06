"""Tests for the policy search index. A fake embedder stands in for the real model (fast, no internet)."""

import pytest

import src.docs_agent.index as index
from src.docs_agent.index import build_index, keyword_search, tokenize, vector_search

WORDS = ["card", "loan", "fee", "dispute"]


def fake_embed_texts(texts):
    """A toy 'meaning': how often each of 4 topic words appears (+0.01 so no list is all zeros)."""
    return [[text.lower().count(word) + 0.01 for word in WORDS] for text in texts]


def chunk(number, section, text):
    return {"id": f"test-{number:02d}", "source": "test.md", "title": "Test Policy", "section": section, "text": text}


CHUNKS = [
    chunk(1, "Cards", "A card card card is a debit card."),
    chunk(2, "Loans", "A loan loan is repaid every month."),
    chunk(3, "Fees", "The statement fee fee depends on the frequency."),
]


@pytest.fixture
def tiny_index(tmp_path, monkeypatch):
    """A real ChromaDB index in a temporary folder, built from 3 chunks with the fake embedder."""
    monkeypatch.setattr(index, "embed_texts", fake_embed_texts)
    monkeypatch.setattr(index, "embed_query", lambda question: fake_embed_texts([question])[0])
    build_index(CHUNKS, path=tmp_path)
    return tmp_path


def test_tokenize_lowercases_and_drops_filler_words_and_punctuation():
    assert tokenize("What is the FEE for a Gold card?") == ["fee", "gold", "card"]


def test_build_index_stores_every_chunk_with_its_labels(tiny_index):
    stored = index.get_collection(tiny_index).get(ids=["test-02"])
    assert index.get_collection(tiny_index).count() == 3
    assert stored["metadatas"][0] == {"source": "test.md", "title": "Test Policy", "section": "Loans"}
    assert stored["documents"][0] == "A loan loan is repaid every month."


def test_building_again_replaces_the_old_chunks(tiny_index):
    assert keyword_search("statement fee", path=tiny_index)[0]["section"] == "Fees"
    assert build_index(CHUNKS[:2], path=tiny_index) == 2
    assert [hit["id"] for hit in keyword_search("statement fee", path=tiny_index)] == ["test-01", "test-02"]


def test_vector_search_puts_the_closest_meaning_first(tiny_index):
    hits = vector_search("loan", k=3, path=tiny_index)
    assert hits[0]["section"] == "Loans"
    assert hits[0]["similarity"] > hits[1]["similarity"]
    assert set(hits[0]) == {"id", "source", "title", "section", "text", "similarity"}


def test_keyword_search_puts_the_best_word_match_first(tiny_index):
    hits = keyword_search("Which fee applies?", k=2, path=tiny_index)
    assert [hit["section"] for hit in hits] == ["Fees", "Cards"]
    assert hits[0]["score"] > 0
    assert hits[1]["score"] == 0