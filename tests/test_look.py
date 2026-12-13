"""Tests for the live map of the office: which box and which wire lights up when."""

import re

import pytest

from app.look import office_map

BOXES = ["Supervisor", "Records desk", "Policies desk", "Actions desk"]


def boxes(html):
    """{"Records desk": ("working", "looks in the database"), ...}"""
    found = re.findall(r'<div class="desk (\w*)"><i></i><div><b>(.*?)</b><small>(.*?)</small>', html)
    return {name: (state, words) for state, name, words in found}


def wires(html):
    """The state of the six wires: three go to the desks, three come back."""
    return re.findall(r'<path class="(\w*)"', html)


def test_before_the_work_starts_everything_is_dark():
    html = office_map({})
    assert boxes(html) == {"Supervisor": ("", "picks the right desk"), "Records desk": ("", "looks in the database"),
                           "Policies desk": ("", "reads the bank's rules"), "Actions desk": ("", "prepares, never does"),
                           "Answer": ("", "puts it together")}
    assert wires(html) == [""] * 6


def test_two_desks_light_up_at_the_same_time():
    html = office_map({"supervisor": ("done", 1.23), "sql_desk": ("working", 0.0), "docs_desk": ("done", 4.56)})
    assert boxes(html)["Supervisor"] == ("done", "done in 1.2 s")
    assert boxes(html)["Records desk"] == ("working", "looks in the database")
    assert boxes(html)["Policies desk"] == ("done", "done in 4.6 s")
    assert wires(html) == ["working", "done", "", "", "working", ""]  # only the desk that is ready sends its slip on


def test_the_answer_box_works_while_the_slips_are_put_together():
    html = office_map({"supervisor": ("done", 1), "sql_desk": ("done", 1), "combine": ("working", 0)})
    assert boxes(html)["Answer"][0] == "working"


def test_at_the_end_the_desks_that_were_not_asked_are_faded():
    html = office_map({"supervisor": ("done", 1), "sql_desk": ("done", 2), "combine": ("done", 0)}, "done")
    assert [boxes(html)[name][0] for name in BOXES] == ["done", "done", "skipped", "skipped"]
    assert boxes(html)["Answer"] == ("done", "ready")
    assert wires(html) == ["done", "skipped", "skipped", "done", "", ""]


@pytest.mark.parametrize("ending, box, wire", [("waiting", ("waiting", "must say yes first"), "waiting"),
                                               ("decided", ("done", "decided"), "done")])
def test_an_action_ends_with_a_person(ending, box, wire):
    html = office_map({"supervisor": ("done", 1), "actions_desk": ("done", 1), "approval": ("waiting", 0)}, ending)
    assert boxes(html)["You"] == box and "Answer" not in boxes(html)
    assert wires(html)[5] == wire


def test_a_desk_that_never_finished_turns_red():
    html = office_map({"supervisor": ("working", 0)}, "failed")
    assert boxes(html)["Supervisor"][0] == "failed"
    assert boxes(html)["Answer"] == ("failed", "not this time")
