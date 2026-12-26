import os, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
import numpy as np
from fastapi.testclient import TestClient
import app as m

m.embed = lambda texts, task: np.ones((len(texts), 4), np.float32) / 2
m.llm = lambda prompt: "Covered after 30 days (p. 1)."
m.read_pages = lambda data: ["Waiting period is 30 days."]

def test_flow():
    c = TestClient(m.app)
    def signup(n):
        r = c.post("/register", json={"name": n, "password": "password123"})
        return {"Authorization": "Bearer " + r.json()["token"]}
    a, b = signup("alice"), signup("bobby")
    d = c.post("/documents", headers=a, files={"file": ("p.pdf", b"%PDF-1.4")}).json()["doc_id"]
    q = {"doc_id": d, "question": "Waiting period?"}
    assert c.post("/ask", headers=a, json=q).json()["sources"][0]["page"] == 1
    assert c.post("/ask", headers=b, json=q).status_code == 404   # other users blocked
    assert c.post("/login", json={"name": "alice", "password": "wrongpass1"}).status_code == 401
    assert c.get("/").status_code == 200
    m.llm = lambda p: '{"required_documents": ["Bill (p. 1)"], "next_question": "Admission date?"}'
    r = c.post("/claim", headers=a, json={"doc_id": d, "story": "I was hospitalised"})
    assert r.json()["required_documents"] == ["Bill (p. 1)"]
    assert c.get("/documents", headers=b).json() == []
    assert c.delete(f"/documents/{d}", headers=b).status_code == 404
    assert c.delete(f"/documents/{d}", headers=a).status_code == 200
    assert c.get("/admin/stats", headers=a).status_code == 403
    d = c.post("/documents", headers=a, files={"file": ("p.pdf", b"%PDF-1.4")}).json()["doc_id"]
    m.llm = lambda p: "Yes (p. 1)."
    for q in ("Is surgery covered?", "And for parents?"):
        assert c.post("/ask", headers=a, json={"doc_id": d, "question": q}).status_code == 200
    assert len(c.get(f"/history/{d}", headers=a).json()) == 2
    assert c.get(f"/history/{d}", headers=b).status_code == 404
