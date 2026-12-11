"""Tests for getting a new computer ready. A tiny file plays the database, and the search index is a fake."""

import lzma

import pytest

from src.product import get_ready as ready


class FakeCollection:
    def __init__(self, count):
        self.number = count

    def count(self):
        return self.number


@pytest.fixture
def computer(tmp_path, monkeypatch):
    """A computer with the squeezed database only. computer.built lists every time the search was built."""
    computer = tmp_path / "bank.db"
    squeezed = tmp_path / "bank.db.xz"
    squeezed.write_bytes(lzma.compress(b"the whole bank"))
    built = []
    monkeypatch.setattr(ready, "DB_PATH", computer)
    monkeypatch.setattr(ready, "unpack", lambda: real_unpack(squeezed, computer))
    monkeypatch.setattr(ready, "get_collection", lambda: FakeCollection(0))
    monkeypatch.setattr(ready, "load_chunks", lambda: ["a chunk"])
    monkeypatch.setattr(ready, "build_index", built.append)
    return computer, built


real_unpack = ready.unpack


def test_squeezing_and_unpacking_gives_the_same_file_back(tmp_path):
    (tmp_path / "bank.db").write_bytes(b"clients and cards" * 1000)
    ready.squeeze(tmp_path / "bank.db", tmp_path / "bank.xz")
    ready.unpack(tmp_path / "bank.xz", tmp_path / "copy.db")
    assert (tmp_path / "copy.db").read_bytes() == b"clients and cards" * 1000
    assert (tmp_path / "bank.xz").stat().st_size < 1000


def test_a_new_computer_gets_the_database_and_the_search(computer):
    database, built = computer
    ready.get_ready()
    assert database.read_bytes() == b"the whole bank"
    assert built == [["a chunk"]]


def test_a_computer_that_is_ready_is_left_alone(computer, monkeypatch):
    database, built = computer
    database.write_bytes(b"my own bank")
    monkeypatch.setattr(ready, "get_collection", lambda: FakeCollection(41))
    ready.get_ready()
    assert database.read_bytes() == b"my own bank"
    assert built == []


def test_a_broken_file_never_becomes_the_database(tmp_path):
    squeezed, database = tmp_path / "bank.xz", tmp_path / "bank.db"
    squeezed.write_bytes(lzma.compress(b"clients and cards" * 1000)[:-40])  # the end is missing
    with pytest.raises(Exception):
        ready.unpack(squeezed, database)
    assert not database.exists()
