"""Cut the bank's policy documents into chunks: one chunk per '## ' section.

Run it:  python -m src.docs_agent.chunker
"""

from pathlib import Path

POLICY_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"


def split_sections(markdown):
    """Return the document's title and a list of (heading, body) pairs, one per '## ' section."""
    title = ""
    sections = []
    for line in markdown.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif sections:
            sections[-1][1].append(line)
    return title, [(heading, "\n".join(body).strip()) for heading, body in sections]


def chunk_document(markdown, source):
    """Turn one policy document into chunks (dicts) ready for the search index."""
    title, sections = split_sections(markdown)
    if not title:
        raise ValueError(f"{source} has no '# ' title line")
    if not sections:
        raise ValueError(f"{source} has no '## ' sections")
    chunks = []
    for number, (heading, body) in enumerate(sections, start=1):
        if not body:
            continue
        chunks.append({
            "id": f"{Path(source).stem}-{number:02d}",
            "source": source,
            "title": title,
            "section": heading,
            "text": f"{title} > {heading}\n\n{body}",
        })
    return chunks


def load_chunks(folder=POLICY_DIR):
    """Read every .md policy in the folder and return all their chunks, in a fixed order."""
    chunks = []
    for path in sorted(Path(folder).glob("*.md")):
        chunks += chunk_document(path.read_text(encoding="utf-8"), path.name)
    return chunks


if __name__ == "__main__":
    chunks = load_chunks()
    for source in sorted({c["source"] for c in chunks}):
        mine = [c for c in chunks if c["source"] == source]
        print(f"{source:<32} {len(mine)} chunks")
    longest = max(chunks, key=lambda c: len(c["text"]))
    print(f"\nTotal: {len(chunks)} chunks | longest: {longest['id']} ({len(longest['text'])} characters)")
    print("\nOne chunk, exactly as the search index will see it:")
    print(f"id: {chunks[0]['id']}  section: {chunks[0]['section']}")
    print(chunks[0]["text"])