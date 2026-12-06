"""Tests for the policy chunker (no AI, no internet)."""

import pytest

from src.docs_agent.chunker import chunk_document, load_chunks, split_sections

SAMPLE = """# Sample Policy

An intro line that belongs to no section.

## First rule

Line one.
Line two.

## Empty section

## Second rule

Only one line.
"""


def test_split_sections_finds_the_title_and_every_section():
    title, sections = split_sections(SAMPLE)
    assert title == "Sample Policy"
    assert sections == [
        ("First rule", "Line one.\nLine two."),
        ("Empty section", ""),
        ("Second rule", "Only one line."),
    ]


def test_chunk_document_builds_one_chunk_per_section_and_skips_empty_ones():
    chunks = chunk_document(SAMPLE, "sample.md")
    assert [c["id"] for c in chunks] == ["sample-01", "sample-03"]
    first = chunks[0]
    assert first["source"] == "sample.md"
    assert first["title"] == "Sample Policy"
    assert first["section"] == "First rule"
    assert first["text"] == "Sample Policy > First rule\n\nLine one.\nLine two."
    assert "intro line" not in " ".join(c["text"] for c in chunks)


@pytest.mark.parametrize("markdown, problem", [
    ("## A rule\n\nText.", "no '# ' title"),
    ("# A policy\n\nText but no sections.", "no '## ' sections"),
])
def test_chunk_document_refuses_a_badly_shaped_document(markdown, problem):
    with pytest.raises(ValueError, match=problem):
        chunk_document(markdown, "bad.md")


def test_the_real_policies_give_40_small_chunks_with_unique_ids():
    chunks = load_chunks()
    assert len(chunks) == 40
    assert len({c["id"] for c in chunks}) == 40
    assert len({c["source"] for c in chunks}) == 7
    assert all(len(c["text"]) < 1000 for c in chunks)


def test_a_known_rule_lands_in_the_right_chunk():
    chunks = {c["section"]: c for c in load_chunks()}
    window = chunks["The 60-day dispute window"]
    assert window["source"] == "card_disputes_and_refunds.md"
    assert "within 60 days" in window["text"]