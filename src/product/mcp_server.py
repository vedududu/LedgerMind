"""The MCP server: an AI assistant (such as Claude) can use our SQL desk and docs desk as its tools.

It only has the two LOOK-UP desks. The actions desk is not on the list, so no assistant can block a card through it.

Run it:  python -m src.product.mcp_server      (normally the assistant starts it by itself)
"""

from mcp.server import MCPServer

from src.team.docs_worker import docs_worker
from src.team.reply import reply_to_text
from src.team.sql_worker import sql_worker

SORRY = "The office could not answer right now. Please try again in a few minutes."

mcp = MCPServer("LedgerMind", instructions="Look up the records and the policies of LedgerMind Demo Bank, a pretend bank.",
                log_level="WARNING")


def as_text(slip):
    """A desk's slip as plain text. Our raw error messages stay private."""
    return SORRY if slip["status"] == "error" else reply_to_text(slip)


@mcp.tool()
def ask_database(question: str) -> str:
    """Count or look up the bank's RECORDS: clients, accounts, cards, loans and payments. Ask in plain English."""
    return as_text(sql_worker(question))


@mcp.tool()
def ask_policies(question: str) -> str:
    """Look up the bank's RULES: fees, limits, disputes, card blocking, loans. Ask in plain English."""
    return as_text(docs_worker(question))


if __name__ == "__main__":
    mcp.run()  # waits for an assistant, and talks to it through standard input and output