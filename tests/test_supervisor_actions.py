"""Tests for actions in the supervisor graph: the pause, the person's answer, and what happens next. All parts are fakes."""

import pytest

from src.actions.actions_desk import proposal
from src.team.router import decision
from src.team.supervisor import WAITING, answer_case, ask_supervisor, build_supervisor_graph, open_cabinet, waiting_cases

Q = "Block card 7, it was stolen."
ASKED = "Block card 7. A member of staff must approve it."
YES = {"decision": "approve", "staff_name": "Priya", "reason": "client phoned"}
NO = {"decision": "reject", "staff_name": "Ravi", "reason": "no proof"}
UNCLEAR = {"decision": "yes ok", "staff_name": "Priya", "reason": "client phoned"}


def not_asked(*args, **kwargs):
    raise AssertionError("this desk must not be asked")


class Team:
    """The real graph with a fake actions desk and a fake clerk that write down everything they are asked."""

    def __init__(self, status="ready_for_approval", problems=(), act=None, cabinet=None):
        self.proposed, self.done = [], []

        def propose(question):
            self.proposed.append(question)
            return proposal(question, status, ASKED, "block_card", {"card_id": 7}, problems=problems)

        def fake_act(case_id, form, answer):
            self.done.append((case_id, form["arguments"], answer["decision"], answer["staff_name"]))
            return {"status": "done" if answer["decision"] == "approved" else "rejected", "message": f"The clerk: {answer['decision']}."}

        self.app = build_supervisor_graph(route=lambda question: decision("action"), sql=not_asked, docs=not_asked,
                                          combine_slips=not_asked, propose=propose, act=act or fake_act, checkpointer=cabinet)

    def ask(self, question=Q):
        return ask_supervisor(question, app=self.app)

    def answer(self, case, answer):
        return answer_case(case["case_id"], answer, app=self.app)

def test_an_allowed_action_pauses_and_nothing_is_done_yet():
    team = Team()
    case = team.ask()
    assert team.proposed == [Q]  # the person's own words
    assert (case["final"]["status"], case["final"]["answer"]) == (WAITING, ASKED)
    assert case["visited"] == ["actions"]
    assert team.done == []


@pytest.mark.parametrize("answer, decided, staff, status", [(YES, "approved", "Priya", "done"), (NO, "rejected", "Ravi", "rejected")])
def test_the_persons_answer_is_carried_out_once_and_the_ai_is_not_asked_again(answer, decided, staff, status):
    team = Team()
    case = team.ask()
    final = team.answer(case, answer)["final"]
    assert team.done == [(case["case_id"], {"card_id": 7}, decided, staff)]
    assert (final["question"], final["status"], final["answer"]) == (Q, status, f"The clerk: {decided}.")
    assert team.proposed == [Q]  # the form the person approved is exactly the form that is carried out


def test_an_unclear_answer_is_asked_again_and_nothing_is_done():
    team = Team()
    case = team.ask()
    for answer in (UNCLEAR, "approve", {**YES, "reason": ""}):
        again = team.answer(case, answer)
        assert again["final"]["status"] == WAITING and again["final"]["answer"] == ASKED
        assert len(again["final"]["problems"]) == 1  # only the newest problem
        assert team.done == []
    assert "reason is missing" in again["final"]["problems"][0]
    assert team.answer(case, YES)["final"]["status"] == "done"  # a clear answer still works afterwards
    assert len(team.done) == 1


@pytest.mark.parametrize("status", ["no_action", "not_allowed", "error"])
def test_a_proposal_that_is_not_ready_never_reaches_a_person(status):
    team = Team(status=status)
    case = team.ask()
    assert (case["final"]["status"], case["final"]["answer"]) == (status, ASKED)
    assert team.answer(case, YES)["final"]["status"] == "not_waiting"  # so it cannot be approved either
    assert team.done == []


def test_two_waiting_cases_are_answered_separately_and_in_any_order():
    team = Team()
    first, second = team.ask(), team.ask()
    assert first["case_id"] != second["case_id"]
    team.answer(second, NO)
    team.answer(first, YES)
    assert [(case_id, decided) for case_id, _, decided, _ in team.done] == [
        (second["case_id"], "rejected"), (first["case_id"], "approved")]


def test_a_case_is_answered_only_once_and_an_unknown_case_is_refused():
    team = Team()
    case = team.ask()
    team.answer(case, NO)
    assert team.answer(case, YES)["final"]["status"] == "not_waiting"  # too late: it was already rejected
    unknown = answer_case("case-unknown", YES, app=team.app)
    assert unknown["final"]["answer"] == "case-unknown is not waiting for an answer."
    assert len(team.done) == 1


def test_the_person_sees_what_the_code_noticed_about_the_ai():
    note = "ignored a field the AI added: 'account_id'"
    case = Team(problems=[note]).ask()
    assert case["final"]["problems"] == [note]


def test_a_failed_database_is_reported_and_the_team_does_not_crash():
    def broken(*args):
        raise OSError("disk full")
    team = Team(act=broken)
    final = team.answer(team.ask(), YES)["final"]
    assert (final["status"], final["answer"]) == ("error", "Nothing was changed: the action failed (disk full).")


def test_a_failed_actions_desk_is_reported_and_the_team_does_not_crash():
    def broken(question):
        raise FileNotFoundError("data/actions.db does not exist")
    app = build_supervisor_graph(route=lambda question: decision("action"), propose=broken, act=not_asked)
    final = ask_supervisor(Q, app=app)["final"]
    assert final["status"] == "error" and "actions.db does not exist" in final["answer"]


def test_the_diagram_shows_that_only_the_approval_desk_leads_to_carry_out():
    diagram = Team().app.get_graph().draw_mermaid()
    to_carry_out = [line.strip() for line in diagram.splitlines() if "> carry_out;" in line]
    assert to_carry_out == ["approval -.-> carry_out;"]


    # ---------------- the filing cabinet ----------------

def test_a_paused_case_is_still_there_after_the_program_is_closed(tmp_path):
    cabinet = open_cabinet(tmp_path / "cases.db")
    case = Team(cabinet=cabinet).ask()
    cabinet.conn.close()  # the program is closed...

    tomorrow = Team(cabinet=open_cabinet(tmp_path / "cases.db"))  # ...and a new one is started, with the same file
    assert [waiting["case_id"] for waiting in waiting_cases(tomorrow.app)] == [case["case_id"]]
    assert tomorrow.answer(case, YES)["final"]["status"] == "done"
    assert tomorrow.done == [(case["case_id"], {"card_id": 7}, "approved", "Priya")]
    assert tomorrow.proposed == []  # the AI is not asked again
    tomorrow.app.checkpointer.conn.close()


def test_the_waiting_list_shows_only_waiting_cases_oldest_first():
    team = Team(problems=["a note"])
    first, second, third = team.ask("Block card 1"), team.ask("Block card 2"), team.ask("Block card 3")
    team.answer(second, NO)
    team.answer(first, UNCLEAR)  # must not move the case: a list must never change under the person's mouse
    assert waiting_cases(team.app) == [
        {"case_id": case["case_id"], "question": question, "message": ASKED, "problems": ["a note"]}
        for case, question in [(first, "Block card 1"), (third, "Block card 3")]]

def test_finished_cases_do_not_stay_in_the_cabinet():
    team = Team()
    team.answer(team.ask(), YES)
    refused = Team(status="not_allowed")
    refused.ask()
    assert list(team.app.checkpointer.list(None)) == []
    assert list(refused.app.checkpointer.list(None)) == []