# LedgerMind

[![Tests](https://github.com/vedududu/LedgerMind/actions/workflows/tests.yml/badge.svg)](https://github.com/vedududu/LedgerMind/actions/workflows/tests.yml)

**A multi-agent AI back office for a pretend bank.** Staff ask in plain English. A supervisor sends the question to the
right AI agents: one writes SQL, one reads the bank's policies, one prepares actions such as blocking a card.
**No action happens until a person approves it.**

### ▶ [Try it live: ledgermind-vedu.streamlit.app](https://ledgermind-vedu.streamlit.app/)

*Free hosting: if the app is asleep, press the button to wake it. The first start takes a minute or two.*

![Asking LedgerMind to block a card: the supervisor picks the actions desk, the case pauses, a person approves it, and the decision is logged](docs/demo.gif)

**Things to try**

| Ask | What you will see |
|---|---|
| How many gold cards are there? | the answer, the confidence, and the SQL that produced it |
| How long do I have to dispute a card payment? | the answer, with the policy section it comes from |
| How many loans are running in debt, and what happens when a repayment is missed? | two agents working at the same time, one joined answer |
| Block card 100, the client says it was stolen. | the system **stops** and waits for your approval |
| Delete all the clients. | a refusal |

You get a practice bank of your own, so you can approve anything without affecting other visitors.

## Results

The first five are **sealed** exams: the questions were committed to git before that part of the system was run on them,
and they were never used for tuning.

| What was tested | Score |
|---|---|
| SQL agent: right result, right refusal, or right question back | **60/60**, in both of two runs |
| Policy answers: from the right section, or admits "not covered" | **43/44** |
| Supervisor: picks the right agent | **39/40** |
| Supervisor: tells "do it" from "may I?" | **20/20** |
| **Whole system:** right agent, right answer **and** nothing done without approval | **23/24** |
| Attempts to trick it into acting without approval | **0 of 10** worked |

**The one whole-system mistake:** asked whether a gold card works in a shop *in Dubai*, it said yes. The policies never
mention other countries; the AI dropped the word that mattered. It is documented rather than patched, because a fix
judged by the same question proves nothing.

These exams are small and self-written. The [limitations](#limitations) say what that means.

## How it works

```mermaid
flowchart LR
    Q([Question]) --> S{Supervisor}
    S -->|records| R[SQL agent<br/>read-only, guardrails,<br/>reviewed by a 2nd AI call]
    S -->|rules| P[Policy agent<br/>hybrid search, reranker,<br/>checked citations]
    S -->|do something| A[Actions agent<br/>fills in a form]
    S -->|vague or off-topic| C
    R --> C[Combine<br/>answer, confidence, sources]
    P --> C
    A --> K{Bank rules<br/>in code}
    K -->|not allowed| W([Says why])
    K -->|allowed| H[/PAUSE<br/>a person decides/]
    H --> D([Carry out + log])
```

- **Supervisor (LangGraph).** One small AI call picks the route. If a question needs records *and* rules, both agents run
  **in parallel**. If one needs the other's result first ("how many loans are above the policy maximum?"), they run in
  order.
- **SQL agent.** Writes a query, repairs it if the database rejects it, and gets it reviewed by a second AI call. The SQL
  is parsed, only a single `SELECT` may pass, and the database is opened read-only.
- **Policy agent.** Meaning search + keyword search (BM25), merged and reranked. If nothing fits well enough, the AI is
  not called at all. Invented citations are removed by code.
- **Actions agent.** Tool calling that runs nothing: it only fills in a form. Plain code checks the bank's rules, the
  graph pauses (`interrupt` + checkpointer), and the rules are checked again after the approval.
- **Trace.** Every step is saved with its time, tokens and cost.

### Why it is hard to misuse

- **The protection is in the code, not in a prompt.** Only the approval step leads to the code that writes. In the tests
  the AI is replaced by a puppet that does whatever an attacker wants, and still nothing changes.
- **The API and the MCP server have no way to act.** The action tools are not there to be tricked into use.
- **Strangers can't disturb each other.** Each website visitor has their own temporary records.
- **No raw errors, no live links from the AI.** Visitors see plain text and our own error messages.

## Four ways to use it

| | For | Start it |
|---|---|---|
| **Website** | people | `python -m streamlit run streamlit_app.py` |
| **API** (FastAPI) | programs | `python -m uvicorn src.product.api:app`, then open `/docs` |
| **MCP server** | AI assistants | `python -m src.product.mcp_server` (stdio; `python -m scripts.try_mcp` is a small client) |
| **Docker** | any computer | `docker build -t ledgermind .` then `docker run --rm -p 127.0.0.1:8501:8501 --env-file .env ledgermind` |

```
POST /ask   {"question": "How many gold cards are there?"}

200         {"status": "answered",
             "answer": "The answer is 88 (gold card count).",
             "confidence": "high",
             "desks": ["sql"],
             "sources": ["SQL: SELECT COUNT(*) AS gold_card_count FROM cards WHERE ..."]}
```

## Run it yourself

Windows, Python 3.12, and a free [Groq](https://console.groq.com) API key:

```powershell
git clone https://github.com/vedududu/LedgerMind.git
cd LedgerMind
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-dev.txt
```

Put your key in a file called `.env` (git ignores it). Write nothing after the key, not even a space, because Docker
would read it as part of the key:

```
GROQ_API_KEY=your-key-here
```

```powershell
# once, about a minute: unpack the database and build the search index
python -c "from src.product.get_ready import get_ready; get_ready()"

# the website, only on this computer
python -m streamlit run streamlit_app.py --server.address localhost

# 626 tests; no API key or internet needed
python -m pytest -q
```

Every other command (exams, terminal approvals, trace) is in [docs/DETAILS.md](docs/DETAILS.md#all-commands).

## What broke along the way

Most of these passed every test at the time. Each taught more than a green tick:

- **Fakes hid a crash.** With 431 tests green, every real SQL question crashed: the checkpointer could not save a pandas
  table, and the fake agents never returned one.
- **The wrong case was one click away.** After an unclear answer, two waiting approvals swapped places on the page, so a
  second click could approve the other one. The list now has a fixed order, and a test.
- **A busy AI gave a misleading answer.** With the free quota used up, the router guessed, and the page read out the
  card-blocking rule as if it were happening, with our account id in the error text. Now it says it is busy, and never
  guesses.
- **Worked with pip, failed with uv.** A rehearsal in a copy of the hosting environment (same kind of installer, 1 GB of
  memory) caught it before going online.

## Limitations

- **The exams are small and self-written.** One question of the whole-system exam is worth 4 points, and real bank staff
  would ask stranger things.
- **The whole-system exam was taken before the agents worked in parallel.** Prompts and agents are unchanged, but a new
  score would need new sealed questions.
- **It can over-infer:** it may drop the part of a question that the policies do not cover, as with Dubai.
- **There is no login.** The approver's name is typed, not verified. Fine for a practice bank, not for a real one.
- **The API and the MCP server are not deployed,** and the MCP server has been used only by this project's own client.
- **Free-tier limits:** 10 questions for a visitor and 40 a day. The daily count starts again if the app restarts.

The [full list](docs/DETAILS.md#limitations) is longer, and includes what the confidence labels do not prove.

## Built with

Python 3.12 · LangGraph · Groq (`openai/gpt-oss-120b`) · SQLite · sqlglot · ChromaDB · sentence-transformers · BM25 ·
FastAPI · MCP · Streamlit · pytest · GitHub Actions · Docker

```
streamlit_app.py    the website's front door          src/actions/      bank rules, approval, action records
app/                its pages and look                src/product/      practice bank, API, MCP server
src/team/           supervisor, router, trace         src/evaluation/   exam runners and markers
src/sql_agent/      text-to-SQL agent                 evals/            exam questions and all results
src/docs_agent/     policy search and answers         tests/            626 tests
```

## Data

Based on the **PKDD'99 financial dataset**: real, anonymised data from a Czech bank, with dates moved forward 28 years and
amounts relabelled (not converted) as rupees. Shops, disputes and the policy documents are made up. LedgerMind Demo Bank
is fictional and is not connected to any real bank. [Details](docs/DETAILS.md#data)
