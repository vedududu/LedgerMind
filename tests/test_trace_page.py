"""Tests for the trace page. Streamlit's own AppTest runs the page without a browser, on a small made-up notebook."""

from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from src.team import trace
from src.team.trace import all_cases, by_desk, priced, steps_of, write_row

LOANS = {"case_id": "case-1", "question": "How many loans?"}
CARDS = {"case_id": "case-2", "question": "How many cards?"}


@pytest.fixture
def notebook(tmp_path):
    """A notebook with two cases. The second one is newer."""
    path = tmp_path / "trace.db"
    for case, desk, time, seconds, calls, tokens_in, tokens_out in [
            (LOANS, "supervisor", "10:00:00", 1, 1, 800, 100),
            (LOANS, "sql_desk", "10:00:01", 9, 2, 2000, 400),
            (CARDS, "supervisor", "11:00:00", 3, 1, 600, 200)]:
        used = {"calls": calls, "in": tokens_in, "out": tokens_out}
        write_row(path, case, desk, f"2026-12-10 {time}", seconds, used, f"{desk} worked")
    return path


@pytest.fixture
def open_page(monkeypatch):
    def open_with(path):
        monkeypatch.setattr(trace, "by_desk", lambda notebook: by_desk(notebook))  # a page that forgets whose notebook crashes
        monkeypatch.setattr(trace, "cost_in_paise", lambda tokens_in, tokens_out: tokens_out / 100)
        page = AppTest.from_file("../app/trace_page.py", default_timeout=30)
        page.session_state["bank"] = SimpleNamespace(trace=path)  # a fake practice bank: only its notebook matters here
        page.run()
        assert not page.exception
        return page
    return open_with


def test_each_case_is_one_row_with_its_totals_and_the_newest_comes_first(notebook):
    assert all_cases(notebook) == [
        {**CARDS, "started_at": "2026-12-10 11:00:00", "seconds": 3, "tokens_in": 600, "tokens_out": 200},
        {**LOANS, "started_at": "2026-12-10 10:00:00", "seconds": 10, "tokens_in": 2800, "tokens_out": 500}]


def test_a_case_that_woke_up_again_is_the_newest(notebook):
    write_row(notebook, LOANS, "approval", "2026-12-10 12:00:00", 0, {"calls": 0, "in": 0, "out": 0}, "approved by Priya")
    assert [case["case_id"] for case in all_cases(notebook)] == ["case-1", "case-2"]
    assert all_cases(notebook)[0]["started_at"] == "2026-12-10 10:00:00"  # the time it began


def test_each_desk_is_one_row_with_its_averages(notebook):
    assert by_desk(notebook) == [
        {"desk": "sql_desk", "jobs": 1, "seconds": 9, "tokens_in": 2000, "tokens_out": 400},
        {"desk": "supervisor", "jobs": 2, "seconds": 2, "tokens_in": 700, "tokens_out": 150}]


def test_priced_adds_the_cost_and_keeps_the_rest(monkeypatch):
    monkeypatch.setattr(trace, "cost_in_paise", lambda tokens_in, tokens_out: tokens_in + tokens_out / 10)
    assert priced([{"desk": "x", "tokens_in": 5, "tokens_out": 20}]) == [{"desk": "x", "tokens_in": 5, "tokens_out": 20, "paise": 7}]


def test_without_a_notebook_there_is_nothing_and_no_file_is_made(tmp_path):
    path = tmp_path / "trace.db"
    assert (all_cases(path), by_desk(path), steps_of(None, path)) == ([], [], [])
    assert list(tmp_path.iterdir()) == []


def test_the_page_shows_the_averages_two_charts_and_the_newest_case(notebook, open_page):
    page = open_page(notebook)
    assert [(tile.label, tile.value) for tile in page.metric] == [
        ("Cases", "2"), ("Average work time", "6.5 s"), ("Average cost", "3.5 paise")]
    assert [title.value for title in page.subheader] == ["Average seconds for one job", "Average paise for one job"]
    assert len(page.get("vega_lite_chart")) == 2
    assert page.dataframe[0].value[["desk", "seconds", "paise"]].values.tolist() == [["supervisor", 3, 2]]


def test_an_older_case_can_be_chosen(notebook, open_page):
    page = open_page(notebook)
    assert page.selectbox[0].options == ["2026-12-10 11:00:00 · How many cards?", "2026-12-10 10:00:00 · How many loans?"]
    page.selectbox[0].select("case-1").run()
    assert page.dataframe[0].value[["desk", "seconds", "paise"]].values.tolist() == [["supervisor", 1, 1], ["sql_desk", 9, 4]]


def test_an_empty_notebook_gives_a_friendly_message(tmp_path, open_page):
    page = open_page(tmp_path / "trace.db")
    assert page.info[0].value == "No trace yet. Ask a question on the Ask page first."
    assert not page.metric
