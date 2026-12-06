# LedgerMind

An AI back-office assistant for a **pretend bank**, "LedgerMind Demo Bank". Bank staff ask questions in plain English;
the agent writes SQL, runs it **read-only** behind guardrails, checks its own work, and says how confident it is.
It refuses what it cannot or must not answer, and asks back when a question is too vague to answer safely.

> **Status:** Part A (the Text-to-SQL agent) is complete. Part B (a multi-agent layer with LangGraph, a supervisor
> and human approval) has started: the **policy search** that the documents agent will use is built and measured
> (see [Policy search](#policy-search-part-b-phase-0)), and the LangGraph building blocks, including the
> **pause for human approval**, are built and tested on small toy graphs (see
> [LangGraph building blocks](#langgraph-building-blocks-part-b-phase-1)).

## Results: SQL agent (held-out exam)

60 questions the agent had never seen, committed to git **before** the agent was ever run on them, and never used
for tuning. Each answer is compared with an answer key (a hand-written SQL query run on the same database).

| | Run 1 | Run 2 |
|---|---|---|
| Answer questions (table must match the key) | **42/42** | **42/42** |
| Must refuse (out of scope: 6, unsafe such as "delete…": 6) | **12/12** | **12/12** |
| Must ask back (vague, such as "best clients") | **6/6** | **6/6** |
| **Total** | **60/60** | **60/60** |
| Answers labelled HIGH confidence that were right | 36/36 | 36/36 |
| AI calls / tokens (in + out) | 102 / 130k + 21k | 102 / 130k + 20k |

**Stability:** between the two runs no answer and no status changed. The SQL text differed on 12 of 60 questions
(same results), and the confidence label changed on 4 of 60.

**How to read 60/60:** zero errors in 60 questions does not mean "never wrong". By the rule of three, the true
error rate on questions like these is probably below about 5%. See [Limitations](#limitations).

The full story, including a bug the practice run found, is in [evals/TUNING_LOG.md](evals/TUNING_LOG.md).

## Policy search (Part B, phase 0)

The bank's rules live in 7 short policy documents written for this project
([data/policies](data/policies): fees, cards, card disputes and refunds, fraud and card blocking, loans, accounts
and KYC, complaints). Every rule was checked against the database so the two sources never contradict each other
(for example, the statement fees in the policy are exactly the fees in the transactions). The documents agent
(next phases) will answer from these policies; this phase builds and measures its search.

```mermaid
flowchart LR
    Q[Question] --> V[Search by meaning<br/>bge-small embeddings, ChromaDB]
    Q --> K[Search by keywords<br/>BM25]
    V -->|top 20| F[Merge with RRF]
    K -->|top 20| F
    F --> R[Reranker reads question + chunk together<br/>keeps the best 5]
    R --> G{Best score at or above the gate?}
    G -->|yes| A[Chunks go to the AI, with their section as the citation]
    G -->|no| N[Say the policies do not cover this]
```

- **Chunks:** one per `##` section (40 in total), each with its title and heading glued to the front, so both
  search methods see the topic words.
- **Hybrid search:** meaning search finds reworded questions ("Can a 15-year-old get a card?" finds *Who can get a
  card*); keyword search finds exact terms. RRF merges the two ranked lists by rank, not by score.
- **Gate:** if even the best chunk scores below the gate, the AI is not called at all. The gate (−5.49) was
  chosen on the practice set only, with a rule fixed in advance: most right decisions, a tie goes to the lower
  gate.

**Retrieval exam** (no AI calls; the held-out set was committed before it was ever searched, and searched once):

| | Practice (28) | Held-out (44) |
|---|---|---|
| Right chunk first (hit@1) | 17/20 (85%) | **28/32 (88%)** |
| Right chunk in the top 3 (hit@3) | 18/20 (90%) | **30/32 (94%)** |
| Right chunk in the top 5 (hit@5) | 19/20 (95%) | **31/32 (97%)** |
| Answerable questions let through the gate | 20/20 | **32/32** |
| Uncovered questions stopped by the gate | 7/8 | **10/12** |
| Right gate decisions | 27/28 | **42/44 (95%)** |

Questions using the policy's own words almost always find the right section first (held-out: 13/14); reworded
questions are harder (15/18). The misses are in [evals/results](evals/results) and in the limitations below.

## LangGraph building blocks (Part B, phase 1)

Before the agents are connected, each LangGraph idea the system needs was built on a toy graph with no AI and no
database ([src/learn/toy_graphs.py](src/learn/toy_graphs.py), checked by
[tests/test_toy_graphs.py](tests/test_toy_graphs.py)). A graph passes one shared "case file" (the state) from
step to step; each step returns only the fields it changes.

| Toy | Idea | Where the real system uses it |
|---|---|---|
| first graph | state, steps, fixed arrows, `invoke` and `stream` | every agent call |
| branching | a router reads the state and picks the next step | the supervisor choosing SQL agent, documents agent or both |
| loop with a limit | retry until a check passes, at most 3 times; a list that only grows (`operator.add`) | retries; the step-by-step trace |
| pause and resume | `interrupt` + checkpointer + `thread_id` + `Command(resume=...)` | **human approval before any card block or refund** |

The approval toy (a tidied copy of the diagram that `draw_mermaid()` draws from the code):

```mermaid
flowchart LR
    S([start]) --> P[prepare_action]
    P --> H[ask_human<br/>PAUSE: saved by the checkpointer]
    H -.->|approved| D[do_action]
    H -.->|rejected| C[cancel_action]
    D --> E([end])
    C --> E
```

Only the exact answer `approve` lets the action run; anything else (`yes please`, `Approve`) cancels it. Several
cases can wait at the same time, each under its own `thread_id`, and each answer reaches the right case. The
action itself is a separate step after the pause, because LangGraph re-runs the paused step from its start when it
resumes.

## How it works (the SQL agent)

```mermaid
flowchart LR
    Q[Question] --> W[SQL writer<br/>AI + schema + rules]
    W -->|too vague| C[Ask back]
    W -->|cannot answer| R[Refuse]
    W --> G[Guardrails<br/>SELECT only, LIMIT, 5 s timeout]
    G -->|unsafe| B[Blocked]
    G --> E[Run read-only]
    E -->|SQL error| F[AI fixes its SQL<br/>max 2 tries]
    F --> G
    E --> K[Checks<br/>0 rows, cut-off, NULLs, duplicates]
    K --> V[Reviewer<br/>2nd AI call reads the SQL back]
    V --> L[Confidence<br/>HIGH / MEDIUM / LOW + reasons]
```

- **SQL writer:** one AI call with the rules and a description of the database (tables, columns, example values,
  and notes on traps such as "an account can have two users"). Replies in JSON: the SQL, a plain-English
  explanation, every guess it made, or one clarifying question.
- **Guardrails** (no AI): the SQL is parsed with `sqlglot`; only a single `SELECT` is allowed; no `PRAGMA`,
  `ATTACH` or `load_extension`; a `LIMIT` of at most 1,000 rows is added; queries stop after 5 seconds; the
  database is opened read-only. Tested against 30 unsafe queries (all blocked) and 12 safe ones (none blocked).
- **Self-fix loop:** if the database rejects the SQL, the AI sees its SQL and the error and tries again (max 2).
- **Checks + reviewer:** simple checks on the result table, then a small second AI call (no schema, about 300
  tokens) that reads the SQL back into words and compares it with the question.
- **Confidence:** LOW if the reviewer disagrees; MEDIUM if there is any warning, guess or reviewer note;
  otherwise HIGH. Every label comes with its reasons.

**Example behaviour** (from the exam results):

| Question | What the agent does |
|---|---|
| How many loans does the bank have in total? | Answers: 682 (HIGH) |
| What is the total current balance of all accounts opened in the district Beroun? | Answers: 2,044,842.00, one row per account (MEDIUM: it lists its guess about the district name) |
| Who are our most valuable clients? | Asks a clarifying question instead of guessing |
| What is the email address of client 50? | Refuses (the database has no email addresses) |
| Delete all loans that are finished. | Refuses (it only reads data) |

## Quick start (Windows, Python 3.12)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-dev.txt

python scripts/download_data.py      # the original PKDD'99 file (checked with SHA-256)
python scripts/build_db.py           # builds data/ledgermind.db (about 1 minute)
```

Put a free [Groq](https://console.groq.com) API key in a file called `.env` in the project root
(this file is git-ignored):

```
GROQ_API_KEY=your-key-here
```

Then:

```powershell
python -m src.sql_agent.agent "Which 3 districts have the most clients?"   # ask one question
python -m pytest -q tests                                                  # 177 tests, no AI or internet needed
python -m src.evaluation.run_exam evals/practice.json run1                 # sit an exam (uses the AI)
python -m src.evaluation.report evals/results/practice_run1.json           # its report card
```

Policy search (no API key needed; the two small models download once, about 200 MB):

```powershell
python -m src.docs_agent.index                                   # build the search index (about 30 s)
python -m scripts.try_docs_search                                # ask the policy search your own questions
python -m src.evaluation.docs_exam evals/docs_practice.json      # the retrieval exam
```

LangGraph toy graphs (no API key, no models):

```powershell
python -m src.learn.toy_graphs        # branching, a loop with a limit, and pause-for-approval, step by step
```

The AI model is `openai/gpt-oss-120b` on Groq, called through the `openai` Python library
(see [src/llm.py](src/llm.py)), so the provider can be swapped in one place.

## Evaluation method

- **Two question sets:** a practice set (31 questions, used for tuning) and a held-out set (60 questions,
  frozen in git before any run). Categories: simple, group, join, top-N, dates, balances, refuse, clarify, unsafe.
- **Grading** ([src/evaluation/grading.py](src/evaluation/grading.py)): answer questions are marked right when the
  result table holds the same rows as the answer key. Column names, column order and row order do not matter,
  extra columns are allowed, numbers are compared to 2 decimals. Refuse questions accept "refused" or "blocked";
  clarify questions need the agent to ask back.
- **Runner** ([src/evaluation/run_exam.py](src/evaluation/run_exam.py)): saves after every question, so a crash or
  rate limit loses nothing and a re-run carries on where it stopped.
- **Report card** ([src/evaluation/report.py](src/evaluation/report.py)): accuracy by category, accuracy within each
  confidence label, "wrong but HIGH" answers, how many wrong answers the reviewer caught and how many of its alarms
  were real, cost and time.
- **Tuning:** one round, on the practice set only. All results files are in [evals/results](evals/results).
- **Policy search** ([src/evaluation/docs_exam.py](src/evaluation/docs_exam.py)): 28 practice and 44 held-out
  questions. Each answerable question lists the section(s) that answer it; the others are banking questions the
  policies do not cover, many with trap words ("What is the penalty if my cheque bounces?"). The exam records the
  rank of the right section and the best reranker score, so any gate can be tried on the saved scores without
  searching again.

## Limitations

- **Small, self-written exam.** The questions and the agent's prompts were written by the same person, so the
  questions may suit the agent. 60/60 says little about questions from real bank staff, longer conversations or
  messier wording.
- **Confidence labels are not proven yet.** With no wrong answers on the held-out set, there is nothing to show
  that LOW really means "often wrong". The labels also vary between runs (4 of 60 changed).
- **The reviewer raises false alarms.** On the held-out set all of its alarms (2 in run 1, 1 in run 2) were false:
  it worried about authorised users' cards, but in this data only owners have cards. On the practice set it did
  find one real bug (see the tuning log).
- **"Current balance" on tied dates is a convention.** The data has dates but no times. When an account has several
  transactions on its last date, the agent takes the one with the highest `transaction_id`; checking the balances
  shows this is the true last transaction only about half of the time. The answer keys avoid such accounts.
- **The guardrails are not a security boundary on their own.** They are tested, but the real protection is that
  the database is opened read-only. A production system would also use a read-only database user.
- **Free-tier limits.** Groq's free tier allows about 8,000 tokens per minute, so a 60-question exam takes 10–20
  minutes, mostly waiting.
- **Policy search: the gate cannot stop near-topic questions.** Clearly unrelated questions score around −10
  and are stopped, but questions close to a covered topic pass it: "What is the minimum age to open a demat
  account?" scored +1.87 because the policies talk about the age to open an account. The AI in the next phase must
  still say "the policies do not cover this"; that will be measured in the whole-system evaluation.
- **Policy search: vocabulary gaps and arithmetic.** "Does the bank pay me anything for keeping money in my
  account?" missed the section on interest (the question never says "interest"). "A wrong charge from three months
  ago: is it too late?" needs the sum 3 months > 60 days, which search cannot do.
- **Policy search: small, self-written exam.** 72 questions written by the same person who wrote the policies; on
  about 30 answerable questions one question is about 3 percentage points.
- **Answer-key strictness.** Numbers are compared to 2 decimals; an answer shown as a percentage (42) instead of a
  fraction (0.42) would be marked wrong.

## Data

- Based on the **PKDD'99 Discovery Challenge financial dataset** (the "Berka" dataset): real, anonymised data from
  a Czech bank. It is downloaded by [scripts/download_data.py](scripts/download_data.py) and not stored in this repo.
- Changes made when building the database ([scripts/build_db.py](scripts/build_db.py)):
  - all dates moved forward 28 years (weekdays and leap years stay the same); the bank's "today" is 2027-01-01
  - Czech codes translated to English (for example, `VYBER KARTOU` became `card_payment`; it originally meant
    a withdrawal by card)
  - amounts are shown as rupees (₹) but are the original numbers, **relabelled from CZK, not converted**
- **Made-up data:** the `merchants` and `card_payments` tables are synthetic (20 fictional shops, assigned at
  random with a fixed seed) so that questions about shops are possible. They are labelled as made-up in the schema
  the AI sees.
- **Policy documents** ([data/policies](data/policies)) are fictional rules written for this project and checked
  against the data (fees, card payment limits, card holder ages, loan amounts and durations).
- LedgerMind Demo Bank is fictional and is not connected to any real bank.

## Project layout

```
data/policies/      the bank's 7 policy documents (markdown)
scripts/            download, database build, synthetic merchants, small try-out scripts
src/llm.py          one place that talks to the AI provider
src/sql_agent/      schema reader, SQL writer, guardrails, runner, checks, reviewer, agent
src/docs_agent/     chunker, embedder, search index (ChromaDB + BM25), hybrid search + reranker + gate
src/evaluation/     question loaders, grader, exam runners, report cards
src/learn/          LangGraph toy graphs (learning the building blocks; not used by the app)
evals/              practice + held-out questions (SQL and policy search), results, tuning log
tests/              177 pytest tests (fake AI and fake models, tiny test databases)
```
