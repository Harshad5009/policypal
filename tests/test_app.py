import os
import tempfile
from datetime import date

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["GEMINI_API_KEY"] = ""  # tests never call the real API
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "")  # empty = SQLite

import pytest
from fastapi.testclient import TestClient

from app import agent, config, rag
from app.ingest import chunk_pages
from app.main import app
from scripts.make_sample_policy import build

client = TestClient(app)


def signup(email):
    res = client.post("/api/auth/register", json={"email": email, "password": "secret123"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


@pytest.fixture(scope="module")
def owner():
    return signup("owner@example.com")


@pytest.fixture(scope="module")
def policy(owner):
    pdf = build(config.DATA_DIR / "sample.pdf")
    res = client.post("/api/policies", headers=owner,
                      files={"file": ("sample.pdf", pdf.read_bytes(), "application/pdf")})
    assert res.status_code == 202, res.text
    assert client.get("/api/policies", headers=owner).json()[0]["status"] == "ready"
    return res.json()["id"]


def test_chunks_keep_page_and_section():
    chunks = chunk_pages(["1. Coverage\nA is covered.", "2. Exclusions\nB is not covered."])
    assert [(c["page"], c["section"]) for c in chunks] == [(1, "1. Coverage"), (2, "2. Exclusions")]


def test_fake_quotes_are_rejected():
    chunks = [{"id": 1, "page": 1, "section": "s", "text": "Dental treatment is not covered."}]
    assert rag.verify_citations([{"chunk_id": 1, "quote": "Dental treatment is covered fully"}], chunks) == []
    assert rag.verify_citations([{"chunk_id": 1, "quote": "treatment is not covered"}], chunks)


def test_add_months_handles_short_months():
    assert agent.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


def test_answer_cites_the_right_page(owner, policy):
    res = client.post("/api/chat", headers=owner,
                      json={"policy_id": policy, "question": "Is dental treatment covered?"}).json()
    assert res["status"] == "answered" and res["citations"][0]["page"] == 3


def test_claim_inside_waiting_period_warns(owner, policy):
    res = client.post("/api/claims/checklist", headers=owner, json={
        "policy_id": policy, "description": "cataract surgery", "policy_start": "2026-01-01",
        "treatment_date": "2026-12-01", "discharge_date": "2026-12-01"}).json()
    assert res["waiting_period"] == {"months": 24, "ends": "2028-01-01", "completed": False}
    assert res["deadline"]["date"] == "2026-12-31"
    assert "rejected" in res["warnings"][0]


def test_page_image_is_rendered(owner, policy):
    res = client.get(f"/api/policies/{policy}/pages/3?quote=Dental treatment", headers=owner)
    assert res.status_code == 200 and res.content.startswith(b"\x89PNG")


def test_other_users_cannot_see_or_delete(policy):
    other = signup("other@example.com")
    assert client.post("/api/chat", headers=other,
                       json={"policy_id": policy, "question": "dental?"}).status_code == 404
    assert client.get(f"/api/policies/{policy}/pages/1", headers=other).status_code == 404
    assert client.delete(f"/api/policies/{policy}", headers=other).status_code == 404
    assert client.get("/api/admin/stats", headers=other).status_code == 403


def test_rejects_non_pdf_and_anonymous(owner):
    res = client.post("/api/policies", headers=owner, files={"file": ("a.pdf", b"hello", "application/pdf")})
    assert res.status_code == 400
    assert client.get("/api/policies").status_code == 401


def test_compare_two_policies(owner, policy):
    pdf = (config.DATA_DIR / "sample.pdf").read_bytes()
    second = client.post("/api/policies", headers=owner,
                         files={"file": ("b.pdf", pdf, "application/pdf")}).json()["id"]
    res = client.post("/api/compare", headers=owner, json={
        "policy_ids": [policy, second], "question": "Is dental treatment covered?"}).json()
    assert [r["status"] for r in res] == ["answered", "answered"]
    assert client.delete(f"/api/policies/{second}", headers=owner).status_code == 204


def test_tables_become_readable_rows():
    import pymupdf
    from app.ingest import table_rows
    page = pymupdf.open().new_page()
    for x in (50, 200, 350):
        page.draw_line((x, 50), (x, 110))
    for y in (50, 80, 110):
        page.draw_line((50, y), (350, y))
    for x, y, t in ((60, 70, "Benefit"), (210, 70, "Limit"), (60, 100, "Ambulance"), (210, 100, "2000")):
        page.insert_text((x, y), t)
    assert "Benefit: Ambulance; Limit: 2000" in table_rows(page)


def test_scanned_page_is_read_with_ocr(tmp_path):
    import shutil
    import pymupdf
    from app.ingest import extract_pages
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract not installed")
    source = pymupdf.open()
    source.new_page().insert_text((60, 100), "Dental treatment is not covered.", fontsize=20)
    scan = pymupdf.open()
    scan.new_page().insert_image(scan[0].rect, pixmap=source[0].get_pixmap(dpi=200))
    scan.save(tmp_path / "scan.pdf")
    assert "Dental treatment" in extract_pages(str(tmp_path / "scan.pdf"))[0]


def test_delete_removes_everything(owner, policy):
    assert client.delete(f"/api/policies/{policy}", headers=owner).status_code == 204
    assert client.get("/api/policies", headers=owner).json() == []
