"""Checks: look at an answer BEFORE it is shown, warn about anything suspicious, and rate our confidence.

No AI here, only plain rules: free, fast, and the same result every time.

Run it:  python -m src.sql_agent.checks
"""

import pandas as pd

from src.sql_agent.guardrails import MAX_ROWS


def check_result(table):
    """Return a list of warnings (plain English) about the answer table. An empty list means nothing looks wrong."""
    warnings = []
    if len(table) == 0:
        warnings.append("No rows came back. A filter may use a value that does not exist (check names, spelling and dates).")
        return warnings
    if len(table) >= MAX_ROWS:
        warnings.append(f"Only the first {MAX_ROWS:,} rows are shown. There may be more.")
    if len(table) == 1 and table.iloc[0].isna().all():
        warnings.append("The answer is empty (NULL): nothing matched, so the total came out as nothing.")
    duplicates = int(table.duplicated().sum())
    if duplicates:
        warnings.append(f"{duplicates} row(s) are exact copies of other rows. A JOIN may have counted something twice.")
    return warnings


def rate_confidence(result):
    """Sum up everything we know about an answered question as ("high" / "medium" / "low", reasons)."""
    reasons = list(result["warnings"])
    reasons += [f"The AI guessed: {guess}" for guess in result["assumptions"]]
    review = result["review"]
    if review is None:
        reasons.append("Nobody reviewed the SQL.")
    else:
        reasons += [f"The reviewer noticed: {problem}" for problem in review["problems"]]
        if not review["matches"]:
            return "low", ["The reviewer says the SQL does not answer the question."] + reasons
    if reasons:
        return "medium", reasons
    return "high", reasons


if __name__ == "__main__":
    examples = {
        "a normal answer": pd.DataFrame({"card_type": ["classic", "gold", "junior"], "cards": [659, 88, 145]}),
        "no rows": pd.DataFrame({"client_id": []}),
        "a NULL total": pd.DataFrame({"total": [None]}),
        "copied rows": pd.DataFrame({"client_id": [7, 7, 9], "loans": [1, 1, 2]}),
        "cut at the limit": pd.DataFrame({"n": range(MAX_ROWS)}),
    }
    for name, table in examples.items():
        print(f"{name}: {check_result(table) or 'no warnings'}")

    print()
    agrees = {"sql_does": "Counts loans.", "matches": True, "problems": []}
    disagrees = {"sql_does": "Counts loans.", "matches": False, "problems": ["Wrong status."]}
    answers = {
        "all clear": {"warnings": [], "assumptions": [], "review": agrees},
        "one guess": {"warnings": [], "assumptions": ["'Last month' means December 2026."], "review": agrees},
        "reviewer disagrees": {"warnings": [], "assumptions": [], "review": disagrees},
    }
    for name, result in answers.items():
        print(f"{name}: {rate_confidence(result)}")