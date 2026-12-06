"""Ask the policy search your own questions. The two models load once; after that each question is quick.

Run it:  python -m scripts.try_docs_search
Type a question and press Enter. Press Enter on an empty line to stop.
"""

import time

from src.docs_agent.embedder import get_model
from src.docs_agent.index import get_collection
from src.docs_agent.search import GATE, get_reranker, search_policies


def main():
    if get_collection().count() == 0:
        print("The search index is empty. Build it first:  python -m src.docs_agent.index")
        return
    print("Loading the two models (only once)...")
    start = time.perf_counter()
    get_model()
    get_reranker()
    print(f"Ready in {time.perf_counter() - start:.0f} s. Type a question (empty line = stop).")

    while True:
        question = input("\nQ: ").strip()
        if not question:
            break
        start = time.perf_counter()
        result = search_policies(question)
        seconds = time.perf_counter() - start
        if result["found"]:
            best = result["chunks"][0]
            body = best["text"].split("\n\n", 1)[-1]
            print(f"FOUND (best {result['best_score']:.2f} >= gate {GATE}) in {seconds:.2f} s")
            print(f"Best match: {best['title']} > {best['section']}")
            print("  " + body[:300] + ("..." if len(body) > 300 else ""))
        else:
            print(f"NOT FOUND (best {result['best_score']:.2f} < gate {GATE}) in {seconds:.2f} s: "
                  "the docs agent will say the policies do not cover this.")
        print("Top 5:")
        for chunk in result["chunks"]:
            print(f"  {chunk['rerank_score']:7.2f}  {chunk['title']} > {chunk['section']}")


if __name__ == "__main__":
    main()