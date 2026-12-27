"""PDF -> pages -> clause-aware chunks -> embeddings -> database."""
import re

import pymupdf

from . import config, db, llm

HEADING = re.compile(r"^(?:section\s+\d+|\d+(?:\.\d+)*[.)]?)\s+\S.{0,80}$", re.IGNORECASE)


class IngestError(ValueError):
    pass


def table_rows(page) -> str:
    """Rewrite tables as 'header: value' lines so limits stay attached to their column names."""
    lines = []
    try:
        for table in page.find_tables().tables:
            rows = table.extract()
            header = [(c or "").strip() for c in rows[0]] if rows else []
            for row in rows[1:]:
                cells = [f"{h}: {(c or '').strip()}" for h, c in zip(header, row) if c]
                if cells:
                    lines.append("Table row. " + "; ".join(cells) + ".")
    except Exception:
        return ""  # table detection is best effort
    return "\n" + "\n".join(lines) if lines else ""


def extract_pages(path: str) -> list[str]:
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise IngestError("This file is not a readable PDF.") from exc
    with doc:
        if doc.needs_pass:
            raise IngestError("Password-protected PDFs are not supported.")
        if doc.page_count > config.MAX_PAGES:
            raise IngestError(f"Policy is longer than {config.MAX_PAGES} pages.")
        pages = []
        for page in doc:
            text = page.get_text("text", sort=True)
            if len(text.strip()) < 30:  # probably a scanned page: try OCR
                try:
                    tp = page.get_textpage_ocr(dpi=200, full=True)
                    text = page.get_text("text", textpage=tp)
                except Exception:
                    pass  # Tesseract is not installed
            pages.append(text + table_rows(page))
    return pages


def chunk_pages(pages: list[str], size: int = 900, overlap: int = 150) -> list[dict]:
    """Split at clause headings first, then by length. Chunks never cross a page."""
    chunks: list[dict] = []
    section = "General"
    for number, text in enumerate(pages, start=1):
        blocks: list[tuple[str, list[str]]] = [(section, [])]
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if HEADING.match(line):
                section = line
                blocks.append((section, []))
            blocks[-1][1].append(line)
        for title, lines in blocks:
            body = " ".join(" ".join(lines).split())
            start = 0
            while body and start < len(body):
                end = min(start + size, len(body))
                if end < len(body):
                    space = body.rfind(" ", start + size // 2, end)
                    end = space if space > 0 else end
                chunks.append({"page": number, "section": title, "text": body[start:end].strip()})
                if end >= len(body):
                    break
                start = max(end - overlap, start + 1)
    return chunks


def process(policy_id: int, path: str) -> None:
    """Read, chunk and embed one uploaded policy, then mark it ready."""
    pages = extract_pages(path)
    chunks = chunk_pages(pages)
    if not chunks:
        raise IngestError("No text found. For scanned PDFs, install Tesseract OCR.")
    vectors = llm.embed([f"{c['section']}\n{c['text']}" for c in chunks])
    with db.connect() as con:
        if not con.execute("SELECT 1 FROM policies WHERE id=?", (policy_id,)).fetchone():
            return  # deleted while processing
        for chunk, vec in zip(chunks, vectors):
            con.execute(
                "INSERT INTO chunks(policy_id, page, section, text, embedding) VALUES (?,?,?,?,?)",
                (policy_id, chunk["page"], chunk["section"], chunk["text"], db.vector(vec)))
        con.execute("UPDATE policies SET pages=?, status='ready' WHERE id=?", (len(pages), policy_id))


def create(user_id: int, filename: str, path: str) -> int:
    with db.connect() as con:
        return con.execute(
            "INSERT INTO policies(user_id, filename, path, embedder) VALUES (?,?,?,?) RETURNING id",
            (user_id, filename, path, llm.embedder_name())).fetchone()["id"]
