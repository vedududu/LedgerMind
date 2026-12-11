"""Get a new computer ready for the website: unpack the bank's database and build the policy search.

GitHub refuses files over 100 MB, and the database is 108 MB. So GitHub holds a squeezed copy of it (17 MB).

Squeeze it again, only if the database ever changes:  python -m src.product.get_ready
"""

import lzma
import shutil

from src.docs_agent.chunker import load_chunks
from src.docs_agent.index import build_index, get_collection
from src.sql_agent.schema_reader import DB_PATH

SQUEEZED = DB_PATH.with_name("ledgermind.db.xz")


def squeeze(database=DB_PATH, squeezed=SQUEEZED):
    with open(database, "rb") as big, lzma.open(squeezed, "wb") as small:
        shutil.copyfileobj(big, small)


def unpack(squeezed=SQUEEZED, database=DB_PATH):
    unfinished = database.with_name(database.name + "-unfinished")
    with lzma.open(squeezed) as small, open(unfinished, "wb") as big:
        shutil.copyfileobj(small, big)
    unfinished.replace(database)  # only a complete database gets the real name


def get_ready():
    """Do whatever is still missing. On a computer that is already set up, this does nothing."""
    if not DB_PATH.exists():
        unpack()
    if get_collection().count() == 0:
        build_index(load_chunks())


if __name__ == "__main__":
    squeeze()
    print(f"{DB_PATH.name}: {DB_PATH.stat().st_size / 1e6:.0f} MB  ->  {SQUEEZED.name}: {SQUEEZED.stat().st_size / 1e6:.0f} MB")
